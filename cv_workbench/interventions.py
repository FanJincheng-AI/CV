"""Trusted human message receipts and context changes; no model-visible permission-grant tool."""
from copy import deepcopy
import json
from uuid import uuid4
from .errors import WorkbenchError
from .storage import digest,encoded,load,save,atomic_bytes
from .contracts import TERMINAL

def setting(db,key,default=None):
    row=db.execute('SELECT body FROM settings WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default

def put(db,key,value):db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,encoded(value).decode()))

def invalidate_files(workbench,task_id,message_id):
    directory=workbench.workspace.root/'tasks'/task_id
    marker={'task_id':task_id,'analysis_status':'invalidated','invalidated_by_intervention':message_id,
            'reason':'人工报告本轮测量期间现场已变更，历史数据不能用于新样品或新条件'}
    save(directory/'context-invalidated.json',marker)
    summary=directory/'analysis-summary.json'
    if summary.is_file():
        backup=directory/'analysis-summary-before-intervention.json'
        if not backup.exists():atomic_bytes(backup,summary.read_bytes())
        try:
            prior=load(summary)
        except WorkbenchError as exc:
            if exc.code!='INVALID_JSON':raise
            prior=None
        # The original bytes are archived above. A damaged view must not
        # prevent the incident from being recorded or a stop being requested.
        if not isinstance(prior,dict):prior={'previous_summary_unreadable':True}
        save(summary,{**prior,**marker})
    index=directory/'result-index.html'
    if index.is_file():
        text=index.read_text(encoding='utf-8')
        if 'data-context-invalidated' not in text:
            banner='<p data-context-invalidated="true" style="color:#a00;font-weight:bold">本轮测量中途现场已变更：以下数据仅保留历史审计，不能用于新样品或新条件。</p>'
            atomic_bytes(index,(text.replace('</style>','</style>'+banner,1) if '</style>' in text else banner+text).encode('utf-8'))
    from .reporting import refresh
    refresh(workbench, workbench.store.get('tasks', task_id)['campaign'])

def context(workbench):
    with workbench.store.transaction() as db:
        tasks=[json.loads(r[0]) for r in db.execute('SELECT body FROM tasks ORDER BY rowid')]
        active=[t for t in tasks if t['state'] not in TERMINAL]
        task=active[0] if len(active)==1 else tasks[-1] if not active and tasks else None
        gate=setting(db,'human_intent_gate',{})
        pending=setting(db,'operator_message:'+gate.get('message_id',''),{})
        if pending.get('prior_gate'):
            pending=setting(db,'operator_message:'+pending['prior_gate'].get('message_id',''),{}) or pending
        grant=setting(db,'authorization:'+task['campaign'],{}) if task else {}
        return {'task_id':task.get('task_id') if task else None,'campaign':task.get('campaign') if task else None,
            'task_state':task.get('state') if task else None,'active_task_count':len(active),
            'batch':task['request']['batch'] if task else None,'goal':grant.get('autonomy'),
            'physical_context':setting(db,'physical_context',{}),
            'pending_change':{k:pending[k] for k in ('message_id','text','decision','question','state') if k in pending}}

def receive(workbench,text,message_id=None):
    if workbench.actor!='operator':raise WorkbenchError('OPERATOR_ONLY','只有真实人工输入可以登记交接意图')
    if not isinstance(text,str) or not text.strip() or len(text)>12000:raise WorkbenchError('INVALID_HUMAN_MESSAGE','人工消息为空或过长')
    supplied_id=message_id is not None
    message_id=message_id or uuid4().hex;facts=context(workbench)
    from .collaboration import snapshot
    authority=snapshot(workbench,facts['campaign'])
    with workbench.store.transaction() as db:
        if not supplied_id:
            gate=setting(db,'human_intent_gate',{})
            pending=setting(db,'operator_message:'+gate.get('message_id',''),{})
            if pending.get('text')==text:return pending
            if not gate:
                current_context=setting(db,'physical_context',{});control=setting(db,'operator_control',{})
                recent=db.execute("SELECT body FROM settings WHERE key LIKE 'operator_message:%' ORDER BY rowid DESC LIMIT 30").fetchall()
                for item in recent:
                    old=json.loads(item[0])
                    if (old.get('text')==text and old.get('state')=='ready' and old.get('change_context')
                        and old.get('context_revision')==current_context.get('revision')
                        and old.get('completed_control_change_id')==control.get('change_id')):
                        return old
        prior=setting(db,'operator_message:'+message_id)
        if prior:
            if prior['text']!=text:raise WorkbenchError('HUMAN_MESSAGE_CONFLICT','同一消息编号不能替换内容')
            return prior
        row={'message_id':message_id,'text':text,'state':'interpreting','task_id':facts['task_id'],
             'campaign':facts['campaign'],'active_task_count':facts['active_task_count'],'authority':authority,
             'prior_gate':setting(db,'human_intent_gate',{})}
        put(db,'operator_message:'+message_id,row)
        put(db,'human_intent_gate',{'message_id':message_id,'state':'interpreting'})
    return row

def _save(workbench,row,state,**values):
    row.update(state=state,**values)
    with workbench.store.transaction() as db:
        put(db,'operator_message:'+row['message_id'],row)
        put(db,'latest_human_intervention',{k:row[k] for k in ('message_id','state','next_plan_id','context_revision','task_id','question') if k in row})
        gate=setting(db,'human_intent_gate',{})
        if gate.get('message_id')==row['message_id']:
            put(db,'human_intent_gate',{} if state in {'ready','observe','takeover','paused','stop_requested'} else {'message_id':row['message_id'],'state':state})
    return row

def resolve(workbench,message_id,decision):
    if workbench.actor!='operator':raise WorkbenchError('OPERATOR_ONLY','模型不能自行登记人工交还或物理变更')
    row=workbench.store.setting('operator_message:'+message_id)
    if not row:raise WorkbenchError('HUMAN_MESSAGE_MISSING','没有对应的真实人工消息')
    if row['state'] in {'ready','observe','takeover','paused','stop_requested'}:return row
    gate=workbench.store.setting('human_intent_gate',{})
    if gate.get('message_id')!=message_id:raise WorkbenchError('HUMAN_MESSAGE_SUPERSEDED','已有更新的人工消息，旧语义结果不执行')
    if 'decision' not in row:
        from .pi.intent import validate
        decision=validate(decision,row['text'])
        from .collaboration import snapshot
        if snapshot(workbench,row['campaign'])!=row['authority']:
            return _save(workbench,row,'needs_clarification',question='理解消息期间权限或目标发生变化，请核对当前任务后再决定。')
        row['decision']=decision
        _save(workbench,row,'processing')
    else:decision=row['decision']
    if row.get('working_authority'):
        from .collaboration import snapshot
        if snapshot(workbench,row['campaign'])!=row['working_authority']:
            return _save(workbench,row,'needs_clarification',question='核对期间出现新的人工权限或授权决定，旧交还不再自动执行。')
    kind=decision['intent']
    if kind in {'observe','none'}:
        _save(workbench,row,'observe')
        if row.get('prior_gate'):
            workbench.store.set_setting('human_intent_gate',row['prior_gate'])
        return row
    if kind=='clarify':return _save(workbench,row,'needs_clarification',question=decision['question'] or '请明确这次是接管、修改，还是交还，以及影响当前轮还是下一轮。')
    if kind in {'takeover','pause','stop'}:
        workbench.operator_control('human')
        if kind in {'pause','stop'}:
            if row['active_task_count']!=1:return _save(workbench,row,'needs_clarification',question='请明确要操作哪一个当前任务；已保留人工控制权。')
            workbench.control(row['task_id'],'pause' if kind=='pause' else 'stop')
        return _save(workbench,row,{'takeover':'takeover','pause':'paused','stop':'stop_requested'}[kind])
    prior_id=row.get('prior_gate',{}).get('message_id')
    prior=workbench.store.setting('operator_message:'+prior_id,{}) if prior_id else {}
    if kind=='return' and not decision['changes'] and prior.get('change_context'):
        decision={**prior['decision'],**{k:decision[k] for k in ('return_to_agent','continue','evidence')},'pause_future':decision.get('pause_future',False),'checked':decision.get('checked',False),'intent':'change'}
        decision['retain_goal']=prior['decision']['retain_goal'] or row['decision']['retain_goal']
        row.update(decision=decision,**{k:deepcopy(prior[k]) for k in ('change_context','next_batch','affects_current','previous_authorization','questions')})
        if decision['retain_goal']:row['questions']=[q for q in row['questions'] if q!='是否沿用原目标和原预算？']
        kind='change';_save(workbench,row,'processing')
    if kind=='return' and not decision['changes'] and row.get('task_id'):
        recovery_status=workbench.task_status(row['task_id'])
        if recovery_status['state'] in {'stopped','cancelled','failed'} and decision['continue']!='none':
            workbench.operator_control('human')
            if decision['continue']=='current':
                return _save(workbench,row,'needs_clarification',error_code='STOPPED_TASK_NOT_RESUMABLE',
                    question='已停止的旧任务不能继续。可在现场核对、解除停止后明确继续后续新任务，沿用原目标和剩余预算。')
            if not decision.get('checked') or not decision.get('retain_goal'):
                return _save(workbench,row,'needs_clarification',error_code='RECOVERY_REQUIRES_OPERATOR',
                    question='请确认现场检查完成，且继续的是原目标下的后续新任务；不会恢复旧任务或重置预算。')
            row['recovery_after_stop']=True
            decision={**decision,'intent':'change'};row['decision']=decision;kind='change'
            # This trusted human return may revise a plan after stop, never resume
            # the stopped job or invent a physical hot change.
            _save(workbench,row,'processing')
    if kind=='return' and not decision['changes']:
        if prior and not (decision.get('no_change') and not prior.get('change_context')):
            return _save(workbench,row,'needs_clarification',question='之前的现场变更尚未核对：'+prior.get('question','请补充实际改动和是否沿用原目标。'))
        # Validate the whole return before releasing control or changing a pause.
        future=decision['continue'] in {'future','both'}
        if not decision['return_to_agent'] or (future and decision.get('pause_future')):
            return _save(workbench,row,'needs_clarification',question='请确认是否交还控制权，以及后续轮次是否仍需暂停。')
        if future and not row.get('campaign'):
            return _save(workbench,row,'needs_clarification',question='请明确要继续的实验目标。')
        if decision['continue'] in {'current','both'}:
            if row['active_task_count']!=1:return _save(workbench,row,'needs_clarification',question='请明确要继续的原任务。')
            status=workbench.task_status(row['task_id'])
            if status.get('stale') or status['state'] in TERMINAL or status['state'] in {'unknown','stop_requested','submission_pending'}:
                return _save(workbench,row,'needs_clarification',question='原任务不能确认可继续，请核对任务状态。')
            if status['state']=='awaiting_operator':
                if not decision.get('checked'):return _save(workbench,row,'needs_clarification',question='原任务是人工暂停，请说明现场检查是否完成。')
                workbench.control(row['task_id'],'resume',expected_version=status['state_version'])
        # A task-specific return never reopens independently suspended campaigns.
        if row.get('campaign') and (future or decision.get('pause_future')):
            if not workbench.store.setting('campaign:'+row['campaign'],{}).get('finished'):
                workbench.pause_automation(row['campaign'],not future)
                if future:workbench.store.set_setting('pi_auto_events_enabled',True)
        workbench.operator_control('agent')
        return _save(workbench,row,'ready')
    if not decision['changes'] and not row.get('recovery_after_stop'):return _save(workbench,row,'needs_clarification',question='请说明实际修改了什么，以及影响当前轮还是下一轮。')
    workbench.operator_control('human')
    if row.get('change_context') and not row.get('working_authority'):
        from .collaboration import snapshot
        row['working_authority']=snapshot(workbench,row['campaign']);_save(workbench,row,'processing')
    if not row.get('task_id') or row.get('active_task_count',0)>1:
        return _save(workbench,row,'needs_clarification',question='请明确变更对应的实验任务。')
    task=workbench.store.get('tasks',row['task_id']);status=workbench.task_status(task['task_id'])
    reported_hot=any(c.get('applied') is True and c.get('target')!='next' for c in decision['changes'])
    if (status.get('stale') or status['state']=='unknown') and not reported_hot:return _save(workbench,row,'waiting_original_end',question='原任务执行状态尚未确认，先核对原任务，不能新开一轮。')
    # The original CV snapshots parameters at measurement start. A proposed hot
    # edit is not an implemented operation, and ambiguity is not physical evidence.
    if not reported_hot and any(c.get('target')!='next' and c.get('applied') is not True for c in decision['changes']):
        return _save(workbench,row,'needs_clarification',error_code='HOT_CHANGE_NOT_SUPPORTED',
            question='原版不支持修改正在采集的扫描或测量中换样。是否仅调整尚未开始的下一轮？当前任务未被修改或重开。')
    if prior.get('error_code')=='UNSUPPORTED_HOT_CHANGE' and not row.get('change_context'):
        if status['state'] not in TERMINAL or not decision.get('checked'):
            return _save(workbench,row,'needs_clarification',error_code='UNSUPPORTED_HOT_CHANGE',
                question='此前实际热修改属于异常；先确认旧任务结束、现场已核对，并明确下一轮方案，不能续接旧测量。')
    if 'change_context' not in row:
        batch=deepcopy(task['request']['batch'])
        physical=deepcopy(workbench.store.setting('physical_context',{}))
        physical.update(revision=uuid4().hex,source='operator_report',observed=False)
        physical.setdefault('samples',{})
        # Clarification can fill a previously reported change without inventing another specimen.
        if prior.get('change_context'):
            physical=deepcopy(prior['change_context']);batch=deepcopy(prior['next_batch'])
        questions=[];affects_current=any(c.get('applied') is True and c.get('target')!='next' for c in decision['changes'])
        for change in decision['changes']:
            if reported_hot and not change.get('applied'):
                # A proposed edit in the same message is not a physical fact.
                continue
            position=change['position']
            if position not in batch['空瓶字典']:questions.append('请明确变更的样品位置。');continue
            target=change.get('target')
            if target not in {'current','next'}:questions.append('修改影响当前轮还是下一轮？')
            affects_current|=change.get('applied') is True and target!='next'
            if change['kind']=='parameter':
                name=change['name']
                if name not in batch['分析仪参数'].get(position,{}):questions.append('当前接口不能确认这个参数的路径。');continue
                if change['value'] is None:questions.append('请说明参数修改后的实际数值。');continue
                batch['分析仪参数'][position][name]=change['value']
            else:
                physical['samples'][position]=change.get('sample_id') or '待确认样品'
                if not change.get('sample_id'):questions.append('新样品的编号是什么？')
                if change.get('same_material') is not True:questions.append('新样品是否属于原授权的同一种材料？')
        row.update(change_context=physical,next_batch=batch,affects_current=affects_current,
                   previous_authorization=workbench.store.setting('authorization:'+task['campaign'],{}))
        if not decision['retain_goal']:questions.append('是否沿用原目标和原预算？')
        row['questions']=questions
        with workbench.store.transaction() as db:
            put(db,'physical_context',physical)
            if affects_current:
                current=json.loads(db.execute('SELECT body FROM tasks WHERE id=?',(task['task_id'],)).fetchone()[0])
                current.update(invalidated_by_intervention=message_id,data_context_status='manual_change_during_measurement',analysis_status='invalidated')
                db.execute('UPDATE tasks SET body=? WHERE id=?',(encoded(current).decode(),task['task_id']))
        if affects_current:invalidate_files(workbench,task['task_id'],message_id)
        from .collaboration import snapshot
        row['working_authority']=snapshot(workbench,row['campaign'])
        _save(workbench,row,'processing')
    if row['affects_current'] and status['state'] not in TERMINAL and status['state']!='stop_requested' and not status.get('pending_control'):
        if row.get('stop_attempts',0)>=3:return _save(workbench,row,'needs_clarification',question='原任务停止回执反复未确认，需要现场核对；未启动新任务。')
        row['stop_attempts']=row.get('stop_attempts',0)+1;_save(workbench,row,'processing')
        try:workbench.control(task['task_id'],'stop')
        except (WorkbenchError,OSError):return _save(workbench,row,'waiting_original_end',question='停止请求回执待核对，沿用原任务，不发起新测量。')
    if row['affects_current']:
        return _save(workbench,row,'needs_clarification',error_code='UNSUPPORTED_HOT_CHANGE',
            question='已报告当前采集条件实际改变，旧数据已隔离并请求停止；这不是原版支持的热修改。现场核对并解除停止后，请明确仅用于下一轮的方案；不会自动重测或恢复旧任务。')
    if row['questions']:return _save(workbench,row,'needs_clarification',question='；'.join(dict.fromkeys(row['questions'])))
    if decision.get('pause_future') and decision['continue'] in {'future','both'}:
        return _save(workbench,row,'needs_clarification',question='后续轮次同时收到暂停和继续要求，请确认是否继续。')
    status=workbench.task_status(task['task_id'])
    if status.get('stale') or (row['affects_current'] and status['state'] not in TERMINAL):
        return _save(workbench,row,'waiting_original_end',question='等待原任务结束回执；保留原任务，不重复执行。')
    if not decision['return_to_agent']:return _save(workbench,row,'awaiting_return',question='变更已登记，人工仍持有权限。')
    health=workbench.connect();native=health.get('gui',{}).get('operator_control') or {}
    if (not health.get('connected') or native.get('human_control') or native.get('stop_latched')
            or health.get('backend')!='simulated' and not all(type(native.get(k)) is bool for k in ('human_control','stop_latched'))):
        return _save(workbench,row,'waiting_native_release',question='现场权限或停止状态尚未放行；后续方案已保留，只读等待核对，不开始新实验。')
    try:
        grant=row['previous_authorization'];current=workbench.store.setting('authorization:'+task['campaign'],{})
        if current.get('authorization_id')!=grant.get('authorization_id') and current.get('context_revision')==row['change_context']['revision']:
            grant=current
        elif current.get('authorization_id')!=grant.get('authorization_id'):
            raise WorkbenchError('AUTHORIZATION_CHANGED','核对期间授权已变化，需要按最新范围核对')
        if workbench.store.setting('campaign:'+task['campaign'],{}).get('finished'):
            raise WorkbenchError('CAMPAIGN_COMPLETED','原目标已经结束，请明确新目标')
        if not grant.get('autonomy'):raise WorkbenchError('SCOPE_REVISION_REQUIRED','原固定步骤授权需要按新现场情况重新明确范围')
        from .autonomy import check_plan,check_budget
        check_plan(row['next_batch'],grant['autonomy'])
        with workbench.store.transaction() as db:
            count=sum(json.loads(r[0])['campaign']==task['campaign'] for r in db.execute('SELECT body FROM tasks'))
        check_budget(grant,count)
        workbench.physical_check(row['next_batch'])
    except WorkbenchError as exc:return _save(workbench,row,'needs_clarification',question=str(exc),error_code=exc.code)
    revision=row['change_context']['revision']
    # SQLite stores canonical JSON with sorted keys. A parameter edit must not
    # silently reorder the operator's original sample queue.
    batch = row['next_batch']
    positions = batch['空瓶字典']
    order = task['request'].get('sample_order', list(positions))
    batch['空瓶字典'] = {key: positions[key] for key in order}
    raw = json.dumps(batch, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf8')
    from .validation import verify_changes
    next_plan=workbench._store_plan(batch,raw,'agent',{
        'verified_changes':verify_changes(task['request']['batch'],batch,None),
        'parent_task_id':task['task_id'],'parent_analysis_id':None if row['affects_current'] else task.get('analysis_id'),
        'reason':'人工消息登记的变更；重新核对后续接','intervention_id':message_id})
    receipt={**grant,'authorization_id':uuid4().hex,'context_revision':revision,'previous_authorization_id':grant['authorization_id'],
             'human_message_id':message_id}
    with workbench.store.transaction() as db:
        from .collaboration import read as authority_read
        if authority_read(db,row['campaign'])!=row['working_authority'] or setting(db,'human_intent_gate',{}).get('message_id')!=message_id:
            raise WorkbenchError('AUTHORITY_CHANGED','交还前出现更新的人工决定，旧交还不执行')
        if setting(db,'authorization:'+task['campaign'],{}).get('authorization_id')!=grant['authorization_id']:
            raise WorkbenchError('AUTHORIZATION_CHANGED','确认范围期间授权已变化，未交还')
        put(db,'authorization_history:'+grant['authorization_id'],grant)
        put(db,'authorization:'+task['campaign'],receipt)
        physical=row['change_context'];physical.update(required_next_plan_id=next_plan['plan_id'],first_task_id=None,
            successor_only=decision['continue']=='current')
        put(db,'physical_context',physical)
        policy=setting(db,'campaign:'+task['campaign'],{})
        if policy.get('finished'):raise WorkbenchError('CAMPAIGN_COMPLETED','目标已经结束，不能因交还重开')
        policy.update(paused=decision['continue'] in {'none','current'} or decision.get('pause_future',False),
                      paused_by='operator',change_id=uuid4().hex)
        put(db,'campaign:'+task['campaign'],policy)
        control={'controller':'agent','change_id':uuid4().hex}
        put(db,'operator_control',control)
        import time
        history=setting(db,'control_history',[])
        history.append({**control,'previous_controller':'human','source':'trusted_operator','human_message_id':message_id,'unix':time.time()})
        put(db,'control_history',history[-200:])
        if decision['continue']!='none' and not decision.get('pause_future'):put(db,'pi_auto_events_enabled',True)
        row.update(state='ready',next_plan_id=next_plan['plan_id'],context_revision=revision,authorization_id=receipt['authorization_id'],
                   completed_control_change_id=control['change_id'],question=None)
        put(db,'operator_message:'+message_id,row);put(db,'human_intent_gate',{})
        put(db,'latest_human_intervention',{k:row[k] for k in ('message_id','state','next_plan_id','context_revision','task_id')})
    return row
