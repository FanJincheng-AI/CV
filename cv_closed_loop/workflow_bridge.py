"""Whole-batch handoff to the original interactive instrument application."""
import asyncio
from hashlib import sha256
from pathlib import Path
import re
import time

from .loop_store import load, save
from .loop_executor import curve_record
from .planning import FIELDS

PROTOCOL = "cv-source-workflow/1"


def _directory(settings):
    value = getattr(settings, "loop_workflow_bridge_dir", None)
    if not value or not Path(value).is_absolute():
        raise ValueError("configure an absolute loop_workflow_bridge_dir")
    return Path(value).resolve(strict=True)


def _shared_json(path):
    """Allow a bounded Windows sharing conflict while the GUI replaces a file."""
    for attempt in range(6):
        try:
            return load(path)
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(.02)


def _ready_snapshot(settings):
    root = _directory(settings)
    ready = _shared_json(root / "ready.json")
    if (ready.get("protocol") != PROTOCOL or ready.get("scope") != "full_source_workflow"
            or ready.get("abandoned") is True
            or type(ready.get("heartbeat_unix")) not in (int, float)
            or not -5 <= time.time() - ready["heartbeat_unix"] <= 30):
        raise ValueError("source workflow bridge is missing, stale or incompatible")
    for name, allowed in (("potential_unit", {"V", "mV"}), ("current_unit", {"A", "mA"})):
        configured = getattr(settings, "loop_" + name, None)
        if configured not in allowed or ready.get(name) != configured:
            raise ValueError("source workflow output units must explicitly match settings")
    return root, ready


def _ready(settings):
    return _ready_snapshot(settings)[0]


async def execute_workflow(plan, job_id, destination, settings, platform):
    root = _ready(settings)
    if plan.targets:
        raise ValueError("full workflow executes the complete batch, not a CV-only subset")
    if any(set(plan.batch["分析仪参数"][p]) != set(FIELDS) for p in plan.positions):
        raise ValueError("source workflow requires all 22 CV fields for every sample")
    if not re.fullmatch(r"[0-9a-f]{32}", job_id): raise ValueError("invalid job identity")
    directory = root / job_id
    directory.mkdir(exist_ok=True)
    request = {"protocol": PROTOCOL, "job_id": job_id, "plan_sha256": plan.digest,
               "plan": plan.to_record(), "ordered_samples": list(plan.positions)}
    path = directory / "request.json"
    if path.exists():
        if load(path) != request: raise ValueError("source job already has a different plan")
    else: save(path, request)
    platform._full_workflow_job_id = job_id
    deadline = time.monotonic() + settings.max_execution_seconds
    while not (directory / "completion.json").exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("source workflow completion timeout; inspect original job, never resubmit")
        await asyncio.sleep(.1)
    reply = _shared_json(directory / "completion.json")
    if any(reply.get(k) != request[k] for k in ("protocol", "job_id", "plan_sha256")):
        raise ValueError("source workflow receipt belongs to another plan/job")
    if reply.get("status") != "completed" or reply.get("queue_idle") is not True or reply.get("producer_finished") is not True:
        raise RuntimeError("source full workflow did not complete: " + str(reply.get("error", reply.get("status")))[:300])
    rows, references, transferred = [], [], 0
    manifest = reply.get("files", [])
    if not isinstance(manifest, list) or len(manifest) > 200:
        raise ValueError("invalid source output manifest")
    used = set()
    for entry in manifest:
        filename = entry.get("file", "")
        if not re.fullmatch(r"measurement-[1-9][0-9]*\.csv", filename) or filename in used:
            raise ValueError("source output must use unique confined CSV names")
        used.add(filename)
        path = (directory / filename).resolve(strict=True)
        if path.parent != directory.resolve() or path.stat().st_size > 20_000_000:
            raise ValueError("source output escapes its job or exceeds transfer limit")
        raw = path.read_bytes()
        transferred += len(raw)
        if transferred > 64_000_000: raise ValueError("source outputs exceed 64 MB")
        if sha256(raw).hexdigest() != entry.get("sha256"):
            raise ValueError("source CSV hash mismatch")
        (destination / filename).write_bytes(raw)
        position = entry.get("position")
        assignment = next((a for a in plan.assignments if a["position"] == position), None)
        if not assignment or entry.get("channel") != assignment["channel"]:
            raise ValueError("source CSV sample/channel mismatch")
        row = curve_record(plan, assignment, destination, filename, settings.loop_potential_unit,
                           settings.loop_current_unit, "source_full_workflow_receipt")
        if entry.get("role") == "sample": rows.append(row)
        elif entry.get("role") == "reference": references.append(row)
        else: raise ValueError("unknown source CSV role")
    rows.sort(key=lambda row: list(plan.positions).index(row["position"]))
    if [row["position"] for row in rows] != list(plan.positions):
        raise ValueError("source workflow must return every sample exactly once")
    if len({r["position"] for r in references}) != len(references):
        raise ValueError("duplicate source reference")
    save(destination / "trace.json", {"protocol": PROTOCOL, "source_receipt": reply,
                                      "submitted_plan": plan.to_record()})
    return {"schema": "cv-execution/1", "job_id": job_id, "plan_sha256": plan.digest,
            "status": "completed", "evidence": "source_full_workflow", "hardware_verified": False,
            "measurements": rows, "reference_measurements": references}


async def stop_workflow(plan, settings, platform):
    root = _directory(settings)
    job_id = getattr(platform, "_full_workflow_job_id", None)
    if not job_id:
        return {"device_stop_confirmed": False, "evidence": "no_source_workflow_session"}
    directory = root / job_id
    save(directory / "stop-request.json", {"protocol": PROTOCOL, "job_id": job_id, "plan_sha256": plan.digest})
    deadline = time.monotonic() + 15
    while not (directory / "stop-ack.json").exists() and time.monotonic() < deadline:
        await asyncio.sleep(.1)
    ack = _shared_json(directory / "stop-ack.json") if (directory / "stop-ack.json").exists() else {}
    confirmed = (ack.get("job_id") == job_id and ack.get("plan_sha256") == plan.digest
                 and ack.get("scope") == "full_source_workflow" and ack.get("all_devices_stopped") is True)
    return {"device_stop_confirmed": confirmed, "evidence": "source_workflow_stop", "source_ack": ack}
