"""A two-round synthetic acceptance flow; no model, SSH or instruments."""
import time

from .adapters.simulated import SimulatedMachine
from .errors import WorkbenchError


def run(workbench):
    if not isinstance(workbench.machine, SimulatedMachine):
        raise WorkbenchError("SIMULATOR_ONLY", "demo只允许隔离模拟工作区")
    workbench.machine.start_runner()
    source = workbench.workspace.config_path.parent / "inputs/synthetic-first-batch.json"
    plan = workbench.import_plan(str(source))
    rows = []
    for index in range(2):
        started = workbench.start(plan["plan_id"], f"acceptance-{index + 1}", "demo")
        deadline = time.monotonic() + 30
        while True:
            status = workbench.task_status(started["task_id"])
            if status.get("stale"):
                raise WorkbenchError("DEMO_DISCONNECTED", "模拟连接中断，请查询原任务", task_id=started["task_id"])
            if status["state"] == "completed": break
            if status["state"] in {"failed", "stopped", "cancelled", "unknown"} or time.monotonic() > deadline:
                raise WorkbenchError("DEMO_INCOMPLETE", "模拟闭环未完成，请查询原任务", task_id=started["task_id"], state=status["state"])
            time.sleep(0.05)
        analysis = workbench.analyze(started["task_id"])
        rows.append({"task_id": started["task_id"], "execution_state": status["state"], "analysis": analysis})
        if index == 0:
            batch = workbench.inspect_plan(plan["plan_id"])["batch"]
            batch["分析仪参数"]["左1-1"]["扫描速率"] = 0.04
            plan = workbench.propose(started["task_id"], batch, "合成验收：验证父任务、方案版本及第二轮交互；不代表科学优化")
    return {"ok": True, "evidence": "synthetic", "hardware_verified": False,
            "model_called": False, "rounds": rows, "events": workbench.events()}
