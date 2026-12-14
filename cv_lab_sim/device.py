"""Local cv-machine/1 fixture. No GUI, SSH, serial port or instrument SDK."""
from hashlib import sha256
from pathlib import Path
import json
import re
import sys
import time
import uuid

BASE = Path(__file__).resolve().parent
CV = BASE.parent
sys.path.insert(0, str(CV))
from cv_workbench.errors import WorkbenchError
from cv_workbench.storage import atomic_bytes, digest, exclusive_file, load, save

MACHINE = "offline-cv-fixture"
TAG = {"evidence": "synthetic", "hardware_verified": False}
CONFIG = {"schema": "offline-cv-fixture/1", "expected_source_evidence": "desktop_demo",
          "machine_id": MACHINE}


def require(condition, code):
    if not condition:
        raise WorkbenchError(code, "Simulated B: " + code)


def setup(root, scenario):
    root.mkdir()
    save(root / "machine.json", CONFIG)
    save(root / "state.json", dict(scenario=scenario, store=uuid.uuid4().hex, session=None,
                                   reset=None, fault=False, jobs={}, events=[], active=None,
                                   staged={}, reset_count=0))


def trace(root, event, **info):
    with (root / "device.jsonl").open("a", encoding="utf8") as f:
        print(json.dumps(dict(at=time.time(), event=event, **info), ensure_ascii=False), file=f)


def health(root, s):
    attached = bool(s["session"])
    control = dict(human_control=s["fault"], stop_latched=s["fault"], all_devices_stopped=False)
    gui = dict(gui_session_id=s["session"], gui_visible=True, desktop_interactive=True,
               startup_reset_supported=True, startup_reset=s["reset"], active_task=s["active"],
               abandoned=s["fault"], operator_control=control, paused=False) if attached else {}
    return dict(machine_id=MACHINE, store_id=s["store"], gui_session_id=s["session"] or "unattached",
                connected=attached, gui_visible=attached, gui=gui, backend="offline_fixture",
                execution_enabled=True, execution_ready=attached and not s["fault"] and not s["active"]
                and (s["reset"] or {}).get("state") == "completed",
                evidence="desktop_demo" if attached else "no_gui_evidence", hardware_verified=False,
                transfer=dict(namespace_kind="native_filesystem", data_root=str(root)))


def emit(root, s, job, state, reason=""):
    seq = len(s["events"]) + 1
    job.update(state=state, state_version=job["state_version"] + 1, reason=reason)
    evt = dict(machine_id=MACHINE, task_id=job["task_id"], event_id=f"{MACHINE}:{s['store']}:{seq}",
               sequence=seq, state=state, state_version=job["state_version"], reason=reason, **TAG)
    s["events"].append(evt)
    trace(root, "state", **evt)


def acquire(root, job, group):
    """Record only this group's synthetic files. Publishing the manifest is a later step."""
    directory = root / "tasks" / job["task_id"] / "output"
    fixture = CV / "cv_closed_loop" / "fixtures" / "v9"
    positions = job["request"]["sample_order"][(group - 1) * 3:group * 3]
    for channel, position in enumerate(positions, 1):
        for role, src in (("reference", "ref-current.csv"), ("sample", "ref-next.csv")):
            raw = (fixture / src).read_bytes()
            name = f"g{group}-ch{channel}-{role}.csv"
            atomic_bytes(directory / name, raw)
            job["curves"].append(dict(group=group, channel=channel, position=position, role=role,
                                      file=name, sha256=sha256(raw).hexdigest(), current_unit="mA",
                                      potential_unit="mV"))
    trace(root, "synthetic_group", task_id=job["task_id"], group=group, positions=positions)


def seal(root, job):
    request = job["request"]
    tid = job["task_id"]
    directory = root / "tasks" / tid / "output"
    common = dict(plan_sha256=request["plan_sha256"], **TAG)
    artifacts = []
    for row in job["curves"]:
        path = directory / row["file"]
        require(sha256(path.read_bytes()).hexdigest() == row["sha256"], "ARTIFACT_CHECKSUM_MISMATCH")
        artifacts.append(dict(artifact_id=path.name, path=path.name, size=path.stat().st_size,
                              **{k: v for k, v in row.items() if k != "file"}))
    def rows(role):
        result = [{k: v for k, v in r.items() if k != "role"} for r in job["curves"] if r["role"] == role]
        require([r["position"] for r in result] == request["sample_order"], "RESULT_INCOMPLETE")
        if role == "sample":
            for row in result:
                row["submitted_cv"] = request["batch"]["分析仪参数"][row["position"]]
        return result
    data = dict(schema="cv-execution/1", job_id=tid, status="completed", measurements=rows("sample"),
                reference_measurements=rows("reference"), **common)
    receipt = dict(task_id=tid, source_accepted=True, producer_finished=True, queue_idle=True, **common)
    for name, role, obj in (("results.json", "execution", data), ("receipt.json", "receipt", receipt)):
        save(directory / name, obj)
        raw = (directory / name).read_bytes()
        artifacts.append(dict(artifact_id=name, path=name, role=role, size=len(raw),
                              sha256=sha256(raw).hexdigest()))
    save(directory / "manifest.json", dict(schema="cv-artifacts/1", machine_id=MACHINE, task_id=tid,
         sealed=True, artifacts=artifacts, **common))


def tick(root):
    """The test host owns the device clock. MCP reads do not advance a task."""
    with exclusive_file(root / "state.lock"):
        s = load(root / "state.json")
        if time.time() < s.get("next", float("inf")):
            return
        s.pop("next")
        reset = s["reset"]
        if reset and reset["state"] in ("pending", "running"):
            if reset["state"] == "pending":
                reset["state"] = "running"
                s["next"] = time.time() + 0.85
            elif s["scenario"] == "reset_failure":
                reset.update(state="failed", reason="Injected startup failure")
                s["fault"] = True
            else:
                reset["state"] = "completed"
            trace(root, "reset", **reset)
        elif s["active"]:
            job = s["jobs"][s["active"]]
            state = job["state"]
            if state == "running":
                group = job["groups_done"] + 1
                if group == 2 and s["scenario"] == "group_failure":
                    emit(root, s, job, "failed", "Synthetic failure in group 2. Operator review required.")
                    s.update(active=None, fault=True)
                else:
                    acquire(root, job, group)
                    job["groups_done"] = group
                    if group * 3 >= len(job["request"]["sample_order"]):
                        emit(root, s, job, "collecting")
            elif state == "collecting":
                seal(root, job)
                emit(root, s, job, "completed")
                s["active"] = None
            else:
                nxt = {"queued": "source_accepted", "source_accepted": "enqueuing", "enqueuing": "running"}
                emit(root, s, job, nxt[state])
            if s["active"]:
                # Leave a window to test unsupported control while the second batch runs.
                delay = 3.5 if len(s["jobs"]) == 2 and job["state"] == "running" else .55
                s["next"] = time.time() + delay
        save(root / "state.json", s)


def dispatch(root, s, op, a):
    if op == "application.connect":
        if not s["session"]:
            s["session"] = uuid.uuid4().hex
        return health(root, s)
    if op == "application.status":
        return health(root, s)
    if op == "application.capabilities":
        return dict(machine_id=MACHINE, operations=["full_batch", "status"],
                    device_operations=["device.probe", "startup.reset"], all_devices_stop_supported=False)
    if op == "application.invoke":
        if a["operation"] == "device.probe":
            return health(root, s)
        require(a["operation"] == "startup.reset" and not a.get("arguments"), "OPERATION_UNAVAILABLE")
        require(s["session"], "SOURCE_GUI_NOT_READY")
        if s["reset"]:
            return s["reset"]
        require(not s["active"] and not s["fault"], "MACHINE_BUSY")
        s["reset_count"] += 1
        s["reset"] = dict(operation="startup.reset", operation_id=s["session"], gui_session_id=s["session"],
                          state="pending", **TAG)
        s["next"] = time.time() + .25
        trace(root, "reset", **s["reset"])
        return s["reset"]
    if op == "events.read":
        events = [e for e in s["events"] if e["sequence"] > a["after"]][:100]
        return dict(machine_id=MACHINE, store_id=s["store"], events=events,
                    next_cursor=events[-1]["sequence"] if events else a["after"])
    tid = a.get("task_id") or a.get("request", {}).get("task_id", "")
    require(re.fullmatch("[0-9a-f]{32}", tid), "INVALID_TASK")
    if op == "input.commit":
        directory = root / "incoming" / tid
        r = load(directory / "request.json")
        raw = (directory / "original.json").read_bytes()
        require(r["machine_id"] == MACHINE and r["task_id"] == tid, "TASK_IDENTITY_MISMATCH")
        require(sha256(raw).hexdigest() == r["original_sha256"]
                and digest(json.loads(raw)) == r["plan_sha256"] == digest(r["batch"]), "INPUT_CHECKSUM_MISMATCH")
        require(r["sample_order"] and r["sample_order"] == list(json.loads(raw)["空瓶字典"]), "SOURCE_FORMAT")
        require(s["staged"].get(tid, digest(r)) == digest(r), "IDEMPOTENCY_CONFLICT")
        s["staged"][tid] = digest(r)
        return {"task_id": tid, "staged": True}
    if op == "experiment.start":
        r = a["request"]
        require(s["staged"].get(tid) == digest(r), "INPUT_NOT_STAGED")
        if tid not in s["jobs"]:
            require(s["session"] and s["session"] == r["gui_session_id"], "GUI_SESSION_CHANGED")
            require(not s["fault"], "OPERATOR_HAS_CONTROL")
            require((s["reset"] or {}).get("state") == "completed", "STARTUP_RESET_REQUIRED")
            require(not s["active"], "MACHINE_BUSY")
            require(all(j["request"]["idempotency_key"] != r["idempotency_key"] for j in s["jobs"].values()),
                    "IDEMPOTENCY_CONFLICT")
            job = dict(task_id=tid, request=r, curves=[], state_version=0, groups_done=0)
            s["jobs"][tid] = job
            s.update(active=tid, next=time.time() + .5)
            emit(root, s, job, "queued")
    job = s["jobs"].get(tid)
    require(job, "TASK_ABSENT")
    if op in ("experiment.status", "experiment.start"):
        state = job["state"]
        return {**health(root, s), **{k: job[k] for k in ("task_id", "state", "state_version", "reason")},
                "source_accepted": state != "queued", "execution_started": job["state_version"] >= 4,
                "all_devices_stopped": False, "recovery": {"agent_retry_safe": False, "kind": "operator_required"}}
    if op in ("experiment.pause", "experiment.resume", "experiment.cancel", "experiment.stop"):
        trace(root, "rejected_control", task_id=tid, op=op, state=job["state"])
        raise WorkbenchError("CONTROL_UNSUPPORTED", "Offline batches cannot be interrupted.")
    if op in ("artifact.list", "artifact.resolve"):
        require(job["state"] == "completed", "RESULT_NOT_READY")
        m = load(root / "tasks" / tid / "output" / "manifest.json")
        if op == "artifact.list":
            return m
        name = a["artifact_id"]
        require(name in {x["artifact_id"] for x in m["artifacts"]}, "ARTIFACT_NOT_FOUND")
        return dict(task_id=tid, artifact_id=name, relative_path=f"tasks/{tid}/output/{name}")
    raise WorkbenchError("CONTROL_UNSUPPORTED", "Offline test covers uninterrupted batches only.")


def rpc(config):
    root = config.resolve().parent
    require(root.is_relative_to(BASE / "runs") and load(config) == CONFIG, "FIXTURE_ONLY")
    message = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    op = message["operation"]
    reply = dict(protocol="cv-machine/1", machine_id=MACHINE)
    with exclusive_file(root / "state.lock"):
        s = load(root / "state.json")
        try:
            result = dispatch(root, s, op, message["arguments"])
            if op in ("application.connect", "application.invoke", "input.commit", "experiment.start"):
                save(root / "state.json", s)
            reply.update(ok=True, data=result)
        except WorkbenchError as exc:
            reply.update(ok=False, error=dict(code=exc.code, message=str(exc)))
        trace(root, "rpc", op=op, ok=reply["ok"], code=reply.get("error", {}).get("code"))
    print(json.dumps(reply))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--config" or sys.argv[3] != "rpc":
        raise SystemExit("Use run.py to run the local fixture.")
    rpc(Path(sys.argv[2]))
