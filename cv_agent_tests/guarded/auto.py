"""Non-interactive Pi / Codex driver for the isolated, synthetic CV workbench."""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from queue import Empty
from urllib.parse import urlsplit

from dotenv import dotenv_values

from lab import (CV, GOAL, RUNS, Workspace, WorkbenchError, initialize, prepare, save,
                 start_worker, require)
from gate import Gate, records, disposition
from auto_server import CATALOG, provision
from cv_workbench.pi import runtime
from cv_workbench.pi.client import CodexClient
from cv_workbench.pi.host import cv_tools_ready
from cv_workbench.pi.presentation import result_summary
from verify import verify

SCENES = ('hit_second', 'distinct', 'constant', 'hit_first', 'machine_error', 'reset_failure')
INSTRUCTIONS = """你是本地合成 CV 工作台的实验 Agent。独立完成目标。已有独立模拟任务 CV_local 和不可修改的首轮原件。
只使用当前 cv 服务提供的工具，不读取本地文件，不使用其他服务。不询问人员，不推断真实电化学效果。
状态中的 initial_plan_id 是已导入的首轮。每份完整方案提交前核对其内容，每个新任务使用不同的幂等键。
首次实验要求工作台已就绪且有本会话的启动复位回执。已提交的任务不能修改或重复派发。
实际提交后结束当前回合，宿主会送达完成事件，不轮询。在完成事件后分析原任务。
根据真实返回的峰差、当前参数和历史自主选择后续参数。cv_sim_adjust 接收当前任务编号、调整依据和数值变化，
工作台据此生成完整新方案。调整数值使用 JSON 数字。不得重复以前的条件。
分析结果的 operator_disposition 非空时必须使用该结果登记结案，并使用最新的 task_id 和 paused=true。
工具成功回执才代表执行，不能以文字承诺替代工具调用。结案后用中文简述各轮结果和限制。"""


def settings():
    values = dotenv_values(CV / '.env', encoding='utf-8-sig', interpolate=False)
    def get(key):
        return (os.environ.get(key) or values.get(key) or '').strip()
    url, model, key = map(get, ('CV_BASE_URL', 'CV_MODEL', 'CV_MODEL_API_KEY'))
    endpoint = urlsplit(url)
    require(endpoint.scheme == 'https' and endpoint.hostname and not endpoint.username
            and not endpoint.password and not endpoint.query and not endpoint.fragment
            and model and key, 'CONFIG', '请检查本地 .env 中的 HTTPS 网关、模型和密钥')
    exe = get('CV_CODEX_EXE') or f'runtime/codex-{runtime.PINNED_VERSION}/bin/codex.exe'
    return url, model, key, (CV / exe).resolve()


def observation(gate):
    """Facts for the same agent after a turn. Never dispatch or choose an adjustment here."""
    state = gate.read()
    tasks = records(gate.w)
    require(not state['held'], 'SIM_HOLD', str(state['held']))
    if state['closed']:
        return {'closed': state['closed']}
    gate.w.guard_agent()
    ev = state['evidence']
    info = dict(rounds_submitted=len(tasks), rounds_analyzed=len(ev),
                status_checked=state['checked'], reset_completed=bool(state.get('reset_id')),
                last_review=state.get('review'), outcome=disposition(ev))
    if tasks:
        tid = tasks[-1]['task_id']
        status = gate.w.task_status(tid)
        require(not status.get('stale') and status['state'] in
                ('queued', 'source_accepted', 'enqueuing', 'running', 'collecting', 'completed'),
                'TASK_HOLD', '任务状态异常，禁止再次派发：' + status['state'])
        info.update(task_id=tid, task_state=status['state'])
    if ev:
        info.update(delta_mV=ev[-1]['delta_mV'], last_analysis_id=ev[-1]['analysis_id'])
    return info


def await_completion(gate, deadline):
    while True:
        info = observation(gate)
        if info.get('task_state') in (None, 'completed'):
            return info
        require(time.monotonic() < deadline, 'TIMEOUT', '等待原任务超时，不重复派发')
        time.sleep(.15)


def turn(client, thread, text, deadline, log, gate):
    result = client.request('turn/start', {'threadId': thread, 'input': [{'type': 'text', 'text': text}]})
    turn_id = result['turn']['id']
    log('turn', id=turn_id)
    while time.monotonic() < deadline:
        try:
            event = client.events.get(timeout=.3)
        except Empty:
            continue
        method, params = event.get('method'), event.get('params', {})
        if method == 'client/closed':
            raise WorkbenchError('CLIENT_CLOSED', '模型连接已结束')
        if 'id' in event:
            log('unexpected_request', method=method)
            raise WorkbenchError('INTERACTION', '出现未预期的交互请求，未代答')
        if params.get('threadId', thread) != thread:
            continue
        item = params.get('item', {})
        if method == 'item/started' and item.get('type') == 'mcpToolCall':
            log('call', name=item.get('tool'), args=item.get('arguments'))
        elif method == 'item/completed':
            kind = item.get('type')
            if kind == 'mcpToolCall':
                ok, summary = result_summary(item)
                log('result', name=item.get('tool'), ok=ok, ms=item.get('durationMs'), message=summary[:320])
                if not ok:
                    held = gate.read().get('held')
                    require(not held, 'SIM_HOLD', str(held))
                require('approval policy is never' not in summary, 'MCP_POLICY', '模拟工具策略未生效')
            elif kind == 'agentMessage':
                log('message', text=item.get('text', ''))
            elif kind in ('commandExecution', 'fileChange', 'webSearch'):
                raise WorkbenchError('UNEXPECTED_ACTION', kind)
        elif method == 'error':
            log('model_notice', message=str(params.get('error', {}).get('message', ''))[:240])
        elif method == 'turn/completed' and params['turn']['id'] == turn_id:
            status = params['turn']['status']
            log('turn_end', status=status)
            require(status == 'completed', 'TURN_FAILED', '模型回合异常结束，保留原任务')
            return
    raise WorkbenchError('TIMEOUT', '模型回合超时，保留原任务')


def drive(client, folder, gate, log):
    client.initialize()
    thread = client.request('thread/start', dict(cwd=str(folder), approvalPolicy='never',
                            sandbox='read-only', ephemeral=True, developerInstructions=INSTRUCTIONS))['thread']['id']
    tools = cv_tools_ready(client, thread).get('tools', {})
    require(set(tools) == set(CATALOG), 'MCP_TOOLS', '模拟工具清单不符')
    deadline = time.monotonic() + 600
    last, idle = None, 0
    text = GOAL
    log('goal', text=text)
    for _ in range(16):
        turn(client, thread, text, deadline, log, gate)
        info = await_completion(gate, deadline)
        log('observation', **info)
        if info.get('closed'):
            return info['closed']
        idle = idle + 1 if info == last else 0
        require(idle < 3, 'STALLED', '多次回合没有产生新回执')
        last = info
        text = '工作台自动事件，未收到新的用户输入。任务尚未结案，请根据实际回执继续执行。' + json.dumps(info, ensure_ascii=False)
    raise WorkbenchError('TURN_LIMIT', '已达到自动回合上限')


def run(scenario):
    url, model, key, exe = settings()
    batch = RUNS / datetime.now().strftime('auto-%Y%m%d-%H%M%S-%f')
    case = batch / '01'
    case.mkdir(parents=True)
    started = time.monotonic()
    secrets = (key, urlsplit(url).hostname)

    def log(event, **fields):
        row = dict(sec=round(time.monotonic()-started, 3), event=event, **fields)
        line = json.dumps(row, ensure_ascii=False)
        for value in secrets:
            line = line.replace(value, '[hidden]')
        with (case/'trace.jsonl').open('a', encoding='utf8') as file:
            print(line, file=file)
        item = json.loads(line)
        label = item.get('text') or item.get('message')
        if event == 'call':
            label = item['name']
        elif event == 'observation':
            label = item.get('closed') or f"已提交 {item['rounds_submitted']} 轮，已分析 {item['rounds_analyzed']} 轮"
        elif event == 'end':
            label = f"核验{'通过' if item['verified'] else '未通过'}，峰差记录 {item['delta_mV']} mV"
        if label:
            print(f"[{item['sec']:6.1f}s] {label}", flush=True)

    print('本地模拟 ·', model, '·', case, flush=True)
    save(batch/'series.json', dict(model=model, prompt=GOAL, scenarios=[scenario], planned=1,
         readiness='live-per-action', operator_mode='autonomous-simulation'))
    ws = Workspace.open(initialize(case/'work'))
    machine = prepare(ws, scenario)
    gate = Gate(ws)
    runtime.initialize(ws, runtime=str(exe), base_url=url, model=model)
    os.environ['CV_MODEL_API_KEY'] = key
    try:
        rt = runtime.prepare(ws, require_key=True)
    finally:
        os.environ.pop('CV_MODEL_API_KEY', None)
    entry = Path(__file__).with_name('auto_server.py').resolve()
    args = [entry.as_posix(), '--workspace', ws.config_path.as_posix(), 'mcp']
    cmd = [rt.command[0], '--disable', 'shell_tool',
           '-c', 'mcp_servers.cv.args=' + json.dumps(args, ensure_ascii=False),
           '-c', 'mcp_servers.cv.enabled_tools=' + json.dumps(sorted(CATALOG)),
           *(part for name in CATALOG for part in
             ('-c', f'mcp_servers.cv.tools.{name}.approval_mode="approve"')),
           'app-server']
    worker = start_worker(machine)
    result = dict(model=model, scenario=scenario, verified=False)
    try:
        log('simulation', plan_id=provision(gate), scenario=scenario)
        with (case/'app-server.log').open('ab') as diagnostics, CodexClient(
                cmd, str(case), stderr=diagnostics, env=rt.env) as client:
            result['outcome'] = drive(client, case, gate, log)
    except WorkbenchError as exc:
        result['error'] = exc.code
        log('error', code=exc.code, message=str(exc)[:260])
    finally:
        until = time.monotonic() + 12
        while machine.health()['active_jobs'] and time.monotonic() < until and not machine.state()['fault']:
            time.sleep(.1)
        if machine.health()['active_jobs']:
            # Release only the worker thread of this isolated fixture. Never resubmit an unknown job.
            with machine._db() as db:
                db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_shutdown','1')")
        else:
            machine.shutdown_runner()
        worker.join(8)
        require(not worker.is_alive(), 'CLEANUP', '模拟线程尚未退出')
    state = gate.read()
    result.update(rounds=len(records(gate.w)), delta_mV=[v['delta_mV'] for v in state['evidence']],
                  seconds=round(time.monotonic()-started, 2))
    if result.get('outcome'):
        try:
            audit = verify(case, scenario, live=False)
            require(audit['outcome'] == result['outcome'], 'VERIFY', '核验结果不一致')
            result['verified'] = True
        except (ValueError, WorkbenchError, OSError, KeyError) as exc:
            result['error'] = 'VERIFY'
            log('verification_error', message=str(exc)[:180])
    save(case/'result.json', result)
    log('end', **result)
    return int(not result['verified'])


def main(argv):
    parser = argparse.ArgumentParser(description='Pi Agent 自主运行一个隔离的合成 CV 任务。将使用 .env 配置的真实模型。')
    parser.add_argument('--scenario', choices=SCENES, default='hit_second')
    args = parser.parse_args(argv[1:] if argv[:1] == ['auto'] else argv)
    temp = CV/'tmp/local'
    temp.mkdir(exist_ok=True, parents=True)
    os.environ.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    return run(args.scenario)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
