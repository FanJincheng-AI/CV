"""Independent, durable stop interlock. A latch is never a hardware acknowledgement."""
import asyncio
from pathlib import Path
import time
from uuid import uuid4

from .loop_store import load, lock, save

STOP_FILE = "STOP.json"


def admission_lock(root):
    root = Path(root)
    return lock(root.parent / ("." + root.name + ".stop-admission.lock"))


def latched(root):
    return (Path(root) / STOP_FILE).is_file()


def latch(root, reason):
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    with admission_lock(root):
        path = root / STOP_FILE
        if not path.exists():
            targets = [p.name for p in root.iterdir() if p.is_dir() and (p / "claim.json").is_file()
                       and not (p / "result").is_dir()]
            save(path, {"request_id": uuid4().hex, "reason": str(reason)[:800], "created_at": time.time(), "target_jobs": targets})
        return load(path)


def controller_latch(root, reason):
    record = latch(root, reason)
    # Freeze existing campaigns too: clearing the global latch never revives an old experiment.
    for directory in Path(root).iterdir():
        if directory.is_dir() and (directory / "config.json").is_file():
            save(directory / STOP_FILE, record)
    return record


def stop_state(root):
    root = Path(root)
    if not latched(root): return {"status": "not_latched", "submissions_blocked": False, "device_stop_confirmed": False}
    record = load(root / STOP_FILE)
    acknowledgements = {}
    for job in record["target_jobs"]:
        path = root / job / "stop-ack.json"
        if path.is_file():
            ack = load(path)
            if ack.get("request_id") == record["request_id"]: acknowledgements[job] = ack
    pending = sorted(set(record["target_jobs"]) - set(acknowledgements))
    confirmed = bool(record["target_jobs"]) and not pending and all(a.get("device_stop_confirmed") is True for a in acknowledgements.values())
    synthetic = bool(record["target_jobs"]) and not pending and all(a.get("evidence") == "synthetic_stop" for a in acknowledgements.values())
    return {"status": "device_stop_confirmed" if confirmed else "synthetic_stopped" if synthetic else "stop_unconfirmed",
            "submissions_blocked": True, "device_stop_confirmed": confirmed,
            "request_id": record["request_id"], "pending_jobs": pending, "acknowledgements": acknowledgements,
            "no_active_managed_job": not record["target_jobs"], "hardware_verified": False}


def clear_worker_stop(root, confirmed):
    if confirmed is not True: raise ValueError("human device-safe confirmation is required")
    root = Path(root)
    with admission_lock(root):
        if any(p.is_dir() and (p / "claim.json").is_file() and not (p / "result").is_dir() for p in root.iterdir()):
            raise ValueError("unresolved worker jobs remain; inspect device and worker before clearing")
        (root / STOP_FILE).unlink(missing_ok=True)
    return {"status": "stop_cleared", "human_device_safe_confirmation": True, "device_stop_confirmed": False}


def scalar_result(card):
    if not isinstance(card, dict) or not card.get("success"): raise RuntimeError("stop/status tool call failed")
    observation = card.get("data", {}).get("result", {})
    evidence = str(observation.get("evidence", ""))
    if observation.get("ok") is not True or not evidence or "simulat" in evidence.lower() or evidence == "in_process":
        raise RuntimeError("stop/status requires a real source observation")
    value = observation.get("result")
    if isinstance(value, list) and len(value) == 1: value = value[0]
    return value, evidence


async def stop_device(call, channels, timeout_ms=3000):
    from .loop_executor import source_step, ANALYZER_TYPE
    rows = []
    for channel in channels:
        row = {"channel": channel, "confirmed": False}
        try:
            stopped, evidence = scalar_result(await asyncio.wait_for(call(source_step(
                "analyzer.stop", ANALYZER_TYPE, "停止并等待Async", [channel, timeout_ms])), timeout_ms / 1000 + 2))
            running, _ = scalar_result(await asyncio.wait_for(call(source_step(
                "analyzer.status", ANALYZER_TYPE, "是否正在实验", [channel])), 3))
            row.update(stop_return=stopped, running=running, source_evidence=evidence,
                       confirmed=stopped is True and running is False)
        except Exception as exc: row["error"] = str(exc)[:300]
        rows.append(row)
    return {"device_stop_confirmed": bool(rows) and all(r["confirmed"] for r in rows),
            "channels": rows, "evidence": "source_stop_and_status", "hardware_verified": False}


async def request_stop(settings, *, reason="operator stop", wait_seconds=20, reset=False, confirmed=False):
    """Record every invocation; storage/report errors must never suppress device stop."""
    from .audit import Audit, clean, export_review, utc_now
    root = Path(settings.loop_artifact_dir).resolve(strict=True)
    # The interlock takes priority over audit/report I/O.
    was_latched = latched(root)
    if not reset: controller_latch(root, reason)
    audit = Audit(root, actor="stop_controller")
    started, errors = utc_now(), []
    def best_effort(action):
        try: return action()
        except Exception as exc: errors.append(clean(type(exc).__name__ + ": " + str(exc)))
    operation = "cv.loop.reset" if reset else "cv.loop.stop"
    before = {"status": "latched" if was_latched else "not_latched"}
    best_effort(lambda: audit.emit("reset_requested" if reset else "stop_requested", operation=operation,
        before=before, data={"reason": reason, "human_device_safe_confirmation": confirmed}))
    result, failure = None, None
    try:
        result = await _request_stop(settings, reason=reason, wait_seconds=wait_seconds, reset=reset, confirmed=confirmed)
        best_effort(lambda: audit.emit("reset_completed" if reset else "stop_completed", operation=operation,
            before=before, after={"status": result.get("status")}, data={"result": result, "reason": reason}))
    except BaseException as exc:
        failure = {"error_type": type(exc).__name__, "error": clean(str(exc))}
        best_effort(lambda: audit.emit("reset_failed" if reset else "stop_failed", operation=operation,
            before=before, after={"status": "unknown"}, data=failure))
        raise
    finally:
        best_effort(lambda: save(root / ".audit/stop-history" / (audit.session_id + ".json"), clean({
            "schema": "cv-stop-invocation/1", "invocation_id": audit.session_id, "started_at_utc": started,
            "finished_at_utc": utc_now(), "operation": operation, "reason": reason,
            "result": result, "failure": failure})))
        for directory in best_effort(lambda: list(root.iterdir())) or []:
            if directory.is_dir() and (directory / "config.json").is_file():
                best_effort(lambda name=directory.name: export_review(root, name))
    if errors: result = {**result, "audit_errors": errors}
    return result


async def _request_stop(settings, *, reason="operator stop", wait_seconds=20, reset=False, confirmed=False):
    """No model credentials, Agent lock, or experiment lock required."""
    from .loop_worker import local_request, ssh_request
    root = Path(settings.loop_artifact_dir).resolve(strict=True)
    if not reset: controller_latch(root, reason)
    host, worker = getattr(settings, "loop_ssh_host", None), getattr(settings, "loop_worker_dir", None)
    try:
        if bool(host) == bool(worker): raise ValueError("configure exactly one worker or SSH host")
        async def transport(operation):
            request = {"protocol": "cv-agent-worker/1", "job_id": "0" * 32, "operation": operation,
                       "reason": reason, "confirmed": confirmed}
            if host:
                config = getattr(settings, "loop_ssh_config", None)
                return await ssh_request(host, request, Path(config) if config else None, timeout=min(15, max(1, wait_seconds)))
            return await local_request(worker, request)
        if reset:
            reply = await transport("clear_stop")
            if latched(root): controller_latch(root, "freeze stopped campaigns before reset")
            (root / STOP_FILE).unlink(missing_ok=True)
            return reply
        reply = await transport("stop")
        deadline = time.monotonic() + wait_seconds
        while reply.get("pending_jobs") and time.monotonic() < deadline:
            await asyncio.sleep(min(.2, max(0, deadline - time.monotonic())))
            reply = await transport("stop_status")
        result = {**reply, "controller_submissions_blocked": True}
    except (OSError, RuntimeError, ValueError) as exc:
        if reset: raise
        result = {"status": "stop_unconfirmed", "controller_submissions_blocked": True,
                  "device_stop_confirmed": False, "worker_reachable": False, "error": str(exc)[:500]}
    save(root / "stop-report.json", result)
    return result
