"""The GUI must accept an initial plan and goal without fabricating operator replies."""
from dataclasses import replace
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cv_workbench.interventions import context
from cv_workbench.pi.desktop import CHECK, RESET
from cv_workbench.pi.intake import initial_request, simulation_goal, SimulationProgress
from cv_workbench.service import Workbench
from cv_workbench.tools import safe_call
from cv_workbench.workspace import initialize
from test_current import finish, job


GOAL = '请通过最多 3 轮 CV 实验，找到使左1-1的峰差不超过100 mV的条件。'


@pytest.fixture
def bench(tmp_path):
    return Workbench(initialize(tmp_path/'gui'))


def imported(w):
    source = w.workspace.config_path.parent/'inputs/synthetic-first-batch.json'
    return w.import_plan(str(source))['plan_id']


@pytest.mark.parametrize('text', [
    '请导入计划“E:/测试/L1-blank.json”，先核对点位和参数，暂不启动实验。',
    '请导入计划“E:/测试/L1-blank.json”，列出点位、参数和检查提示，暂不启动实验。',
    RESET, CHECK, GOAL,
])
def test_initial_input_is_not_an_intervention(bench, text):
    assert initial_request(text, context(bench), bench.local_execution_context())
    assert simulation_goal(bench, text) is None
    assert not bench.local_execution_context()['campaigns']


@pytest.mark.parametrize('text', ['我要接管一下', '先别继续，暂停', '请停止实验', '我已经换样了', '把控制权交还给Agent'])
def test_operator_instructions_keep_the_handoff_path(bench, text):
    assert not initial_request(text, context(bench), bench.local_execution_context())


@pytest.mark.parametrize('text', [
    '能否开展最多 3 轮 CV 实验？', '请先不要进行 CV 实验，最多 3 轮',
    '请开展 CV 实验', '请做最多4轮CV实验，找到峰差最小的条件',
    '请对右5-5开展最多三轮 CV 实验', '请开展最多 2 轮 CV 实验，然后最多 3 轮',
])
def test_no_implicit_grant_for_ambiguous_inputs(bench, text):
    imported(bench)
    assert simulation_goal(bench, text) is None


def test_local_goal_is_bound_once_to_actual_import(bench):
    original = imported(bench)
    grant = simulation_goal(bench, GOAL)
    assert grant['initial_plan_id'] == original and grant['max_rounds'] == 3
    assert grant['autonomy']['objective'] == GOAL
    assert simulation_goal(bench, GOAL) is None
    assert not initial_request(GOAL, context(bench), bench.local_execution_context())
    assert bench.local_execution_context()['campaigns'][0]['used_rounds'] == 0


@pytest.mark.parametrize('case', ['rpc', 'transport', 'agent', 'takeover', 'pending', 'paused', 'ambiguous'])
def test_simulation_scope_does_not_override_control_or_other_backends(bench, case):
    imported(bench)
    if case == 'rpc':
        bench.workspace = replace(bench.workspace, machine={'kind':'rpc'})
    if case == 'transport':
        bench.workspace = replace(bench.workspace, machine={'kind':'simulated','transport':{'kind':'ssh'}})
    if case == 'agent':
        bench = Workbench(bench.workspace, actor='agent')
    if case == 'takeover':
        bench.operator_control('human')
    if case == 'pending':
        bench.store.set_setting('human_intent_gate', {'state':'needs_clarification'})
    if case == 'paused':
        bench.store.set_setting('pi_auto_events_enabled', False)
    if case == 'ambiguous':
        new = bench.workspace.config_path.parent/'inputs/second.json'
        new.write_bytes((new.parent/'synthetic-first-batch.json').read_bytes()+b'\n')
        bench.import_plan(str(new))
    assert simulation_goal(bench, GOAL) is None
    assert not bench.local_execution_context()['campaigns']


def test_progress_never_reissues_a_task_or_user_reply(bench):
    imported(bench)
    grant = simulation_goal(bench, GOAL)
    progress = SimulationProgress(grant, 'goal')
    def wake(turn='goal'):
        progress.completed({'id':turn,'status':'completed'}, None)
        return progress.notification(bench)
    assert wake('unrelated') is None
    assert '无新用户输入' in wake()
    assert progress.notification(bench) is None
    assert wake() and wake() is None
    assert bench.local_execution_context()['campaigns'][0]['used_rounds'] == 0


def test_progress_stops_when_operator_takes_control(bench):
    imported(bench)
    progress = SimulationProgress(simulation_goal(bench, GOAL), 'test')
    progress.completed({'id':'test','status':'completed'}, None)
    bench.operator_control('human')
    assert progress.notification(bench) is None


def test_numeric_changes_go_through_the_normal_analysis_and_parent_checks(job):
    w, agent, tid = job
    finish(w,tid)
    original = w.store.get('tasks',tid)['request']['batch']
    rate = original['分析仪参数']['左1-1']['扫描速率']
    value = .02 if rate != .02 else .03
    args = dict(parent_task_id=tid,batch={},reason='分析后调整扫速',
                analyzer_changes=[dict(position='左1-1',parameter='扫描速率',value=value)])
    assert safe_call(agent,'cv_plan_propose',args)['code']=='ANALYSIS_REQUIRED'
    agent.analyze(tid)
    result = safe_call(agent,'cv_plan_propose',args)
    assert result['ok'], result
    plan = agent.inspect_plan(result['data']['plan_id'])
    assert plan['verified_changes']==[{'path':['分析仪参数','左1-1','扫描速率'],'value':value}]
    assert plan['batch']['分析仪参数']['左1-1']['扫描速率']==value
    assert w.store.get('tasks',tid)['request']['batch']==original


@pytest.mark.parametrize('case', ['remote', 'empty', 'unknown', 'repeat', 'mixed', 'boolean'])
def test_do_not_guess_or_apply_ambiguous_changes(job, case):
    w, agent, tid = job
    change = dict(position='左1-1',parameter='扫描速率',value=.02)
    args = dict(parent_task_id=tid, batch={}, reason='改成 0.02', analyzer_changes=[change])
    if case=='remote':
        agent.workspace=replace(agent.workspace, machine={'kind':'rpc'})
    if case=='empty': args['analyzer_changes'] = [{}]
    if case=='unknown': change['parameter']='未知参数'
    if case=='repeat': args['analyzer_changes'].append(change.copy())
    if case=='mixed': args['declared_changes']=[]
    if case=='boolean': change['value']=True
    assert safe_call(agent,'cv_plan_propose',args)['code']=='INVALID_ARGUMENTS'
