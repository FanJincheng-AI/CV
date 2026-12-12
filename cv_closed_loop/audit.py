"""Local, durable audit events and a read-only Chinese review of experiment evidence.

Each event is a separate atomic file: independent stop never waits for an Agent lock.
These are local records, not signed, tamper-proof or a statistical confidence model.
"""
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from .loop_store import load, save


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def clean(value, secrets=()):
    protected = tuple(str(v) for v in (*secrets, *(v for k, v in os.environ.items()
        if k.endswith(("_API_KEY", "_TOKEN", "_PASSWORD")) or k == "LLM_BASE_URL")) if v)
    if isinstance(value, dict):
        return {str(k): "<REDACTED>" if any(x in str(k).lower() for x in
                ("api_key", "authorization", "password", "access_token", "secret")) else clean(v, protected)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [clean(v, protected) for v in value]
    if isinstance(value, str):
        for secret in sorted(set(protected), key=len, reverse=True): value = value.replace(secret, "<REDACTED>")
        return value
    return value


def snapshot(root, campaign):
    """Only stable identifiers/state are copied; raw CSVs stay in the execution directory."""
    from .agent_loop import loop_context
    from .loop_stop import latched
    directory = Path(root) / campaign
    try:
        if not (directory / "config.json").exists(): return {"status": "not_started"}
        context = loop_context(directory)
        result = {k: context.get(k) for k in ("status", "round", "job_id", "plan_sha256", "result_sha256", "parameters")}
        if latched(root) or latched(directory): result["status"] = "stopped"
        return result
    except Exception as exc:
        return {"status": "unreadable", "error": clean(str(exc))}


class Audit:
    def __init__(self, root, campaign=None, *, actor="agent", secrets=()):
        self.root, self.campaign, self.actor = Path(root), campaign, actor
        if campaign is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", campaign):
            raise ValueError("campaign must be a simple name")
        self.session_id, self.secrets = uuid4().hex, secrets

    def emit(self, event, *, operation=None, before=None, after=None, data=None):
        stamp = utc_now()
        record = clean({"schema": "cv-audit/1", "event_id": uuid4().hex,
            "timestamp_utc": stamp, "session_id": self.session_id, "campaign": self.campaign,
            "actor": self.actor, "event": event, "operation": operation,
            "round": (after or before or {}).get("round"), "before": before, "after": after,
            "data": data or {}}, self.secrets)
        name = stamp.replace(":", "").replace("-", "") + "-" + record["event_id"] + ".json"
        save(self.root / ".audit/events" / name, record)
        return record


def read_events(root, campaign):
    events, warnings = [], []
    for path in sorted((Path(root) / ".audit/events").glob("*.json")):
        try:
            event = load(path)
            if event.get("schema") != "cv-audit/1": raise ValueError("unknown audit schema")
            # A workspace stop applies to every campaign in that workspace.
            if event.get("campaign") in {campaign, None}: events.append(event)
        except Exception:
            warnings.append("无法读取审计文件：" + path.name)
    return sorted(events, key=lambda e: (e["timestamp_utc"], e["event_id"])), warnings


def _text(value):
    if not isinstance(value, str): value = json.dumps(value, ensure_ascii=False)
    return html.escape(str(clean(value))).replace("|", "&#124;").replace("\r", "").replace("\n", "<br>")


def _json(value):
    # HTML <pre> avoids user feedback closing a Markdown code fence.
    return "<pre>" + html.escape(json.dumps(clean(value), ensure_ascii=False, indent=2)) + "</pre>"


LABELS = {"session_started": "控制会话开始", "session_finished": "控制会话结束",
    "session_failed": "控制会话失败", "model_request": "请求模型决策", "model_call": "收到模型操作",
    "model_failed": "模型调用失败", "tool_requested": "接口操作发出", "tool_completed": "接口操作返回",
    "tool_failed": "接口操作异常", "tool_rejected": "接口拒绝操作", "feedback_read": "读取分析反馈",
    "feedback_received": "收到分析反馈", "waiting_feedback": "等待分析反馈", "review": "需要人员复核",
    "stop_requested": "请求停止", "stop_completed": "停止请求返回", "reset_requested": "请求人工解锁",
    "reset_completed": "人工解锁返回", "stop_failed": "停止请求异常", "reset_failed": "人工解锁失败",
    "bootstrap_failed": "配置或启动失败", "automatic_resume": "恢复原任务", "stop": "循环终态",
    "feedback_file_read": "读取反馈文件快照", "feedback_failed": "反馈校验失败", "report_failed": "审阅报告生成失败"}


def export_review(root, campaign):
    """Regenerates derived reports without changing source evidence or needing a model/key."""
    audit = Audit(root, campaign)
    root, directory = audit.root, audit.root / campaign
    events, warnings = read_events(root, campaign)
    current = snapshot(root, campaign)
    if not events: warnings.append("没有新版时间线；旧实验可回看原始文件，但不能补造历史操作时间。")
    config = None
    if (directory / "config.json").exists():
        try: config = load(directory / "config.json")
        except Exception: warnings.append("实验配置无法读取。")
    lines = ["# CV 实验中文审阅报告", "", "生成时间（UTC）：" + utc_now(), "",
        "实验：" + _text(campaign), "", "当前状态：" + _text(current.get("status")), "",
        "本报告汇总软件操作与现有证据。未计算统计置信度，不证明科学结论或仪器物理状态正确。",
        "本地记录未做数字签名；UTC 时间来自各电脑时钟，跨机顺序需结合任务身份核对。",
        "有请求而无返回表示结果待核对，不能推断操作未执行，也不能据此重做测量。", ""]
    if config:
        if (directory / "initial-review.json").is_file():
            try: lines += ["## 人工首轮方案的 Agent 审阅", "", _json(load(directory / "initial-review.json")), ""]
            except Exception: warnings.append("首轮审阅记录无法读取。")
        lines += ["## 实验目标与约束", "", "目标：" + _text(config.get("goal")), "",
            _json({k: config.get(k) for k in ("max_rounds", "allowed_fields", "bounds")}), ""]
    lines += ["## 操作时间线", "", "| UTC 时间 | 轮次 | 操作者 / 事件 | 操作 | 状态变化 | 摘要 |",
        "|---|---|---|---|---|---|"]
    for event in events:
        data = event.get("data", {})
        summary = data.get("error", data.get("reason", ""))
        if not summary and data.get("result"): summary = data["result"].get("tool_error", data["result"].get("status", ""))
        before, after = event.get("before") or {}, event.get("after") or {}
        lines.append("| " + " | ".join(_text(v) for v in (event["timestamp_utc"], event.get("round") or "—",
            event.get("actor", "") + " / " + LABELS.get(event["event"], event["event"]), event.get("operation") or "—",
            str(before.get("status", "—")) + " → " + str(after.get("status", "—")), summary)) + " |")
    lines += ["", "完整事件中的参数、请求、反馈与异常详情保存在同名 JSON 报告的 events 字段，以及 ../events/。", ""]
    rounds = []
    parameters = ((config or {}).get("initial", {}).get("batch_snapshot_request", {})
                  .get("arguments", {}).get("data", {}).get("分析仪参数", {}))
    for folder in sorted(directory.glob("round-*")):
        item = {"round_directory": folder.name, "parameters": parameters}
        lines += ["## " + _text(folder.name), "", "### 本轮提交参数", "", _json(parameters), ""]
        for label, relative in (("执行结果", "execution/results.json"), ("v9 源码分析", "analysis-v9/report.json"), ("分析反馈", "decision/feedback.json"),
                                ("Agent 决定", "decision/decision.json"), ("下一轮方案", "decision/next-plan.json")):
            path = folder / relative
            if path.exists():
                try:
                    value = load(path); item[relative] = value
                    if label == "分析反馈":
                        lines += ["反馈来源：" + _text(value.get("provider")), "",
                                  "反馈状态：" + _text(value.get("status")), "",
                                  "分析摘要：" + _text(value.get("summary")), ""]
                    if label == "Agent 决定":
                        lines += ["决定：" + _text({"continue": "继续下一轮", "stop": "结束循环"}.get(value.get("action"), value.get("action"))), "",
                                  "理由：" + _text(value.get("reason")), "",
                                  "| 孔位 | 参数 | 本轮值 | 下一轮值 |", "|---|---|---|---|"]
                        for position, updates in value.get("parameter_updates", {}).items():
                            for field, new in updates.items():
                                lines.append("| " + " | ".join(_text(v) for v in (position, field, parameters.get(position, {}).get(field), new)) + " |")
                        lines.append("")
                    if label == "下一轮方案":
                        parameters = value.get("batch_snapshot_request", {}).get("arguments", {}).get("data", {}).get("分析仪参数") or {}
                    lines += ["### " + label, "", _json(value), ""]
                except Exception: warnings.append("无法读取：" + folder.name + "/" + relative)
        trace = folder / "execution/trace.json"
        if trace.exists():
            try: item["source_trace"] = load(trace); lines += ["### CV 源接口操作记录", "", _json(item["source_trace"]), ""]
            except Exception: warnings.append("无法读取源接口记录：" + folder.name)
        rounds.append(item)
    # Inspect existing integrity seals; never turn a broken artifact into a trusted report.
    from .loop_store import verify
    for folder in directory.glob("round-*"):
        for stage in (folder / "execution", folder / "decision"):
            if stage.is_dir():
                try: verify(stage)
                except Exception: warnings.append("完整性校验失败，需复核：" + folder.name + "/" + stage.name)
    if current.get("status") == "unreadable": warnings.append("实验状态不可验证：" + current.get("error", ""))
    lines += ["## 异常与审阅注意事项", ""]
    if warnings: lines += ["- " + _text(w) for w in warnings]
    else: lines += ["未发现文件读取或完整性异常；操作失败仍请查看上方时间线和事件详情。"]
    lines += ["", "置信度：尚未计算。usable 为流程可用标记；objective_met 为外部反馈支持下报告的目标状态；二者均不等于统计置信度。", "",
        "请核对原始 CSV、参数单位、仪器回执、反馈来源与分析方法；仪器内部未暴露的动作不在记录范围内。", ""]
    report = clean({"schema": "cv-review/1", "campaign": campaign, "generated_at_utc": utc_now(),
        "current": current, "configuration": config, "events": events, "rounds": rounds, "warnings": warnings,
        "statistical_confidence": "not_computed", "scientific_validation": "not_performed"})
    destination = root / ".audit/review"; destination.mkdir(parents=True, exist_ok=True)
    save(destination / (campaign + ".json"), report)
    # Atomic replacement for a report opened concurrently by a reviewer.
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile("w", encoding="utf8", dir=destination, delete=False) as f:
        temporary = Path(f.name); f.write("\n".join(lines)); f.flush(); os.fsync(f.fileno())
    try: temporary.replace(destination / (campaign + ".md"))
    finally: temporary.unlink(missing_ok=True)
    return str(destination / (campaign + ".md"))
