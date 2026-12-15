"""User-facing protocol presentation; no model, device or transport decisions."""
import json
import re


LABELS = {
    "cv_campaign_authorize": "确认整次实验的授权范围",
    "cv_application_connect": "打开或唤起CV前端",
    "cv_application_status": "检查工作区与执行端", "cv_capabilities": "查询可用能力",
    "cv_plan_import": "导入实验计划", "cv_plan_inspect": "查看实验计划", "cv_plan_propose": "生成后续计划",
    "cv_experiment_start": "提交并开始任务", "cv_experiment_status": "查询任务状态",
    "cv_experiment_control": "控制指定任务", "cv_artifact_list": "获取结果清单",
    "cv_artifact_fetch": "下载并校验任务文件", "cv_analysis_run": "运行本机v9分析",
    "cv_events_read": "读取任务事件", "cv_campaign_pause": "调整后续自动提交", "cv_device_invoke": "调用命名设备操作",
}
STATES = {"queued": "已收单，等待执行", "source_accepted": "原程序已接收", "enqueuing": "正在构建队列",
          "running": "正在执行", "collecting": "正在收集结果", "completed": "执行已完成", "failed": "执行失败",
          "awaiting_operator": "等待人工处理", "stop_requested": "已请求停止，等待确认", "stopped": "任务已停止",
          "cancelled": "已取消", "unknown": "状态未知，需核对", "submission_pending": "提交待确认"}


def clean(text, secrets=(), limit=None):
    text = str(text)
    for secret in secrets:
        if secret: text = text.replace(secret, "[密钥已隐藏]")
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    return text if limit is None or len(text) <= limit else text[:limit] + "…"


def export_notice(reason, task_id):
    text = str(reason)
    if 'EXPORT_RECORD_MISSING' in text:
        issue = '曲线漏登记'
    elif 'EXPORT_RECORD_CONFLICT' in text:
        issue = '曲线重复登记'
    elif '本轮缺少唯一的原生导出记录' in text:
        issue = '曲线登记数量异常'
    else:
        return text
    return (f'{issue}。请核对 B 端桥接目录下 {task_id}/export-validation.json 与 exports.json，'
            f'按点位、样品或参比检查登记。保留原数据，不自动重测。原始回执 · {text}')


def _result_body(item):
    result = item.get("result") or {}
    body = result.get("structuredContent")
    if not isinstance(body, dict):
        for content in result.get("content", []):
            if isinstance(content, dict) and content.get("type") == "text":
                try: body = json.loads(content["text"])
                except (ValueError, KeyError): continue
                if isinstance(body, dict): break
    return body


def result_summary(item):
    if item.get("error"):
        error = item["error"]
        return False, str(error.get("message", "工具执行失败") if isinstance(error, dict) else error)
    result = item.get("result") or {}
    body = _result_body(item)
    if isinstance(body, dict) and body.get("ok") is False:
        message = f"{body.get('code', '工具失败')}：{body.get('message', '请查看任务状态')}"
        violations = body.get('details', {}).get('violations', [])
        if isinstance(violations, list):
            for row in violations[:3]:
                if isinstance(row, dict): message += '；'+str(row.get('path',''))+'：'+str(row.get('message',''))
        return False, message
    if item.get("status") == "failed" or result.get("isError"):
        return False, "工具返回错误；不能据此判断设备已停止"
    if not isinstance(body, dict):
        return None, "调用已结束；未提供结构化业务回执"
    data = body.get("data", body)
    if not isinstance(data, dict): return True, "已返回结果"
    pieces = []
    if isinstance(data.get("machine"), dict):
        machine = data["machine"]
        if machine.get("backend"): pieces.append("模拟执行端" if machine["backend"] == "simulated" else "执行端 " + str(machine["backend"]))
        pieces.append(f"当前声明{len(machine.get('operations', []))}项流程操作、{len(machine.get('device_operations', []))}项设备操作")
    if "declared_count" in data: pieces.append(f"旧清单{data['declared_count']}项登记，不等同于已接通")
    if data.get("backend"): pieces.append("模拟执行端" if data["backend"] == "simulated" else f"执行端 {data['backend']}")
    if data.get("connected") is False: pieces.append("接入会话未就绪")
    if data.get("evidence") == "synthetic": pieces.append("合成数据，无真实仪器动作证明")
    if data.get("evidence") == "contract_fixture": pieces.append("无设备合约测试，非真实仪器")
    if data.get("evidence") == "desktop_demo": pieces.append("原界面本机演示；设备动作与测量均为模拟")
    if data.get("task_id"): pieces.append("任务 " + str(data["task_id"]))
    if data.get('operation') == 'startup.reset' and data.get('state') == 'completed':
        pieces.append('本会话已复位，沿用已有回执，未再次动作' if data.get('reset_receipt_reused')
                      else '启动复位完成，未启动实验')
    elif data.get("state"): pieces.append(STATES.get(data["state"], str(data["state"])))
    if data.get("stale"): pieces.append("连接失效，以上为上次状态")
    if (data.get("started") is False or data.get("submitted") is False) and item.get("tool") in {"cv_plan_import", "cv_plan_propose"}:
        pieces.append("仅导入，尚未提交实验" if item["tool"] == "cv_plan_import" else "后续计划已保存，尚未提交实验")
    elif data.get("execution_started") is False: pieces.append("尚未开始执行")
    if "sample_count" in data: pieces.append(f"{data['sample_count']}个样品")
    physical = data.get('physical_check')
    if isinstance(physical, dict) and physical.get('ok'):
        pieces.append('现场物理限制校验通过')
        if physical.get('warnings'): pieces.append(f"{len(physical['warnings'])}项物理/背景提示，需查看说明")
    if data.get("plan_id"): pieces.append("计划 " + str(data["plan_id"])[:21] + "…")
    if isinstance(data.get("files"), list): pieces.append(f"已返回{len(data['files'])}个文件的下载/校验记录")
    if isinstance(data.get("artifacts"), list): pieces.append(f"{len(data['artifacts'])}个封存文件引用")
    if data.get("analysis_status"): pieces.append("分析状态 " + {"completed": "已完成", "needs_review": "需要复核", "failed": "失败", "not_requested": "尚未请求"}.get(data["analysis_status"], str(data["analysis_status"])))
    if data.get("execution_status"): pieces.append("实验执行状态 " + STATES.get(data["execution_status"], str(data["execution_status"])))
    if data.get("report_ref"): pieces.append("报告 " + str(data["report_ref"]))
    if data.get('result_index_ref'):pieces.append('结果入口 '+str(data['result_index_ref']))
    if data.get('pending_attachments'):pieces.append('有加粉记录待补传，请对原任务重新分析，不重做实验')
    if data.get("warnings"): pieces.append(f"{len(data['warnings'])}项分析告警，执行事实单独保留")
    if "future_agent_submissions_paused" in data: pieces.append("后续自动提交已暂停" if data["future_agent_submissions_paused"] else "后续自动提交已恢复")
    if data.get("current_experiment_changed") is False: pieces.append("当前实验任务不受影响")
    if isinstance(data.get("events"), list): pieces.append(f"返回{len(data['events'])}条任务事件")
    if data.get("all_devices_stopped") is False: pieces.append("未确认全设备停止")
    if data.get("reason"): pieces.append(export_notice(data["reason"], data.get('task_id','')))
    if item.get("tool") == "cv_analysis_run":
        if data.get("analysis_status") == "failed":
            if data.get("error") == "curve needs finite data and strictly increasing time":
                pieces.append("请核对时间是否严格递增，以及时间、电位和电流是否均为有限数值")
            pieces.append("请查看分析报告，核对后只重试分析，不重做实验")
            return False, "；".join(pieces)
        if data.get("data_review_required"):
            pieces.append("样品原始曲线与历史记录重复，请核对样品位置和原任务，不自动重测或判定达标")
            return None, "；".join(pieces)
        if data.get("analysis_status") == "needs_review":
            return None, "；".join(pieces)
    return True, "；".join(pieces) or "业务接口已返回结果"


class ConversationView:
    def __init__(self, write, secrets=(), *, agent_writer=None, on_reply=None):
        self.write = write
        self.agent_writer = agent_writer
        self.on_reply = on_reply
        self.last_message = {}
        self.comments = set()
        self.campaign_closed = {}
        self.secrets = tuple(value for value in secrets if value)
        self.agent_block = None
        self.pending = {}
        self.received = set()
        self.calls = {}
        self.started = set()
        self.finished = set()
        self.line_open = False
        self.references = {}
        self.reference_changed = None

    def compact(self, text):
        """Keep locations available by stable reference without printing directory trees."""
        def ref(value):
            value = value.rstrip('。；，')
            def identity(path):
                if path.startswith('\\\\?\\UNC\\'): path = '\\\\' + path[8:]
                elif path.startswith('\\\\?\\'): path = path[4:]
                if re.match(r'[A-Za-z]:[\\/]|\\\\', path): return path.replace('\\', '/').casefold()
                return path
            for name, existing in self.references.items():
                if identity(existing) == identity(value): break
            else:
                name = '文件' + str(len(self.references) + 1)
                self.references[name] = value
                if self.reference_changed: self.reference_changed(self.references)
            leaf = value.replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]
            if len(leaf) > 48: leaf = leaf[:24] + '…' + leaf[-16:]
            return f'{name}（{leaf}）'
        start = r'(?:[A-Za-z]:[\\/]|\\\\|/(?:home|tmp|mnt|Users|var)/|https?://)'
        text = re.sub(r'\[([^\]\n]+)\]\((' + start + r'[^\n]+?)\)', lambda m: m[1] + '（' + ref(m[2]) + '）', str(text))
        text = re.sub(r'`(' + start + r'[^`\n]+)`', lambda m: ref(m[1]), text)
        text = re.sub(r'"(' + start + r'[^"\n]+)"', lambda m: ref(m[1]), text)
        return re.sub(start + r'[^\s`<>"，。；！？）)]+', lambda m: ref(m[0]), text)

    def _emit(self, text):
        self.write(text)
        if text: self.line_open = not text.endswith("\n")

    def notice(self, label, message, full_paths=False, limit=1100):
        if self.line_open: self._emit("\n")
        message = clean(message, self.secrets)
        if not full_paths: message = self.compact(message)
        self._emit(f"\n[{label}] {clean(message, limit=None if full_paths else limit)}\n")
        self.agent_block = None

    def user(self, text):
        self.notice("你", text)

    def _agent(self, key, text, final=False):
        pending = self.pending.get(key, "") + text
        for secret in self.secrets: pending = pending.replace(secret, "[密钥已隐藏]")
        hold = 0
        if not final:
            for secret in self.secrets:
                for length in range(1, min(len(secret), len(pending) + 1)):
                    if pending.endswith(secret[:length]): hold = max(hold, length)
            # A path can span many deltas. Hold it until the line/message is complete,
            # including partial drive/URL prefixes, so no location leaks before shortening.
            paths = list(re.finditer(r'[A-Za-z]:[\\/]|\\\\|/(?:home|tmp|mnt|Users|var)/|https?://', pending))
            if paths:
                newline = pending.rfind('\n')
                current_paths = [path for path in paths if path.start() > newline]
                if current_paths: hold = max(hold, len(pending) - current_paths[0].start())
            prefix = re.search(r'(?:[A-Za-z]:?|\\{1,2}|https?:?/?/?|/(?:h(?:o(?:me)?)?|t(?:mp)?|m(?:nt)?|U(?:sers)?|v(?:ar)?))$', pending)
            if prefix: hold = max(hold, len(pending) - prefix.start())
            for root in ('/home/', '/tmp/', '/mnt/', '/Users/', '/var/', 'http://', 'https://'):
                for length in range(1, len(root)):
                    if pending.endswith(root[:length]): hold = max(hold, length)
        visible = pending[:-hold] if hold else pending
        self.pending[key] = pending[-hold:] if hold else ""
        if not visible: return
        if self.agent_writer is not None:
            # Deliver only already redacted text. A Markdown delta can itself look like a system notice.
            self.agent_writer(key, self.compact(clean(visible)))
            return
        if self.agent_block != key:
            if self.line_open: self._emit("\n")
            self._emit("\nAgent ›\n")
            self.agent_block = key
        self._emit(self.compact(clean(visible)))

    def event(self, event, *, background=False):
        method, params = event.get("method"), event.get("params", {})
        turn_id = params.get("turnId")
        if method == "item/agentMessage/delta":
            key = (params.get("turnId"), params.get("itemId", "agent"))
            if self.on_reply:
                self.last_message[turn_id] = key
            self.received.add(key)
            self._agent(key, params.get("delta", ""))
        elif method in {"item/started", "item/completed"}:
            item = params.get("item", {})
            key = (params.get("turnId"), item.get("id"))
            kind = item.get("type")
            if kind == "agentMessage":
                if self.on_reply:
                    self.last_message[turn_id] = key
                    if item.get("phase") == "commentary":
                        self.comments.add(key)
                if method == "item/completed":
                    self._agent(key, item.get("text", "") if key not in self.received else "", final=True)
            elif kind in {"mcpToolCall", "commandExecution", "fileChange", "webSearch", "dynamicToolCall"}:
                # A message before a tool call describes work in progress.
                self.last_message.pop(turn_id, None)
                if key not in self.calls: self.calls[key] = len(self.calls) + 1
                number = self.calls[key]
                name = item.get("tool", "")
                title = LABELS.get(name, name or {"commandExecution": "本机命令", "fileChange": "本机文件修改", "webSearch": "搜索"}.get(kind, "工具调用"))
                server = item.get("server")
                if server and server != "cv": title = server + " / " + title
                if method == "item/started" and key not in self.started and key not in self.finished:
                    self.started.add(key)
                    args = item.get("arguments") or {}
                    if isinstance(args, str):
                        try: args = json.loads(args)
                        except ValueError: args = {}
                    fields = []
                    if isinstance(args, dict):
                        for field in ("task_id", "campaign", "action", "operation"):
                            if field in args: fields.append(f"{field}={args[field]}")
                        if isinstance(args.get("source"), str): fields.append("文件=" + args["source"].replace("\\", "/").rsplit("/", 1)[-1])
                        if isinstance(args.get("analyzer_changes"), list):
                            fields.append(f"沿用上一轮方案，调整 {len(args['analyzer_changes'])} 项参数")
                        elif isinstance(args.get("batch"), dict):
                            fields.append(f"方案含{len(args['batch'].get('空瓶字典', {}))}个样品")
                    self.notice(f"工具 #{number} · 开始", title + ("｜" + "，".join(fields) if fields else ""))
                elif method == "item/completed" and key not in self.finished:
                    self.finished.add(key)
                    if kind == "mcpToolCall":
                        success, summary = result_summary(item)
                        if self.on_reply and success and item.get("server") == "cv":
                            if name == "cv_experiment_start":
                                self.campaign_closed[turn_id] = False
                            elif name == "cv_campaign_pause":
                                body = _result_body(item)
                                data = body.get("data", body)
                                self.campaign_closed[turn_id] = isinstance(data, dict) and data.get("finished") is True
                    else:
                        success = item.get("status") in {"completed", "success"} and item.get("exitCode", 0) in {0, None}
                        summary = "操作完成" if success else "操作未成功，请查看Agent说明"
                    status = "成功" if success is True else "失败" if success is False else "结束"
                    duration = item.get("durationMs")
                    elapsed = f" · {duration / 1000:.1f}秒" if isinstance(duration, (int, float)) else ""
                    self.notice(f"工具 #{number} · {status}{elapsed}", title + "｜" + summary)
        elif method == "item/mcpToolCall/progress":
            key = (params.get("turnId"), params.get("itemId"))
            self.notice(f"工具 #{self.calls.get(key, '?')} · 进度", params.get("message", "正在执行"))
        elif method == "turn/started":
            self.notice("会话", "Agent正在处理；你可以继续补充意见。")
        elif method == "turn/completed":
            for key in list(self.pending): self._agent(key, "", final=True)
            status = params.get("turn", {}).get("status")
            error = params.get("turn", {}).get("error")
            turn_id = params.get("turn", {}).get("id", turn_id)
            key = self.last_message.pop(turn_id, None)
            # A background turn ending does not by itself mean the experiment ended.
            ready = self.campaign_closed.pop(turn_id, not background)
            if self.on_reply and status == "completed" and ready and key and key not in self.comments:
                self.on_reply(key)
            self.comments = {k for k in self.comments if k[0] != turn_id}
            if status == "failed": self.notice("错误", error.get("message", "模型回合失败") if isinstance(error, dict) else "模型回合失败")
            elif status == "interrupted": self.notice("会话", "模型回答已中断；实验状态需单独查询。")
            else: self.notice("会话", "本轮回答结束。")
        elif method == "error":
            error = params.get("error", {})
            self.notice("错误", error.get("message", "模型请求异常"))

    def task(self, event):
        summary = f"任务 {event['task_id']}｜{STATES.get(event['state'], event['state'])}"
        if event.get("evidence") == "synthetic": summary += "｜模拟任务"
        if event.get("reason"): summary += "｜" + export_notice(event["reason"], event['task_id'])
        self.notice("实验进度", summary)
