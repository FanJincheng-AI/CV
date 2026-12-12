"""Goal-scoped decisions: explicit resources and budgets, flexible numerical choices."""
from copy import deepcopy
from decimal import Decimal,InvalidOperation
import time

from .errors import WorkbenchError

TEXT={'type':'string','minLength':1}
SCHEMA={'type':'object','properties':{
    'objective':TEXT,'stop_conditions':{'type':'array','minItems':1,'items':TEXT},
    'max_duration_seconds':{'type':'number','exclusiveMinimum':0},
    'parameter_ranges':{'type':'array','items':{'type':'object','properties':{
        'path':{'type':'array','minItems':1,'items':TEXT},'minimum':{'type':'number'},'maximum':{'type':'number'}},
        'required':['path','minimum','maximum'],'additionalProperties':False}},
    'sample_positions':{'type':'array','minItems':1,'uniqueItems':True,'items':TEXT},
    'reagent_positions':{'type':'array','uniqueItems':True,'items':TEXT},
    'liquid_ports':{'type':'array','uniqueItems':True,'items':{'type':['string','integer']}},
    'allow_recovery':{'type':'boolean'},'max_recovery_attempts':{'type':'integer','minimum':0}},
    'required':['objective','stop_conditions'],'additionalProperties':False}

def numeric(value):
    if isinstance(value,bool):raise InvalidOperation
    result=Decimal(str(value))
    if not result.is_finite():raise InvalidOperation
    return result

def materials(batch):
    return {key for row in batch['空瓶字典'].values() for key in row}

def ports(batch):
    return {str(row['孔位']) for rows in batch['单工位参数'].values() for row in rows if '孔位' in row}

def normalize(value,batch,max_rounds):
    from jsonschema import Draft202012Validator
    error=next(Draft202012Validator(SCHEMA).iter_errors(value),None)
    if error:raise WorkbenchError('INVALID_AUTHORIZATION',error.message)
    result=deepcopy(value)
    result.setdefault('parameter_ranges',[])
    result.setdefault('sample_positions',list(batch['空瓶字典']))
    result.setdefault('reagent_positions',sorted(materials(batch)))
    result['liquid_ports']=sorted(map(str,result.get('liquid_ports',ports(batch))))
    result.setdefault('allow_recovery',True)
    result.setdefault('max_recovery_attempts',3)
    if max_rounds is None and 'max_duration_seconds' not in result:
        raise WorkbenchError('INVALID_AUTHORIZATION','请明确总轮数或时间预算；停止目标由Agent判断，人员随时可停止')
    try:
        for rule in result['parameter_ranges']:
            if numeric(rule['minimum'])>numeric(rule['maximum']):raise InvalidOperation
        if 'max_duration_seconds' in result:numeric(result['max_duration_seconds'])
    except (InvalidOperation,ValueError):raise WorkbenchError('INVALID_AUTHORIZATION','参数范围和时间预算须为有效有限数值，最小值不得超过最大值')
    check_plan(batch,result)
    return result

def leaves(value,path=()):
    if isinstance(value,dict):
        for key,item in value.items():yield from leaves(item,path+(key,))
    elif isinstance(value,list):
        for index,item in enumerate(value):yield from leaves(item,path+(str(index),))
    else:yield path,value

def matches(rule,path):
    return len(rule)==len(path) and all(left=='*' or left==right for left,right in zip(rule,path))

def check_plan(batch,scope):
    def reject(message,**details):raise WorkbenchError('CAMPAIGN_PLAN_OUTSIDE_SCOPE',message,**details)
    if set(batch['空瓶字典'])-set(scope['sample_positions']):reject('新增样品位置超出本次可用范围')
    if materials(batch)-set(scope['reagent_positions']):reject('新增试剂超出本次明确的材料范围')
    if ports(batch)-set(scope['liquid_ports']):reject('新增液路超出本次明确的材料范围')
    if set(batch['空瓶字典'])-set(batch['分析仪参数']):reject('每个本轮样品须保留对应的原生CV参数')
    for rule in scope['parameter_ranges']:
        # Numeric constraints cannot be bypassed by deleting a constrained key.
        def required(node,path,prefix=()):
            if not path:return
            if node is None:return
            key=path[0]
            if key=='*':
                for child,value in (node.items() if isinstance(node,dict) else enumerate(node) if isinstance(node,list) else []):required(value,path[1:],prefix+(str(child),))
            elif isinstance(node,dict):
                if key not in node:reject('不能删除授权范围中受约束的参数',path=list(prefix+(key,)))
                required(node[key],path[1:],prefix+(key,))
            elif isinstance(node,list) and key.isdigit() and int(key)<len(node):
                required(node[int(key)],path[1:],prefix+(key,))
        required(batch,rule['path'])
        for path,value in leaves(batch):
            if not matches(rule['path'],path):continue
            try:
                if path[0]=='空瓶字典' and isinstance(value,str):
                    from .physical import MASS
                    mass=MASS.search(value)
                    if mass:value=mass[1].strip()
                valid=numeric(rule['minimum'])<=numeric(value)<=numeric(rule['maximum'])
            except (InvalidOperation,ValueError):valid=False
            if not valid:reject('参数超出本次允许范围',path=list(path),minimum=rule['minimum'],maximum=rule['maximum'])

def check_budget(grant,count):
    if grant['max_rounds'] is not None and count>=grant['max_rounds']:
        raise WorkbenchError('CAMPAIGN_ROUND_LIMIT','已达到本次明确的总轮数，未提交新任务')
    if grant.get('deadline_unix') is not None and time.time()>=grant['deadline_unix']:
        raise WorkbenchError('CAMPAIGN_TIME_LIMIT','已达到本次时间预算，未提交新任务')

def recovery_scope(workbench,task,status):
    scope=workbench.store.setting('authorization:'+task['campaign'],{})
    autonomy=scope.get('autonomy')
    if not autonomy or not autonomy['allow_recovery']:
        raise WorkbenchError('RECOVERY_AUTHORIZATION_REQUIRED','本次尚未授权自主恢复；请明确继续原任务，勿重新提交实验')
    if scope.get('deadline_unix') is not None and time.time()>=scope['deadline_unix']:
        raise WorkbenchError('CAMPAIGN_TIME_LIMIT','已达到本次时间预算，保留原任务等待处理')
    if workbench.store.setting('campaign:'+task['campaign'],{}).get('paused'):
        raise WorkbenchError('AUTOMATION_PAUSED','人员已暂停本次自主推进，不能自动恢复')
    if status.get('stale') or status['state']!='awaiting_operator' or not status.get('recovery',{}).get('agent_retry_safe'):
        raise WorkbenchError('RECOVERY_REQUIRES_OPERATOR','当前暂停未提供可安全重试证据，需人工核对；不跳过检查点')
    used=workbench.store.setting('recovery:'+task['task_id'],{})
    if used.get('attempts',0)>=autonomy['max_recovery_attempts']:
        raise WorkbenchError('RECOVERY_BUDGET_REACHED','本任务自动恢复次数已用完，保留原任务等待处理')
    return scope
