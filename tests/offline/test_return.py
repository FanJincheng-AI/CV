from test_current import job,finish,receive,resolve,safe_call,Workbench,pytest
def send(w,text,mode='future',**changes):
    d=dict(intent='return',return_to_agent=True,retain_goal=True,evidence=text,changes=[],**{'continue':mode})
    d.update(changes)
    return resolve(w,receive(w,text)['message_id'],d)

@pytest.mark.parametrize('case',['unchecked','conflict','denied','ended'])
def test_incomplete_return_keeps_human_and_pause(job,case):
    w,a,t=job
    if case=='ended':finish(w,t)
    else:w.control(t,'pause')
    w.operator_automation(True)
    w.operator_control('human')
    out=send(w,'核对交还范围',mode='future' if case in ('conflict','denied') else 'both',
             pause_future=case=='conflict',return_to_agent=case!='denied',no_change=True)
    assert out['state']=='needs_clarification'
    assert w.store.setting('operator_control')['controller']=='human'
    assert w.store.setting('campaign:audit')['paused']
    assert not w.store.setting('pi_auto_events_enabled')
    assert w.task_status(t)['state']==('completed' if case=='ended' else 'awaiting_operator')

def test_return_does_not_reopen_other_goals(job):
    w,a,t=job
    w.authorize_campaign(campaign='another',initial_plan_id=w.store.get('tasks',t)['plan_id'],max_rounds=1)
    w.pause_automation('another',True)
    w.operator_control('human')
    w.pause_automation('audit',True)
    assert send(w,'当前目标交还并继续后续轮次',no_change=True)['state']=='ready'
    assert not w.store.setting('campaign:audit')['paused']
    assert w.store.setting('campaign:another')['paused']

@pytest.mark.parametrize('mode,paused',[('future',False),('none',True)])
def test_next_change_then_separate_return(job,mode,paused):
    w,a,t=job
    finish(w,t)
    original=w.store.setting('authorization:audit')
    d=dict(kind='parameter',position='左1-1',name='扫描速率',value=.03,target='next',applied=False)
    out=send(w,'下一轮调整，暂时不交还',mode='none',intent='change',changes=[d],return_to_agent=False)
    assert out['state']=='awaiting_return'
    result=send(w,'只交还，先别继续' if paused else '沿用刚才的改动，交还继续',mode=mode,pause_future=paused)
    assert result['state']=='ready' and w.store.setting('campaign:audit')['paused']==paused
    assert w.inspect_plan(result['next_plan_id'])['batch']['分析仪参数']['左1-1']['扫描速率']==.03
    assert w.store.setting('authorization:audit')['max_rounds']==original['max_rounds']
    if paused:
        assert not safe_call(a,'cv_experiment_start',dict(plan_id=result['next_plan_id'],campaign='audit',idempotency_key='blocked'))['ok']

def test_next_sample_preserves_history_and_blocks_old_plan(job):
    w,a,t=job
    finish(w,t)
    s1=a.analyze(t)
    d=dict(kind='sample',position='左1-1',sample_id='B',same_material=True,target='next',applied=True)
    out=send(w,'上一轮结束，现已换同材料B，沿用原预算继续下一轮',intent='change',changes=[d])
    assert out['state']=='ready'
    assert not safe_call(a,'cv_experiment_start',dict(plan_id=w.store.get('tasks',t)['plan_id'],campaign='audit',idempotency_key='bad'))['ok']
    t2=a.start(out['next_plan_id'],'new','audit')['task_id']
    finish(w,t2)
    s2=a.analyze(t2)
    assert s2['sample_context']=={'左1-1':'B'} and s1['sample_context']=={}
    assert a.analyze(t)['historical_context']
    assert not safe_call(a,'cv_experiment_start',dict(plan_id=out['next_plan_id'],campaign='audit',idempotency_key='again'))['ok']
