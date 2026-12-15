"""Responses tool selection for live operator input and structured handoff decisions."""
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request,urlopen
from ..errors import WorkbenchError

def validate(value,text):
    if not isinstance(value,dict):raise WorkbenchError('INTENT_INVALID','语言理解未返回对象，未执行交接')
    if value.get('intent') not in {'observe','none','takeover','pause','stop','change','return','clarify'}:
        raise WorkbenchError('INTENT_INVALID','未知意图，未执行交接')
    evidence=value.get('evidence')
    if not isinstance(evidence,str) or not evidence or evidence not in text:raise WorkbenchError('INTENT_EVIDENCE_MISSING','语义结果缺少本条人工消息的原文证据')
    if value.get('continue','none') not in {'none','current','future','both'}:raise WorkbenchError('INTENT_INVALID','续接目标不明确')
    for key in ('return_to_agent','retain_goal','checked','no_change','pause_future'):
        if key in value and type(value[key]) is not bool:raise WorkbenchError('INTENT_INVALID','交接语义字段类型不合法')
    changes=value.get('changes',[])
    if value['intent'] in {'observe','none','clarify'}:
        # Uncertain/quoted descriptions are not executable changes, even when the
        # model includes an incomplete illustrative item beside its question.
        value={**value,'changes':[],'return_to_agent':False,'continue':'none'};changes=[]
    if not isinstance(changes,list) or len(changes)>30:raise WorkbenchError('INTENT_INVALID','变更清单不合法')
    for change in changes:
        if (not isinstance(change,dict) or change.get('kind') not in {'parameter','sample'}
            or not isinstance(change.get('position'),str) or change.get('target') not in {'current','next','unknown'}
            or type(change.get('applied')) is not bool):raise WorkbenchError('INTENT_INVALID','变更字段不完整，未执行交接')
        if change['kind']=='parameter' and (not isinstance(change.get('name'),str) or type(change.get('value')) not in {int,float,type(None)}):
            raise WorkbenchError('INTENT_INVALID','参数修改值不明确')
        if change['kind']=='parameter' and change.get('value') is not None:
            import math
            if not math.isfinite(change['value']):raise WorkbenchError('INTENT_INVALID','参数必须是有限数值')
        if change['kind']=='sample' and (change.get('same_material') is not None and type(change['same_material']) is not bool):
            raise WorkbenchError('INTENT_INVALID','材料关系不明确')
        if change['kind']=='sample' and change.get('sample_id') is not None and (not isinstance(change['sample_id'],str) or not 1<=len(change['sample_id'])<=128):
            raise WorkbenchError('INTENT_INVALID','样品标识不合法')
    question=value.get('question')
    if question is not None and not isinstance(question,str):raise WorkbenchError('INTENT_INVALID','澄清问题格式不合法')
    return {**value,'changes':changes,'return_to_agent':value.get('return_to_agent',False),
            'continue':value.get('continue','none'),'retain_goal':value.get('retain_goal',False),'question':question}

def parse(raw,text):
    try:
        if raw.strip().startswith('```'):raw=raw.strip().split('\n',1)[1].rsplit('```',1)[0]
        return validate(json.loads(raw),text)
    except (ValueError,TypeError,IndexError) as exc:raise WorkbenchError('INTENT_INVALID','无法核对语言理解回执，未执行交接') from exc

def interpretation_failed(workbench,message_id):
    """Do not leave an offline interpreter running forever or replay it on restart."""
    from ..interventions import setting,put
    with workbench.store.transaction() as db:
        gate=setting(db,'human_intent_gate',{})
        if gate.get('message_id')!=message_id or gate.get('state')!='interpreting':return False
        key='operator_message:'+message_id
        row=setting(db,key,{})
        if row.get('state')!='interpreting' or row.get('decision'):return False
        question='上次消息未能解析，未执行。请说明仍需处理的现场变更或当前要求。'
        put(db,key,{**row,'state':'needs_clarification','reason':'interpretation_failed','question':question})
        put(db,'human_intent_gate',{**gate,'state':'needs_clarification'})
        return False

def _request(runtime, body):
    settings=runtime.settings
    key=runtime.env.get(settings['key_env'],'')
    if not key:raise WorkbenchError('MODEL_KEY_MISSING','语言理解缺少当前配置的模型凭据，未执行。')
    request=Request(settings['base_url'].rstrip('/')+'/responses',data=json.dumps(body,ensure_ascii=False).encode('utf-8'),
                    headers={'Content-Type':'application/json','Authorization':'Bearer '+key},method='POST')
    try:
        with urlopen(request,timeout=90) as response:result=json.loads(response.read(1_000_000))
    except Exception as exc:
        if isinstance(exc,HTTPError):detail=f'HTTP {exc.code}'
        elif isinstance(exc,TimeoutError) or isinstance(getattr(exc,'reason',None),TimeoutError):detail='请求超时'
        elif isinstance(exc,URLError):detail='网关连接失败'
        elif isinstance(exc,ValueError):detail='返回内容不是有效 JSON'
        else:detail=type(exc).__name__
        raise WorkbenchError('INTENT_PROVIDER_UNAVAILABLE',f'模型服务请求失败（{detail}）。未派发设备动作。',error_type=type(exc).__name__) from exc
    if not isinstance(result,dict) or not isinstance(result.get('output'),list):
        raise WorkbenchError('INTENT_INVALID','模型服务没有返回有效的 Responses 消息，未执行交接。')
    if result.get('status', 'completed') != 'completed' or result.get('error'):
        raise WorkbenchError('INTENT_INVALID','模型回执未完成，未执行。')
    return result['output']


def interpret(runtime, text, context, *, workbench=None):
    """A live model turn may inspect local inputs before making one terminal call."""
    from . import natural
    enabled = workbench is not None and isinstance(context, natural.Context)
    inputs = [{'role':'user', 'content':json.dumps({'text':text,'context':context}, ensure_ascii=False)}]
    body = {'model':runtime.settings['model'],
            'instructions':Path(__file__).with_name('operator.md').read_text(encoding='utf-8'),
            'input':inputs, 'tools':natural.tools(context) if enabled else [],
            'stream':False, 'parallel_tool_calls':False}
    seen = set()
    for _ in range(6):
        output = _request(runtime,body)
        calls = [i for i in output if isinstance(i,dict) and i.get('type')=='function_call']
        raw = ''.join(part['text'] for i in output if isinstance(i,dict) and i.get('type')=='message'
                      and isinstance(i.get('content'),list) for part in i['content']
                      if isinstance(part,dict) and part.get('type')=='output_text' and isinstance(part.get('text'),str))
        if not calls:
            return parse(raw,text)
        if (not enabled or len(calls)!=1 or raw.strip() or calls[0].get('status','completed')!='completed'
                or any(not isinstance(i,dict) or i.get('type') not in ('reasoning','function_call','message') for i in output)):
            raise WorkbenchError('INTENT_INVALID','收到不唯一或不完整的工具调用，未执行。')
        call = calls[0]
        value = natural.invoke(workbench,context,text,call)
        if isinstance(value,(natural.Order,natural.Question)):
            return value
        if call['call_id'] in seen:
            break
        seen.add(call['call_id'])
        inputs.extend(output)
        inputs.append({'type':'function_call_output', 'call_id':call['call_id'],
                       'output':json.dumps(value,ensure_ascii=False)})
    raise WorkbenchError('INTENT_INVALID','模型反复查询方案，未提交实验。')
