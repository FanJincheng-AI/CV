"""Implementation of Pi’s scoped experiment tool. Never parses operator language."""
from dataclasses import dataclass
from uuid import uuid4
import json
import threading
from concurrent.futures import Future

from .. import collaboration, validation
from ..contracts import TERMINAL
from ..errors import WorkbenchError
from ..progress import emit
from ..service import Workbench
from ..storage import exclusive_file
from ..tools import invoke


@dataclass(frozen=True)
class Order:
    source: str
    reset: bool
    digest: str
    evidence: str = ""


def check_idle_stop(wb, *, archive=False):
    """An old request to stop with zero live jobs has no task to select.

    Only a new, explicit single-run order may retire that stale question. Keep
    all real interventions, the old control history and existing goal pauses.
    """
    from ..interventions import setting,put
    with wb.store.transaction() as db:
        gate=setting(db,'human_intent_gate',{})
        if not gate:return
        mid=gate.get('message_id')
        record=setting(db,'operator_message:'+str(mid),{})
        decision=record.get('decision') or {}
        if (not mid or gate.get('state')!='needs_clarification'
                or record.get('message_id')!=mid or record.get('state')!='needs_clarification'
                or record.get('active_task_count')!=0 or record.get('prior_gate')
                or record.get('change_context') or decision.get('changes')
                or decision.get('intent') not in ('pause','stop')
                or any(json.loads(row[0])['state'] not in TERMINAL for row in db.execute('SELECT body FROM tasks'))):
            raise WorkbenchError('HUMAN_CHANGE_UNRESOLVED','上次接管或现场变更仍待核对，未派发新实验。')
        if archive:
            put(db,'operator_message:'+mid,{**record,'state':'not_dispatched','reason':'no_active_task_on_stop'})
            put(db,'human_intent_gate',{})
            put(db,'latest_human_intervention',{'message_id':mid,'state':'not_dispatched','task_id':record.get('task_id')})


def execute(wb, order, expected=None, cancelled=None):
    if wb.actor!='operator' or not isinstance(order,Order):
        raise WorkbenchError('OPERATOR_ONLY','仅接受人员直接发送的单轮指令。')
    expected=expected or collaboration.snapshot(wb)
    def check(token, *, initial=False):
        if (cancelled and cancelled.is_set()) or collaboration.snapshot(wb)!=token:
            raise WorkbenchError('AUTHORITY_CHANGED','准备期间收到接管、取消或现场变更，未继续派发。')
        if initial:check_idle_stop(wb)
        else:collaboration.require_reconciled(wb)
    with exclusive_file(wb.workspace.root/'.one-round.lock',timeout=.1):
        check(expected,initial=True)
        original_gate=wb.store.setting('human_intent_gate',{})
        with wb.store.transaction() as db:
            if any(json.loads(r[0])['state'] not in TERMINAL for r in db.execute('SELECT body FROM tasks')):
                raise WorkbenchError('MACHINE_BUSY','已有未结束或状态不明的任务，请核对原任务。')
        path=wb.workspace.input_file(order.source)
        plan=wb.inspect_plan(wb.import_plan(str(path))['plan_id'])
        if str(path)!=order.source or plan['raw_sha256']!=order.digest:
            raise WorkbenchError('INPUT_CHANGED','当前文件与本轮模型选定的原件不一致，未启动。')
        if not plan['samples']:
            raise WorkbenchError('SOURCE_FORMAT','没有样品点位，未启动。')
        context=wb.store.setting('physical_context',{})
        if context.get('required_next_plan_id') and not context.get('first_task_id'):
            raise WorkbenchError('HUMAN_PLAN_REQUIRED','已有待执行的现场变更，请先核对原方案。')
        health=wb.connect()
        session=health['gui_session_id']
        gui=health.get('gui') or {}
        # The new command can hand back A locally. It cannot clear a site latch.
        native=(gui.get('operator_control') or {})
        if native.get('human_control') or native.get('stop_latched') or native.get('persistence_error'):
            raise WorkbenchError('OPERATOR_HAS_CONTROL','B 端正在人工接管或已锁停，未发送设备动作。')
        site=collaboration.describe({'operator_control':{'controller':'agent'},'automation_requested':False}, health)
        validation.check_ready({**health,'collaboration':site},requesting_reset=order.reset)
        if original_gate:
            if wb.store.setting('human_intent_gate',{})!=original_gate:
                raise WorkbenchError('AUTHORITY_CHANGED','收到新的现场消息，未启动实验。')
            check(expected,initial=True)
            check_idle_stop(wb,archive=True)
        check(expected)
        if expected['controller']=='human':
            change=wb.operator_control('agent',expected=expected)
            expected={**expected,'controller':'agent','control_change_id':change['change_id']}
        check(expected)
        agent=Workbench(wb.workspace,wb.machine,actor='agent')
        report=plan.get('physical_check') or {}
        emit(wb.workspace.root, f"{path.name} · 点位 {', '.join(plan['samples'])} · 已核对原始参数，仅执行一轮。")
        for warning in report.get('warnings',[]):
            emit(wb.workspace.root, '参数提示 · '+warning['message'])
        reset_mode='not_requested'
        if order.reset:
            if (gui.get('startup_reset') or {}).get('state')=='completed':
                reset_mode='reused'
            else:
                emit(wb.workspace.root,'按本次指令执行启动复位，等待完成回执。')
                receipt=invoke(agent,'startup.reset',{})
                if receipt.get('state')!='completed' or receipt.get('gui_session_id')!=session:
                    raise WorkbenchError('RESET_STATUS_UNKNOWN','未取得本会话有效复位回执，未启动实验。')
                reset_mode='reused' if receipt.get('reset_receipt_reused') else 'completed'
            emit(wb.workspace.root,'沿用当前会话复位回执。' if reset_mode=='reused' else '本次启动复位已完成。')
        check(expected)
        campaign='single-'+uuid4().hex
        wb.authorize_campaign(campaign=campaign,initial_plan_id=plan['plan_id'],max_rounds=1)
        token=collaboration.capture(agent,campaign)
        check(expected)
        return agent.start(plan['plan_id'],campaign,campaign,single_run={
            'filename':path.name,'reset_mode':reset_mode,'gui_session_id':session,'authority':token,
            'cancelled':cancelled})


def launch(wb, order, expected):
    future=Future()
    cancel=threading.Event()
    def worker():
        try:future.set_result(execute(wb,order,expected,cancel))
        except Exception as exc:future.set_exception(exc)
    threading.Thread(target=worker,daemon=True,name='cv-single-run').start()
    return future,cancel
