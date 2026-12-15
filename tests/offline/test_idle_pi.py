import sys, json
from types import SimpleNamespace
from pathlib import Path
from queue import Queue
from contextlib import contextmanager
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from cv_workbench.pi import host,intent
from cv_workbench.pi.presentation import ConversationView
from cv_workbench.interventions import receive
from cv_workbench.workspace import initialize
from cv_workbench.service import Workbench
from cv_workbench.errors import WorkbenchError

def fixture(tmp_path):
    wb=Workbench(initialize(tmp_path/'isolated'))
    path=wb.workspace.config_path.parent/'inputs/L1-blank.json'
    path.write_text('{}')
    return wb,f'请导入计划“{path}”，先核对点位和参数，进行一次复位，再完成全部的实验流程直到数据分析得到结果，只进行这一轮实验'

def drive(wb,lines,interpreter=None):
    output=[]; calls=[]; intents=[]
    @contextmanager
    def term(q):
        import time
        start=time.monotonic()
        for msg in lines:q.put(msg)
        class Port:
            write=output.append
            @property
            def failure(self):
                if (not lines or calls or (not q.qsize() and not wb.store.setting('human_intent_gate',{}))):
                    if q.empty():q.put('/quit')
                assert time.monotonic()-start<8, ''.join(output)[-500:]
        yield Port()
    def request(method,params):
        calls.append((method,params))
        return {'turn':{'id':'fake-turn'}}
    def observe(*args):
        intents.append(args[1])
        return {'intent':'observe','evidence':args[1]}
    runtime=SimpleNamespace(env={},settings={'key_env':'FAKE','model':'fake','base_url':'https://invalid.invalid'})
    host.interact(SimpleNamespace(events=Queue(),request=request),wb,'test',runtime,terminal_factory=term,intent_interpreter=interpreter or observe)
    return calls,intents,''.join(output)

def test_first_plan_goes_to_pi_once(tmp_path):
    wb,line=fixture(tmp_path)
    line='仅导入 L1-blank.json，帮我读一下参数。'
    calls,intents,out=drive(wb,[line])
    assert intents==[line] and [m for m,p in calls]==['turn/start']
    assert calls[0][1]['input'][0]['text']==line
    assert not wb.store.setting('human_intent_gate',{})
    assert '理解你的意思' in out
    assert not list((wb.workspace.root/'tasks').iterdir())

def test_reopen_never_automatically_reissues_an_operator_message(tmp_path):
    wb,line=fixture(tmp_path)
    receive(wb,line)
    calls,intents,out=drive(wb,[])
    assert not calls and not intents and '未重发' in out
    assert wb.store.setting('human_intent_gate')['state']=='needs_clarification'


def test_quote(tmp_path):
    wb,line=fixture(tmp_path)
    v=ConversationView(lambda s:None)
    assert 'L1-blank.json）”' in v.compact(line)
    assert v.references['文件1'].endswith('.json')

def test_pending_change_and_controls_preserved(tmp_path):
    wb,line=fixture(tmp_path)
    prior=receive(wb,'我已经换样')
    current=receive(wb,line)
    from cv_workbench.pi.natural import supersede
    assert supersede(wb,current)
    assert wb.store.setting('human_intent_gate')['message_id']==prior['message_id']
    assert wb.store.setting('human_intent_gate')['state']=='interpreting'
    assert wb.store.setting('operator_message:'+prior['message_id'])['state']=='interpreting'

def test_status_is_local(tmp_path):
    wb,line=fixture(tmp_path)
    calls,intents,out=drive(wb,['权限状态'])
    assert not calls and not intents and '人机协作' in out

def test_original_desktop_actions(tmp_path):
    from cv_workbench.pi.desktop import CHECK,RESET
    wb,line=fixture(tmp_path)
    calls,intents,out=drive(wb,[CHECK,RESET])
    assert intents==[RESET] and '人机协作' in out
    assert len(calls)==1 and calls[0][1]['input'][0]['text']==RESET

def test_live_native_authority_visible(tmp_path):
    wb,line=fixture(tmp_path)
    wb.workspace.machine['demo_mode']=True
    original=wb.machine.health
    wb.machine.health=lambda:{**original(),'connected':True,'evidence':'desktop_demo',
        'gui':{'paused':False,'active_task':'','operator_control':{'human_control':True,'stop_latched':False}}}
    calls,intents,out=drive(wb,['权限状态',line])
    assert intents==[line] and len(calls)==1 and '现场人工' in out
    assert not wb.store.setting('human_intent_gate',{})

def test_existing_display_record(tmp_path):
    wb,line=fixture(tmp_path)
    p=wb.workspace.config_path.parent/'inputs/L1-blank.json'
    from cv_workbench.storage import save,load
    ref=wb.workspace.root/'pi/display-files.json'
    save(ref,{'文件1':str(p)+'”'})
    calls,intents,out=drive(wb,['显示文件1的位置'])
    assert not calls and not intents and str(p)+'”' not in out and str(p) in out
    assert load(ref)['文件1']==str(p)

def test_provider_details(monkeypatch):
    from urllib.error import HTTPError
    def failed(*a,**kw):raise HTTPError('https://invalid.invalid',401,'sensitive',{},None)
    monkeypatch.setattr(intent,'urlopen',failed)
    runtime=SimpleNamespace(env={'FAKE':'private'},settings={'key_env':'FAKE','model':'fake','base_url':'https://invalid.invalid'})
    with pytest.raises(WorkbenchError) as caught:intent.interpret(runtime,'我来接管',{})
    assert '401' in str(caught.value) and 'sensitive' not in str(caught.value) and 'private' not in str(caught.value)
