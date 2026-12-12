"""Durable local/SSH execution worker for the Agent loop, separate from analysis."""
import asyncio
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .agent_loop import PROTOCOL, MAX_TRANSFER
from .loop_executor import cv_interface_execute, synthetic_execute
from .loop_store import digest, load, lock, publish, save, seal, verify
from .loop_stop import STOP_FILE, latched, latch, stop_state, clear_worker_stop, stop_device, admission_lock
from .planning import json_bytes, parse_plan

JOB = re.compile(r"[0-9a-f]{32}")


def response(root, request):
    job_id = request.get("job_id")
    if request.get("protocol") != PROTOCOL or not isinstance(job_id, str) or not JOB.fullmatch(job_id):
        raise ValueError("invalid Agent worker protocol/job")
    directory = Path(root) / job_id
    result = directory / "result"
    status = "completed" if result.is_dir() else "started" if directory.is_dir() else "absent"
    reply = {"protocol": PROTOCOL, "job_id": job_id, "status": status}
    if status == "completed" and request["operation"] == "result":
        verify(result)
        files = [p for p in result.iterdir() if p.name != "integrity.json"]
        if sum(p.stat().st_size for p in files) > MAX_TRANSFER:
            raise ValueError("worker output exceeds 64 MB")
        reply["files"] = {p.name: {"data": b64encode(p.read_bytes()).decode("ascii"),
                                   "sha256": sha256(p.read_bytes()).hexdigest()} for p in files}
    return reply


def reserve(root, request, settings_identity):
    response(root, request)
    plan = parse_plan(request["plan"])
    claim = {"job_id": request["job_id"], "plan": plan.to_record(), "settings_identity": settings_identity}
    directory = Path(root) / request["job_id"]
    directory.parent.mkdir(parents=True, exist_ok=True)
    try:
        directory.mkdir()
    except FileExistsError:
        if not (directory / "claim.json").is_file() or load(directory / "claim.json") != claim:
            raise ValueError("job is already reserved by a different/unconfirmed request")
        return directory, False
    save(directory / "claim.json", claim)
    return directory, True


async def execute_reserved(directory, execute, stop=None):
    try:
        (directory / "execution-claimed").mkdir()
    except FileExistsError:
        return  # An interrupted/finished physical job is never silently repeated.
    claim = load(directory / "claim.json")
    plan = parse_plan(claim["plan"])
    with TemporaryDirectory(prefix=".loop-execute-", dir=directory) as temporary:
        stage = Path(temporary)
        try:
            task = None
            if not latched(directory.parent):
                task = asyncio.create_task(execute(plan, claim["job_id"], stage))
                while not task.done() and not latched(directory.parent):
                    await asyncio.wait({task}, timeout=.1)
            if latched(directory.parent):
                record = load(directory.parent / STOP_FILE)
                try:
                    ack = await asyncio.wait_for(stop(plan), 20) if stop else {"device_stop_confirmed": False, "evidence": "synthetic_stop" if execute is synthetic_execute else "stop_adapter_unavailable"}
                except Exception as exc:
                    ack = {"device_stop_confirmed": False, "evidence": "stop_failed", "error": str(exc)[:300]}
                save(directory / "stop-ack.json", {**ack, "request_id": record["request_id"]})
                if task and not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                result = {"schema": "cv-execution/1", "job_id": claim["job_id"], "plan_sha256": plan.digest,
                          "status": "stopped", "evidence": "operator_stop", "measurements": [],
                          "device_stop_confirmed": ack.get("device_stop_confirmed", False)}
            else:
                result = await task
        except asyncio.CancelledError:
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            # Execution may have reached hardware. Record uncertainty; never retry silently.
            result = {"schema": "cv-execution/1", "job_id": claim["job_id"], "plan_sha256": plan.digest,
                      "status": "failed", "evidence": "execution_interrupted", "measurements": [],
                      "error": "execution interrupted; device state must be checked"}
        except Exception as exc:
            result = {"schema": "cv-execution/1", "job_id": claim["job_id"], "plan_sha256": plan.digest,
                      "status": "failed", "evidence": "executor_error", "measurements": [],
                      "error": str(exc)[:800]}
        save(stage / "results.json", result)
        seal(stage)
        def commit(target):
            for p in stage.iterdir():
                (target / p.name).write_bytes(p.read_bytes())
        publish(directory / "result", commit)


async def local_request(root, request, *, execute=synthetic_execute, settings_identity="synthetic/1", stop=None):
    operation = request.get("operation")
    response(root, request)
    if operation in {"stop", "stop_status", "clear_stop"}:
        if operation == "clear_stop": return clear_worker_stop(root, request.get("confirmed"))
        if operation == "stop": latch(root, request.get("reason", "operator stop"))
        return stop_state(root)
    if operation == "submit":
        with admission_lock(root):
            if latched(root): raise ValueError("worker stop is latched; submission refused")
            directory, created = reserve(root, request, settings_identity)
        if created:
            await execute_reserved(directory, execute, stop=stop)
    elif operation not in {"status", "result"}:
        raise ValueError("unknown Agent worker operation")
    return {**response(root, request), "worker_identity": digest([str(Path(root).resolve()), settings_identity])}


async def ssh_request(host, request, config=None, timeout=30):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("use a configured SSH host alias")
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10"]
    if config:
        command += ["-F", str(config)]
    command += [host, "python -m platforms.cv_async.parts.local_analysis.engine.loop_worker"]
    try:
        reply = await asyncio.to_thread(subprocess.run, command, input=json_bytes(request), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise OSError("SSH worker reply timed out; resume queries the original job") from exc
    stdout = reply.stdout
    if reply.returncode or len(stdout) > MAX_TRANSFER * 1.5:
        raise OSError("SSH worker reply failed; resume queries the original job")
    try:
        return json.loads(stdout)
    except (ValueError, UnicodeError) as exc:
        raise OSError("SSH reply incomplete; resume queries the original job") from exc


async def platform_call(platform, payload, session):
    from types import SimpleNamespace
    cards = asyncio.Queue()
    agent = SimpleNamespace(session_id=session, notify_platform_result_ready=cards.put_nowait)
    call_id = os.urandom(12).hex()
    await platform.execute(agent=agent, tool_call_id=call_id, payload=payload)
    return await cards.get()


def executor_capabilities(settings):
    mode = getattr(settings, "loop_executor", "simulated")
    result = {"executor": mode, "full_batch_plan": True,
            "physical_full_workflow": mode == "source_workflow",
            "prepared_samples_only": mode == "cv_interface", "synthetic": mode == "simulated",
            "recipe_files": ["多工位加液配置数据.json", "参比分析仪参数.json", "酸洗分析仪参数.json"],
            "motion_sequence": "source_owned", "hardware_verified": False}
    if mode == "source_workflow":
        from .workflow_bridge import _ready_snapshot
        _, ready = _ready_snapshot(settings)
        result["source_document_templates"] = ready.get("source_documents", {})
    return result


def settings_executor(settings, platform):
    mode = getattr(settings, "loop_executor", "simulated")
    if mode == "simulated":
        delay = getattr(settings, "loop_simulated_delay_seconds", 0)
        if delay:
            async def delayed(plan, job_id, root):
                await asyncio.sleep(delay)
                return await synthetic_execute(plan, job_id, root)
            return delayed
        return synthetic_execute
    if mode == "source_workflow":
        if not getattr(settings, "hardware_enabled", False):
            raise ValueError("source workflow requires explicit hardware_enabled=true after commissioning")
        from .workflow_bridge import execute_workflow
        async def execute(plan, job_id, root):
            return await execute_workflow(plan, job_id, root, settings, platform)
        return execute
    if mode != "cv_interface" or not getattr(settings, "hardware_enabled", False):
        raise ValueError("CV interface executor requires explicit hardware_enabled=true")
    transport = getattr(settings, "source_transport", "in_process")
    if transport in {"in_process", "in-process", "inprocess", "none"}:
        raise ValueError("configure a real persistent CV source bridge")
    output = getattr(settings, "loop_cv_output_dir", None)
    if not output:
        raise ValueError("configure loop_cv_output_dir on the CV computer")
    if (getattr(settings, "loop_potential_unit", None) not in {"V", "mV"}
            or getattr(settings, "loop_current_unit", None) not in {"A", "mA"}):
        raise ValueError("configure the actual CV output units before execution")
    async def execute(plan, job_id, root):
        async def call(payload):
            return await platform_call(platform, payload, "cv-agent-loop-device")
        initialized = bool(getattr(platform, "_agent_loop_cv_initialized", False))
        result = await cv_interface_execute(plan, job_id, root, call=call, output_dir=output,
            potential_unit=getattr(settings, "loop_potential_unit", None),
            current_unit=getattr(settings, "loop_current_unit", None),
            reference_labels=getattr(settings, "loop_reference_labels", None), initialize=not initialized,
            stop_requested=lambda: latched(root.parent.parent))
        platform._agent_loop_cv_initialized = True
        return result
    return execute


def settings_stopper(settings, platform):
    if getattr(settings, "loop_executor", "simulated") == "source_workflow":
        from .workflow_bridge import stop_workflow
        async def workflow_stop(plan): return await stop_workflow(plan, settings, platform)
        return workflow_stop
    if getattr(settings, "loop_executor", "simulated") == "simulated":
        async def synthetic_stop(plan): return {"device_stop_confirmed": False, "evidence": "synthetic_stop"}
        return synthetic_stop
    async def stop(plan):
        async def call(payload): return await platform_call(platform, payload, "cv-agent-loop-device")
        return await stop_device(call, sorted({a["channel"] for a in plan.assignments}))
    return stop


def main():
    configured = os.environ.get("CV_LOOP_CONFIG")
    if not configured:
        raise ValueError("set CV_LOOP_CONFIG to a local worker settings JSON")
    values = load(Path(configured))
    root = Path(values.pop("worker_root")).resolve()
    identity = digest(values)
    if len(sys.argv) == 3 and sys.argv[1] == "--task":
        job_id = sys.argv[2]
        if not JOB.fullmatch(job_id):
            raise ValueError("invalid task job id")
        from platforms.cv_async import CvAsyncPlatform, CvAsyncSettings
        settings = CvAsyncSettings(**values)
        directory = root / job_id
        async def run():
            platform = CvAsyncPlatform(settings=settings)
            async def execute(plan, job, stage):
                if load(directory / "claim.json")["settings_identity"] != identity:
                    raise ValueError("worker configuration changed after submission")
                return await settings_executor(settings, platform)(plan, job, stage)
            await execute_reserved(directory, execute, stop=settings_stopper(settings, platform))
        with asyncio.Runner() as runner:
            runner.run(run())
        return
    raw = sys.stdin.buffer.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("worker request too large")
    request = json.loads(raw)
    operation = request.get("operation")
    response(root, request)
    if operation == "health":
        print(json.dumps({"status": "worker_ready", "protocol": PROTOCOL, "python": sys.version.split()[0],
            "executor": values.get("loop_executor", "simulated"), "hardware_enabled": values.get("hardware_enabled", False),
            "stop_monitor_available": True, "native_async_cv_ticket": True,
            "worker_root_exists": root.is_dir(), "potential_unit": values.get("loop_potential_unit"),
            "current_unit": values.get("loop_current_unit"), "hardware_verified": False}, ensure_ascii=False)); return
    if operation in {"stop", "stop_status", "clear_stop"}:
        if operation == "clear_stop": reply = clear_worker_stop(root, request.get("confirmed"))
        else:
            if operation == "stop": latch(root, request.get("reason", "operator stop"))
            reply = stop_state(root)
        print(json.dumps(reply, ensure_ascii=False)); return
    if operation == "submit":
        with admission_lock(root):
            if latched(root): raise ValueError("worker stop is latched; submission refused")
            directory, created = reserve(root, request, identity)
        if created:
            command = [sys.executable, "-m", "platforms.cv_async.parts.local_analysis.engine.loop_worker", "--task", request["job_id"]]
            with (directory / "worker.log").open("ab") as log:
                subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0,
                    start_new_session=os.name != "nt")
    elif operation not in {"status", "result"}:
        raise ValueError("unknown worker operation")
    print(json.dumps({**response(root, request), "worker_identity": digest([str(root), identity])}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()
