"""Exercise CV's original MCP server with an isolated local cv-machine/1 endpoint."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import shlex
import sys
from threading import Event
import time

sys.dont_write_bytecode = True
import device
from cv_workbench.service import Workbench
from cv_workbench.storage import load, save
from cv_workbench.workspace import initialize
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CASES = ("normal", "group_failure", "reset_failure")
DONE = ["queued", "source_accepted", "enqueuing", "running", "collecting", "completed"]


def prepare(folder):
    folder.mkdir()
    b = folder / "B"
    device.setup(b, folder.name)
    script = device.BASE / "device.py"
    if os.name == "nt":
        shim = b / "entry.cmd"
        shim.write_text(f'@echo off\n"{sys.executable}" -B "{script}" %*\n', encoding="ascii")
    else:
        shim = b / "entry"
        shim.write_text(f'#!/bin/sh\nexec {shlex.join([sys.executable,"-B",str(script)])} "$@"\n')
        shim.chmod(0o700)
    cfg = initialize(folder / "A")
    workspace = load(cfg)
    assert workspace["policy"]["require_campaign_authorization"]
    workspace["machine"] = dict(kind="rpc", machine_id=device.MACHINE, demo_mode=True,
                                transport=dict(kind="local_process", entry=str(shim), config=str(b / "machine.json")))
    save(cfg, workspace)
    batch = load(cfg.parent / "inputs/synthetic-first-batch.json")
    for key in ("空瓶字典", "分析仪参数"):
        batch[key] = {f"左1-{i}": batch[key]["左1-1"] for i in range(1, 5)}
    source = cfg.parent / "inputs/four.json"
    save(source, batch)
    return cfg, source


def clock(b, stop):
    while not stop.wait(.05):
        device.tick(b)


async def exercise(folder, cfg, source, session):
    case = folder.name
    start = time.monotonic()
    log = folder / "calls.jsonl"
    summary = dict(case=case, tasks=[], checks=[])

    def record(name, arguments, reply, duration):
        with log.open("a", encoding="utf8") as f:
            print(json.dumps(dict(elapsed_s=round(time.monotonic()-start, 3), duration_s=round(duration, 3),
                                  call=name, arguments=arguments, response=reply), ensure_ascii=False), file=f)

    async def call(name, args=None, code="OK"):
        t = time.monotonic()
        res = await session.call_tool(name, args or {})
        obj = res.structuredContent or json.loads(res.content[0].text)
        record(name, args or {}, obj, time.monotonic()-t)
        if name != "cv_events_read":
            print(case, name, obj.get("code"), flush=True)
        if obj.get("code") != code or bool(res.isError) != (code != "OK"):
            raise RuntimeError(f"{name} expected {code}, received {str(obj)[:900]}")
        if code != "OK":
            summary["checks"].append([name, code])
        return obj.get("data", obj)

    await session.initialize()
    names = [t.name for t in (await session.list_tools()).tools]
    interface = json.loads((await session.read_resource("cv://interface")).contents[0].text)
    assert len(names) == 16 and interface["mcp_actor"] == "agent"
    record("cv://interface", {}, interface, time.monotonic()-start)
    summary.update(tools=len(names), actor=interface["mcp_actor"])
    health = await call("cv_application_status")
    assert health["backend"] == "offline_fixture" and not health["hardware_verified"]
    if not health["connected"]:
        await call("cv_application_connect")
        health = await call("cv_application_status")
    assert health["connected"] and health["gui"]["startup_reset_supported"]
    caps = await call("cv_capabilities")
    assert "startup.reset" in caps["machine"]["device_operations"]
    plan = await call("cv_plan_import", {"source": str(source)})
    grant = dict(campaign="offline", initial_plan_id=plan["plan_id"], max_rounds=2)
    cursor = 0
    for n in (1, 2):
        inp = await call("cv_plan_inspect", {"plan_id": plan["plan_id"]})
        assert inp["sample_count"] == 4
        args = dict(campaign="offline", plan_id=plan["plan_id"], idempotency_key=f"round-{n}")
        health = await call("cv_application_status")
        reset = health["gui"].get("startup_reset") or {}
        if reset.get("state") != "completed":
            assert n == 1 and not reset
            # Negative probes are specific to this isolated test, never an operational fallback.
            await call("cv_experiment_start", args, "STARTUP_RESET_REQUIRED")
            if case == "reset_failure":
                await call("cv_device_invoke", {"operation": "startup.reset"}, "STARTUP_RESET_FAILED")
                health = await call("cv_application_status")
                assert health["gui"]["startup_reset"]["state"] == "failed"
                break
            reset = await call("cv_device_invoke", {"operation": "startup.reset"})
            assert reset["state"] == "completed"
        assert reset["gui_session_id"] == health["gui_session_id"]
        if n == 1:
            await call("cv_campaign_authorize", grant, "CAMPAIGN_AUTHORIZATION_REQUIRED")
            await call("cv_experiment_start", args, "CAMPAIGN_AUTHORIZATION_REQUIRED")
            # A separate simulated operator approves only this new offline workspace.
            t = time.monotonic()
            approved = Workbench(cfg, actor="operator").authorize_campaign(**grant)
            record("simulated_operator.authorize_campaign", grant, approved, time.monotonic()-t)
            await call("cv_campaign_authorize", grant)
        job = await call("cv_experiment_start", args)
        tid = job["task_id"]
        assert (await call("cv_experiment_start", args))["task_id"] == tid
        states = []
        probed = False
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            data = await call("cv_events_read", {"after": cursor})
            cursor = data["next_cursor"]
            states.extend(e["state"] for e in data["events"] if e["task_id"] == tid)
            if states and states[-1] in ("completed", "failed", "unknown", "stopped", "awaiting_operator"):
                break
            if n == 2 and not probed and states and states[-1] == "running":
                # Deliberately invalid action against the fixture, solely to test the MCP boundary.
                await call("cv_experiment_control", dict(task_id=tid, action="pause"), "CONTROL_UNSUPPORTED")
                probed = True
            await asyncio.sleep(.25)
        print(case, tid, states, flush=True)
        target = dict(task_id=tid)
        status = await call("cv_experiment_status", target)
        assert states and not status["stale"] and status["state"] == states[-1]
        task = dict(task_id=tid, states=states, duplicate_same_id=True)
        if n == 2:
            assert probed
            task["pause_rejected_while_running"] = True
        summary["tasks"].append(task)
        if states[-1] == "failed":
            assert case == "group_failure" and states == DONE[:4] + ["failed"]
            assert status["all_devices_stopped"] is False
            await call("cv_artifact_list", target, "RESULT_NOT_READY")
            await call("cv_analysis_run", target, "RESULT_NOT_READY")
            await call("cv_experiment_start", dict(args, idempotency_key="blocked"), "OPERATOR_HAS_CONTROL")
            task.update(reason=status.get("reason"), all_devices_stopped=status["all_devices_stopped"])
            break
        assert case == "normal" and states == DONE
        manifest = await call("cv_artifact_list", target)
        assert manifest["sealed"] and len(manifest["artifacts"]) == 10
        fetched = await call("cv_artifact_fetch", target)
        assert len(fetched["files"]) == 10 and all(r["hash_verified"] for r in fetched["files"])
        analysis = await call("cv_analysis_run", target)
        assert analysis["analysis_status"] == "completed" and not analysis["hardware_verified"]
        assert analysis["evidence"] == "synthetic" and len(analysis["measurements"]) == 4
        for key in ("report_ref", "result_index_ref", "peaks_csv_ref"):
            assert Path(analysis[key]).is_file()
        task.update(files_verified=10, analysis=analysis["analysis_status"],
                    peaks=[len(r["peaks"]) for r in analysis["measurements"]],
                    result=analysis["result_index_ref"])
        if n == 1:
            plan = await call("cv_plan_propose", dict(parent_task_id=tid, batch=inp["batch"],
                              reason="Repeat the synthetic fixture to verify session reuse."))
        else:
            await call("cv_campaign_pause", dict(campaign="offline", paused=True, outcome="objective_reached",
                       task_id=tid, reason="Offline test completed."))
    return summary


async def run_case(folder):
    cfg, source = prepare(folder)
    server = StdioServerParameters(command=sys.executable,
        args=["-B", str(device.CV / "cv_workbench/run.py"), "--workspace", str(cfg), "mcp"],
        env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
    b = folder / "B"
    stop = Event()
    started = time.monotonic()
    with ThreadPoolExecutor(1) as pool:
        timer = pool.submit(clock, b, stop)
        try:
            async with stdio_client(server) as (read, write), ClientSession(
                    read, write, read_timeout_seconds=timedelta(seconds=170)) as session:
                summary = await exercise(folder, cfg, source, session)
        finally:
            stop.set()
            timer.result()
    state = load(b / "state.json")
    assert state["reset_count"] == 1 and state["active"] is None
    assert len(state["jobs"]) == len(summary["tasks"]) == {"normal": 2, "group_failure": 1, "reset_failure": 0}[folder.name]
    assert state["fault"] == (folder.name != "normal")
    if folder.name == "normal":
        events = [json.loads(line) for line in (b / "device.jsonl").read_text(encoding="utf8").splitlines()]
        assert any(e["event"] == "rejected_control" and e["op"] == "experiment.pause"
                   and e["state"] == "running" and e["task_id"] == summary["tasks"][1]["task_id"] for e in events)
    for task in summary["tasks"]:
        job = state["jobs"][task["task_id"]]
        output = b / "tasks" / task["task_id"] / "output"
        task.update(groups_done=job["groups_done"], csv_count=len(list(output.glob("*.csv"))),
                    sealed=(output / "manifest.json").is_file())
        assert (task["groups_done"], task["csv_count"], task["sealed"]) == (
            (2, 8, True) if folder.name == "normal" else (1, 6, False))
    summary.update(passed=True, reset_count=state["reset_count"], reset_state=state["reset"]["state"],
                   fault_latched=state["fault"], seconds=round(time.monotonic()-started, 2))
    return summary


async def main():
    if not __debug__:
        raise SystemExit("Assertions required. Run without -O.")
    cases = sys.argv[1:] or CASES
    if len(set(cases)) != len(cases) or not set(cases).issubset(CASES):
        raise SystemExit(f"Choose distinct cases from {CASES}")
    root = device.BASE / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    root.mkdir(parents=True)
    print(root, flush=True)
    results = []
    for case in cases:
        results.append(await run_case(root / case))
        (root / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
        print("PASS", case, results[-1]["seconds"], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
