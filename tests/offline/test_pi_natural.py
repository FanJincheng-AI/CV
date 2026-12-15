"""Exercise the local Responses tool protocol. Never call an external model or instrument."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager
from queue import Queue
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cv_workbench.errors import WorkbenchError
from cv_workbench.interventions import receive
from cv_workbench.pi import host, intent, natural
from cv_workbench.service import Workbench
from cv_workbench.workspace import initialize
from cv_workbench.storage import load, save

RUNTIME = SimpleNamespace(env={'TEST':'fixture'}, settings={
    'key_env':'TEST', 'model':'offline', 'base_url':'https://offline.invalid/v1'})


@pytest.fixture
def bench(tmp_path):
    config = initialize(tmp_path/'site')
    settings = load(config)
    settings['machine']['step_seconds'] = 0
    save(config, settings)
    wb = Workbench(config)
    assert wb.workspace.machine['kind'] == 'simulated'
    wb.machine._require_runner = lambda: None
    folder = config.parent/'inputs'
    for name in ('L1-blank.json', 'L1-DMeFc.json'):
        (folder/name).write_bytes((folder/'synthetic-first-batch.json').read_bytes())
    wb.operator_control('human')
    return wb


def call(name, **args):
    return {'type':'function_call', 'name':name, 'arguments':json.dumps(args, ensure_ascii=False),
            'call_id':'call_local'}


def observation(text):
    return {'type':'message', 'content':[{'type':'output_text', 'text':
            json.dumps({'intent':'observe', 'evidence':text}, ensure_ascii=False)}]}


def dispatch(text, ref='p1', reset=False):
    return call('cv_run_experiment', ref=ref, reset=reset, evidence=text, rounds=1)


def fake_provider(monkeypatch, *outputs):
    log = []
    def response(request, **kwargs):
        assert request.full_url == 'https://offline.invalid/v1/responses'
        log.append(json.loads(request.data))
        output = outputs[len(log)-1]
        return io.BytesIO(json.dumps({'output':output if isinstance(output, list) else [output]}).encode())
    monkeypatch.setattr(intent, 'urlopen', response)
    return log


def drive(wb, lines, stop, timeout=12):
    printed, turns = [], []
    @contextmanager
    def terminal(inputs):
        pending = iter(lines)
        inputs.put(next(pending))
        start = time.monotonic()
        def write(s):
            printed.append(s)
            if '[需要补充]' in s:
                inputs.put(next(pending, '/quit'))
            elif stop in s:
                inputs.put('/quit')
        class Port:
            @property
            def failure(self):
                assert time.monotonic()-start < timeout, ''.join(printed)[-500:]
                if turns and inputs.empty():inputs.put('/quit')
        port=Port()
        port.write=write
        yield port
    def request(method, params):
        turns.append((method, params))
        return {'turn':{'id':'offline'}}
    host.interact(SimpleNamespace(events=Queue(),request=request), wb, 'test', RUNTIME, terminal_factory=terminal)
    return ''.join(printed), turns


def tasks(wb):
    with wb.store.transaction() as db:
        return [json.loads(r[0]) for r in db.execute('select body from tasks')]


@pytest.mark.parametrize('text,reset', [
    ('空白那份现在给我测一下，出数据以后直接报结果。',False),
    ('开工吧，用 L1-blank，记得先做开机复位。',True),
    ('Run the blank once and report the result. Skip reset.',False),
    ('今天咱们就拿 blank 做一遍吧，测完我再看。',False),
    ('请导入 L1-blank.json，核对点位及实验参数，按实验前复位规则执行，完成一轮实验，自动收集CSV并进行数据分析，返回分析结果。本次只执行一轮。',True),
])
def test_real_host_accepts_only_a_model_tool_call(bench, monkeypatch, text, reset):
    requests = fake_provider(monkeypatch, dispatch(text, reset=reset))
    out, turns = drive(bench, [text], '完成后将自动收集')
    req, = requests
    body = json.loads(req['input'][0]['content'])
    assert body['text'] == text
    assert any(t['name']=='cv_run_experiment' for t in req['tools'])
    assert body['context']['inputs'][0]['name']=='L1-blank.json'
    assert not turns and '需要你的答复' not in out
    row, = tasks(bench)
    assert row['input_filename']=='L1-blank.json'
    assert (row['reset_mode']!='not_requested') is reset
    assert bench.store.setting('authorization:'+row['campaign'])['max_rounds']==1


def test_interactive_inspection_then_missing_plan_then_answer(bench,monkeypatch):
    first='测一下吧，做完给我峰位。'
    reply='就用 DMeFc 那份。'
    requests=fake_provider(monkeypatch,
        call('cv_ask_for_plan', question='用空白还是 DMeFc？', evidence=first),
        call('cv_plan_preview',ref='p2'), dispatch(reply,ref='p2'))
    out, turns=drive(bench,[first,reply],'完成后将自动收集')
    assert len(requests)==3 and not turns and out.count('[需要补充]')==1
    assert json.loads(requests[1]['input'][0]['content'])['context']['pending_request']['text']==first
    assert requests[2]['input'][-1]['type']=='function_call_output'
    assert json.loads(requests[2]['input'][-1]['output'])['samples']
    row,=tasks(bench)
    assert row['input_filename']=='L1-DMeFc.json'


@pytest.mark.parametrize('text', [
    '只核对 L1-blank.json，先别开机。',
    '如果我说“把 blank 跑一下”，你会怎么做？',
    '同事刚刚说“执行一轮”，我还没有决定。',
    '导入 L1-blank.json，跑一轮',
    '等我回来确认之后再测。',
])
def test_no_phrase_can_bypass_the_model(bench,monkeypatch,text):
    # Including a legacy positive trigger routed as discussion proves there is no fast path.
    requests=fake_provider(monkeypatch, observation(text))
    out,turns=drive(bench,[text],'[未执行]')
    assert len(turns)==len(requests)==1
    assert turns[0][0]=='turn/start' and turns[0][1]['input'][0]['text']==text
    assert '需要你的答复' not in out
    assert not tasks(bench) and bench.store.setting('operator_control')['controller']=='human'


def test_provider_outage_never_falls_back_to_old_prompt(bench,monkeypatch):
    def unavailable(*a,**k):raise TimeoutError()
    monkeypatch.setattr(intent,'urlopen',unavailable)
    out,_=drive(bench,['导入 L1-blank.json，跑一轮'],'请求超时')
    assert not tasks(bench) and '请求超时' in out
    assert bench.store.setting('operator_control')['controller']=='human'
    text='导入 L1-blank.json，跑一轮'
    log=fake_provider(monkeypatch,dispatch(text))
    drive(bench,[text],'完成后将自动收集')
    assert len(log)==1 and len(tasks(bench))==1


@pytest.mark.parametrize('bad', [
    dispatch('伪造证据'), dispatch('测空白',ref='../other.json'),
    dispatch('测空白',reset='false'), [dispatch('测空白'),dispatch('测空白')],
    call('cv_run_experiment',ref='p1',reset=False,evidence='测空白',rounds=2),
    call('cv_run_experiment',ref='p1',reset=False,evidence='测空白',rounds=True),
    call('cv_campaign_authorize',ref='p1'), call('cv_run_experiment',ref='p1'),
    {'type':'message','content':[{'type':'output_text','text':'{"intent":"execute","evidence":"测空白"}'}]},
])
def test_malformed_proposal_is_not_authority(bench,monkeypatch,bad):
    fake_provider(monkeypatch,bad)
    drive(bench,['测空白'],'[未执行]')
    assert not tasks(bench) and not bench.local_execution_context()['campaigns']
    assert bench.store.setting('operator_control')['controller']=='human'


@pytest.mark.parametrize('cause',['file','takeover','new_message','duplicate'])
def test_superseded_proposal_is_not_replayable(bench,monkeypatch,cause):
    text='帮我测一遍空白'
    fake_provider(monkeypatch,dispatch(text))
    row=receive(bench,text)
    facts=natural.context(bench,row,{})
    choice=intent.interpret(RUNTIME,text,facts,workbench=bench)
    if cause=='file':
        (bench.workspace.config_path.parent/'inputs/L1-blank.json').write_text('{}')
    elif cause=='takeover':
        bench.operator_control('agent')
        bench.operator_control('human')
    elif cause=='new_message':
        receive(bench,'停一下')
    else:
        natural.claim(bench,row,choice)
    with pytest.raises(WorkbenchError):
        natural.claim(bench,row,choice)
    assert not tasks(bench)


def test_new_authority_does_not_inherit_pending_execution(bench):
    row=receive(bench,'开始测吧')
    question=natural.Question('哪个方案？',row['text'])
    natural.claim(bench,row,question)
    pending={'authority':row['authority'],'task_id':None,'text':row['text'],'question':question.question}
    bench.operator_control('agent')
    reply=receive(bench,'空白那份')
    assert 'pending_request' not in natural.context(bench,reply,{},pending)


def test_approval_cannot_survive_immediate_correction(bench,monkeypatch):
    first='按空白方案测一下'
    correction='等等，先别启动，仪器还在检查。'
    log=fake_provider(monkeypatch,dispatch(first),observation(correction))
    turns=[]
    @contextmanager
    def terminal(inputs):
        inputs.put(first)
        inputs.put(correction)
        start=time.monotonic()
        class Port:
            write=staticmethod(lambda s: None)
            @property
            def failure(self):
                if turns and inputs.empty():inputs.put('/quit')
                assert time.monotonic()-start<10
        yield Port()
    def request(method,params):
        turns.append(params)
        return {'turn':{'id':'offline'}}
    host.interact(SimpleNamespace(events=Queue(),request=request),bench,'test',RUNTIME,terminal_factory=terminal)
    assert json.loads(log[1]['input'][0]['content'])['text']==first+'\n'+correction
    assert not tasks(bench) and not bench.store.setting('human_intent_gate',{})


def test_only_current_operator_may_launch_after_idle_stop(bench,monkeypatch):
    from cv_workbench.interventions import resolve
    old=receive(bench,'停止当前实验')
    resolve(bench,old['message_id'],{'intent':'stop','evidence':old['text']})
    text='先把空白做了吧'
    fake_provider(monkeypatch,dispatch(text))
    out,turns=drive(bench,[text],'完成后将自动收集')
    assert not turns and '需要你的答复' not in out and '请明确要操作' not in out
    assert len(tasks(bench))==1 and not bench.store.setting('human_intent_gate',{})
