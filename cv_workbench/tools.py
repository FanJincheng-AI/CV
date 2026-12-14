"""One tool catalog for MCP, CLI and future transports; domain names stay stable."""
from collections import Counter
import json

from .errors import WorkbenchError
from .storage import load
from .autonomy import SCHEMA as AUTONOMY_SCHEMA


TEXT = {"type": "string", "minLength": 1}
TASK = {"task_id": TEXT}
CAMPAIGN_ID = {"type": "string", "minLength": 1, "maxLength": 80,
               "pattern": "^[A-Za-z0-9_-]{1,80}$",
               "description": "Agent生成并始终复用的内部实验编号；仅英文字母、数字、下划线和短横线。不要使用中文标题或空格，不要求实验人员改名。"}


def spec(description, properties=None, required=()):
    return {"description": description, "inputSchema": {"type": "object", "properties": properties or {},
            "required": list(required), "additionalProperties": False}}


TOOLS = {
    "cv_campaign_authorize": spec("申请整次任务授权。自主任务优先使用autonomy定义目标、停止条件、可用材料/样品和参数范围；Agent可在范围内自行选值、重设计和恢复可重试状态，无需逐值确认。max_rounds可为null并改用时间预算。旧固定值授权仍兼容。人员可随时介入，模型不能自行授予或扩大权限。",
        {"campaign": CAMPAIGN_ID, "initial_plan_id": TEXT, "max_rounds": {"type":["integer","null"],"minimum":1},
         "allowed_changes": {"type":"array","maxItems":20,"items":{"type":"object","properties":{"path":{"type":"array","minItems":1,"items":TEXT},"value":{}},"required":["path","value"],"additionalProperties":False}},
         "full_redesign":{"type":"boolean"},"autonomy":AUTONOMY_SCHEMA}, ["campaign","initial_plan_id","max_rounds"]),
    "cv_application_connect": spec("启动或唤起同一个可人工操作的CV前端；未启动时通过配置的本机或SSH桌面入口启动。连接不开始实验。"),
    "cv_application_status": spec("查询明确的目标和工作区身份；连接事实不等于硬件验收。"),
    "cv_capabilities": spec("查询当前执行端可用操作及旧CV清单的登记情况；登记不等于真机可用。", {"group": TEXT}),
    "cv_plan_import": spec("导入可信人工原JSON，保留原件；不启动、不做科学批准。", {"source": TEXT}, ["source"]),
    "cv_plan_inspect": spec("读取已明确导入的计划。", {"plan_id": TEXT}, ["plan_id"]),
    "cv_plan_propose": spec("依据最新分析生成完整后续方案。用 declared_changes 声明每项变更的 path 字符串数组及 value（删除用 removed=true），与实际差异核对。",
        {"parent_task_id": TEXT, "batch": {"type": "object"}, "reason": TEXT,
         "declared_changes": {"type": "array", "items": {"type": "object"}}}, ["parent_task_id", "batch", "reason"]),
    "cv_experiment_start": spec("显式开始；立即返回任务身份。重试必须沿用原幂等键，返回收单不等于仪器动作。",
        {"plan_id": TEXT, "idempotency_key": TEXT, "campaign": CAMPAIGN_ID}, ["plan_id", "idempotency_key"]),
    "cv_experiment_status": spec("按需单次查询原任务的执行和分析状态，失联不推断已停止；等待完成由后台事件监管，不要循环查询。", TASK, ["task_id"]),
    "cv_experiment_control": spec("暂停/恢复/取消/停止指定任务；范围取决于执行端，不声明全设备已停。",
        {**TASK, "action": {"enum": ["pause", "resume", "cancel", "stop"]}, "expected_version": {"type": "integer", "minimum": 1}}, ["task_id", "action"]),
    "cv_artifact_list": spec("任务完成后获取封存清单，不遍历设备目录；未就绪时等待后台完成事件，不循环查询，分析可直接调用cv_analysis_run。", TASK, ["task_id"]),
    "cv_artifact_fetch": spec("按文件引用下载并验哈希；默认只取当前分析必要文件，失败仅补传。",
        {**TASK, "artifact_ids": {"type": "array", "items": TEXT, "uniqueItems": True}}, ["task_id"]),
    "cv_analysis_run": spec("下载并校验曲线，在本机运行v9分析，同时取回清单中的加粉记录。pending_attachments 非空要提示待补传，只对原任务重试。", TASK, ["task_id"]),
    "cv_events_read": spec("短请求同步设备事件；after是本地持久游标。", {"after": {"type": "integer", "minimum": 0}}),
    "cv_campaign_pause": spec("暂停未来派发或登记目标结束，不隐式停止正在执行的仪器。目标结束时设置paused=true、outcome、task_id和reason，结束记录跨重启保留。",
        {"campaign": CAMPAIGN_ID, "paused": {"type": "boolean"},
         "outcome":{"enum":['objective_reached','budget_exhausted','not_achievable','operator_stopped','analysis_unusable']},
         "task_id":TEXT,"reason":TEXT}, ["campaign", "paused"]),
    "cv_device_invoke": spec("单独启动复位用 startup.reset，无需计划，不启动实验。同一 GUI 会话只执行一次，reset_receipt_reused 为 true 表示已有回执。探测用 device.probe。",
        {"operation": TEXT, "arguments": {"type": "object"}}, ["operation"]),
}


def capabilities(workbench, group=None):
    available = workbench.machine.capabilities()
    path = workbench.workspace.legacy_root.parent / "cv_async_offline_release/metadata/接口能力清单.json"
    if not path.is_file():
        return {"machine": available, "legacy_catalog_available": False}
    rows = load(path)["operations"]
    summary = {"machine": available, "legacy_catalog_available": True, "declared_count": len(rows),
               "groups": dict(Counter(row["const"].split(".")[0] for row in rows)),
               "note": "旧清单为复用底表；需接入同一GUI并现场验证，不能据此声明200项已可运行"}
    if group:
        summary["declared_operations"] = [row for row in rows if row["const"].split(".")[0] == group]
    return summary


def invoke(workbench, operation, arguments=None):
    if operation!='device.probe':workbench.guard_agent()
    from .collaboration import capture,require_current
    authority=capture(workbench) if operation!='device.probe' else None
    if operation=='startup.reset':
        def confirmed(record):
            if record.get('state') in {'failed','unknown'}:
                raise WorkbenchError('STARTUP_RESET_FAILED' if record['state']=='failed' else 'RESET_STATUS_UNKNOWN',
                                     record.get('reason') or '启动复位未确认完成，不重复复位或开始实验',reset=record)
            if (previous.get('operation_id') and previous.get('operation_id') == record.get('operation_id')
                    and previous.get('gui_session_id') == record.get('gui_session_id')):
                return {**record, 'reset_receipt_reused': True}
            return record
        if arguments or not workbench.workspace.policy.get('allow_startup_reset',True):
            raise WorkbenchError('OUTSIDE_AUTHORIZATION','启动复位仅允许当前会话的固定复位流程，不接受自定义设备指令')
        previous = (workbench.connect().get('gui') or {}).get('startup_reset') or {}
        if operation not in workbench.machine.capabilities().get('device_operations',[]):
            raise WorkbenchError('OPERATION_UNAVAILABLE','当前执行端未提供独立启动复位；需要本机准备的新版接口')
        require_current(workbench,authority)
        result=workbench.machine.invoke(operation,{})
        if result.get('state') in {'completed','failed','unknown'}:return confirmed(result)
        import time
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            time.sleep(.3)
            health=workbench.connect()
            if not health.get('connected') or health.get('gui_session_id')!=result.get('gui_session_id'):
                raise WorkbenchError('RESET_STATUS_UNKNOWN','复位后执行端失联或会话改变；查询原复位记录，不重新复位')
            current=health.get('gui',{}).get('startup_reset') or {}
            if current.get('operation_id')==result.get('operation_id') and current.get('state') in {'completed','failed','unknown'}:
                return confirmed(current)
        raise WorkbenchError('RESET_STATUS_UNKNOWN','启动复位尚未确认结束；不会重复复位或开始实验',operation_id=result.get('operation_id'))
    allowed = workbench.workspace.policy.get("allowed_device_operations", ["device.probe"])
    if operation not in allowed:
        raise WorkbenchError("OUTSIDE_AUTHORIZATION", "该命名设备操作未在工作区授权")
    workbench.connect()
    if operation not in workbench.machine.capabilities().get("device_operations", []):
        raise WorkbenchError("OPERATION_UNAVAILABLE", "执行端尚未接入此操作；旧清单登记不等于已接通")
    require_current(workbench,authority)
    return workbench.machine.invoke(operation, arguments or {})


def call(workbench, name, arguments=None):
    from jsonschema import Draft202012Validator
    arguments = {} if arguments is None else arguments
    if name not in TOOLS:
        raise WorkbenchError("UNKNOWN_TOOL", "未知CV业务工具")
    error = next(Draft202012Validator(TOOLS[name]["inputSchema"]).iter_errors(arguments), None)
    if error:
        raise WorkbenchError("INVALID_ARGUMENTS", error.message)
    routes = {
        "cv_campaign_authorize": workbench.authorize_campaign,
        "cv_application_connect": workbench.connect_application,
        "cv_application_status": workbench.connect,
        "cv_capabilities": lambda **args: capabilities(workbench, **args),
        "cv_plan_import": workbench.import_plan,
        "cv_plan_inspect": workbench.inspect_plan,
        "cv_plan_propose": workbench.propose,
        "cv_experiment_start": workbench.start,
        "cv_experiment_status": workbench.task_status,
        "cv_experiment_control": workbench.control,
        "cv_artifact_list": workbench.artifacts,
        "cv_artifact_fetch": workbench.fetch,
        "cv_analysis_run": workbench.analyze,
        "cv_events_read": workbench.events,
        "cv_campaign_pause": workbench.pause_automation,
        "cv_device_invoke": lambda **args: invoke(workbench, **args),
    }
    return {"ok": True, "code": "OK", "data": routes[name](**arguments)}


def safe_call(workbench, name, arguments=None):
    try:
        return call(workbench, name, arguments)
    except WorkbenchError as exc:
        return exc.result()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"ok": False, "code": "LOCAL_OPERATION_FAILED", "message": str(exc)}
