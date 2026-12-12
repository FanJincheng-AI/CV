"""Local-only front end for the delivery's existing offline verification."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
STATE = {"status": "idle"}
STAGES = [
    ("python-syntax", "Python 源码语法"),
    ("package-info", "原 r12.3 发布包完整性"),
    ("deployment-tests", "本机部署与统一入口回归"),
    ("init-simulator", "创建独立模拟工作区"),
    ("two-rounds", "两轮模拟实验与数据分析"),
    ("stop-simulator", "模拟服务退出"),
]


def read_tail(path, limit=16000):
    if not path.exists():
        return ""
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - limit))
        return stream.read().decode("utf-8-sig", errors="replace")


def snapshot():
    with LOCK:
        state = dict(STATE)
    if state.get("run"):
        directory = Path(state["run"])
        state["stages"] = [{"label": label, "done": (directory / (key + ".stdout.txt")).exists()}
                           for key, label in STAGES]
        logs = []
        for path in sorted(directory.glob("*.txt")):
            content = read_tail(path, 5000).strip()
            if content:
                logs.append(path.name + "\n" + content)
        state["logs"] = "\n\n".join(logs)[-48000:]
    else:
        state["stages"] = [{"label": label, "done": False} for _, label in STAGES]
    state["console"] = read_tail(ROOT / "verification/ui-last-run.log") if state["status"] != "idle" else ""
    return state


def verify():
    directory = ROOT / "verification"
    runs = directory / "runs"
    runs.mkdir(exist_ok=True)
    before = set(runs.iterdir())
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for name in ("CV_MODEL_API_KEY", "OPENAI_API_KEY", "PYTHONPATH", "PYTHONHOME"):
        env.pop(name, None)
    try:
        with (directory / "ui-last-run.log").open("wb") as log:
            child = subprocess.Popen([str(ROOT / "cv_workbench/.venv/Scripts/python.exe"),
                                      "-u", str(directory / "verify_local.py")], cwd=ROOT,
                                     env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            while child.poll() is None:
                new = [p for p in runs.iterdir() if p not in before and p.is_dir()]
                if new:
                    with LOCK:
                        STATE["run"] = str(max(new, key=lambda p: p.stat().st_mtime))
                threading.Event().wait(0.5)
            code = child.wait()
        result = json.loads((directory / "latest-result.json").read_text(encoding="utf8"))
        with LOCK:
            if result.get("run") != STATE.get("run"):
                raise RuntimeError("未得到本次运行的报告；请查看运行日志。")
            STATE.update(status="passed" if code == 0 and result.get("ok") else "failed",
                         result=result, report=str(directory / "latest-result.json"))
    except Exception as exc:
        with LOCK:
            STATE.update(status="failed", error=str(exc))


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, content_type="application/json; charset=utf-8"):
        raw = body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.headers.get("Host") not in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}:
            return self.reply(403, "{}")
        if self.path == "/":
            html = Path(__file__).with_name("index.html").read_text(encoding="utf8").replace("__TOKEN__", TOKEN)
            return self.reply(200, html, "text/html; charset=utf-8")
        if self.path == "/api/status":
            return self.reply(200, json.dumps(snapshot(), ensure_ascii=False))
        return self.reply(404, "{}")

    def do_POST(self):
        if self.path != "/api/run" or self.headers.get("X-CV-Test") != TOKEN:
            return self.reply(403, "{}")
        with LOCK:
            if STATE["status"] == "running":
                return self.reply(409, '{"error":"已有测试正在运行"}')
            STATE.clear()
            STATE.update(status="running")
        threading.Thread(target=verify, daemon=True).start()
        self.reply(202, '{"started":true}')

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args()
    ROOT, PORT = args.root.resolve(), args.port
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        if args.open_browser:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/status", timeout=2) as response:
                    existing = json.load(response)
                if "stages" in existing and "status" in existing:
                    webbrowser.open(f"http://127.0.0.1:{PORT}")
                    raise SystemExit(0)
            except (OSError, ValueError):
                pass
        raise
    if args.open_browser:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    print(f"CV offline test: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
