"""Local-only CV launcher. Never use the lab workspace or a hardware transport."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "cv_workbench/workspaces/local-env"


def main():
    parser = argparse.ArgumentParser(description="CV 内置模拟端。check 和 demo 均不调用模型。")
    parser.add_argument("mode", nargs="?", default="check",
                        choices=["check", "demo", "check-model", "chat"])
    mode = parser.parse_args().mode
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
        return cli(args + (["chat", "--auto-events"] if mode == "chat" else ["check-model"]))
    except WorkbenchError as exc:
        print(exc.code, str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
