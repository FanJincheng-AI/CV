"""Only known CV requests get automatic protocol approval; shell/files never do."""
import re
from ..tools import TOOLS
from ..errors import WorkbenchError


AUTOMATIC={'cv_application_status','cv_capabilities','cv_plan_import','cv_plan_inspect',
           'cv_experiment_status','cv_artifact_list','cv_artifact_fetch','cv_analysis_run','cv_events_read',
           'cv_plan_propose','cv_experiment_start'}


def cv_request(event):
    params=event.get('params',{});meta=params.get('_meta') or {}
    if event.get('method')!='mcpServer/elicitation/request' or params.get('serverName')!='cv' or meta.get('codex_approval_kind')!='mcp_tool_call':return None
    match=re.search(r'tool [\"\'](cv_\w+)',params.get('message',''))
    name=meta.get('tool_name') or (match.group(1) if match else None)
    args=meta.get('tool_params')
    if name not in TOOLS or not isinstance(args,dict):return None
    from jsonschema import Draft202012Validator
    if next(Draft202012Validator(TOOLS[name]['inputSchema']).iter_errors(args),None):return None
    return name,args


def automatic(event, workbench):
    request=cv_request(event)
    if not request:return False
    name,args=request
    if name=='cv_campaign_authorize':
        from ..service import Workbench
        try:
            Workbench(workbench.workspace, machine=workbench.machine, actor='agent').authorize_campaign(**args)
            return True
        except WorkbenchError:
            return False
    if name in AUTOMATIC:
        # start/propose are not blanket authorized here: their business entry
        # checks the persisted operator grant, budget and current human latch.
        return True
    if name=='cv_application_connect':return not workbench.store.setting('operator_control',{}).get('controller')=='human'
    if name=='cv_experiment_control' and args['action'] in {'pause','cancel','stop'}:return True
    if name=='cv_experiment_control' and args['action']=='resume':
        try:
            workbench.guard_agent()
            if workbench.store.setting('operator_control',{}).get('controller')=='human':return False
            from ..autonomy import recovery_scope
            recovery_scope(workbench,workbench.store.get('tasks',args['task_id']),workbench.task_status(args['task_id']))
            return True
        except WorkbenchError:return False
    if name=='cv_device_invoke' and args['operation']=='device.probe':return True
    if name=='cv_device_invoke' and args['operation']=='startup.reset':
        return (not args.get('arguments') and workbench.workspace.policy.get('allow_startup_reset',True)
                and workbench.store.setting('operator_control',{}).get('controller')!='human')
    if name=='cv_campaign_pause' and args['paused']:return True
    if name=='cv_campaign_pause' and not args['paused']:
        prior=workbench.store.setting('campaign:'+args['campaign'],{})
        return prior.get('paused_by')=='agent' and bool(workbench.store.setting('authorization:'+args['campaign'],{}).get('autonomy'))
    return False


def question_authority(event,workbench):
    from ..collaboration import snapshot
    request=cv_request(event);campaign=None
    if request:
        campaign=request[1].get('campaign')
        if request[0]=='cv_experiment_control':
            try:campaign=workbench.store.get('tasks',request[1]['task_id'])['campaign']
            except WorkbenchError:pass
    return snapshot(workbench,campaign)

def record_operator_answer(event, workbench, accepted):
    if accepted and '_cv_authority' in event and event['_cv_authority']!=question_authority(event,workbench):
        raise WorkbenchError('APPROVAL_EXPIRED','提问后发生权限或目标变化，本次旧答复无效；请核对当前任务后重新提出')
    request=cv_request(event)
    if request and request[0]=='cv_campaign_authorize' and accepted:
        from ..authorization import grant
        result=grant(workbench,**request[1])
        if request[1].get('autonomy'):workbench.pause_automation(request[1]['campaign'],False)
        return result
    if request and request[0]=='cv_experiment_control' and request[1]['action']=='resume' and accepted:
        status=workbench.task_status(request[1]['task_id'])
        if status.get('stale') or status['state']!='awaiting_operator':
            raise WorkbenchError('STATE_CONFLICT','原任务暂停状态已改变，请查询原任务后再继续')
        from ..collaboration import snapshot
        task=workbench.store.get('tasks',request[1]['task_id'])
        workbench.store.set_setting('resume_grant:'+request[1]['task_id'],{'state_version':status['state_version'],
            'authority':snapshot(workbench,task['campaign'])})
