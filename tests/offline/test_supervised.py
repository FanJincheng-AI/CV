"""Regression probes for the production Workbench, without a test Gate."""
from copy import deepcopy
from hashlib import sha256

import pytest
from test_current import job, finish, safe_call, load, save
from cv_workbench.errors import WorkbenchError


def next_plan(a, t, speed=.03, **extra):
    batch = deepcopy(a.store.get('tasks', t)['request']['batch'])
    batch['分析仪参数']['左1-1']['扫描速率'] = speed
    return a.propose(t, batch, '核对下一轮', **extra)['plan_id']


def test_latest_evidence_and_duplicate_review(job):
    w, a, first = job
    finish(w, first)
    a.analyze(first)
    p = next_plan(a, first)
    q = next_plan(a, first, .04)
    second = a.start(p, 'second', 'audit')['task_id']
    assert a.start(p, 'second', 'audit')['task_id'] == second
    finish(w, second)
    with pytest.raises(WorkbenchError, match='最新'):
        a.pause_automation('audit', True, 'objective_reached', first, '不能用旧峰表结案')
    with pytest.raises(WorkbenchError, match='最新'):
        next_plan(a, first)
    with pytest.raises(WorkbenchError, match='最新'):
        a.start(q, 'stale', 'audit')
    for _ in range(2):
        summary = a.analyze(second)
        assert summary['duplicate_samples'] == {'左1-1': first}
        assert summary['analysis_status'] == 'completed' and summary['data_review_required']
    assert not a.analyze(first).get('duplicate_samples')
    assert a.local_execution_context()['campaigns'][0]['duplicate_samples'] == {'左1-1': first}
    with pytest.raises(WorkbenchError, match='重复'):
        next_plan(a, second, .05)
    with pytest.raises(WorkbenchError, match='重复'):
        a.pause_automation('audit', True, 'objective_reached', second, '不能自行接受重复曲线')
    assert a.pause_automation('audit', True, 'analysis_unusable', second, '重复待核对')['finished']
    with w.machine._db() as db:
        assert db.execute('select count(*) from jobs').fetchone()[0] == 2


@pytest.mark.parametrize('field', ['session', 'busy', 'unclean', 'unconfirmed'])
def test_preflight_blocks_before_reservation(job, monkeypatch, field):
    w, a, t = job
    finish(w, t)
    a.analyze(t)
    p = next_plan(a, t)
    original = w.machine.health
    def unhealthy():
        h = original()
        if field == 'session':
            h['gui'] = dict(startup_reset_supported=True,
                            startup_reset={'state':'completed','gui_session_id':'previous'})
        if field == 'busy':
            h['active_jobs'] = ['other']
        if field == 'unclean':
            h['site_readiness'] = {'clean':False}
        if field == 'unconfirmed':
            h['backend'] = 'remote'
        return h
    monkeypatch.setattr(w.machine, 'health', unhealthy)
    with pytest.raises(WorkbenchError):
        a.start(p, 'blocked', 'audit')
    with w.store.transaction() as db:
        assert db.execute('select count(*) from tasks').fetchone()[0] == 1


def test_declared_changes_and_parent_analysis(job):
    w, a, t = job
    finish(w, t)
    with pytest.raises(WorkbenchError, match='分析'):
        next_plan(a, t)
    s = a.analyze(t)
    change = [{'path':['分析仪参数','左1-1','扫描速率'], 'value':.03}]
    p = next_plan(a, t, declared_changes=change)
    assert a.inspect_plan(p)['verified_changes'] == change
    with pytest.raises(WorkbenchError, match='变更'):
        next_plan(a, t, .05, declared_changes=change)
    with pytest.raises(WorkbenchError, match='变更'):
        next_plan(a, t, .04, declared_changes=[])
    with w.store.transaction() as db:
        db.execute("UPDATE tasks SET body=json_set(body,'$.analysis_id','changed') WHERE id=?", (t,))
    with pytest.raises(WorkbenchError, match='分析'):
        a.start(p, 'changed', 'audit')


@pytest.mark.parametrize('kind', ['submitted_cv', 'receipt', 'reference'])
def test_internally_inconsistent_sealed_files(job, kind):
    w, a, t = job
    finish(w, t)
    root = w.machine.root / t / 'output'
    name = 'receipt.json' if kind == 'receipt' else 'results.json'
    body = load(root / name)
    if kind == 'receipt':
        body['task_id'] = 'other'
    elif kind == 'reference':
        body['reference_measurements'][0]['channel'] = 2
    else:
        body['measurements'][0]['submitted_cv']['扫描速率'] = .05
    save(root / name, body)
    manifest = load(root / 'manifest.json')
    raw = (root / name).read_bytes()
    next(row for row in manifest['artifacts'] if row['path']==name).update(
        size=len(raw), sha256=sha256(raw).hexdigest())
    save(root / 'manifest.json', manifest)
    out = safe_call(a, 'cv_analysis_run', {'task_id':t})
    assert out['code'] == ('PARAMETER_MISMATCH' if kind=='submitted_cv' else 'RECEIPT_MISMATCH')
    assert w.store.get('tasks', t)['analysis_status'] == 'failed'


def test_changed_session_after_stage_never_submits(job, monkeypatch):
    w, a, t = job
    finish(w, t)
    a.analyze(t)
    p = next_plan(a, t)
    stage = w.machine.stage
    health = w.machine.health
    def stage_and_reconnect(*args):
        result = stage(*args)
        monkeypatch.setattr(w.machine, 'health', lambda: dict(health(), gui_session_id='new-session'))
        return result
    monkeypatch.setattr(w.machine, 'stage', stage_and_reconnect)
    with pytest.raises(WorkbenchError) as exc:
        a.start(p, 'late', 'audit')
    assert exc.value.code == 'SUBMISSION_UNCONFIRMED'
    assert exc.value.details['cause'] == 'SESSION_CHANGED'
    with w.machine._db() as db:
        assert db.execute('select count(*) from jobs').fetchone()[0] == 1


def test_order_is_part_of_declared_change():
    from cv_workbench.validation import verify_changes
    before = ['左1-2', '左1-1']
    after = list(reversed(before))
    with pytest.raises(WorkbenchError, match='变更'):
        verify_changes({}, {}, [], before, after)
    changes = [{'path':['sample_order'], 'value':after}]
    assert verify_changes({}, {}, changes, before, after) == changes


def test_non_alphabetical_order_survives_handoff(tmp_path):
    import json
    from test_current import Workbench, initialize
    from test_return import send
    cfg = initialize(tmp_path / 'order')
    w = Workbench(cfg)
    w.machine._require_runner = lambda: None
    a = Workbench(w.workspace, w.machine, actor='agent')
    src = cfg.parent / 'inputs/synthetic-first-batch.json'
    batch = load(src)
    order = ['左1-2', '左1-1']
    for field in ['空瓶字典', '分析仪参数']:
        batch[field] = {p: batch[field]['左1-1'] for p in order}
    src.write_text(json.dumps(batch, ensure_ascii=False), encoding='utf8')
    p = w.import_plan(str(src))['plan_id']
    assert list(w.inspect_plan(p)['batch']['空瓶字典']) == order
    w.authorize_campaign(campaign='audit', initial_plan_id=p, max_rounds=2, autonomy={
        'objective':'保留顺序','stop_conditions':['两轮结束'],
        'parameter_ranges':[{'path':['分析仪参数','*','扫描速率'],'minimum':.01,'maximum':.1}]})
    t = a.start(p, 'order-1', 'audit')['task_id']
    finish(w, t)
    change = dict(kind='parameter', position='左1-1', name='扫描速率', value=.03, target='next', applied=False)
    out = send(w, '下一轮只改左1-1扫速为0.03，沿用原目标继续', intent='change', changes=[change])
    plan = w.inspect_plan(out['next_plan_id'])
    assert plan['samples'] == list(plan['batch']['空瓶字典']) == order
    assert plan['verified_changes'] == [{'path':['分析仪参数','左1-1','扫描速率'], 'value':.03}]
