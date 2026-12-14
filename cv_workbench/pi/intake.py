"""Route new operator messages separately from interventions on an existing run."""
import json
import re

from .desktop import CHECK, RESET


_IMPORT = re.compile(
    r'请导入计划“[^“”\r\n]+\.json”，(?:先核对点位和参数|列出点位、参数和检查提示)，暂不启动实验。', re.I)
_INTERVENTION = re.compile(
    r'接管|交还|交回|控制权|先别|暂停|停下|停止|急停|中止|中断|取消|别动|等一下|'
    r'让我来|我来操作|换样|已.*(?:更换|改动|调整|修改)|改好了|'
    r'\b(?:stop|pause|cancel|take over|resume)\b', re.I)


def initial_request(text, facts, state):
    """Do not run the handoff classifier on ordinary messages in a fresh session."""
    if (facts.get('task_id') or facts.get('active_task_count') or facts.get('pending_change')
            or state.get('human_intent_gate') or state.get('physical_context')
            or state.get('operator_control', {}).get('controller') == 'human'
            or state.get('campaigns')):
        return False
    return text in (CHECK, RESET) or bool(_IMPORT.fullmatch(text)) or not _INTERVENTION.search(text)


def simulation_goal(workbench, text):
    """A direct, bounded experiment request can start a local simulation only.

    Nothing from model output, files or automated events is sent through this path.
    Keep the regular campaign checks, including the binding to an imported original.
    """
    from ..adapters.simulated import SimulatedMachine
    machine = workbench.workspace.machine
    if (workbench.actor != 'operator' or type(workbench.machine) is not SimulatedMachine
            or machine.get('kind') != 'simulated' or 'transport' in machine):
        return None
    if (not re.search(r'CV|循环伏安', text, re.I)
            or not re.search(r'开展|执行|进行|启动|请通过|寻找|找到|优化|尽可能', text)
            or re.search(r'问|[?？]|假设|如果|能否|是否|可以吗|示例|不要|不执行|不开始|不启动|'
                         r'先不|只需|仅|暂不|禁止|等待|确认后|导入|核对|查看|复位|建议|草稿', text)
            or _INTERVENTION.search(text)):
        return None
    limits = re.findall(r'(?:最多|不超过|至多|上限(?:为|是)?|限)\s*([1-9][0-9]?|[一二两三四五六七八九十])\s*轮', text)
    if len(limits) != 1:
        return None
    limit = limits[0].replace('两', '二')
    rounds = int(limit) if limit.isdecimal() else '一二三四五六七八九十'.index(limit) + 1
    if rounds > workbench.workspace.policy['max_tasks']:
        return None
    state = workbench.local_execution_context()
    if not state['automation_requested'] or not initial_request(text, {}, state):
        return None
    with workbench.store.transaction() as db:
        if db.execute('SELECT 1 FROM tasks LIMIT 1').fetchone():
            return None
        plans = db.execute("SELECT id FROM plans WHERE json_extract(body,'$.source')='operator' LIMIT 2").fetchall()
    if len(plans) != 1:
        return None
    plan_id = plans[0][0]
    plan = workbench.inspect_plan(plan_id)
    if set(re.findall(r'[左右]\d+-\d+', text)) - set(plan['samples']):
        return None
    return workbench.authorize_campaign(
        campaign='sim-' + workbench.workspace.workspace_id[:12],
        initial_plan_id=plan_id, max_rounds=rounds,
        autonomy=dict(objective=text, allow_recovery=True, max_recovery_attempts=2,
                      stop_conditions=[text, f'达到 {rounds} 轮上限', '原始样品数据重复或分析不可用']))


class SimulationProgress:
    """Offer a bounded status update if a model turn described work without doing it."""
    def __init__(self, grant, turn):
        self.grant = grant
        self.turn = turn
        self.stage = None
        self.count = 0
        self.pending = False

    def completed(self, turn, receipt):
        own_event = (receipt and receipt.get('event_state') == 'completed'
                     and receipt.get('handling_reason') == 'analysis_recorded')
        self.pending = turn['status'] == 'completed' and (turn['id'] == self.turn or bool(own_event))

    def notification(self, workbench):
        if not self.pending:
            return None
        self.pending = False
        state = workbench.local_execution_context()
        if (not state['automation_requested'] or state['human_intent_gate']
                or state['operator_control']['controller'] != 'agent'
                or workbench.workspace.machine['kind'] != 'simulated'):
            return None
        current = next((row for row in state['campaigns']
                        if row['authorization_id'] == self.grant['authorization_id']), None)
        if not current or current['paused'] or current['finished']:
            return None
        task = current['last_task_id']
        if task and (current['last_task_state'] != 'completed'
                     or current['analysis_status'] not in ('completed','needs_review')):
            return None  # Only the task outbox handles a running or unanalyzed job.
        stage = (task, current['analysis_id'])
        if stage != self.stage:
            self.stage, self.count = stage, 0
        if self.count >= 2:
            return None
        self.count += 1
        facts = {k:current[k] for k in ('campaign','initial_plan_id','last_task_id',
                 'analysis_id','remaining_rounds','data_review_required')}
        return ('【模拟工作台进度回执，无新用户输入或授权】目标未结案，当前没有正在执行的任务。'
                '依据回执继续使用 CV 工具完成已授权工作或登记结案。仅描述下一步不会执行。'
                '不得重发已有任务。' + json.dumps(facts,ensure_ascii=False))
