"""Thin JSONL client for the existing Codex app-server, not another model runner."""
from queue import Queue
import json
import subprocess
import threading

from ..errors import WorkbenchError


class CodexClient:
    def __init__(self, command, cwd, stderr=None, env=None):
        self.process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=stderr, text=True, encoding="utf8", bufsize=1, env=env)
        self.events = Queue()
        self.pending = {}
        self.sequence = 0
        self.lock = threading.Lock()
        self.failure = None
        self.before_first_turn = None
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.process.stdout:
                message = json.loads(line)
                if "id" in message and "method" not in message:
                    with self.lock:
                        entry = self.pending.get(message["id"])
                        if entry:
                            entry["response"] = message
                            entry["ready"].set()
                else:
                    self.events.put(message)
        except (ValueError, OSError) as exc:
            self.failure = str(exc)
        finally:
            self.failure = self.failure or "Codex app-server 已退出"
            with self.lock:
                for entry in self.pending.values(): entry["ready"].set()
            self.events.put({"method": "client/closed", "params": {"message": self.failure}})

    def _send(self, value):
        with self.lock:
            if self.failure or self.process.poll() is not None:
                raise WorkbenchError("CODEX_CLOSED", self.failure or "Codex 已关闭")
            self.process.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
            self.process.stdin.flush()

    def request(self, method, params=None, timeout=30):
        with self.lock:
            self.sequence += 1
            identity = self.sequence
            entry = {"ready": threading.Event()}
            self.pending[identity] = entry
        try:
            if method == "turn/start" and self.before_first_turn is not None:
                # Persist the session before dispatch, even if the reply is lost.
                self.before_first_turn()
                self.before_first_turn = None
            self._send({"id": identity, "method": method, "params": params or {}})
            if not entry["ready"].wait(timeout):
                raise WorkbenchError("CODEX_REPLY_UNKNOWN", f"{method} 响应超时；不要盲目重发可能已开始的回合")
            response = entry.get("response")
            if response is None:
                raise WorkbenchError("CODEX_CLOSED", self.failure or "Codex 已关闭")
            if "error" in response:
                raise WorkbenchError("CODEX_REQUEST_FAILED", response["error"].get("message", "Codex 请求失败"))
            return response["result"]
        finally:
            with self.lock: self.pending.pop(identity, None)

    def notify(self, method, params=None):
        self._send({"method": method, "params": params or {}})

    def reply(self, identity, result):
        self._send({"id": identity, "result": result})

    def initialize(self):
        result = self.request("initialize", {"clientInfo": {"name": "cv-workbench", "title": "CV Workbench", "version": "0.1.0"},
                                              "capabilities": {"experimentalApi": True}})
        self.notify("initialized")
        return result

    def close(self):
        if self.process.poll() is None:
            try: self.process.stdin.close()
            except OSError: pass
            try: self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=5)
        self.reader.join(timeout=2)

    def __enter__(self): return self
    def __exit__(self, *_): self.close()
