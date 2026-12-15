"""Exercise operator input, the real workbench, supervisor, CSVs and v9 without SSH."""
import json
from datetime import date
from pathlib import Path
from contextlib import contextmanager
from queue import Queue
from types import SimpleNamespace
import sys
import time
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cv_workbench.workspace import initialize
from cv_workbench.service import Workbench
from cv_workbench.errors import WorkbenchError
from cv_workbench.storage import load, save
from cv_workbench.pi import host
from cv_workbench.pi.desk import results
from cv_workbench.supervisor import sync_once

PROMPT='请导入 L1-blank.json，核对点位及实验参数，按实验前复位规则执行，完成一轮实验，自动收集CSV并进行数据分析，返回分析结果。本次只执行一轮。'

def selection(w, reset=False, filename='L1-blank.json'):
    from cv_workbench.pi.single_run import Order
    from hashlib import sha256
    path=w.workspace.config_path.parent/'inputs'/filename
    return Order(str(path),reset,sha256(path.read_bytes()).hexdigest() if path.exists() else '')



@pytest.fixture
def site(tmp_path):
    cfg=initialize(tmp_path/'w')
    opts=load(cfg)
    opts['machine']['step_seconds']=0
    save(cfg,opts)
    w=Workbench(cfg)
    w.machine._require_runner=lambda:None
    path=cfg.parent/'inputs/L1-blank.json'
    path.write_bytes((path.parent/'synthetic-first-batch.json').read_bytes())
    return w


def tasks(w):
    with w.store.transaction() as db:
        return [json.loads(r[0]) for r in db.execute('select body from tasks order by rowid')]


def test_host_single_sentence_to_verified_results(site,monkeypatch):
    from cv_workbench.pi import intent
    import io
    model=[]
    def respond(request,**options):
        body=json.loads(request.data)
        facts=json.loads(body['input'][0]['content'])
        model.append(facts['text'])
        ref=next(x['ref'] for x in facts['context']['inputs'] if x['name']=='L1-blank.json')
        args=json.dumps({'evidence':PROMPT,'ref':ref,'rounds':1,'reset':True})
        return io.BytesIO(json.dumps({'output':[{'type':'function_call','call_id':'offline',
            'name':'cv_run_experiment','arguments':args}]}).encode())
    monkeypatch.setattr(intent,'urlopen',respond)
    w=site
    w.operator_control('human')
    w.store.set_setting('pi_auto_events_enabled',False)
    output=[]
    calls=[]
    def request(method, params):
        calls.append(method)
        return {'turn':{'id':'model'}}
    @contextmanager
    def terminal(inputs):
        inputs.put(PROMPT)
        def write(s):
            output.append(s)
            if '[单轮分析]' in s:inputs.put('/quit')
        start=time.monotonic()
        class Port:
            @property
            def failure(self):
                if time.monotonic()-start>55:raise AssertionError(''.join(output)[-900:])
                if calls:inputs.put('/quit')
                rows=tasks(w)
                if rows and rows[-1]['state'] not in ('completed','submission_pending'):
                    w.machine.run(rows[-1]['task_id'])
                    sync_once(w)
        port=Port()
        port.write=write
        yield port
    runtime=SimpleNamespace(env={'FAKE':'fixture'},settings={'key_env':'FAKE','model':'offline','base_url':'https://invalid.invalid'})
    host.interact(SimpleNamespace(events=Queue(),request=request),w,'test',runtime,
                  terminal_factory=terminal)
    assert model==[PROMPT] and not calls, 'one model tool call, no second authorization turn'
    row,=tasks(w)
    assert row['analysis_status']=='completed'
    assert 'mV vs DmFc' in ''.join(output)
    assert '需要你的答复' not in ''.join(output)
    assert w.store.setting('authorization:'+row['campaign'])['max_rounds']==1
    folder=w.workspace.root/'tasks'/f"{date.today()}_L1-blank_{row['task_id']}"
    assert (folder/'result-index.html').is_file()
    assert str(folder) in results(w)
    assert load(folder/'analysis-summary.json')['task_id']==row['task_id']
    assert list((folder/'download').glob('*.csv'))


def test_no_reset_without_request_or_second_approval(site):
    from cv_workbench.pi.single_run import execute
    w=site
    w.machine.invoke=lambda *a:pytest.fail('unrequested reset')
    res=execute(w,selection(w))
    tid=res['task_id']
    w.machine.run(tid)
    w.operator_control('human')
    sync_once(w)
    sync_once(w)
    row,=tasks(w)
    assert row['analysis_status']=='completed' and row['analysis_attempts']==1
    assert w.store.setting('operator_control')['controller']=='human'
    with pytest.raises(WorkbenchError):
        Workbench(w.workspace,w.machine,actor='agent').start(row['plan_id'],'double',row['campaign'])
    assert len(tasks(w))==1


def test_no_grant_from_model_or_on_missing_file(site):
    from cv_workbench.pi.single_run import execute
    w=site
    with pytest.raises(WorkbenchError):execute(Workbench(w.workspace,w.machine,actor='agent'),selection(w,True))
    with pytest.raises(WorkbenchError):execute(w,selection(w,filename='missing.json'))
    assert not tasks(w) and not w.local_execution_context()['campaigns']


@pytest.mark.parametrize('reason',['human_control','stop_latched','active_task','failed','unknown','running','pending'])
def test_site_hold_blocks_single_sentence(site,reason):
    from cv_workbench.pi.single_run import execute
    w=site
    health=w.machine.health()
    control={'human_control':False,'stop_latched':False}
    gui={'operator_control':control,'startup_reset_supported':True}
    if reason in control:control[reason]=True
    elif reason=='active_task':gui[reason]='other'
    else:gui['startup_reset']={'state':reason,'gui_session_id':health['gui_session_id']}
    w.machine.health=lambda:{**health,'gui':gui}
    w.machine.invoke=lambda *a:pytest.fail('reset despite hold')
    with pytest.raises(WorkbenchError):execute(w,selection(w,True))
    assert not tasks(w)


def test_only_one_reset_duplicate_message_and_reopening(site):
    from cv_workbench.pi.single_run import execute
    w=site
    original=w.machine.invoke
    actions=[]
    def invoke(*a):
        actions.append(a)
        return original(*a)
    w.machine.invoke=invoke
    tid=execute(w,selection(w,True))['task_id']
    with pytest.raises(WorkbenchError):execute(w,selection(w,True))
    assert len(actions)==1 and actions[0][0]=='startup.reset'
    w.machine.run(tid)
    sync_once(Workbench(w.workspace,w.machine))
    assert tasks(w)[0]['analysis_status']=='completed'


def test_bad_csv_never_reaches_worker(site,monkeypatch):
    from cv_workbench.pi.single_run import execute
    w=site
    tid=execute(w,selection(w))['task_id']
    w.machine.run(tid)
    orig=w.machine.fetch
    def broken(t,i,d):
        orig(t,i,d)
        if '.csv' in str(d):d.write_bytes(b'partial')
    w.machine.fetch=broken
    monkeypatch.setattr('cv_workbench.analysis.run_isolated',lambda *args:pytest.fail('bad CSV'))
    sync_once(w)
    row,=tasks(w)
    assert row['analysis_status']=='failed' and row['analysis_error']['code']=='ARTIFACT_CHECKSUM_MISMATCH'
    assert row['state']=='completed'


def test_old_directory_and_safe_name(tmp_path):
    from cv_workbench.task_paths import folder_name, task_dir
    tid='a'*32
    assert task_dir(tmp_path,{'task_id':tid})==tmp_path/'tasks'/tid
    name=folder_name('中文'+('x'*180)+'.json',tid)
    assert name.startswith(str(date.today())+'_中文') and name.endswith('_'+tid) and len(name)<130
    with pytest.raises(WorkbenchError):task_dir(tmp_path,{'task_id':tid,'folder_name':'../escape'})


@pytest.mark.parametrize('condition',['idle_stop','was_active','pending_change','previous_gate'])
def test_old_stop_must_have_no_target_or_change(site,condition):
    from cv_workbench.pi.single_run import execute
    w=site
    w.operator_control('human')
    gate={'message_id':'old','state':'needs_clarification'}
    w.store.set_setting('human_intent_gate',gate)
    w.store.set_setting('operator_message:old',{**gate,'active_task_count':int(condition=='was_active'),
        'decision':{'intent':'stop','changes':[{'type':'sample'}] if condition=='pending_change' else []},
        'prior_gate':{'message_id':'older'} if condition=='previous_gate' else {}})
    if condition=='idle_stop':
        assert execute(w,selection(w))['task_id']
        assert not w.store.setting('human_intent_gate')
        assert w.store.setting('operator_message:old')['state']=='not_dispatched'
    else:
        with pytest.raises(WorkbenchError):execute(w,selection(w))
        assert not tasks(w)
        assert w.store.setting('human_intent_gate')==gate


def test_legacy_terminal_avoids_creating_an_unconfirmed_task(site):
    from cv_workbench.pi.single_run import execute
    w=site
    health=w.machine.health()
    w.machine.health=lambda:{**health,'backend':'v15_gui','gui':{'startup_reset_supported':True,
            'operator_control':{'stop_latched':False,'human_control':False}}}
    with pytest.raises(WorkbenchError) as exc:execute(w,selection(w))
    assert exc.value.code=='STARTUP_RESET_REQUIRED' and not tasks(w)


def test_verified_csv_analysis_survives_connection_loss(site):
    from cv_workbench.pi.single_run import execute
    w=site
    tid=execute(w,selection(w))['task_id']
    w.machine.run(tid)
    assert w.task_status(tid)['state']=='completed'
    w.fetch(tid)
    w.machine.health=lambda:pytest.fail('verified files should need no connection')
    sync_once(Workbench(w.workspace,w.machine,actor='agent'))
    assert tasks(w)[0]['analysis_status']=='completed'


def test_agent_cannot_extend_the_single_grant(site):
    from cv_workbench.pi.single_run import execute
    w=site
    tid=execute(w,selection(w))['task_id']
    w.machine.run(tid)
    w.task_status(tid)
    row,=tasks(w)
    agent=Workbench(w.workspace,w.machine,actor='agent')
    with pytest.raises(WorkbenchError):
        agent.start(row['plan_id'],'extra',row['campaign'])
    assert len(tasks(w))==1


def test_only_use_completed_reset_for_current_session(site):
    from cv_workbench.pi.single_run import execute
    w=site
    h=w.machine.health()
    w.machine.health=lambda:{**h,'gui':{'startup_reset_supported':True,
        'startup_reset':{'state':'completed','gui_session_id':h['gui_session_id']}}}
    w.machine.invoke=lambda *args:pytest.fail('duplicate physical reset')
    execute(w,selection(w,True))
    assert tasks(w)[0]['reset_mode']=='reused'


def test_takeover_during_reset_stops_submission(site):
    from cv_workbench.pi.single_run import execute
    w=site
    def revoke(*args):
        w.operator_control('human')
        return dict(state='completed',gui_session_id=w.machine.health()['gui_session_id'])
    w.machine.invoke=revoke
    with pytest.raises(WorkbenchError):
        execute(w,selection(w,True))
    assert not tasks(w)
