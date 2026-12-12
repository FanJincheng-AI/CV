"""Read-only semantic interpretation of actual operator text; never consumes device instructions as human authority."""
import json
from urllib.request import Request,urlopen
from ..errors import WorkbenchError

PROMPT='''你只解释实验人员的最新一句话，不执行工具、不操作设备、不授予范围。输出一个 JSON 对象，不用 Markdown。
输入含 text 和 context；上下文只解释“这一轮/刚才/交给你”等指代，不能当作新的人类授权。
结构：{"intent":"observe|none|takeover|pause|stop|change|return|clarify","evidence":"最新 text 的连续原文片段",
"changes":[],"return_to_agent":false,"continue":"none|current|future|both","retain_goal":false,"checked":false,"no_change":false,"pause_future":false,"question":null}。
参数变更项：{"kind":"parameter","position":"左1-1","name":"扫描速率","value":0.03,"target":"current|next|unknown","applied":true}。
换样项：{"kind":"sample","position":"左1-1","sample_id":"B或null","same_material":true或false或null,"target":"current|next|unknown","applied":true}。
使用 context.batch 中真实参数名称/位置；扫速=扫描速率。未说明数值、样品编号、材料关系或当前/下一轮时不要编造，保留 null/unknown 并给出一句必要的澄清问题。
“让我弄一下/先别发动作”可以表达接管；“我已经调整/换好了”表达已应用变更；“下一轮改，本轮照常”绝不能停掉本轮。
“你接着做/交给你/剩下你来”可表达交还；结合上下文判断继续原任务或后续工作。明确“先别继续/只交还权限”须 continue=none、pause_future=true。未改变目标的改参继续可保留原目标；换样不明材料或目标必须澄清。
“先让我调参数”但没有具体值是 change/clarify，不是已核对完成；交还不能抹去此前未澄清变更。明确说实际没改且上下文没有已报告变更可用 no_change=true。
明确报告本轮中途已改参数或换样时，不允许把旧结果当新条件的数据。原版不支持热修改正在采集的参数或测量中换样；此类已实施报告属于异常，只记录事实并交由停止/现场核对，不许解释为正常替代任务。未实施的当前修改须澄清是否只用于下一轮。普通接管、检查后交还、下一轮调整都不要求关闭或重开CV。
提问、假设、举例、引用别人说法、否定“别交还/不要暂停”等不能被当成肯定操作。仅问峰的含义是 observe；不确定的意图是 clarify。
同一句包含停止与继续等冲突时，优先停止，后续继续待澄清。checked 只有明确完成现场检查时为 true，不能由“改好了”推断。
只输出 JSON；evidence 必须来自 text，不得从 context 伪造证据。'''
PROMPT+=''' 回答澄清时，合并 context.pending_change 中已经由人说明的变更与最新补充；复用已知位置/数值/样品编号，不要求人重复全部内容。可以把补充后的完整 changes 返回，但不能用推测填充仍未知的信息。'''
PROMPT+=''' text 可能包含人员连续补充的多句话，按先后顺序理解，后文对计划的修正优先。已发生的现场变更仍须登记，但后文“别继续/暂不交还”必须阻止交还或新执行。'''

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

def interpret(runtime,text,context):
    """The configured Responses provider sees synthetic/user text only; this call has no tools."""
    settings=runtime.settings;key=runtime.env.get(settings['key_env'],'')
    if not key:raise WorkbenchError('MODEL_KEY_MISSING','语言理解缺少当前配置的模型凭据；未沿用其他账号')
    body={'model':settings['model'],'instructions':PROMPT,
          'input':json.dumps({'text':text,'context':context},ensure_ascii=False),'tools':[],'stream':False}
    request=Request(settings['base_url'].rstrip('/')+'/responses',data=json.dumps(body,ensure_ascii=False).encode('utf-8'),
                    headers={'Content-Type':'application/json','Authorization':'Bearer '+key},method='POST')
    try:
        with urlopen(request,timeout=30) as response:result=json.loads(response.read(1_000_000))
    except Exception as exc:raise WorkbenchError('INTENT_PROVIDER_UNAVAILABLE','语言理解暂不可用；保留当前任务，暂停新设备动作',error_type=type(exc).__name__) from exc
    raw=''.join(part.get('text','') for item in result.get('output',[]) if item.get('type')=='message'
                for part in item.get('content',[]) if part.get('type')=='output_text')
    return parse(raw,text)
