"""Cross-check workbench evidence. No test target, instrument settings or model here."""
import json

from .authorization import differences, equivalent, MISSING
from .errors import WorkbenchError
from .storage import digest


def check_reset(health, *, requesting=False):
    gui = health.get('gui') or {}
    reset = gui.get('startup_reset')
    if reset is not None:
        if (not isinstance(reset,dict) or reset.get('state') != 'completed'
                or reset.get('gui_session_id') != health['gui_session_id']):
            raise WorkbenchError('RESET_STATUS_UNKNOWN','已有复位未完成、失败或会话不符，请先核对原记录，不重复复位')
    elif (not requesting and gui.get('startup_reset_supported')
          and health.get('backend')=='v15_gui' and health.get('startup_reset_optional') is not True):
        raise WorkbenchError('STARTUP_RESET_REQUIRED','当前 B 端仍强制启动复位。请使用含复位的指令，或升级到支持可选复位的入口。未提交。')


def check_ready(health, *, requesting_reset=False):
    gui = health.get('gui') or {}
    check_reset(health, requesting=requesting_reset)
    if not health.get('connected') or health['collaboration']['device_authority'] != 'agent':
        raise WorkbenchError('MACHINE_NOT_READY', '连接或现场控制权未确认，不能派发新任务')
    if (health.get('execution_ready', True) is not True or health.get('active_jobs')
            or any(gui.get(k) for k in ('active_task', 'queue_processing', 'queue_pending', 'abandoned', 'paused'))):
        raise WorkbenchError('MACHINE_NOT_READY', '执行端未就绪或仍有旧任务，先核对原任务')
    # Older B endpoints lack this optional extension. Never synthesize positive readings.
    site = health.get('site_readiness', {})
    if not isinstance(site, dict) or any(v is not True for v in site.values()):
        raise WorkbenchError('SITE_HOLD', '现场状态未放行，核对样品、耗材、清洗及归位回执')


def latest(db, campaign):
    # The caller holds the same write transaction used to reserve or close the task.
    tasks = (json.loads(row[0]) for row in db.execute('SELECT body FROM tasks'))
    return max((t for t in tasks if t['campaign'] == campaign), key=lambda t: t['round'], default=None)


def check_parent(parent, latest_task, analysis_id, autonomous):
    if not latest_task or parent['task_id'] != latest_task['task_id']:
        raise WorkbenchError('STALE_PARENT', '请使用当前目标最新任务，不能从历史轮次分叉')
    parent = latest_task
    if (parent.get('invalidated_by_intervention') or parent['state'] != 'completed'
            or parent.get('analysis_id') != analysis_id):
        raise WorkbenchError('STALE_ANALYSIS', '父任务状态或分析已变化，请核对最新分析')
    if autonomous:
        if parent.get('duplicate_samples'):
            raise WorkbenchError('DUPLICATE_SAMPLE', '原始样品曲线重复，请人工核对或登记分析不可用')
        if not analysis_id or parent.get('analysis_status') != 'completed':
            raise WorkbenchError('ANALYSIS_REQUIRED', '自主续轮前请完成并核对上一轮分析')


def verify_changes(before, after, declared, previous_order=None, next_order=None):
    changes = []
    for path, value in sorted(differences(before, after), key=lambda pair: pair[0]):
        entry = {'path': list(path)}
        if value is MISSING:
            entry['removed'] = True
        else:
            entry['value'] = value
        changes.append(entry)
    if previous_order is not None and next_order is not None and previous_order != next_order:
        changes.append({'path': ['sample_order'], 'value': next_order})
    if declared is not None:
        if (not isinstance(declared, list) or len(declared) != len(changes)
                or not all(any(equivalent(d, change) for d in declared) for change in changes)):
            raise WorkbenchError('INTENT_MISMATCH', '声明的变更与完整方案实际差异不符')
    return changes


def verify_result(task, manifest, result, receipt):
    """Bind both curves to the downloaded manifest and to the original submission."""
    request = task['request']
    def require(condition):
        if not condition:
            raise WorkbenchError('RECEIPT_MISMATCH', '执行回执、样品、参比或清单与任务不一致')
    require(isinstance(receipt, dict) and isinstance(result, dict))
    require(result.get('job_id') == receipt.get('task_id') == task['task_id']
            and receipt.get('plan_sha256') == result.get('plan_sha256') == request['plan_sha256']
            and request['plan_sha256'] == digest(request['batch'])
            and receipt.get('producer_finished') is True and receipt.get('queue_idle') is True
            and receipt.get('state', 'completed') == result.get('status') == 'completed'
            and receipt.get('gui_session_id', request['gui_session_id']) == request['gui_session_id'])
    artifacts = {r['path']: r for r in manifest['artifacts']}
    for name, role in [('results.json', 'execution'), ('receipt.json', 'receipt')]:
        require(artifacts.get(name, {}).get('role') == role)
    hashes, channels = {}, {}
    positions = set(request['sample_order'])
    for name, role in [('measurements', 'sample'), ('reference_measurements', 'reference')]:
        rows = result.get(name)
        require(isinstance(rows, list) and len(rows) == len(positions) and positions)
        seen = set()
        for row in rows:
            require(isinstance(row, dict) and isinstance(row.get('file'), str))
            item = artifacts.get(row['file'], {})
            pos = row.get('position')
            require(isinstance(pos, str) and pos in positions and pos not in seen)
            seen.add(pos)
            require(item.get('role') == role and item.get('sha256') == row.get('sha256')
                    and all(item.get(k) == row.get(k) for k in ('position','channel','potential_unit','current_unit')))
            pair = (row.get('group'), row.get('channel'))
            require(all(type(v) is int and v > 0 for v in pair))
            if role == 'sample':
                if not equivalent(row.get('submitted_cv'), request['batch']['分析仪参数'][pos]):
                    raise WorkbenchError('PARAMETER_MISMATCH', '样品回执中的提交参数与计划不一致')
                hashes[pos] = row['sha256']
                channels[pos] = pair
            else:
                require(pair == channels[pos])
    return hashes


def annotate_duplicates(store, task, hashes, summary):
    # Preserve v9's own verdict. A valid numerical result may still repeat an earlier file.
    matches = {}
    with store.transaction() as db:
        for row in db.execute('SELECT body FROM tasks ORDER BY rowid'):
            old = json.loads(row[0])
            if old['campaign'] != task['campaign'] or old['round'] >= task['round']:
                continue
            for pos, sha in hashes.items():
                if (old.get('sample_hashes', {}).get(pos) == sha and
                        old.get('sample_context', {}).get(pos) == task.get('sample_context', {}).get(pos)):
                    matches[pos] = old['task_id']
    return {**summary, 'sample_hashes': hashes, 'duplicate_samples': matches,
            'data_review_required': bool(matches)}
