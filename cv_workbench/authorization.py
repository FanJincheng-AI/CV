"""Operator-owned campaign grants, shared by terminal policy and business enforcement."""
import json
from uuid import uuid4

from .errors import WorkbenchError
from .storage import encoded

MISSING=object()


def equivalent(left,right):
    if isinstance(left,dict) and isinstance(right,dict):
        return left.keys()==right.keys() and all(equivalent(left[k],right[k]) for k in left)
    if isinstance(left,list) and isinstance(right,list):
        return len(left)==len(right) and all(equivalent(a,b) for a,b in zip(left,right))
    return left==right and isinstance(left,bool)==isinstance(right,bool)

def differences(before, after, path=()):
    if isinstance(before, dict) and isinstance(after, dict):
        result=[]
        for key in before.keys() | after.keys():
            if key not in before or key not in after: result.append((path+(key,), after.get(key,MISSING)))
            else: result.extend(differences(before[key],after[key],path+(key,)))
        return result
    equal=equivalent(before,after)
    return [] if equal else [(path,after)]


def grant(workbench, campaign, initial_plan_id, max_rounds, allowed_changes=None, full_redesign=False, autonomy=None):
    import re
    if not isinstance(campaign,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',campaign):raise WorkbenchError('INVALID_CAMPAIGN','实验内部编号须为1～80位英文字母、数字、下划线或短横线；请由Agent生成有效编号。')
    if not ((autonomy is not None and max_rounds is None) or type(max_rounds)==int and 1<=max_rounds and (autonomy is not None or max_rounds<=100)):
        raise WorkbenchError('INVALID_AUTHORIZATION','请明确本次总轮数，或在目标自主模式中明确时间预算')
    if type(full_redesign)!=bool:raise WorkbenchError('INVALID_AUTHORIZATION','方案改写权限无效')
    allowed_changes=[] if allowed_changes is None else allowed_changes
    if not isinstance(allowed_changes,list) or any(not isinstance(row,dict) or set(row)!={'path','value'} or not isinstance(row['path'],list) or not row['path'] or not all(isinstance(k,str) for k in row['path']) for row in allowed_changes):
        raise WorkbenchError('INVALID_AUTHORIZATION','请逐项明确允许改变的参数路径和值')
    fields=dict(campaign=campaign,initial_plan_id=initial_plan_id,max_rounds=max_rounds,allowed_changes=allowed_changes,full_redesign=full_redesign)
    plan=workbench.store.get('plans',initial_plan_id)
    if plan['source']!='operator':raise WorkbenchError('INVALID_AUTHORIZATION','任务授权须绑定人工输入的首轮方案')
    if autonomy is not None:
        from .autonomy import normalize
        if allowed_changes or full_redesign:raise WorkbenchError('INVALID_AUTHORIZATION','目标自主模式直接定义资源和范围，无需同时枚举固定值或开启无限重设计')
        fields['autonomy']=normalize(autonomy,plan['batch'],max_rounds)
    with workbench.store.transaction() as db:
        context_row=db.execute("SELECT body FROM settings WHERE key='physical_context'").fetchone()
        revision=json.loads(context_row[0]).get('revision') if context_row else None
        prior=db.execute('SELECT body FROM settings WHERE key=?',('authorization:'+campaign,)).fetchone()
        if prior and json.loads(prior[0]).get('context_revision')==revision and ('autonomy' in json.loads(prior[0]))==('autonomy' in fields) and all(equivalent(json.loads(prior[0]).get(k),v) for k,v in fields.items()):
            return json.loads(prior[0])
        if workbench.actor!='operator':
            if not prior or json.loads(prior[0]).get('context_revision')!=revision or ('autonomy' in json.loads(prior[0]))!=('autonomy' in fields) or any(not equivalent(json.loads(prior[0]).get(k),v) for k,v in fields.items()):
                raise WorkbenchError('CAMPAIGN_AUTHORIZATION_REQUIRED','请先由实验人员确认本次总轮数及允许的方案变化')
            return json.loads(prior[0])
        rows=[json.loads(r[0]) for r in db.execute('SELECT body FROM tasks')]
        same=[r for r in rows if r['campaign']==campaign]
        if same and (same[0]['plan_id']!=initial_plan_id or max_rounds is not None and len(same)>max_rounds):
            raise WorkbenchError('AUTHORIZATION_CONFLICT','本次授权与已有任务记录不一致；不会重置已消耗的轮数')
        record={**fields,'authorization_id':uuid4().hex,'schema':'cv-campaign-authorization/1','context_revision':revision}
        if prior:
            previous=json.loads(prior[0])
            db.execute('INSERT OR IGNORE INTO settings VALUES (?,?)',('authorization_history:'+previous['authorization_id'],prior[0]))
        if autonomy is not None:
            import time
            record['schema']='cv-campaign-authorization/2';record['granted_unix']=time.time()
            if 'max_duration_seconds' in fields['autonomy']:record['deadline_unix']=record['granted_unix']+fields['autonomy']['max_duration_seconds']
        db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('authorization:'+campaign,encoded(record).decode()))
    return record


def enforce(workbench, db, plan, campaign, same):
    if workbench.actor!='agent':return
    row=db.execute('SELECT body FROM settings WHERE key=?',('authorization:'+campaign,)).fetchone()
    if not row:
        if workbench.workspace.policy.get('require_campaign_authorization',True):
            raise WorkbenchError('CAMPAIGN_AUTHORIZATION_REQUIRED','本次任务尚未授权；先说明总轮数及方案变化范围')
        return
    scope=json.loads(row[0])
    context_row=db.execute("SELECT body FROM settings WHERE key='physical_context'").fetchone()
    context=json.loads(context_row[0]) if context_row else {}
    if scope.get('context_revision')!=context.get('revision'):
        raise WorkbenchError('AUTHORIZATION_CONTEXT_STALE','原授权尚未绑定变更后的现场，先核对交接')
    from .autonomy import check_budget,check_plan
    check_budget(scope,len(same))
    initial=json.loads(db.execute('SELECT body FROM plans WHERE id=?',(scope['initial_plan_id'],)).fetchone()[0])
    if not same and plan['plan_id']!=scope['initial_plan_id']:
        raise WorkbenchError('CAMPAIGN_PLAN_OUTSIDE_SCOPE','首轮方案不是实验人员授权的原方案')
    if same:
        if not plan.get('parent_task_id') or plan['parent_task_id'] not in {r['task_id'] for r in same}:
            raise WorkbenchError('CAMPAIGN_PLAN_OUTSIDE_SCOPE','后续轮次须关联本次已执行的父任务，不能重新提交一份人工方案绕过范围')
        if scope.get('autonomy'):
            check_plan(plan['batch'],scope['autonomy'])
        elif not scope['full_redesign']:
            if initial.get('sample_order')!=plan.get('sample_order') and not any(r['path']==['sample_order'] and equivalent(r['value'],plan.get('sample_order')) for r in scope['allowed_changes']):
                raise WorkbenchError('CAMPAIGN_PLAN_OUTSIDE_SCOPE','样品顺序变化超出授权，需要重新确认')
            for path,value in differences(initial['batch'],plan['batch']):
                if not any(tuple(r['path'])==path and equivalent(r['value'],value) for r in scope['allowed_changes']):
                    raise WorkbenchError('CAMPAIGN_PLAN_OUTSIDE_SCOPE','方案变化超出授权，需要重新确认',path=list(path))
    return scope['authorization_id']
