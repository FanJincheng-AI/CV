"""Persistent, explicitly synthetic execution adapter, isolated from all instrument code."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time

from ..contracts import TERMINAL
from ..errors import WorkbenchError
from ..storage import encoded, load, save


class SimulatedMachine:
    def __init__(self, workspace):
        self.workspace = workspace
        self.root = workspace.root / "machine"
        self.machine_id = workspace.machine["machine_id"]
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,request TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,claimed INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,body TEXT NOT NULL);
            """)
            db.execute("INSERT OR IGNORE INTO metadata VALUES ('store_id',?)", (uuid4().hex,))
            self.store_id = db.execute("SELECT value FROM metadata WHERE key='store_id'").fetchone()[0]

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.root / "simulated.sqlite", timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _emit(self, db, task_id, state, version, reason=""):
        body = {"machine_id": self.machine_id, "task_id": task_id, "state": state,
                "state_version": version, "reason": reason, "evidence": "synthetic",
                "hardware_verified": False}
        db.execute("INSERT INTO events(body) VALUES (?)", (encoded(body).decode(),))

    def health(self):
        with self._db() as db:
            heartbeat = db.execute("SELECT value FROM metadata WHERE key='runner_heartbeat'").fetchone()
            shutting_down = db.execute("SELECT 1 FROM metadata WHERE key='runner_shutdown'").fetchone()
        runner_ready = bool(heartbeat and not shutting_down and time.time() - float(heartbeat[0]) < 5)
        return {"machine_id": self.machine_id, "store_id": self.store_id,
                "gui_session_id": "simulator-" + self.store_id, "connected": True,
                "backend": "simulated", "evidence": "synthetic", "hardware_verified": False,
                "independent_runner_ready": runner_ready,
                "note": "隔离模拟执行端，不读取点位、不连接仪器"}

    def capabilities(self):
        return {**self.health(), "operations": ["full_batch", "status", "pause", "resume", "cancel", "stop"],
                "device_operations": ["device.probe","startup.reset"], "all_devices_stop_supported": False}

    def stage(self, task_id, files):
        if not __import__("re").fullmatch(r"[0-9a-f]{32}", task_id):
            raise WorkbenchError("INVALID_TASK", "任务身份无效")
        target = self.root / task_id / "input"
        target.mkdir(parents=True, exist_ok=True)
        from ..storage import atomic_bytes
        for name, source in files.items():
            if name not in {"original.json", "request.json"}:
                raise WorkbenchError("INVALID_INPUT_FILE", "输入文件不在执行包白名单中")
            atomic_bytes(target / name, Path(source).read_bytes())
        return {"task_id": task_id, "staged": True, "execution_started": False}

    def submit(self, request):
        task_id = request["task_id"]
        from ..storage import digest
        fingerprint = digest(request)
        original = self.root / task_id / "input/original.json"
        if not original.is_file() or sha256(original.read_bytes()).hexdigest() != request["original_sha256"]:
            raise WorkbenchError("INPUT_CHECKSUM_MISMATCH", "远端暂存输入与原件身份不一致")
        if not request["batch"].get("空瓶字典"):
            raise WorkbenchError("SOURCE_INPUT_UNSUPPORTED", "模拟整轮执行需要样品；无样品连接测试请调用 device.probe")
        with self._db() as db:
            row = db.execute("SELECT fingerprint FROM jobs WHERE id=?", (task_id,)).fetchone()
            if row:
                if row["fingerprint"] != fingerprint:
                    raise WorkbenchError("IDEMPOTENCY_CONFLICT", "同一任务已绑定其他输入")
            else:
                heartbeat = db.execute("SELECT value FROM metadata WHERE key='runner_heartbeat'").fetchone()
                if not heartbeat or time.time() - float(heartbeat[0]) >= 5 or db.execute("SELECT 1 FROM metadata WHERE key='runner_shutdown'").fetchone():
                    self._require_runner()
                busy = db.execute("SELECT id FROM jobs WHERE state NOT IN ('completed','failed','cancelled','stopped')").fetchone()
                if busy:
                    raise WorkbenchError("MACHINE_BUSY", "设备已有活动或未知任务", active_task_id=busy["id"])
                db.execute("INSERT INTO jobs(id,fingerprint,request,state,version) VALUES (?,?,?,'queued',1)",
                           (task_id, fingerprint, encoded(request).decode()))
                self._emit(db, task_id, "queued", 1)
        return self.status(task_id)

    def _require_runner(self):
        raise WorkbenchError("SIMULATOR_NOT_RUNNING", "请先独立启动 simulator；MCP不能持有执行进程，否则断开连接可能终止任务")

    def status(self, task_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise WorkbenchError("TASK_ABSENT", "执行端尚无此任务")
        state = row["state"]
        return {**self.health(), "task_id": task_id, "state": state, "state_version": row["version"],
                "reason": row["reason"], "source_accepted": state not in {"queued", "cancelled"},
                "execution_started": bool(row["claimed"]), "all_devices_stopped": False,
                'recovery':self._recovery(task_id)}

    def _recovery(self,task_id):
        with self._db() as db:row=db.execute('SELECT value FROM metadata WHERE key=?',('retry:'+task_id,)).fetchone()
        return {'agent_retry_safe':bool(row and row[0]=='true'),'kind':'synthetic_read_retry' if row else 'operator_required'}

    def pause_for_retry(self,task_id,reason):
        self._transition(task_id,'awaiting_operator',reason)
        with self._db() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('retry:'+task_id,'true'))
        return self.status(task_id)

    def _transition(self, task_id, state, reason=""):
        with self._db() as db:
            row = db.execute("SELECT state,version FROM jobs WHERE id=?", (task_id,)).fetchone()
            if row["state"] in TERMINAL:
                return False
            version = row["version"] + 1
            db.execute("UPDATE jobs SET state=?,version=?,reason=? WHERE id=?", (state, version, reason, task_id))
            self._emit(db, task_id, state, version, reason)
        return True

    def control(self, task_id, action, expected_version=None,require_safe_recovery=False):
        with self._db() as db:
            row = db.execute("SELECT state,version FROM jobs WHERE id=?", (task_id,)).fetchone()
            if row is None:
                raise WorkbenchError("TASK_ABSENT", "执行端尚无此任务")
            if expected_version is not None and row["version"] != expected_version:
                raise WorkbenchError("STATE_CONFLICT", "任务状态已改变，请重新查询")
            state = row["state"]
            if require_safe_recovery:
                retry=db.execute('SELECT value FROM metadata WHERE key=?',('retry:'+task_id,)).fetchone()
                if not retry or retry[0]!='true':raise WorkbenchError('RECOVERY_REQUIRES_OPERATOR','当前暂停不是可安全重试状态')
            if state in TERMINAL:
                return self._snapshot_row(task_id, state, row["version"])
            if action == "cancel":
                if state != "queued":
                    raise WorkbenchError("ALREADY_DISPATCHED", "已派发任务，请明确请求停止")
                target = "cancelled"
            elif action == "stop": target = "stop_requested"
            elif action == "pause" and state in {"queued", "source_accepted", "enqueuing", "running"}: target = "awaiting_operator"
            elif action == "resume" and state == "awaiting_operator": target = "running"
            else: raise WorkbenchError("CONTROL_UNSUPPORTED", "此状态不支持该控制操作")
            version = row["version"] + 1
            db.execute('DELETE FROM metadata WHERE key=?',('retry:'+task_id,))
            db.execute("UPDATE jobs SET state=?,version=?,reason=? WHERE id=?", (target, version, "模拟控制：" + action, task_id))
            self._emit(db, task_id, target, version, "模拟控制：" + action)
        return self.status(task_id)

    def _snapshot_row(self, task_id, state, version):
        return {"machine_id": self.machine_id, "task_id": task_id, "state": state,
                "state_version": version, "evidence": "synthetic", "all_devices_stopped": False}

    def events(self, after):
        with self._db() as db:
            rows = db.execute("SELECT seq,body FROM events WHERE seq>? ORDER BY seq LIMIT 100", (after,)).fetchall()
        events = [{**json.loads(row["body"]), "sequence": row["seq"],
                   "event_id": f"{self.machine_id}:{self.store_id}:{row['seq']}"} for row in rows]
        return {"machine_id": self.machine_id, "store_id": self.store_id, "events": events,
                "next_cursor": rows[-1]["seq"] if rows else after}

    def manifest(self, task_id):
        if self.status(task_id)["state"] != "completed":
            raise WorkbenchError("RESULT_NOT_READY", "仅封存完成的任务可获取结果")
        return load(self.root / task_id / "output/manifest.json")

    def fetch(self, task_id, artifact_id, destination):
        entries = self.manifest(task_id)["artifacts"]
        entry = next((item for item in entries if item["artifact_id"] == artifact_id), None)
        if entry is None:
            raise WorkbenchError("ARTIFACT_NOT_FOUND", "该任务没有此文件引用")
        shutil.copyfile(self.root / task_id / "output" / entry["path"], destination)

    def invoke(self, operation, arguments):
        if operation=='startup.reset' and not arguments:
            with self._db() as db:
                busy=db.execute("SELECT 1 FROM jobs WHERE state NOT IN ('completed','failed','cancelled','stopped')").fetchone()
                if busy: raise WorkbenchError('MACHINE_BUSY','已有未结束任务，不能进行启动复位')
                prior=db.execute("SELECT value FROM metadata WHERE key='startup_reset'").fetchone()
                if prior:return {**json.loads(prior[0]), 'reset_receipt_reused':True}
                result={'operation':'startup.reset','state':'completed','operation_id':uuid4().hex,
                        'gui_session_id':'simulator-'+self.store_id,'evidence':'synthetic','hardware_verified':False}
                db.execute("INSERT INTO metadata VALUES ('startup_reset',?)",(encoded(result).decode(),))
                return result
        if operation != "device.probe" or arguments:
            raise WorkbenchError("OPERATION_UNAVAILABLE", "模拟执行端没有此设备操作；不会模拟成真机成功")
        return {**self.health(), "probe": "simulator_only", "device_connected": False}

    def serve(self):
        """Run as a sibling of MCP/Codex, analogous to the separate instrument GUI.

        A stdio client's process-tree cleanup may kill children of its server even
        with DETACHED_PROCESS. Independent execution must therefore have its own owner.
        """
        import threading
        token = uuid4().hex
        with self._db() as db:
            row = db.execute("SELECT value FROM metadata WHERE key='runner_heartbeat'").fetchone()
            if row and time.time() - float(row[0]) < 5:
                raise WorkbenchError("SIMULATOR_ALREADY_RUNNING", "已有独立模拟执行端")
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_token',?)", (token,))
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_heartbeat',?)", (str(time.time()),))
            db.execute("DELETE FROM metadata WHERE key='runner_shutdown'")
            # Claimed tasks without a living owner cannot be silently replayed.
            for row in db.execute("SELECT id,version FROM jobs WHERE claimed=1 AND state NOT IN ('completed','failed','cancelled','stopped')").fetchall():
                db.execute("UPDATE jobs SET state='unknown',version=version+1,reason='模拟执行端重启，需核对' WHERE id=?", (row["id"],))
                self._emit(db, row["id"], "unknown", row["version"] + 1, "模拟执行端重启，需核对")
        stopped = threading.Event()
        def heartbeat():
            while not stopped.wait(0.5):
                with self._db() as db:
                    db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_heartbeat',?)", (str(time.time()),))
        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            while True:
                with self._db() as db:
                    if db.execute("SELECT 1 FROM metadata WHERE key='runner_shutdown'").fetchone(): break
                    rows = db.execute("SELECT id FROM jobs WHERE claimed=0 AND state NOT IN ('completed','failed','cancelled','stopped','unknown') ORDER BY rowid").fetchall()
                for row in rows:
                    try: self.run(row["id"])
                    except Exception as exc:
                        self._transition(row["id"], "failed", f"模拟执行失败：{type(exc).__name__}: {exc}")
                time.sleep(0.05)
        finally:
            stopped.set()
            thread.join(timeout=2)
            with self._db() as db:
                db.execute("DELETE FROM metadata WHERE key='runner_heartbeat'")

    def shutdown_runner(self):
        with self._db() as db:
            active = db.execute("SELECT id FROM jobs WHERE state NOT IN ('completed','failed','cancelled','stopped') LIMIT 1").fetchone()
            if active:
                raise WorkbenchError("SIMULATOR_BUSY", "先明确处理原任务；关闭模拟执行端不代替停止任务", task_id=active["id"])
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_shutdown','1')")
        deadline = time.monotonic() + 6
        while True:
            with self._db() as db:
                heartbeat = db.execute("SELECT value FROM metadata WHERE key='runner_heartbeat'").fetchone()
            if not heartbeat or time.time() - float(heartbeat[0]) >= 5: break
            if time.monotonic() > deadline:
                raise WorkbenchError("SIMULATOR_SHUTDOWN_UNKNOWN", "模拟执行端退出待确认")
            time.sleep(0.05)
        return {"simulator_shutdown_requested": True, "hardware_affected": False}

    def start_runner(self):
        if self.health()["independent_runner_ready"]:
            return None
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / "run.py"),
                   "--workspace", str(self.workspace.config_path), "simulator"]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        log = (self.root / "runner.log").open("ab")
        try:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       creationflags=flags, start_new_session=os.name != "nt")
        finally: log.close()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self.health()["independent_runner_ready"]: return process
            if process.poll() is not None: break
            time.sleep(0.05)
        process.terminate()
        process.wait(timeout=5)
        raise WorkbenchError("SIMULATOR_LAUNCH_FAILED", "独立模拟执行端未就绪，请查看runner.log")

    def run(self, task_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (task_id,)).fetchone()
            if row is None or row["claimed"] or row["state"] in TERMINAL or row["state"] == "unknown":
                return
            db.execute("UPDATE jobs SET claimed=1 WHERE id=?", (task_id,))
            request = json.loads(row["request"])
        delay = float(self.workspace.machine.get("step_seconds", 0.15))
        for stage in ("source_accepted", "enqueuing", "running", "collecting"):
            time.sleep(delay)
            if not self._advance(task_id, stage): return
        self._outputs(task_id, request)
        self._advance(task_id, "completed")

    def _advance(self, task_id, target):
        # Observe controls and publish the next stage within one transaction.
        # Waiting retries the same stage, so a pause cannot skip queue construction.
        while True:
            with self._db() as db:
                row = db.execute("SELECT state,version FROM jobs WHERE id=?", (task_id,)).fetchone()
                current = row["state"]
                if current in TERMINAL or current == "unknown": return False
                if current != "awaiting_operator":
                    state = "stopped" if current == "stop_requested" else target
                    reason = "仅模拟任务已停止，没有物理停止证据" if state == "stopped" else ""
                    version = row["version"] + 1
                    db.execute("UPDATE jobs SET state=?,version=?,reason=? WHERE id=?", (state, version, reason, task_id))
                    self._emit(db, task_id, state, version, reason)
                    return state != "stopped"
            time.sleep(0.03)

    def _outputs(self, task_id, request):
        output = self.root / task_id / "output"
        output.mkdir(exist_ok=True)
        fixture = self.workspace.legacy_root / "fixtures/v9/ref-current.csv"
        measurements, references, artifacts = [], [], []
        for index, position in enumerate(request.get("sample_order", list(request["batch"]["空瓶字典"]))):
            for role, target in (("sample", measurements), ("reference", references)):
                name = f"measurement-{index + 1}-{role}.csv"
                raw = fixture.read_bytes()
                (output / name).write_bytes(raw)
                row = {"position": position, "group": index // 3 + 1, "channel": index % 3 + 1,
                       "file": name, "sha256": sha256(raw).hexdigest(), "potential_unit": "mV", "current_unit": "mA",
                       "submitted_cv": request["batch"]["分析仪参数"][position]}
                target.append(row)
                artifacts.append({"artifact_id": name, "path": name, "role": role, "position": position,
                                  "channel": row["channel"], "potential_unit": "mV", "current_unit": "mA",
                                  "size": len(raw), "sha256": row["sha256"]})
        result = {"schema": "cv-execution/1", "job_id": task_id, "plan_sha256": request["plan_sha256"],
                  "status": "completed", "evidence": "synthetic", "hardware_verified": False,
                  "measurements": measurements, "reference_measurements": references}
        receipt = {"task_id": task_id, "plan_sha256": request["plan_sha256"], "source_accepted": True,
                   "producer_finished": True, "queue_idle": True, "evidence": "synthetic", "hardware_verified": False}
        for name, body, role in (("results.json", result, "execution"), ("receipt.json", receipt, "receipt")):
            save(output / name, body)
            raw = (output / name).read_bytes()
            artifacts.append({"artifact_id": name, "path": name, "role": role, "size": len(raw), "sha256": sha256(raw).hexdigest()})
        save(output / "manifest.json", {"schema": "cv-artifacts/1", "machine_id": self.machine_id,
             "task_id": task_id, "plan_sha256": request["plan_sha256"], "sealed": True,
             "evidence": "synthetic", "artifacts": artifacts})
