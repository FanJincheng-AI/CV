"""Minimal terminal host. Codex owns conversations and tools; CV owns device facts."""
from collections import deque
from pathlib import Path
from queue import Empty, Queue
import json
import time

from .client import CodexClient
from .events import EventOutbox
from .read_loop import ReadLoopGuard
from ..errors import WorkbenchError
from .runtime import prepare
from .presentation import ConversationView
from .terminal import Terminal
from .questions import Question, normalized
from .approval_policy import automatic as automatically_answer, record_operator_answer, cv_request


INSTRUCTIONS = Path(__file__).with_name('conversation.md').read_text(encoding='utf-8')


def cv_tools_ready(client, thread_id):
    """Wait for MCP startup before allowing the first model turn; no model call."""
    deadline = time.monotonic() + 30
    while True:
        listed = client.request("mcpServerStatus/list", {"threadId": thread_id}, timeout=max(1, deadline-time.monotonic()))
        cv = next((row for row in listed["data"] if row["name"] == "cv"), {})
        if cv.get("tools"): return cv
        if time.monotonic() >= deadline:
            raise WorkbenchError("CV_MCP_NOT_READY", "CV工具未就绪，未启动模型回合；请检查Pi诊断日志")
        time.sleep(0.1)


def connect_frontend(workbench):
    """An unmanaged native CV keeps ownership; conversation can remain read-only."""
    try:
        health=workbench.connect_application()
    except WorkbenchError as exc:
        if exc.code not in {'CV_PROCESS_CONFLICT','CV_PROCESS_CHECK_UNAVAILABLE'}:raise
        gate={'state':'existing_cv_requires_local_check','error_code':exc.code,'message':str(exc),
              'device_execution_allowed':False,'original_process_untouched':True}
        workbench.store.set_setting('pi_frontend_gate',gate)
        return gate
    workbench.store.set_setting('pi_frontend_gate',{})
    return {'state':'connected','device_execution_allowed':True,'health':health}


def chat(workbench, *, executable=None, auto_events=False, check_only=False, window=False):
    if check_only:return _chat(workbench,executable=executable,auto_events=auto_events,check_only=True)
    from ..launch_control import agent_lease
    with agent_lease(workbench.workspace):
        return _chat(workbench,executable=executable,auto_events=auto_events,check_only=False,window=window)


def _chat(workbench, *, executable=None, auto_events=False, check_only=False, window=False):
    runtime = prepare(workbench.workspace, require_key=not check_only, executable=executable)
    if not check_only:
        from ..supervisor import start
        start(workbench)
    if not check_only and (workbench.workspace.machine.get('transport', {}).get('kind') == 'ssh' or workbench.workspace.machine.get('demo_mode')):
        print('正在打开或唤起CV前端，确认窗口显示后进入聊天……', flush=True)
        frontend=connect_frontend(workbench)
        if frontend['device_execution_allowed']:
            print('CV前端已连接。请用“设备检查”查看原任务和现场权限。', flush=True)
        else:
            print('检测到已有原生或身份未确认的CV。保留原进程，进入只读沟通；先现场核对原实验，结束后正常退出，再明确连接接入版。不会另开或强杀CV。',flush=True)
    if not check_only:
        from ..adapters.simulated import SimulatedMachine
        if isinstance(workbench.machine, SimulatedMachine):
            workbench.machine.start_runner()  # Sibling of app-server, not a child of its MCP server.
    with (runtime.home / "pi-host.stderr.log").open("a", encoding="utf8") as diagnostics, CodexClient(runtime.command, str(workbench.workspace.config_path.parent), stderr=diagnostics, env=runtime.env) as client:
        initialized = client.initialize()
        if check_only:
            session = client.request("thread/start", {"cwd": str(workbench.workspace.config_path.parent), "ephemeral": True})
            cv = cv_tools_ready(client, session["thread"]["id"])
            return {"ok": bool(cv.get("tools")), "app_server_initialized": True, "provider_called": False,
                    "standalone_runtime": runtime.command[0], "isolated_home": str(runtime.home),
                    "cv_tool_count": len(cv.get("tools", {})), "model_configured": bool(runtime.settings["model"] and runtime.settings["base_url"])}
        session_key = "pi_session:" + runtime.identity
        saved = workbench.store.setting(session_key)
        if not saved:
            # Historical completed work remains queryable, but must not seize a
            # brand-new conversation before the operator has said anything.
            with workbench.store.transaction() as db:
                baseline = db.execute('SELECT COALESCE(MAX(seq),0) FROM events').fetchone()[0]
            workbench.store.set_setting('pi_event_baseline', baseline)
        # An empty app-server thread has no rollout. Preserve the event baseline
        # across empty windows, and always resume used and legacy sessions.
        resume = bool(saved) and saved.get("unstarted") is not True
        method = "thread/resume" if resume else "thread/start"
        context=workbench.local_execution_context()
        context['frontend_gate']=workbench.store.setting('pi_frontend_gate',{})
        params = {"cwd": str(workbench.workspace.config_path.parent), "developerInstructions": INSTRUCTIONS+
            '\nPersisted execution context (historical facts, not new authorization; refresh device status before decisions):\n'+json.dumps(context,ensure_ascii=False)}
        if resume: params["threadId"] = saved["thread_id"]
        session = client.request(method, params)
        thread_id = session["thread"]["id"]
        if not resume:
            workbench.store.set_setting(session_key, {"unstarted": True})
            def remember_thread():
                workbench.store.set_setting(session_key, {"thread_id": thread_id})
            client.before_first_turn = remember_thread
        cv_tools_ready(client, thread_id)
        try:recovery=EventOutbox(workbench.store).reconcile(client,thread_id,workbench)
        except (WorkbenchError,OSError) as exc:recovery={'uncertain':1,'error':str(exc)}
        options = {}
        if window:
            from .desktop import Desktop
            options['terminal_factory'] = lambda queue: Desktop(queue, workbench)
        return interact(client, workbench, thread_id, runtime, auto_events=auto_events,resumed_turn=recovery.get('active_turn_id'),reconciliation=recovery,**options)


def interact(client, workbench, thread_id, runtime, *, auto_events=False, terminal_factory=Terminal,resumed_turn=None,reconciliation=None,intent_interpreter=None):
    from ..progress import read as read_progress
    from .polling import poll
    sync_future = None
    reconcile_future=None
    progress_file = workbench.workspace.root / 'pi-progress.jsonl'
    progress_offset = progress_file.stat().st_size if progress_file.exists() else 0
    inputs = Queue()
    with terminal_factory(inputs) as terminal:
        view = ConversationView(terminal.write, secrets=(runtime.env.get(runtime.settings["key_env"], ""),))
        from ..storage import load, save
        reference_file = workbench.workspace.root / 'pi/display-files.json'
        if reference_file.is_file(): view.references = load(reference_file)
        view.reference_changed = lambda references: save(reference_file, references)
        # Older display records included the closing Chinese quotation mark.
        repaired=False
        for label,path in view.references.items():
            if isinstance(path,str) and path.lower().endswith('.json”'):
                try:corrected=workbench.workspace.input_file(path[:-1])
                except (OSError,ValueError,WorkbenchError):continue
                if corrected.is_file():
                    view.references[label]=str(corrected)
                    repaired=True
        if repaired:view.reference_changed(view.references)
        from .desk import Desk, ApprovalClick
        desk = Desk(workbench, terminal, view)
        def ask(question):
            request=cv_request(question.event)
            scope=request and request[0]=='cv_campaign_authorize'
            view.notice('需要你的答复', question.prompt(), limit=None if scope else 1100)
        view.notice("系统", "CV工作台已就绪，请直接用中文交流，随时可以追问或修改要求。可说“我来接管”“把控制权交还给Agent”“中断回答”“退出聊天”。需要文件位置时说“显示文件1的位置”。")
        from . import natural, single_run
        from .desk import results as local_results
        single_future=single_cancel=pending_request=None
        recent_operator_text=deque(maxlen=4)
        next_analysis_check=0
        view.notice('单轮实验','用自己的话说明要做的实验。明确执行即授权一轮，按需复位，自动收集 CSV 并分析。')
        if workbench.store.setting('operator_control', {}).get('controller') == 'human':
            view.notice('人工接管', '明确发送新的单轮指令会交还 A 端权限。B 端现场接管和锁停保持有效。')
        active, approvals = resumed_turn, {}
        if reconciliation and reconciliation.get('uncertain'):
            view.notice('会话待核对','上次模型回合尚未获得唯一回执；原任务继续监管，不重做实验。可说“核对会话”再次读取记录。')
        queued_message = None
        outbox = EventOutbox(workbench.store)
        read_guard = ReadLoopGuard()
        last_sync, last_sync_error = 0, None
        last_reconcile=0;closed_turn_ids=set();revoked_turn_ids=set()
        intent_future=None;intent_receipt=None;intent_text=None;natural_queue=[];waiting_change=None;last_change_poll=0
        status_cursor = workbench.store.setting("pi_status_cursor", 0)
        event_mode_enabled=auto_events
        automatic, direct_counter = auto_events and workbench.store.setting('pi_auto_events_enabled',True) and workbench.store.setting('operator_control', {}).get('controller') != 'human', 0
        def set_automatic(value):
            nonlocal automatic,event_mode_enabled
            automatic=value
            if value:event_mode_enabled=True
            workbench.store.set_setting('pi_auto_events_enabled',value)
        def automatic_allowed():
            return (event_mode_enabled and workbench.store.setting('pi_auto_events_enabled',True)
                    and workbench.store.setting('operator_control',{}).get('controller')!='human'
                    and not workbench.store.setting('human_intent_gate',{}))
        def cancel_pending():
            nonlocal queued_message
            pending=list(approvals.values());approvals.clear();queued_message=None
            if active:revoked_turn_ids.add(active)
            for request in pending:
                try:client.reply(request['id'],Question(request,workbench).cancel())
                except (WorkbenchError,OSError):
                    view.notice('请求已失效','本机已撤销旧问题；模型回执待确认，不能在交还后批准旧请求。')
        def record_answer(event,accepted):
            try:result=record_operator_answer(event,workbench,accepted)
            except WorkbenchError:
                try:client.reply(event['id'],Question(event,workbench).cancel())
                except (WorkbenchError,OSError):pass
                raise
            request=cv_request(event)
            if accepted and request and request[0]=='cv_campaign_authorize' and request[1].get('autonomy') and workbench.store.setting('operator_control',{}).get('controller')!='human':
                set_automatic(True)
            return result
        def unique_current_task():
            from ..contracts import TERMINAL
            with workbench.store.transaction() as db:
                tasks=[json.loads(row[0]) for row in db.execute('SELECT body FROM tasks')]
            tasks=[task for task in tasks if task['state'] not in TERMINAL and not task.get('remote',{}).get('artifact_retry_only')]
            if not tasks:raise WorkbenchError('NO_CURRENT_TASK','没有可唯一定位的登记设备任务；不能确认全部设备停止，需要时请使用现场停止入口')
            if len(tasks)!=1:raise WorkbenchError('TASK_SELECTION_REQUIRED','有多个未结束任务，已保留人工控制权；请明确任务编号或使用现场停止入口',task_ids=[t['task_id'] for t in tasks])
            return tasks[0]['task_id']
        def begin_natural(text,message_id=None):
            nonlocal intent_future,intent_receipt,intent_text
            from ..interventions import receive
            from .intent import interpret
            from concurrent.futures import Future
            import threading
            intent_receipt=receive(workbench,text,message_id) if message_id else natural.receive_live(workbench,text)
            intent_text=text
            intent_future=Future()
            future,receipt,refs,pending=intent_future,intent_receipt,dict(view.references),pending_request
            history=tuple(recent_operator_text)
            def worker():
                try:
                    facts=natural.context(workbench,receipt,refs,pending,history)
                    if intent_interpreter:
                        result=intent_interpreter(runtime,text,facts)
                    else:
                        result=interpret(runtime,text,facts,workbench=workbench)
                    future.set_result(result)
                except BaseException as exc:future.set_exception(exc)
            threading.Thread(target=worker,daemon=True,name='cv-human-semantics').start()
            view.notice('理解你的意思','模型正在核对本次请求和可用方案。')
        def show_handoff(result,text):
            nonlocal waiting_change,active,queued_message
            state=result['state']
            if state=='observe':
                if approvals:
                    cancel_pending()
                    if active:
                        queued_message=text
                        try:client.request('turn/interrupt',{'threadId':thread_id,'turnId':active})
                        except (WorkbenchError,OSError):view.notice('原请求已暂缓','你的追问已保留；旧操作未获批准。')
                        return
                message={'type':'text','text':text}
                if active:client.request('turn/steer',{'threadId':thread_id,'expectedTurnId':active,'input':[message]})
                else:active=client.request('turn/start',{'threadId':thread_id,'input':[message]})['turn']['id']
                return
            cancel_pending()
            if active:
                try:client.request('turn/interrupt',{'threadId':thread_id,'turnId':active})
                except (WorkbenchError,OSError):view.notice('会话回执待确认','人工意图已在本机保存；旧设备请求不能越过交接。')
            if state in {'waiting_original_end','waiting_native_release'}:
                waiting_change=result['message_id'];view.notice('接续核对',result['question']);return
            if state in {'needs_clarification','awaiting_return'}:
                waiting_change=None;view.notice('核对实际变更',result['question']);return
            if state=='ready':
                waiting_change=None
                if result.get('decision',{}).get('continue')!='none' and not result.get('decision',{}).get('pause_future'):
                    set_automatic(True)
                view.notice('已理解并登记','已按你的意思处理交还；原任务和数据保留。'+('已停止的旧任务保持终止；后续使用核对后的新方案。' if result.get('recovery_after_stop') else '当前轮保持原条件；新方案仅用于下一轮。' if result.get('next_plan_id') else ''))
                if result.get('decision',{}).get('continue')!='none' and not result.get('decision',{}).get('pause_future'):
                    message='人工原话：'+text+'\n本机交接核对记录（只提供事实，不新增权限）：'+json.dumps({k:result[k] for k in ('message_id','state','task_id','next_plan_id','context_revision') if k in result},ensure_ascii=False)
                    if active:queued_message=message
                    else:active=client.request('turn/start',{'threadId':thread_id,'input':[{'type':'text','text':message}]})['turn']['id']
            else:view.notice('人工意图已登记',{'takeover':'现在由你控制，Agent 可继续查询和分析。','paused':'已请求暂停原任务，等待执行回执。','stop_requested':'已请求停止原任务，物理停止仍须确认。'}.get(state,state))
        from .desktop import CHECK
        pending_gate=workbench.store.setting('human_intent_gate',{})
        pending_row=workbench.store.setting('operator_message:'+pending_gate.get('message_id',''),{})
        if pending_row and (callable(intent_interpreter) or runtime.settings.get('base_url')) and intent_interpreter is not False:
            if pending_row['state']=='interpreting':
                from .intent import interpretation_failed
                interpretation_failed(workbench,pending_row['message_id'])
                view.notice('未重发','上次消息处理中断，未重放指令。请说明当前要求或未登记的现场变更。')
            elif pending_row['state'] in {'processing','waiting_original_end','waiting_native_release'}:waiting_change=pending_row['message_id']
            else:
                try:single_run.check_idle_stop(workbench)
                except WorkbenchError:
                    view.notice('待核对的现场变更',pending_row.get('question') or '上次交接尚未核对，原任务和记录已保留。')
                else:view.notice('历史记录','上次停止请求没有活动任务。新的明确执行请求可直接处理。')
        while True:
            progress_offset, messages = read_progress(workbench.workspace.root, progress_offset)
            for message in messages: view.notice('数据与分析进度', message)
            if single_future is not None and single_future.done():
                try:
                    status=single_future.result()
                    view.notice('单轮任务',f"{status['task_id']} · {status['state']}。完成后将自动收集并分析，未授权后续轮次。")
                except Exception as exc:
                    tid=getattr(exc,'details',{}).get('task_id')
                    view.notice('单轮任务未继续',str(exc)+(f' 原任务 {tid}' if tid else ''))
                single_future=single_cancel=None
            if time.monotonic()>=next_analysis_check:
                next_analysis_check=time.monotonic()+1
                with workbench.store.transaction() as db:
                    ready=[r[0] for r in db.execute(
                        "SELECT id FROM tasks WHERE json_extract(body,'$.single_run')=1 "
                        "AND json_extract(body,'$.analysis_status') IN ('completed','needs_review','failed') "
                        "AND NOT EXISTS (SELECT 1 FROM settings WHERE key='single_report:'||tasks.id)")]
                for tid in ready:
                    record=workbench.store.setting('auto_analysis:'+tid,{})
                    if record.get('status')=='retry':continue
                    row=workbench.store.get('tasks',tid)
                    if row['analysis_status']=='failed' and not record.get('done'):continue
                    view.notice('单轮分析',local_results(workbench,tid),full_paths=True)
                    workbench.store.set_setting('single_report:'+tid,{'status':row['analysis_status']})
            if terminal.failure: raise WorkbenchError("TERMINAL_FAILED", terminal.failure)
            try:
                while True:
                    event = client.events.get_nowait()
                    method, params = event.get("method"), event.get("params", {})
                    if params.get("threadId", thread_id) != thread_id:
                        continue
                    if "id" in event:
                        if str(event['id']) in approvals: continue
                        request_turn=params.get('turnId')
                        known=cv_request(event)
                        read_only=known and known[0] in {'cv_application_status','cv_capabilities','cv_plan_import','cv_plan_inspect',
                            'cv_experiment_status','cv_artifact_list','cv_artifact_fetch','cv_analysis_run','cv_events_read','cv_plan_propose'}
                        if workbench.store.setting('human_intent_gate',{}) and not read_only:
                            try:client.reply(event['id'],Question(event,workbench).cancel())
                            except (WorkbenchError,OSError):pass
                            continue
                        unattributed_after_handoff=not request_turn and bool(revoked_turn_ids) and not read_only
                        if request_turn in closed_turn_ids|revoked_turn_ids or unattributed_after_handoff:
                            try:client.reply(event['id'],Question(event,workbench).cancel())
                            except (WorkbenchError,OSError):pass
                            if unattributed_after_handoff:view.notice('旧请求未批准','交接后该请求缺少可核对的回合标识；请在当前回合重新提出，已有目标授权仍保留。')
                            continue
                        if automatically_answer(event, workbench):
                            client.reply(event['id'], {'action':'accept','content':{}})
                            continue
                        from .approval_policy import question_authority
                        event['_cv_authority']=question_authority(event,workbench)
                        approvals[str(event["id"])] = event
                        if len(approvals) == 1:
                            current_question = Question(event, workbench)
                            ask(current_question)
                        else:
                            view.notice("待答问题", "还有其他问题等待回答；先处理当前这一项，之后依次询问。")
                    elif method == 'serverRequest/resolved':
                        identity = str(params.get('requestId'))
                        was_current = bool(approvals) and identity == next(iter(approvals))
                        approvals.pop(identity, None)
                        if was_current and approvals:
                            current_question = Question(next(iter(approvals.values())), workbench)
                            ask(current_question)
                    elif method == "client/closed":
                        approvals.clear()
                        view.notice('模型连接中断','对话内核已断开；独立监管仍记录原任务，人工权限保持不变。重新启动Agent可接续原会话，不会重发实验。')
                        raise WorkbenchError("CODEX_CLOSED", params["message"])
                    elif method == "turn/started": active = params["turn"]["id"]
                    elif method == "turn/completed":
                        turn = params["turn"]
                        closed_turn_ids.add(turn['id'])
                        # A request belongs to its originating turn, never to the
                        # next operator message after interruption or reconnect.
                        for identity, request in list(approvals.items()):
                            if request.get('params',{}).get('turnId',turn['id'])==turn['id']:
                                approvals.pop(identity,None)
                        if approvals:
                            current_question=Question(next(iter(approvals.values())),workbench)
                        read_guard.finish(turn["id"])
                        if active == turn['id']: active = None
                        receipt = outbox.finish_turn(turn["id"], workbench, turn.get("status"))
                        if receipt and receipt["handling_status"] == "needs_attention":
                            if turn['id'] in revoked_turn_ids or workbench.store.setting('operator_control',{}).get('controller')=='human' or workbench.store.setting('human_intent_gate',{}):
                                view.notice('人工介入','原回合已保留待处理；人工交接不覆盖此前的自主推进意图，也不会重做实验。')
                                continue
                            if automatic and outbox.pending_retry(workbench):
                                view.notice('回合接续','上个模型回合已结束，后续处理未完成；将在原授权和恢复次数内接续，原实验不会重做。')
                                continue
                            set_automatic(False)
                            label = "自动推进停滞" if turn.get("status") == "completed" else "自动推进中断"
                            view.notice(label, f"任务 {receipt['task_id']} 的后台回合状态={turn.get('status')}，尚未完成后续处理。"
                                        f"执行状态={receipt['task_state']}，分析状态={receipt['analysis_status']}。"
                                        "已暂停自动推进；不会重发事件或重做实验，请查看本回合解释或继续询问。")
                    view.event(event)
                    if active and params.get('turnId', active) == active and read_guard.observe(event, active):
                        try:
                            client.request('turn/interrupt', {'threadId': thread_id, 'turnId': active})
                        except WorkbenchError:
                            view.notice('后台监管', '模型查询回合已结束或中断回执待确认；后台继续跟踪原任务，不重发实验。')
                        else:
                            view.notice('后台监管', '原任务状态或结果尚无变化，已结束模型的重复查询；后台继续跟踪原任务，完成后处理结果，不重发实验。')
            except Empty: pass
            from .polling import reconcile_poll
            if reconcile_future is not None and reconcile_future.done():
                try:
                    reconciled=reconcile_future.result()
                    recovered_turn=reconciled.get('active_turn_id')
                    if recovered_turn and recovered_turn not in closed_turn_ids:active=recovered_turn
                    if reconciled.get('reconciled'):view.notice('会话对账','已从原会话确认回执；沿用原任务和原结果，不重做实验。')
                except (WorkbenchError,OSError) as exc:
                    view.notice('会话待核对','原回合暂时无法核对，继续监管设备；未重投：'+str(exc))
                reconcile_future=None
            if reconcile_future is None and time.monotonic()-last_reconcile>2:
                last_reconcile=time.monotonic()
                if any(row['delivery_state'] in {'sending','uncertain'} for row in outbox.status()):
                    reconcile_future=reconcile_poll(client,thread_id,workbench)
            if intent_future is not None and intent_future.done() and inputs.empty():
                from ..interventions import resolve
                if natural_queue:
                    # Newer human corrections invalidate the older interpretation
                    # before it can release control or wake an execution turn.
                    gate=workbench.store.setting('human_intent_gate',{})
                    natural_queue.clear();intent_future=None
                    if gate=={'message_id':intent_receipt['message_id'],'state':'interpreting'}:
                        begin_natural(intent_text,intent_receipt['message_id'])
                else:
                    try:
                        choice=intent_future.result()
                        recent_operator_text.append(intent_text[-2000:])
                        prior_request,pending_request=pending_request,None
                        if isinstance(choice,natural.Question):
                            natural.claim(workbench,intent_receipt,choice)
                            if prior_request and (prior_request['authority']!=intent_receipt['authority']
                                                  or prior_request['task_id']!=intent_receipt['task_id']):
                                prior_request=None
                            original=(prior_request['text']+'\n' if prior_request else '')+intent_text
                            pending_request={'text':original[-12000:],'question':choice.question,
                                             'authority':intent_receipt['authority'],'task_id':intent_receipt['task_id']}
                            view.notice('需要补充',choice.question)
                        elif isinstance(choice,single_run.Order):
                            expected=natural.claim(workbench,intent_receipt,choice)
                            if (single_future is not None or waiting_change or queued_message
                                    or (reconciliation or {}).get('uncertain')):
                                raise WorkbenchError('BUSY','仍有未核对的原任务或现场状态，未排队执行。')
                            if active or approvals:
                                cancel_pending()
                                if active:client.request('turn/interrupt',{'threadId':thread_id,'turnId':active})
                            single_future,single_cancel=single_run.launch(workbench,choice,expected)
                            view.notice('单轮任务','模型已选择 '+Path(choice.source).name+'，正在核对计划和现场状态。')
                        else:
                            result=resolve(workbench,intent_receipt['message_id'],choice)
                            show_handoff(result,intent_text)
                    except (WorkbenchError,OSError,ValueError,KeyError) as exc:
                        from .intent import interpretation_failed
                        pending_request=None
                        interpretation_failed(workbench,intent_receipt['message_id'])
                        view.notice('未执行',str(exc))
                    intent_future=None
            if waiting_change and intent_future is None and time.monotonic()-last_change_poll>1:
                last_change_poll=time.monotonic()
                from ..interventions import resolve
                try:
                    result=resolve(workbench,waiting_change,{})
                    if result['state'] not in {'waiting_original_end','waiting_native_release'}:show_handoff(result,result['text'])
                except (WorkbenchError,OSError) as exc:view.notice('原任务待核对',str(exc))
            if queued_message is not None and not active and not workbench.store.setting('human_intent_gate',{}):
                active = client.request('turn/start', {'threadId': thread_id, 'input': [{'type': 'text', 'text': queued_message}]})['turn']['id']
                queued_message = None
                view.notice('会话', '已把你的补充交给Agent，原操作未获批准。')
            pending = next(iter(approvals.values()), None)
            if hasattr(terminal, 'authorization'):
                terminal.authorization(pending)
            try:
                line = inputs.get_nowait()
            except Empty: line = None
            if isinstance(line, ApprovalClick):
                line = line.answer(pending)
                if line is None:
                    view.notice('请求已失效', '授权对象已变化，本次点击未生效。')
                    continue
            if line is not None:
                view.user(line)
                try:
                    if desk.handle(line):
                        continue
                except (WorkbenchError, OSError, ValueError) as exc:
                    view.notice('本地工作区', str(exc))
                    continue
                aliases = {'我来接管': '/takeover', '人工接管': '/takeover',
                           '把控制权交还给agent': '/release', '交还控制权': '/release',
                           '交还agent权限': '/release', '交还agent监管': '/release', '恢复agent监管': '/release',
                           '交还权限':'/release','接管但不暂停':'/takeover',
                           '接管并暂停':'/takeover-current','暂停当前实验':'/takeover-current',
                           '停止当前实验':'/stop-current',
                           '检查完成并交还继续当前实验':'/checked-return-current',
                           '中断回答': '/interrupt', '退出聊天': '/quit',
                           '暂停自主实验':'/automation-pause','暂停后续实验':'/automation-pause','停止自主实验':'/automation-pause',
                           '继续自主实验':'/automation-resume',
                           '交还并继续自主实验':'/release-and-continue',
                           '交还权限并继续自主实验':'/release-and-continue',
                           '核对会话':'/reconcile',
                           '开启自动推进': '/auto-events on', '停止自动推进': '/auto-events off'}
                line = '权限状态' if line in (CHECK,'设备检查') else aliases.get(normalized(line), line)
                if line.startswith(('修改目标：','修改目标:','新的目标：','新的目标:')):
                    workbench.operator_automation(True);set_automatic(False)
                    cancel_pending()
                    view.notice('目标修改','已暂停旧目标的后续派发；当前任务保持原记录，接下来按你的新目标更新授权。')
                import re
                location = re.fullmatch(r'显示(文件\d+)的位置', line.strip())
                if location:
                    value = view.references.get(location[1])
                    view.notice('文件位置', value or '没有找到这个文件编号。', full_paths=True)
                    continue
                if line == "/quit":
                    if single_cancel:single_cancel.set()
                    view.notice("系统", "已退出对话；实验执行端的任务状态保持独立。")
                    return {"ok": True, "thread_id": thread_id, "device_stop_requested": False}
                try:
                    from .questions import YES,NO
                    if line.startswith('/') and line.split()[0] in {
                            '/interrupt','/takeover','/takeover-current','/stop','/stop-current','/automation-pause'}:
                        pending_request=None
                        if intent_future:
                            natural.supersede(workbench,intent_receipt)
                            intent_future=None
                            natural_queue.clear()
                    if single_cancel and line in {'/interrupt','/takeover','/stop-current','/automation-pause','/takeover-current'}:
                        single_cancel.set()
                    has_provider=bool(runtime.settings.get('base_url') and runtime.settings.get('model'))
                    use_semantics=(intent_interpreter is not False and (callable(intent_interpreter) or has_provider))
                    local_query=normalized(line) in {'权限状态','协作状态','查看权限状态','监管状态','查看监管状态'}
                    if (line.strip() and not line.startswith('/') and use_semantics and not local_query
                            and not (approvals and normalized(line) in YES|NO)):
                        if single_cancel:single_cancel.set()
                        if intent_future is not None:
                            from ..interventions import receive
                            combined=intent_text+'\n'+line
                            if len(combined)>12000 or not natural.supersede(workbench,intent_receipt):
                                intent_future=None
                                natural_queue.clear()
                                raise WorkbenchError('HUMAN_MESSAGE_CONFLICT','补充信息过长或权限已变化，未使用旧结果。')
                            intent_receipt=receive(workbench,combined)
                            intent_text=combined
                            natural_queue.append(line)
                        else:begin_natural(line)
                        continue
                    if line=='/reconcile':
                        recovery=outbox.reconcile(client,thread_id,workbench)
                        reconciliation=recovery
                        active=recovery.get('active_turn_id') or active
                        view.notice('会话核对','已核对现有回合，未重发实验。' if not recovery['uncertain'] else '仍无唯一回执，保留原任务和记录，未重投。')
                    elif line in {'/automation-pause','/automation-resume'}:
                        paused=line=='/automation-pause'
                        workbench.operator_automation(paused)
                        set_automatic(not paused and workbench.store.setting('operator_control',{}).get('controller')!='human')
                        if paused:
                            cancel_pending()
                            if active:client.request('turn/interrupt',{'threadId':thread_id,'turnId':active})
                        elif automatic:
                            message={'type':'text','text':'人员已明确继续自主实验。核对原任务后，在原目标、材料范围与剩余预算内继续；不重复已有实验。'}
                            if active:client.request('turn/steer',{'threadId':thread_id,'expectedTurnId':active,'input':[message]})
                            else:active=client.request('turn/start',{'threadId':thread_id,'input':[message]})['turn']['id']
                        view.notice('自主实验','已暂停后续自主推进；正在执行的设备动作保持原状态，仍持续监管。' if paused else '已恢复原任务授权内的自主推进；原任务和停止条件保留。')
                    elif normalized(line) in {'监管状态','查看监管状态'}:
                        from ..supervisor import status
                        view.notice('独立监管',json.dumps(status(workbench),ensure_ascii=False))
                    elif normalized(line) in {'协作状态','权限状态','查看权限状态'}:
                        health=workbench.connect()
                        facts=health['collaboration']
                        gui=health.get('gui') or {}
                        native=gui.get('operator_control') or {}
                        if native:
                            owner='停止锁定' if native.get('stop_latched') else '现场人工' if native.get('human_control') else 'Agent' if native.get('human_control') is False else '待核对'
                            view.notice('B 端状态',('已连接' if health.get('connected') else '连接未确认')+
                                '，控制权 '+owner+'，队列'+('暂停' if gui.get('paused') else '执行中' if gui.get('queue_processing') else '有待办' if gui.get('queue_pending') else '空闲')+
                                '，任务 '+str(gui.get('active_task') or '无')+'，启动复位 '+str((gui.get('startup_reset') or {}).get('state') or '暂无回执')+
                                '，会话 '+str(health.get('gui_session_id') or '待核对')[:12]+'。')
                        names={'agent':'Agent具备设备操作权；每次操作仍检查目标范围', 'human':'本机人工持有设备操作权',
                               'site_human':'现场人工仍持有设备操作权','stopped':'现场停止已锁存','unconfirmed':'现场权限暂未确认'}
                        from ..supervisor import status
                        alive=status(workbench).get('supervisor_alive',False)
                        view.notice('人机协作',names[facts['device_authority']]+'；后续自主推进意图：'+('允许' if facts['autonomy_requested'] else '暂停')+'；独立监管心跳：'+('正常' if alive else '未确认，请查看监管状态')+'。')
                    elif line in {'/takeover-current','/stop-current','/checked-return-current'}:
                        workbench.operator_control('human');automatic=False;cancel_pending()
                        if line=='/stop-current':workbench.operator_automation(True)
                        task_id=unique_current_task()
                        action='resume' if line=='/checked-return-current' else 'stop' if line=='/stop-current' else 'pause'
                        result=workbench.control(task_id,action)
                        if line=='/checked-return-current':
                            workbench.operator_control('agent');automatic=automatic_allowed()
                        view.notice('人工设备操作','已向原任务发送'+{'resume':'现场检查后的继续','stop':'停止','pause':'暂停'}[action]+'请求；当前软件状态='+result['state']+'。未创建新实验；全部设备物理停止仍以现场确认为准。')
                        if active:client.request('turn/interrupt',{'threadId':thread_id,'turnId':active})
                    elif line == '/takeover' or line.startswith('/takeover '):
                        workbench.operator_control('human')
                        automatic=False  # Authority changes do not overwrite a separate human progression intent.
                        cancel_pending()
                        view.notice('人工接管', 'Agent新提交、恢复和设备操作已禁止；已发出的设备动作不会自动撤回。')
                        task_id = line[len('/takeover'):].strip()
                        if task_id:
                            status = workbench.control(task_id, 'pause')
                            view.notice('暂停请求', json.dumps(status, ensure_ascii=False))
                        if active:
                            client.request('turn/interrupt', {'threadId': thread_id, 'turnId': active})
                    elif line in {'/release','/release-and-continue'}:
                        workbench.operator_control('agent')
                        if line=='/release-and-continue':
                            workbench.operator_automation(False)
                            set_automatic(True)
                        automatic=automatic_allowed()
                        explanation=('已按你的明确指令允许原授权内后续自主推进；已结束目标保留结束状态。' if line=='/release-and-continue' else '此前暂停/中断意图保留。')
                        view.notice('控制权限', '已交还本机Agent权限；只读监管持续可用，未自动恢复设备或新建任务。'+explanation+'现场接管或停止仍须现场解除。')
                        if line=='/release-and-continue' and automatic:
                            message={'type':'text','text':'人员明确交还本机权限并继续原授权内自主实验。先核对原任务、现场控制和剩余预算；普通人工暂停的设备仍须现场复检，不能重做已有实验或复活已结束目标。'}
                            if active and active not in revoked_turn_ids:client.request('turn/steer',{'threadId':thread_id,'expectedTurnId':active,'input':[message]})
                            elif active:queued_message=message['text']
                            else:active=client.request('turn/start',{'threadId':thread_id,'input':[message]})['turn']['id']
                    elif line == "/interrupt":
                        set_automatic(False)
                        workbench.operator_automation(True)
                        cancel_pending()
                        if active: client.request("turn/interrupt", {"threadId": thread_id, "turnId": active})
                        view.notice("会话", "已请求中断模型并停止自动推进；仪器任务未被隐式停止。")
                    elif line.startswith("/stop "):
                        workbench.operator_control('human')
                        set_automatic(False)
                        cancel_pending()
                        direct_counter += 1
                        item = {"id": f"direct-stop-{direct_counter}", "type": "mcpToolCall", "server": "cv", "tool": "cv_experiment_control",
                                "arguments": {"task_id": line[6:].strip(), "action": "stop"}}
                        view.event({"method": "item/started", "params": {"item": item}})
                        try: body = {"ok": True, "data": workbench.control(line[6:].strip(), "stop")}
                        except WorkbenchError as exc: body = exc.result()
                        except OSError: body = {"ok": False, "code": "TRANSPORT_ERROR", "message": "停止请求连接失败，请查询原任务"}
                        view.event({"method": "item/completed", "params": {"item": {**item, "status": "completed", "result": {"structuredContent": body}}}})
                    elif line.startswith(("/allow ", "/deny ", "/reply ")):
                        action, identity, *payload = line.split(" ", 2)
                        request = approvals.pop(identity)
                        if action == "/reply": answer = json.loads(payload[0])
                        elif request["method"] in {"item/commandExecution/requestApproval", "item/fileChange/requestApproval"}:
                            answer = {"decision": "accept" if action == "/allow" else "decline"}
                        else: raise WorkbenchError("REPLY_REQUIRED", "该请求需要 /reply 编号 JSON，不能用简单批准替代")
                        record_answer(request,answer.get('action') == 'accept')
                        client.reply(request["id"], answer)
                        view.notice("会话", "已发送你的答复。")
                        if approvals:
                            current_question = Question(next(iter(approvals.values())), workbench)
                            ask(current_question)
                    elif line == "/auto-events on":
                        set_automatic(workbench.store.setting('operator_control', {}).get('controller') != 'human')
                        view.notice("会话", "已开启自动事件推进；任务事件可能触发模型调用。")
                    elif line == "/auto-events off":
                        set_automatic(False)
                        view.notice("会话", "已关闭自动事件推进；仍显示实验进度。")
                    elif line.strip() and approvals:
                        previous_values = current_question.values.copy()
                        followup = line.rstrip().endswith(('?', '？')) or line.startswith(('为什么', '先别', '先不要', '等一下', '等等', '改成', '请先解释'))
                        ready, answer = (False, None) if followup else current_question.answer(line)
                        if ready:
                            identity = next(iter(approvals))
                            request=approvals.pop(identity)
                            record_answer(request,answer.get('action') == 'accept')
                            client.reply(request['id'], answer)
                            view.notice('会话', '已回答当前问题。')
                            if approvals:
                                current_question = Question(next(iter(approvals.values())), workbench)
                                ask(current_question)
                        elif current_question.values != previous_values:
                            ask(current_question)
                        else:
                            # Clarification/change of intent is conversation, not
                            # an invalid menu choice. Revoke unexecuted requests
                            # before returning to the model in the SAME thread.
                            for event in list(approvals.values()):
                                client.reply(event['id'], Question(event, workbench).cancel())
                            approvals.clear()
                            set_automatic(False)
                            if active:
                                queued_message = line
                                try: client.request('turn/interrupt', {'threadId': thread_id, 'turnId': active})
                                except WorkbenchError:
                                    view.notice('会话', '等待当前回合结束后处理你的补充；未批准原操作。')
                            else:
                                active = client.request('turn/start', {'threadId': thread_id, 'input': [{'type': 'text', 'text': line}]})['turn']['id']
                            view.notice('会话', '已暂缓未执行的操作，继续按你的新消息对话。')
                    elif line.strip():
                        message = {"type": "text", "text": line}
                        if active:
                            client.request("turn/steer", {"threadId": thread_id, "expectedTurnId": active, "input": [message]})
                            view.notice("会话", "补充意见已发送给当前回合。")
                        else:
                            active = client.request("turn/start", {"threadId": thread_id, "input": [message]})["turn"]["id"]
                            view.notice("会话", "消息已发送，等待Agent响应。")
                except (WorkbenchError, ValueError, KeyError, OSError) as exc:
                    view.notice("错误", str(exc))
            if time.monotonic() - last_sync > 1:
                last_sync = time.monotonic()
                if sync_future is None:
                    sync_future = poll(workbench, status_cursor)
                if not sync_future.done():
                    time.sleep(0.03)
                    continue
                try:
                    completed_sync, sync_future = sync_future, None
                    batch = completed_sync.result()
                    for event in batch["events"]:
                        view.task(event)
                    status_cursor = batch["next_cursor"]
                    workbench.store.set_setting("pi_status_cursor", status_cursor)
                    automatic=automatic_allowed()
                    if automatic and not active and not approvals and single_future is None:
                        event = outbox.pending()
                        if event:
                            view.notice("自动推进", f"将任务 {event['task_id']} 的 {event['state']} 事件交给Agent处理。")
                            snapshot = batch.get('snapshots', {}).get(event['task_id'])
                            if snapshot is None:
                                # An older pending delivery may precede this batch.
                                task = workbench.store.get('tasks', event['task_id'])
                                snapshot = {**task.get('remote', {}), 'task_id': event['task_id'],
                                            'state': task['state'], 'analysis_status': task.get('analysis_status')}
                            active = outbox.deliver(client, thread_id, event, snapshot)["turn"]["id"]
                        else:
                            retry=outbox.pending_retry(workbench)
                            if retry:
                                view.notice('回合接续','继续处理原任务的已确认未完成回合；不重新执行实验。')
                                active=outbox.retry(client,thread_id,workbench,retry['event_id'])['turn']['id']
                    last_sync_error = None
                except (WorkbenchError, OSError) as exc:
                    # Keep operator intent through a transient transport loss.
                    # Ambiguous model delivery still needs reconciliation.
                    # The outbox itself quarantines ambiguous delivery. Keep the
                    # operator's intent through read/reply failures, so a later
                    # positive reconciliation can safely continue it.
                    if str(exc) != last_sync_error:
                        view.notice("后台监管", "本次同步未完成，将继续检查原任务；不重发实验：" + str(exc))
                        last_sync_error = str(exc)
            time.sleep(0.03)
