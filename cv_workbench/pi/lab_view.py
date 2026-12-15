"""Read-only desktop projections of local records. No machine or model calls."""
from contextlib import closing
import json
import re
import sqlite3

from ..reporting import OUTCOMES, _record, num
from .presentation import STATES, export_notice


def stages(task, issue=None):
    """Never infer completion of a stage from a pause or a failed submission."""
    state = task.get('state')
    analysis = task.get('analysis_status')
    steps = ['任务提交', '仪器执行', '结果收集', '峰值分析']
    states = ['waiting'] * len(steps)
    if state == 'completed':
        states[:3] = ['done'] * 3
        if task.get('invalidated_by_intervention') or issue:
            states[3] = 'error'
        elif analysis == 'needs_review' or task.get('duplicate_samples'):
            states[3] = 'review'
        elif analysis in ('failed', 'invalidated'):
            states[3] = 'error'
        elif analysis == 'completed':
            states[3] = 'done'
        elif analysis == 'running':
            states[3] = 'active'
    elif state in ('collecting', 'running', 'enqueuing', 'source_accepted', 'queued'):
        stage = 2 if state == 'collecting' else 1 if state == 'running' else 0
        states[:stage] = ['done'] * stage
        states[stage] = 'active'
    else:
        # A failed receipt doesn't necessarily identify which physical step failed.
        steps[0] = STATES.get(state, '待确认')
        states[0] = 'active' if state == 'submission_pending' else 'error'
    return list(zip(steps, states))


def status(task):
    if task.get('invalidated_by_intervention'):
        return '现场变更 · 已失效'
    if task['state'] != 'completed':
        return STATES.get(task['state'], '状态待确认')
    if task.get('duplicate_samples'):
        return '数据待复核'
    return {'completed': '分析完成', 'running': '分析中', 'needs_review': '数据待复核',
            'failed': '分析失败', 'invalidated': '分析失效'}.get(task.get('analysis_status'), '执行完成 · 待分析')


def _summary(task):
    positions = task['request'].get('sample_order') or []
    pos = positions[0] if positions else '未指定'
    params = task['request']['batch']['分析仪参数'].get(pos, {})
    rate = params.get('扫描速率')
    return dict(tid=task['task_id'], campaign=task['campaign'], number=task['round'],
                name=pos if len(positions) < 2 else f'{pos} 等 {len(positions)} 个样品',
                rate='—' if rate is None else str(rate) + ' V/s', status=status(task))


def snapshot(workbench, selected=None, previous=None):
    """Take one SQLite snapshot and release it before checking downloads."""
    with closing(sqlite3.connect(workbench.store.path, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        rows = []
        task = None
        for (raw,) in db.execute('SELECT body FROM tasks ORDER BY rowid DESC'):
            t = json.loads(raw)
            if not re.fullmatch('[a-f0-9]{32}', t.get('task_id', '')):
                continue
            rows.append(_summary(t))
            if task is None or selected == t['task_id']:
                task = t
        if task is None:
            return {'history': [], 'stamp': ()} if previous != () else None

        def setting(name):
            result = db.execute('SELECT body FROM settings WHERE key=?', (name + ':' + task['campaign'],)).fetchone()
            return json.loads(result[0]) if result else {}

        grant = setting('authorization')
        close = setting('campaign')
        result = db.execute('SELECT body FROM plans WHERE id=?', (task['plan_id'],)).fetchone()
        plan = json.loads(result[0]) if result else {}
    stamp = (rows, task, grant, close, plan)
    if previous == stamp:
        return None
    ready = task.get('analysis_status') in ('completed', 'needs_review')
    entry = _record(workbench.workspace.root, task, plan) if ready else {}
    issue = entry.get('issue')
    warnings = list(entry.get('warnings', []))
    if task.get('invalidated_by_intervention'):
        issue = '测量时现场发生变更，历史数据仅供审计。'
    if issue:
        warnings.insert(0, issue)
    if task.get('duplicate_samples'):
        warnings.append('样品文件与历史记录相同，不能据此判断优化有效。')
    if task.get('state') in ('failed', 'unknown', 'stopped', 'cancelled', 'awaiting_operator'):
        reason = task.get('remote', {}).get('reason')
        if reason:
            warnings.append(export_notice(reason, task['task_id']))
    if task.get('analysis_error'):
        warnings.append(str(task['analysis_error'].get('message') or '分析失败，请核对原任务。'))
    current_grant = task.get('authorization_id') == grant.get('authorization_id')
    info = _summary(task)
    if issue and not task.get('invalidated_by_intervention'):
        info['status'] = '校验异常'
    return dict(history=rows, current=info, stamp=stamp, steps=stages(task, issue),
                measurements=entry.get('rows', []), warnings=warnings,
                cap=grant.get('max_rounds') if current_grant else None,
                objective=(grant.get('autonomy') or {}).get('objective') if current_grant else None,
                reason=plan.get('reason'), parameters=task['request']['batch']['分析仪参数'],
                close=close if close.get('task_id') == task['task_id'] else {})


def describe(data, view, transcript):
    """Present persisted evidence without fabricating or replaying a conversation."""
    view.configure(state='normal')
    view.delete('1.0', 'end')
    view.configure(state='disabled')
    if not data.get('history'):
        transcript.notice('本轮记录', '尚无任务。导入 JSON 后，可以用自然语言描述实验目标。')
        return
    record = data['current']
    title = f"第 {record['number']} 轮   /   {record['name']}   ·   {record['status']}"
    close = data['close']
    if close:
        outcome = OUTCOMES.get(close.get('outcome'), '已结束' if close.get('finished') else '已暂停')
        label = '结案记录' if close.get('finished') or close.get('outcome') else '暂停记录'
        transcript.section(label + '　·　' + outcome, close.get('reason'), reply=True)
    transcript.section('运行轨迹　·　' + title, data.get('objective') or '本轮未保存目标描述。')
    if data['reason']:
        transcript.notice('方案说明', data['reason'], formatted=True)
    for warning in data['warnings']:
        transcript.notice('需要核对', warning, 'error')
    for row in data['measurements']:
        gap = num(row['gap'])
        values = [f"扫描速率  {row['params'].get('扫描速率','—')} V/s      ΔEp  {gap} mV"]
        for peak in row.get('peaks', []):
            kind = {'oxidation': '氧化峰', 'reduction': '还原峰'}.get(peak.get('peak_type'), '峰')
            values.append(f"{kind}   {num(peak.get('E_raw_mV_auto'),True)} mV      "
                          f"{num(peak.get('E_vs_DmFc_mV_auto'),True)} mV vs DmFc      "
                          f"{num(peak.get('I_auto_mA'),True)} mA")
        transcript.notice(row['position'] + '   /   峰值明细', '\n'.join(values), 'agent')
    for pos, params in data['parameters'].items():
        transcript.notice(pos + '   /   提交参数', '\n'.join(f'{k}    {v}' for k,v in params.items()))
    transcript.notice('任务编号', record['tid'])
    view.yview_moveto(0)
