"""Replay operator decisions through the real workbench in a fresh simulated workspace."""
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cv_workbench.adapters.simulated import SimulatedMachine
from cv_workbench.interventions import receive, resolve
from cv_workbench.service import Workbench
from cv_workbench.storage import load, save
from cv_workbench.tools import call
from cv_workbench.workspace import initialize


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    folder = ROOT / "cv_lab_sim/runs" / ("operator-" + uuid4().hex[:10])
    cfg = initialize(folder)
    settings = load(cfg)
    settings["machine"]["step_seconds"] = .6
    save(cfg, settings)
    human = Workbench(cfg)
    check(type(human.machine) is SimulatedMachine, "仅限本机合成工作区")
    agent = Workbench(human.workspace, human.machine, actor="agent")
    log = []
    print("离线实验员演练 · 合成数据 · 预设意图 · 不调用外部模型", folder, flush=True)

    def note(event, **data):
        log.append(dict(event=event, **data))
        save(folder / "rehearsal.json", dict(events=log, model_called=False, hardware_verified=False))
        print(event, data, flush=True)

    def say(text, intent, expected, **extra):
        message = receive(human, text)
        decision = dict(intent=intent, evidence=text, return_to_agent=intent == "return",
                        retain_goal=True, **extra)
        row = resolve(human, message["message_id"], decision)
        note(text, state=row["state"], question=row.get("question"))
        check(row["state"] == expected, text)
        return row

    def finish(task):
        end = time.monotonic() + 45
        while time.monotonic() < end:
            status = human.task_status(task)
            check(not status["stale"], "保留原任务待核对")
            if status["state"] == "completed":
                break
            time.sleep(.2)
        else:
            raise TimeoutError(task)
        human.sync_events()
        data = call(agent, "cv_analysis_run", dict(task_id=task))["data"]
        note("回传与分析", task=task, analysis=data["analysis_status"],
             duplicates=data["duplicate_samples"], index=data["result_index_ref"])
        check(data["analysis_status"] == "completed" and not data["hardware_verified"], "请检查原分析")
        return data

    plan = human.import_plan(str(cfg.parent / "inputs/synthetic-first-batch.json"))["plan_id"]
    human.authorize_campaign(campaign="practice", initial_plan_id=plan, max_rounds=2, autonomy={
        "objective":"检查合成采集、交还与重复文件识别",
        "stop_conditions":["两轮上限","原始曲线重复"],
        "parameter_ranges":[{"path":["分析仪参数","左1-1","扫描速率"],"minimum":.01,"maximum":.1}]})
    note("实验员同意首轮原件与两轮预算", plan=plan)
    human.machine.start_runner()
    active = None
    try:
        reset = call(human, "cv_device_invoke", dict(operation="startup.reset"))["data"]
        check(reset["state"] == "completed", "模拟复位未完成")
        note("模拟复位完成", session=reset["gui_session_id"])
        first = active = agent.start(plan, "first", "practice")["task_id"]
        say("我要检查，先接管并暂停当前实验。", "pause", "paused")
        say("交还并继续当前轮。", "return", "needs_clarification", **{"continue":"current"})
        check(human.task_status(first)["state"] == "awaiting_operator", "未经检查恢复")
        say("检查完成，没改条件，交还并继续原任务。", "return", "ready",
            checked=True, no_change=True, **{"continue":"current"})
        finish(first)
        active = None
        edit = dict(position="左1-1", kind="parameter", name="扫描速率",
                    value=.03, target="next", applied=False)
        say("仅下一轮左1-1扫描速率改为0.03，先不交还。", "change", "awaiting_return", changes=[edit])
        row = say("交还并继续余下轮次，沿用刚才的改动。", "return", "ready", **{"continue":"future"})
        new = row["next_plan_id"]
        check(agent.inspect_plan(new)["batch"]["分析仪参数"]["左1-1"]["扫描速率"] == .03, "变更未应用")
        second = active = agent.start(new, "second", "practice")["task_id"]
        check(first != second and agent.start(new, "second", "practice")["task_id"] == second, "重复派发")
        result = finish(second)
        active = None
        # The stock simulator emits identical bytes even after a rate change.
        check(result["duplicate_samples"] == {"左1-1": first}, "重复原始曲线未识别")
        end = agent.pause_automation("practice", True, "analysis_unusable", second, "两轮合成文件相同，停止优化")
        note("结案，未追加实验", outcome=end["outcome"], task=second)
    finally:
        if active and human.task_status(active)["state"] not in {"completed","failed","stopped","cancelled"}:
            human.control(active, "stop")
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and human.task_status(active)["state"] != "stopped":
                time.sleep(.1)
        human.machine.shutdown_runner()


if __name__ == "__main__":
    main()
