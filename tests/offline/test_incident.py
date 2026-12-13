from test_current import job,finish,receive,resolve,safe_call,Workbench,pytest
from test_return import send

@pytest.mark.parametrize('state',['running','damaged_summary'])
def test_actual_change_wins_over_ambiguous_second_change(job,state):
    w,a,t=job
    if state=='damaged_summary':
        finish(w,t)
        (w.workspace.root/'tasks'/t/'analysis-summary.json').write_text('{',encoding='utf8')
    else:
        w.machine._transition(t,'running')
        w.task_status(t)
    sample=dict(kind='sample',position='左1-1',sample_id='B',same_material=True,target='current',applied=True)
    rate=dict(kind='parameter',position='左1-1',name='扫描速率',value=None,target='unknown',applied=False)
    out=send(w,'本轮中途已经换成B，另外还想调整扫速',intent='change',changes=[sample,rate] if state=='running' else [sample])
    assert out.get('error_code')=='UNSUPPORTED_HOT_CHANGE'
    assert w.store.get('tasks',t)['analysis_status']=='invalidated'
    assert w.store.setting('operator_control')['controller']=='human'
    assert (w.workspace.root/'tasks'/t/'context-invalidated.json').exists()
    if state=='running':
        assert w.task_status(t)['state']=='stop_requested'
        w.machine.run(t)
        assert w.task_status(t)['state']=='stopped'
    assert not safe_call(a,'cv_analysis_run',dict(task_id=t))['ok']

@pytest.mark.parametrize('field',['sample','parameter'])
def test_after_hot_change_requires_explicit_checked_next(job,field):
    w,a,t=job
    d=dict(kind=field,position='左1-1',target='current',applied=True)
    if field=='sample':d.update(sample_id='B',same_material=True)
    else:d.update(name='扫描速率',value=.03)
    row=send(w,'本轮测量时已经变更',intent='change',changes=[d])
    assert row['error_code']=='UNSUPPORTED_HOT_CHANGE'
    w.machine.run(t)
    assert w.task_status(t)['state']=='stopped'
    w=Workbench(w.workspace,w.machine)
    assert send(w,'直接继续刚才的任务',mode='current')['state']=='needs_clarification'
    d['target']='next'
    out=send(w,'已确认旧任务结束并检查完毕，变更仅适用于下一轮，原目标继续',intent='change',changes=[d],checked=True)
    assert out['state']=='ready' and out['next_plan_id']
    successor=a.start(out['next_plan_id'],'replacement','audit')
    assert successor['task_id']!=t and successor['round']==2
    assert a.start(out['next_plan_id'],'replacement','audit')['task_id']==successor['task_id']
    assert not safe_call(a,'cv_experiment_start',dict(campaign='audit',plan_id=out['next_plan_id'],idempotency_key='again'))['ok']
