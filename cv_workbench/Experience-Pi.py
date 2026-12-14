"""D edition: no legacy desktop project, credentials or implicit workspace fallback."""
import argparse
import getpass
import json
import os
import shutil
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(description='启动本目录的CV Agent；不读取旧桌面项目密钥')
    parser.add_argument('--window', action='store_true', help='使用 Pi 图形工作台')
    parser.add_argument('--workspace',type=Path,default=ROOT/'cv_workbench/workspaces/lab-v6/workspace.json')
    args=parser.parse_args();workspace=args.workspace.resolve()
    if not workspace.is_file():raise SystemExit('请先完成本目录的一键部署，建立lab-v6工作区。')
    from cv_workbench.workspace import Workspace
    from cv_workbench.launch_control import agent_lease
    from cv_workbench.errors import WorkbenchError
    try:
        with agent_lease(Workspace.open(workspace)):
            return run_agent(workspace, window=args.window)
    except WorkbenchError as exc:
        if exc.code not in {'AGENT_ALREADY_RUNNING','LAUNCH_GUARD_UNAVAILABLE'}:raise
        print(str(exc),file=sys.stderr);return 3


def run_agent(workspace, *, window=False):
    pi=workspace.with_name('pi.json')
    if not pi.exists():
        source=ROOT/'cv_machine/deploy-config/pi.json'
        settings=json.loads(source.read_text(encoding='utf8'))
        from cv_workbench.pi.runtime import validate
        validate(settings,require_model=True)
        with pi.open('x',encoding='utf8') as stream:json.dump(settings,stream,ensure_ascii=False,indent=2)
    settings=json.loads(pi.read_text(encoding='utf8'))
    if not os.environ.get(settings['key_env'],'').strip():
        key=getpass.getpass('模型 API Key（隐藏输入，仅当前进程，不保存）：')
        if not key.strip():raise SystemExit('未提供模型Key。')
        os.environ[settings['key_env']]=key
    from cv_workbench.cli import main as cli
    return cli(['--workspace',str(workspace),'chat','--auto-events'] + (['--window'] if window else []))


if __name__=='__main__':raise SystemExit(main())
