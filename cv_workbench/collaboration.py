"""Persisted authority snapshots: a handoff invalidates old mutation requests even after return."""
import json
from .errors import WorkbenchError
from .storage import digest

def read(db,campaign=None):
    def setting(key):
        row=db.execute('SELECT body FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else {}
    control=setting('operator_control')
    token={'controller':control.get('controller','agent'),'control_change_id':control.get('change_id')}
    token['context_revision']=setting('physical_context').get('revision')
    if campaign is not None:
        token.update(campaign=campaign,campaign_revision=digest(setting('campaign:'+campaign)),
                     authorization_id=setting('authorization:'+campaign).get('authorization_id'))
    return token

def snapshot(workbench,campaign=None):
    with workbench.store.transaction() as db:return read(db,campaign)

def capture(workbench,campaign=None):
    if workbench.actor!='agent':return None
    token=snapshot(workbench,campaign)
    require_reconciled(workbench)
    if token['controller']=='human':raise WorkbenchError('OPERATOR_HAS_CONTROL','人工已接管；只读、分析和交谈仍可继续')
    return token

def require_current(workbench,token):
    if token is None:return
    require_reconciled(workbench)
    current=snapshot(workbench,token.get('campaign'))
    if current['controller']=='human':raise WorkbenchError('OPERATOR_HAS_CONTROL','人工已接管，旧设备请求不再派发')
    if current!=token:
        raise WorkbenchError('AUTHORITY_CHANGED','请求期间发生权限交接、暂停或目标授权变化；旧请求已失效，请核对原任务后重新决定')

def require_reconciled(workbench):
    if workbench.store.setting('human_intent_gate',{}):
        raise WorkbenchError('HUMAN_CHANGE_UNRESOLVED','人工消息或现场变更尚未核对；可交谈和分析历史数据，不能派发新设备动作')

def describe(context,health):
    local=context['operator_control'].get('controller','agent')
    native=health.get('gui',{}).get('operator_control') or {}
    if not health.get('connected'):authority='unconfirmed'
    elif native.get('stop_latched'):authority='stopped'
    elif local=='human':authority='human'
    elif native.get('human_control'):authority='site_human'
    elif (all(type(native.get(key)) is bool for key in ('human_control','stop_latched'))
          or health.get('backend')=='simulated'):authority='agent'
    else:authority='unconfirmed'
    return {'schema':'cv-collaboration/1','local_controller':local,'device_authority':authority,
        'autonomy_requested':context['automation_requested'],'native_control_observed':bool(native),
        'monitoring_independent':True,'hardware_resumed':False,'new_experiment_authorized':False}
