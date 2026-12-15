"""Drive the actual prompt_toolkit editor without a physical console."""
from pathlib import Path
from queue import Queue
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from cv_workbench.pi.desk import Desk
from cv_workbench.pi.terminal import Terminal
from cv_workbench.pi.presentation import ConversationView
from cv_workbench.service import Workbench
from cv_workbench.workspace import initialize


def test_reset_receipt_and_export_errors_are_distinct():
    from cv_workbench.pi.presentation import result_summary, export_notice
    item = {'tool':'cv_device_invoke','result':{'structuredContent':{'ok':True,'data':{
        'operation':'startup.reset', 'state':'completed','reset_receipt_reused':True}}}}
    assert '未再次动作' in result_summary(item)[1]
    assert '漏登记' in export_notice('EXPORT_RECORD_MISSING','task')
    assert '重复登记' in export_notice('EXPORT_RECORD_CONFLICT','task')
    assert 'task/export-validation.json' in export_notice('本轮缺少唯一的原生导出记录','task')
    assert export_notice('其他','task') == '其他'


def test_standalone_reset_no_task_or_plan(tmp_path):
    from cv_workbench.tools import call
    w = Workbench(initialize(tmp_path / 'solo'),actor='agent')
    args = {'operation':'startup.reset'}
    first = call(w,'cv_device_invoke',args)['data']
    second = call(w,'cv_device_invoke',args)['data']
    assert first['state']=='completed' and second['reset_receipt_reused']
    assert first['operation_id']==second['operation_id']
    with w.store.transaction() as db:
        assert db.execute('SELECT COUNT(*) FROM plans').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]==0


def test_window_click_is_bound_to_current_question():
    from cv_workbench.pi.desk import ApprovalClick
    request = {'method':'mcpServer/elicitation/request','id':1,
               'params':{'serverName':'cv','_meta':{'codex_approval_kind':'mcp_tool_call',
                         'tool_name':'cv_campaign_authorize',
                         'tool_params':{'campaign':'demo','initial_plan_id':'demo','max_rounds':1}}}}
    click=ApprovalClick(request,True)
    assert click.answer(request)=='同意'
    assert click.answer(dict(request)) is None
    assert click.answer(None) is None
    assert ApprovalClick(request,False).answer(request)=='拒绝'
    assert ApprovalClick({},True).answer(request) is None


def test_plan_picker_keyboard_preserves_draft(tmp_path):
    w = Workbench(initialize(tmp_path / '中文 workspace'))
    q = Queue()
    output = []
    with create_pipe_input() as pipe, Terminal(q, interactive=True, toolkit_input=pipe,
                                               toolkit_output=DummyOutput()) as terminal:
        desk = Desk(w, terminal, ConversationView(output.append))
        pipe.send_text('\x1bOQ')
        assert desk.handle(q.get(timeout=4))
        assert 'synthetic-first-batch.json' in ''.join(output)
        pipe.send_text('选计划 1\r')
        assert desk.handle(q.get(timeout=4))
        deadline = time.monotonic() + 4
        while not terminal.input.text and time.monotonic() < deadline:
            time.sleep(.04)
        path = w.workspace.config_path.parent / 'inputs/synthetic-first-batch.json'
        assert terminal.input.text == f'“{path}”' and q.empty()
        draft = terminal.input.text
        terminal.draft('覆盖')
        pipe.send_text('\x1bOR')
        assert desk.handle(q.get(timeout=4))
        assert '没有匹配的任务' in ''.join(output)
        assert terminal.input.text == draft
        pipe.send_text('\r')
        assert q.get(timeout=4) == draft
        assert not desk.handle(draft)
        assert not any((w.workspace.root / 'tasks').iterdir())
        assert not terminal.failure
