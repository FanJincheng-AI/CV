import argparse
import asyncio
import json
from pathlib import Path
import sys

from .errors import WorkbenchError


def main(argv=None):
    parser = argparse.ArgumentParser(description="CV本地工作台：明确工作区、稳定业务工具、可替换执行端")
    parser.add_argument("--workspace", type=Path, help="已有 workspace.json 的绝对路径")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="显式创建新的隔离模拟工作区")
    init.add_argument("directory", type=Path)
    commands.add_parser("check", help="检查既有配置与目标身份，不初始化、不操作仪器")
    commands.add_parser("connect-cv", help="在B电脑桌面启动或显示同一个CV；可能连接设备，不开始实验")
    commands.add_parser("tools", help="列出业务工具与参数")
    operator = commands.add_parser('operator-control', help='人工接管或交还控制权；不隐式停止或恢复设备')
    operator.add_argument('controller', choices=['human','agent'])
    commands.add_parser("demo", help="无模型、无硬件两轮闭环验收；只接受隔离模拟工作区")
    execute = commands.add_parser("call")
    execute.add_argument("tool")
    execute.add_argument("--arguments", default="{}", help="JSON参数；复杂输入可用--arguments-file")
    execute.add_argument("--arguments-file", type=Path)
    commands.add_parser("mcp", help="使用官方MCP SDK启动本地stdio工具接口")
    commands.add_parser("check-interface", help="只验收CV MCP工具接口，不需要Pi、Codex或模型")
    commands.add_parser("simulator", help="独立运行无硬件模拟执行端；与MCP/Codex分开持有任务")
    commands.add_parser("simulator-stop", help="仅在没有活动任务时退出模拟执行端")
    worker = commands.add_parser("simulate-worker", help=argparse.SUPPRESS)
    worker.add_argument("--task", required=True)
    analysis_worker = commands.add_parser("analysis-worker", help=argparse.SUPPRESS)
    analysis_worker.add_argument("--task", required=True)
    codex = commands.add_parser("codex-config", help="生成独立Codex配置片段，不写用户全局配置")
    codex.add_argument("--output", required=True, type=Path)
    pi_init = commands.add_parser("pi-init", help="复用独立CLI创建专用Pi配置，不登录账号、不调用模型")
    pi_init.add_argument("--runtime", type=Path)
    pi_init.add_argument("--base-url", default="")
    pi_init.add_argument("--model", default="")
    pi_init.add_argument("--key-env", default="CV_MODEL_API_KEY")
    commands.add_parser("check-model", help="显式调用已配置中转站验证Responses与只读CV工具；可能产生API费用")
    chat = commands.add_parser("chat", help="复用现有Codex app-server的简洁交互；正常聊天会调用已配置模型")
    chat.add_argument("--codex-executable", type=Path)
    chat.add_argument("--window", action="store_true", help="使用 Pi 图形工作台")
    chat.add_argument("--auto-events", action="store_true", help="将设备完成等事件交给同一模型会话，可能自动调用模型和后续实验工具")
    check_codex = commands.add_parser("check-codex", help="只初始化app-server握手，不启动模型回合")
    check_codex.add_argument("--codex-executable", type=Path)
    commands.add_parser("event-deliveries", help="查询设备事件投递和待对账回合，不调用模型")
    resolve = commands.add_parser("event-resolve", help="人工核对会话后记录已存在回合或跳过，不重新投递")
    resolve.add_argument("--event", required=True)
    decision = resolve.add_mutually_exclusive_group(required=True)
    decision.add_argument("--turn-id")
    decision.add_argument("--skip", action="store_true")
    commands.add_parser('supervisor',help='独立只读监管；不调用模型、不开始或恢复实验')
    commands.add_parser('supervisor-stop',help='停止独立监管；不停止设备任务')
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
        sys.stderr.reconfigure(encoding="utf8")
    try:
        from .workspace import initialize, Workspace
        if args.command == "init":
            result = {"ok": True, "workspace": str(initialize(args.directory))}
        elif args.command == "tools":
            from .tools import TOOLS
            result = TOOLS
        else:
            if args.workspace is None:
                raise WorkbenchError("CONFIG_PATH_REQUIRED", "请使用 --workspace 指定已有配置的绝对路径")
            workspace = Workspace.open(args.workspace)
            if args.command in {'supervisor','supervisor-stop'}:
                from .supervisor import serve
                from .service import Workbench
                workbench=Workbench(workspace,actor='agent')
                if args.command=='supervisor-stop':workbench.store.set_setting('supervisor_stop',True)
                else:serve(workbench)
                return 0
            if args.command == "mcp":
                from .mcp_server import serve
                asyncio.run(serve(workspace.config_path))
                return 0
            if args.command == 'check-interface':
                from .integration import check_mcp
                print(json.dumps(asyncio.run(check_mcp(workspace.config_path)), ensure_ascii=False, indent=2))
                return 0
            if args.command == "simulate-worker":
                if workspace.machine["kind"] != "simulated":
                    raise WorkbenchError("SIMULATOR_ONLY", "该入口不支持真实执行端")
                from .adapters.simulated import SimulatedMachine
                SimulatedMachine(workspace).run(args.task)
                return 0
            if args.command in {"simulator", "simulator-stop"}:
                if workspace.machine["kind"] != "simulated":
                    raise WorkbenchError("SIMULATOR_ONLY", "模拟执行端只能使用simulated工作区")
                from .adapters.simulated import SimulatedMachine
                machine = SimulatedMachine(workspace)
                if args.command == "simulator-stop":
                    print(json.dumps(machine.shutdown_runner(), ensure_ascii=False))
                else: machine.serve()
                return 0
            if args.command == "analysis-worker":
                from .analysis import analyze
                from .storage import Store
                task = Store(workspace.root / "index.sqlite").get("tasks", args.task)
                from .task_paths import task_dir
                result = analyze(workspace, task, task_dir(workspace.root,task) / "download")
                print(json.dumps(result, ensure_ascii=False, allow_nan=False))
                return 0
            if args.command == "pi-init":
                from .pi.runtime import initialize as initialize_pi
                result = {"ok": True, "data": initialize_pi(workspace, runtime=args.runtime, base_url=args.base_url, model=args.model, key_env=args.key_env)}
            elif args.command == "check-model":
                from .pi.probe import probe
                result = probe(workspace)
            elif args.command == "codex-config":
                from .pi.config import export_config
                result = export_config(workspace, args.output)
            elif args.command in {"chat", "check-codex"}:
                from .service import Workbench
                from .pi.host import chat
                result = chat(Workbench(workspace), executable=args.codex_executable,
                              auto_events=getattr(args, "auto_events", False), check_only=args.command == "check-codex",
                              window=getattr(args, "window", False))
                if args.command == "chat": return 0
            else:
                from .service import Workbench
                workbench = Workbench(workspace)
                if args.command == 'operator-control':
                    result = {'ok': True, 'data': workbench.operator_control(args.controller)}
                elif args.command == "check":
                    result = {"ok": True, "data": workbench.connect()}
                elif args.command == "connect-cv":
                    result = {"ok": True, "data": workbench.connect_application()}
                elif args.command == "demo":
                    from .demo import run
                    result = run(workbench)
                elif args.command in {"event-deliveries", "event-resolve"}:
                    from .pi.events import EventOutbox
                    outbox = EventOutbox(workbench.store)
                    data = outbox.status() if args.command == "event-deliveries" else outbox.resolve(args.event, turn_id=args.turn_id, skip=args.skip)
                    result = {"ok": True, "data": data}
                else:
                    from .storage import parse_json
                    from .tools import safe_call
                    raw = args.arguments_file.read_bytes() if args.arguments_file else args.arguments.encode("utf8")
                    result = safe_call(workbench, args.tool, parse_json(raw))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0 if result.get("ok", True) else 2
    except WorkbenchError as exc:
        print(json.dumps(exc.result(), ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "code": "LOCAL_OPERATION_FAILED", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
