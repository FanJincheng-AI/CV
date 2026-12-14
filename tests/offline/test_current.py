"""Only isolated synthetic workspaces. Use the project's Python environment."""
import sys, json
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from cv_workbench.service import Workbench
from cv_workbench.storage import load,save
from cv_workbench.workspace import initialize
from cv_workbench.tools import safe_call
from cv_workbench.pi.presentation import result_summary
from cv_workbench.interventions import receive,resolve
from cv_workbench.pi.intent import validate
from cv_workbench.pi.events import EventOutbox

@pytest.fixture
def job(tmp_path):
    config=initialize(tmp_path/'w')
    values=load(config)
    values['machine']['step_seconds']=0
    save(config,values)
    w=Workbench(config)
    w.machine._require_runner=lambda: None
    plan=w.import_plan(str(config.parent/'inputs/synthetic-first-batch.json'))
    w.authorize_campaign(campaign="audit",initial_plan_id=plan['plan_id'],max_rounds=3,autonomy={
        'objective':'合成验证','stop_conditions':['三轮'],'parameter_ranges':[{'path':['分析仪参数','*','扫描速率'],'minimum':.01,'maximum':.1}]})
    a=Workbench(w.workspace,w.machine,actor='agent')
    t=a.start(plan['plan_id'],'first','audit')['task_id']
    return w,a,t

def finish(w,t):
    w.machine.run(t)
    w.sync_events()
    assert w.task_status(t)['state']=='completed'

def test_analysis_failure_is_visible():
    ok,summary=result_summary({'tool':'cv_analysis_run','result':{'structuredContent':{'ok':True,'data':{'analysis_status':'failed','execution_status':'completed','error':'curve needs finite data and strictly increasing time'}}}})
    assert ok is False and '执行已完成' in summary and '时间' in summary and '不重做' in summary

def test_review_not_unqualified_success():
    ok,summary=result_summary({'tool':'cv_analysis_run','result':{'structuredContent':{'ok':True,'data':{'analysis_status':'needs_review'}}}})
    assert ok is None and '复核' in summary

def test_long_plan_original(tmp_path):
    directory=tmp_path/('long-'+'a'*max(1,210-len(str(tmp_path))))
    w=Workbench(initialize(directory))
    w.machine._require_runner=lambda:None
    plan=w.import_plan(str(w.workspace.config_path.parent/'inputs/synthetic-first-batch.json'))
    path=w.workspace.root/'plans'/plan['plan_id']/'original.json'
    assert len(str(path))>260
    started=w.start(plan['plan_id'],'long-path')
    assert started['state']=='queued'
    finish(w,started['task_id'])
    assert all(f['hash_verified'] for f in w.fetch(started['task_id'])['files'])

@pytest.mark.parametrize("collision",["./measurement-1-sample.csv","measurement-1-sample.csv.part"])
def test_manifest_path_collisions(job,collision,monkeypatch):
    w,a,t=job
    finish(w,t)
    m=w.machine.manifest(t)
    m['artifacts'][1]['path']=collision
    monkeypatch.setattr(w.machine,'manifest',lambda _:m)
    assert safe_call(a,'cv_artifact_list',{'task_id':t})['code']=='INVALID_MANIFEST'

def test_finish_receipt_immutable(job):
    w,a,t=job
    finish(w,t)
    first=w.pause_automation('audit',True,'operator_stopped',t,'人工决定终止')
    assert w.pause_automation('audit',True,'operator_stopped',t,'人工决定终止')==first
    other=safe_call(a,'cv_campaign_pause',dict(campaign='audit',paused=True,outcome='budget_exhausted',task_id=t,reason='覆盖旧理由'))
    assert not other['ok'] and other['code']=='CAMPAIGN_COMPLETED'
    assert Workbench(w.workspace).store.setting('campaign:audit')['outcome']=='operator_stopped'


@pytest.mark.parametrize('missing',[False,True])
def test_powder_record_is_archived_without_blocking_curves(job,monkeypatch,missing):
    from hashlib import sha256
    from cv_workbench.errors import WorkbenchError
    w,a,t=job
    finish(w,t)
    data='序号,模拟样本-Z9\r\n1,12.345\r\n2,67.890\r\n'.encode('utf-8-sig')
    manifest=w.machine.manifest(t)
    manifest['artifacts'].append(dict(role='native_log',artifact_id='powder',path='artifact-4.csv',
        original_filename='模拟样本-Z9固体加粉参数.csv',size=len(data),sha256=sha256(data).hexdigest()))
    monkeypatch.setattr(w.machine,'manifest',lambda _:manifest)
    fetch=w.machine.fetch
    def transfer(task,identifier,destination):
        if identifier!='powder':return fetch(task,identifier,destination)
        if missing:raise WorkbenchError('TRANSPORT_ERROR','offline')
        destination.write_bytes(data)
    monkeypatch.setattr(w.machine,'fetch',transfer)
    folder=w.workspace.root/'tasks'/t
    (folder/'download').mkdir(exist_ok=True)
    (folder/'download/artifact-4.csv').write_bytes(b'stale')
    summary=a.analyze(t)
    assert summary['analysis_status']=='completed'
    html=(folder/'result-index.html').read_text(encoding='utf8')
    assert ('download/artifact-4.csv' in html)==(not missing)
    assert '模拟样本-Z9固体加粉参数.csv' in html
    assert bool(summary['pending_attachments'])==missing
    from cv_workbench.pi.desk import results
    recent=results(w,t)
    assert str(folder/'result-index.html') in recent and 'mV vs DmFc' in recent
    assert '没有匹配' in results(w,'0'*32)
    Path(summary['report_ref']).write_text('{}',encoding='utf8')
    assert '校验异常' in results(w,t) and 'result-index' not in results(w,t)
    if not missing:assert (folder/'download/artifact-4.csv').read_bytes()==data
    with w.machine._db() as db:assert db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]==1

@pytest.mark.parametrize('bad',[None,{},'bad',{'artifact_id':'a','path':[],'size':1}])
def test_bad_manifest(job,bad,monkeypatch):
    w,a,t=job
    finish(w,t)
    m=w.machine.manifest(t)
    m['artifacts'][0]=bad
    monkeypatch.setattr(w.machine,'manifest',lambda _:m)
    result=safe_call(a,'cv_artifact_list',{'task_id':t})
    assert result['code']=='INVALID_MANIFEST'

def test_wrong_or_corrupt_analysis_cache(job):
    w,a,t=job
    finish(w,t)
    orig=a.analyze(t)
    assert orig['analysis_status']=='completed'
    summary=Path(orig['result_directory'])/'analysis-summary.json'
    for broken in [dict(orig,task_id='other',measurements=[]),[],None,dict(orig,measurements=[])]:
        save(summary,broken)
        now=a.analyze(t)
        assert now['task_id']==t and now['measurements']==orig['measurements']
    for path in [summary,Path(orig['report_ref'])]:
        path.write_text('{',encoding='utf8')
        assert a.analyze(t)['measurements']==orig['measurements']
    with w.machine._db() as db:assert db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]==1

@pytest.mark.parametrize('kind',['sample','parameter'])
@pytest.mark.parametrize('when',['during','late','racing'])
def test_actual_hot_change_is_incident(job,kind,when,monkeypatch):
    w,a,t=job
    if when!='during': finish(w,t)
    text='本次测量中途已经换样或调参，交还继续'
    change=dict(position='左1-1',target='current',applied=True,kind=kind)
    change.update(dict(sample_id='B',same_material=True) if kind=='sample' else dict(name='扫描速率',value=.03))
    d=validate(dict(intent='change',evidence=text,changes=[change],retain_goal=True,return_to_agent=True,**{'continue':'future'}),text)
    def incident():
        row=receive(w,text)
        out=resolve(w,row['message_id'],d)
        assert out['state']=='needs_clarification' and out['error_code']=='UNSUPPORTED_HOT_CHANGE'
        assert not out.get('next_plan_id')
        assert receive(w,text)['message_id']==row['message_id']
    if when=='racing':
        import cv_workbench.analysis as analysis
        orig=analysis.run_isolated
        def worker(*args):
            r=orig(*args)
            incident()
            return r
        monkeypatch.setattr(analysis,'run_isolated',worker)
        result=safe_call(a,'cv_analysis_run',{'task_id':t})
        assert not result['ok']
    else:incident()
    if when=='during':
        assert w.task_status(t)['state']=='stop_requested'
        w.machine.run(t)
        assert w.task_status(t)['state']=='stopped'
    assert w.store.get('tasks',t)['analysis_status']=='invalidated'
    assert w.store.setting('operator_control')['controller']=='human'
    assert EventOutbox(w.store).pending() is None
    assert not safe_call(a,'cv_analysis_run',{'task_id':t})['ok']
    with w.machine._db() as db:assert db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]==1
