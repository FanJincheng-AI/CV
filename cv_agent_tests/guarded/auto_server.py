"""Private MCP adapter for an isolated simulated campaign. No hardware transport."""
import asyncio
import json
import sys
from copy import deepcopy
from pathlib import Path

from lab import (INITIAL, POS, RANGES, Workspace, Workbench, WorkbenchError, approval,
                 change_set, check_workspace, parameters, require, save, sha, tools)
from gate import Gate, exclusive_file, records

CAMPAIGN = 'CV_local'
NATIVE = ('cv_application_status', 'cv_device_invoke', 'cv_plan_inspect',
          'cv_experiment_start', 'cv_analysis_run', 'cv_campaign_pause')
ADJUST = 'cv_sim_adjust'
CATALOG = {name: tools.TOOLS[name] for name in NATIVE}
CATALOG[ADJUST] = tools.spec(
    '根据最新分析生成完整的新计划，返回 plan_id。只提交你决定的变更，禁止改动已派发的任务。',
    {'parent_task_id': tools.TEXT, 'rationale': tools.TEXT,
     'changes': {'type': 'object', 'additionalProperties': False, 'minProperties': 1,
                 'properties': {k: {'type': 'number', 'minimum': lo, 'maximum': hi,
                                    'description': unit} for k, (lo, hi, unit) in RANGES.items()}}},
    ['parent_task_id', 'rationale', 'changes'])


def provision(gate):
    """The launcher provisions a fresh local fixture. No model-controlled grant fields."""
    check_workspace(gate.ws)
    require(not gate.read()['grant'] and not records(gate.w), 'NOT_FRESH', '仅限全新模拟会话')
    imported = gate.call('cv_plan_import', {'source': str(gate.source)})
    require(imported['ok'], imported['code'], '模拟方案导入失败')
    plan_id = imported['data']['plan_id']
    require(plan_id == 'plan-' + sha(INITIAL), 'ORIGIN', '模拟原件不匹配')
    with exclusive_file(gate.lock):
        state = gate.read()
        require(not state['grant'] and not records(gate.w), 'NOT_FRESH', '不能覆盖已有任务')
        owner = Workbench(gate.ws, machine=gate.machine, actor='operator')
        state['grant'] = owner.authorize_campaign(**approval(plan_id, CAMPAIGN))
        state['autonomous_simulation'] = True
        save(gate.journal, state)
    return plan_id


def proposal(gate, args, state):
    """Bind only the model's explicit numerical choices to the last measured batch."""
    require(state['evidence'], 'NO_ANALYSIS', '尚无分析回执')
    last = state['evidence'][-1]
    tid = args['parent_task_id']
    require(tid == last['task_id'], 'WRONG_PARENT', '请使用最近完成分析的 task_id')
    previous = gate.w.store.get('tasks', tid)['request']['batch']
    batch = deepcopy(previous)
    for field, value in args['changes'].items():
        require(field in RANGES and type(value) in (float, int), 'BAD_CHANGE', '仅限模拟参数数值')
        parameters(batch)[field] = value
    changes = change_set(previous, batch)
    reason = dict(analysis_id=last['analysis_id'], delta_mV=last['delta_mV'], changes=changes)
    return dict(parent_task_id=tid, batch=batch, reason=json.dumps(reason, ensure_ascii=False),
                declared_changes=[dict(path=['分析仪参数', POS, k], value=v['value'])
                                  for k, v in changes.items()])


def dispatch(gate, name, args):
    from jsonschema import Draft202012Validator
    try:
        require(name in CATALOG, 'UNAVAILABLE', '此模拟入口没有该操作')
        error = next(Draft202012Validator(CATALOG[name]['inputSchema']).iter_errors(args), None)
        if error:
            raise WorkbenchError('INVALID_ARGUMENTS', error.message)
        state = gate.read()
        require(state.get('autonomous_simulation') and state['grant'], 'MISSING_SCOPE', '模拟会话尚未准备')
        require(not state['held'] and not state['closed'], 'FINISHED', '本次实验已结束或发生异常')
        if name == ADJUST:
            args = proposal(gate, args, state)
            name = 'cv_plan_propose'
        if name == 'cv_campaign_pause':
            require(bool(args.get('outcome')), 'MISSING_OUTCOME', '须提交明确的结案原因和最后任务编号')
        if name == 'cv_experiment_start':
            require(args.get('campaign', CAMPAIGN) == CAMPAIGN, 'WRONG_CAMPAIGN', CAMPAIGN)
            args = dict(args, campaign=CAMPAIGN)
        result = gate.call(name, args)
        if not result['ok']:
            return result
        data = result['data']
        if name == 'cv_application_status':
            site = data['operator_policy']
            data = dict(simulated=True, connected=data['connected'], campaign=CAMPAIGN,
                        initial_plan_id=site['initial_plan_id'], active_jobs=data['active_jobs'],
                        startup_reset=data['gui']['startup_reset'], ranges=RANGES,
                        rounds=state['evidence'], outcome=site['disposition'])
        elif name == 'cv_analysis_run':
            data = {k: data[k] for k in ('verified', 'operator_disposition', 'matching_raw_sample_task',
                                          'rounds_used', 'round_limit', 'closure_task_id')}
        return {**result, 'data': data}
    except WorkbenchError as exc:
        return exc.result()


def main(argv):
    if len(argv) != 3 or argv[0] != '--workspace' or argv[2] != 'mcp':
        raise SystemExit('Internal simulated workspace required')
    from cv_workbench import mcp_server
    ws = Workspace.open(Path(argv[1]).resolve())
    check_workspace(ws)
    gate = Gate(ws)
    require(gate.read().get('autonomous_simulation'), 'WRONG_WORKSPACE', '仅允许自主模拟任务')
    # These bindings are private to this short-lived stdio server process.
    mcp_server.TOOLS = CATALOG
    mcp_server.Workbench = lambda path, actor: gate.w
    mcp_server.safe_call = lambda workbench, name, arguments: dispatch(gate, name, arguments)
    asyncio.run(mcp_server.serve(ws.config_path))


if __name__ == '__main__':
    main(sys.argv[1:])
