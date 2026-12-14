"""Local-only CV launcher. Never use the lab workspace or a hardware transport."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "cv_workbench/workspaces/local-env"


def repeated_scope(store, args):
    """A changed objective must never silently replace an active operator grant."""
    from cv_workbench.authorization import equivalent

    campaign = args["campaign"]
    saved = store.setting("authorization:" + campaign)
    if not saved or not saved.get("autonomy") or not args.get("autonomy"):
        return False
    status = store.setting("campaign:" + campaign, {})
    if status.get("finished") or status.get("paused") or saved.get("deadline_unix", float("inf")) <= time.time():
        return False
    if (store.setting("operator_control", {}).get("controller") == "human"
            or store.setting("human_intent_gate", {})
            or saved.get("context_revision") != store.setting("physical_context", {}).get("revision")):
        return False
    # Exact retries already have native idempotent handling. Never grant a new
    # objective, even when the other fields are identical.
    old = dict(saved["autonomy"])
    new = dict(args["autonomy"])
    if old.pop("objective", None) == new.pop("objective", None):
        return False
    return (equivalent(old, new) and args["initial_plan_id"] == saved["initial_plan_id"]
            and equivalent(args["max_rounds"], saved["max_rounds"])
            and equivalent(args.get("allowed_changes", []), saved["allowed_changes"])
            and equivalent(args.get("full_redesign", False), saved["full_redesign"]))


class LocalEvents:
    """Keep a rejected scope rewrite out of the terminal approval queue."""
    def __init__(self, client, store, thread_id):
        self.source = client.events
        self.send = client._send
        self.store = store
        self.thread_id = thread_id

    def put(self, event):
        self.source.put(event)

    def get_nowait(self):
        from cv_workbench.pi.approval_policy import cv_request

        while True:
            event = self.source.get_nowait()
            if ("id" not in event or event.get("method") != "mcpServer/elicitation/request"
                    or event.get("params", {}).get("threadId") != self.thread_id):
                return event
            request = cv_request(event)
            if not request or request[0] != "cv_campaign_authorize" or not repeated_scope(self.store, request[1]):
                return event
            # Protocol error, not a user answer. Nothing is approved or written.
            print("ACTIVE_GRANT_LOCKED 本地策略已拒绝重写现有授权目标，无人工答复。", file=sys.stderr, flush=True)
            self.send({"id": event["id"], "error": {"code": -32001, "message":
                "ACTIVE_GRANT_LOCKED: 现有目标授权仍生效，不能改写目标。请查询原授权和最新任务，仅在原范围内继续。"}})


def run_simulated_chat(cli, args):
    """Use the CV tools for experiment data, without exposing a general command shell."""
    from cv_workbench.pi import host

    original = host.CodexClient
    interact = host.interact

    def local_interact(client, workbench, thread_id, *pos, **kwargs):
        events = LocalEvents(client, workbench.store, thread_id)
        client.events = events
        try:
            return interact(client, workbench, thread_id, *pos, **kwargs)
        finally:
            client.events = events.source

    class LocalChatClient(original):
        def __init__(self, command, *pos, **kwargs):
            super().__init__([command[0], "--disable", "shell_tool", *command[1:]], *pos, **kwargs)

        def request(self, method, params=None, **kwargs):
            if method in ("thread/start", "thread/resume"):
                params = {**(params or {}), "sandbox": "read-only", "approvalPolicy": "on-request"}
            return super().request(method, params, **kwargs)

    # Scope the adapter to this local, simulated launch. Preserve Pi's authorization policy.
    host.CodexClient = LocalChatClient
    host.interact = local_interact
    try:
        return cli(args + ["chat", "--auto-events"])
    finally:
        host.CodexClient = original
        host.interact = interact


def main():
    parser = argparse.ArgumentParser(description="CV 内置模拟端。check、demo 和 rehearse 均不调用模型。")
    parser.add_argument("mode", nargs="?", default="check",
                        choices=["check", "demo", "rehearse", "check-model", "chat"])
    mode = parser.parse_args().mode
    if mode == "rehearse":
        from cv_lab_sim.rehearse import main as rehearse
        return rehearse()
    values = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)

    def setting(name, default=""):
        return (os.environ.get(name) or values.get(name) or default).strip()

    temp = (ROOT / setting("CV_TEMP_DIR", "tmp/local")).resolve()
    temp.mkdir(parents=True, exist_ok=True)
    os.environ.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    tempfile.tempdir = str(temp)
    provider = {name: setting(name) for name in ("CV_BASE_URL", "CV_MODEL", "CV_MODEL_API_KEY")}
    os.environ.pop("CV_MODEL_API_KEY", None)

    from cv_workbench.cli import main as cli
    from cv_workbench.errors import WorkbenchError
    from cv_workbench.pi.runtime import PINNED_VERSION, validate
    from cv_workbench.storage import load, save
    from cv_workbench.workspace import Workspace, initialize

    try:
        if mode == "demo":
            from cv_workbench.demo import run
            from cv_workbench.service import Workbench
            folder = temp / datetime.now().strftime("demo-%Y%m%d-%H%M%S-%f")
            bench = Workbench(initialize(folder))
            try:
                result = run(bench)
                save(folder / "demo-output.json", result)
                print(json.dumps({"workspace": str(folder), "model_called": result["model_called"],
                                  "hardware_verified": result["hardware_verified"],
                                  "rounds": [[r["execution_state"], r["analysis"]["analysis_status"]]
                                             for r in result["rounds"]]}, ensure_ascii=False))
                return 0
            finally:
                bench.machine.shutdown_runner()

        cfg = LOCAL / "workspace.json"
        if not cfg.exists():
            initialize(LOCAL)
        workspace = Workspace.open(cfg)
        if workspace.machine.get("kind") != "simulated" or workspace.machine.get("transport"):
            raise SystemExit("本地入口只接受内置模拟端，已停止。")
        args = ["--workspace", str(cfg)]
        exe = setting("CV_CODEX_EXE", f"runtime/codex-{PINNED_VERSION}/bin/codex.exe")
        settings = dict(schema="cv-pi/1", runtime_version=PINNED_VERSION, wire_api="responses",
                        runtime=str((ROOT / exe).resolve()), base_url=provider["CV_BASE_URL"],
                        model=provider["CV_MODEL"], key_env="CV_MODEL_API_KEY")
        online = mode in ("chat", "check-model")
        if online:
            missing = [name for name, value in provider.items() if not value]
            if missing:
                raise SystemExit("请在 CV/.env 或当前进程中设置 " + ", ".join(missing))
            os.environ["CV_MODEL_API_KEY"] = provider["CV_MODEL_API_KEY"]
        validate(settings, require_model=online)
        target = LOCAL / "pi.json"
        if not target.exists() or load(target) != settings:
            save(target, settings)
        if mode == "check":
            return cli(args + ["check-interface"]) or cli(args + ["check-codex"])
        if mode == "chat":
            return run_simulated_chat(cli, args)
        return cli(args + ["check-model"])
    except WorkbenchError as exc:
        print(exc.code, str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
