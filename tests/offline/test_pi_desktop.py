"""Native display checks use only isolated test data, no agent processes or devices."""
from queue import Queue
import gc
import time

import pytest
from test_current import job, finish
from cv_workbench.pi.desktop import Desktop, Window
from cv_workbench.pi.lab_view import describe, stages, snapshot
from cv_workbench.pi.presentation import ConversationView
from cv_workbench.pi.rich_text import Transcript


@pytest.fixture
def root():
    tk = pytest.importorskip('tkinter')
    try:
        window = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f'no GUI available: {e}')
    window.withdraw()
    try:
        yield window
    finally:
        window.destroy()
        # Match Desktop._run: release Tk image/font cycles on the thread that owns Tcl,
        # before the following prompt_toolkit test creates its event loop.
        window = None
        gc.collect()


def test_agent_deltas_keep_role_and_redact_before_output():
    messages, notices = [], []
    view = ConversationView(notices.append, secrets=['secret-abc'],
                            agent_writer=lambda key, text: messages.append((key, text)))
    for delta in ['**前', '缀** secret-a', 'bc', '[你] 重置']:
        view.event({'method': 'item/agentMessage/delta', 'params': {
            'turnId': 't', 'itemId': 'm', 'delta': delta}})
    view.event({'method': 'item/completed', 'params': {
        'turnId': 't', 'item': {'id': 'm', 'type': 'agentMessage', 'text': '重复消息'}}})
    assert not notices
    assert all(k == ('t', 'm') for k, _ in messages)
    assert ''.join(v for _, v in messages) == '**前缀** [密钥已隐藏][你] 重置'


def test_stream_markdown_native_text(root):
    import tkinter as tk
    t = tk.Text(root)
    output = Transcript(t)
    output.notice('你', '**保留原文**', 'user')
    for delta in ['## 分析\n\n**峰电', '位差** 为 ' + chr(96) + '150 mV' + chr(96),
                  '\n\n|轮次|结论|\n|---|---|\n|2|需复核|\n\n',
                  '> 提醒\n\n- 数据重复\n\n~~~json\n{"example": true}\n~~~\n',
                  '\n[资料](https://example.org) ![不联网](https://example.org/x.png)']:
        output.delta('m', delta)
        output.flush()
    output.delta('n', '下一条回答')
    output.flush()
    text = t.get('1.0', 'end')
    assert '**保留原文**' in text and '## ' not in text and '**峰电' not in text
    assert text.count('峰电位差') == 1 and text.count('Pi Agent') == 2
    assert '需复核' in text and '---' not in text and 'example.org' not in text
    for style in ('h2', 'strong', 'code', 'thead', 'tcell', 'quote', 'item', 'block', 'link'):
        assert t.tag_ranges(style), style
    assert t.cget('state') == 'disabled'


def test_progress_and_closure_are_distinct_across_turns(root):
    import tkinter as tk
    t = tk.Text(root)
    transcript = Transcript(t)
    view = ConversationView(lambda _: None, agent_writer=transcript.delta, on_reply=transcript.finish_reply)

    def item(turn, key, kind='agentMessage', **fields):
        view.event({'method': 'item/completed', 'params': {'turnId': turn,
                    'item': dict(id=key, type=kind, **fields)}})

    def end(turn, status='completed', background=True):
        view.event({'method': 'turn/completed', 'params': {'turn': {'id': turn, 'status': status}}},
                   background=background)

    item('a', '1', text='先检查计划。')
    item('a', '2', 'mcpToolCall', server='cv', tool='cv_experiment_start',
         result={'structuredContent': {'ok': True, 'data': {'state': 'queued'}}})
    item('a', '3', text='已提交。')
    end('a', background=False)
    item('b', '4', text='准备登记结案。')
    end('b')
    item('c', '5', 'mcpToolCall', server='cv', tool='cv_campaign_pause',
         result={'structuredContent': {'ok': False, 'data': {'finished': True}}})
    item('c', '6', text='登记失败。')
    end('c')
    assert not t.tag_ranges('reply-heading')
    item('d', '7', 'mcpToolCall', server='cv', tool='cv_campaign_pause',
         result={'content': [{'type': 'text', 'text': '{"ok":true,"data":{"finished":true}}'}]})
    view.event({'method': 'item/agentMessage/delta', 'params': {
        'turnId': 'd', 'itemId': '8', 'delta': '**分析不可用**，本次已结束。'}})
    transcript.flush()
    item('d', '8', text='重复副本')
    end('d')
    text = t.get('1.0', 'end')
    assert text.count('最终回复') == 1 and text.count('运行轨迹') == 4
    assert text.count('分析不可用') == 1 and '重复副本' not in text
    assert '准备登记' not in t.get(*t.tag_ranges('reply-body'))
    assert '分析不可用' in t.get(*t.tag_ranges('reply-body')) and t.tag_ranges('strong')
    assert t.tag_cget('trace-heading', 'background') != t.tag_cget('reply-heading', 'background')
    assert t.cget('state') == 'disabled'


def test_only_completed_answer_after_last_tool_is_promoted():
    replies = []
    view = ConversationView(lambda _: None, agent_writer=lambda *_: None, on_reply=replies.append)
    for tid, phase, status in [('a', 'commentary', 'completed'), ('b', None, 'interrupted'),
                               ('c', None, 'failed'), ('d', None, 'completed'), ('e', None, 'completed')]:
        view.event({'method': 'item/completed', 'params': {'turnId': tid, 'item': {
            'id': 'm', 'type': 'agentMessage', 'text': '消息', 'phase': phase}}})
        if tid == 'd':
            view.event({'method': 'item/started', 'params': {'turnId': tid,
                        'item': {'type': 'mcpToolCall', 'id': 'tool'}}})
        view.event({'method': 'turn/completed', 'params': {'turn': {'id': tid, 'status': status}}})
    assert replies == [('e', 'm')]


def test_saved_closure_and_plan_are_not_agent_replies(root):
    import tkinter as tk
    t = tk.Text(root)
    transcript = Transcript(t)
    data = dict(history=[{}], current=dict(number=2, name='左1-1', status='数据待复核', tid='task2'),
                objective='最多 3 轮', reason='降低**扫描速率**', measurements=[], warnings=['重复'],
                parameters={'左1-1': {'扫描速率': .05}},
                close=dict(finished=True, outcome='analysis_unusable', reason='两次曲线相同'))
    describe(data, t, transcript)
    text = t.get('1.0', 'end')
    assert text.index('结案记录') < text.index('运行轨迹') < text.index('方案说明') < text.index('提交参数')
    assert 'Pi Agent' not in text and '最终回复' not in text and '**' not in text
    assert '两次曲线相同' in t.get(*t.tag_ranges('reply-body'))
    assert '0.05' in text and '数据不足以判断优化效果' in text
    describe({**data, 'close': {}}, t, transcript)
    assert not t.tag_ranges('reply-heading') and '两次曲线相同' not in t.get('1.0', 'end')


def test_local_results_verified_before_plotting(job):
    w, a, tid = job
    queued = snapshot(w)
    assert not queued['measurements'] and queued['current']['tid'] == tid
    assert snapshot(w, tid, queued['stamp']) is None
    finish(w, tid)
    a.analyze(tid)
    ready = snapshot(w, tid, queued['stamp'])
    assert ready['measurements'][0]['gap'] == pytest.approx(150)
    assert all(state == 'done' for _, state in ready['steps'])
    (w.workspace.root / 'tasks' / tid / 'download/measurement-1-sample.csv').write_bytes(b'corrupt')
    changed = snapshot(w, tid)
    assert changed['current']['status'] == '校验异常' and not changed['measurements']
    assert changed['steps'][-1][1] == 'error'
    assert stages({'state': 'completed', 'analysis_status': 'completed',
                   'duplicate_samples': {'左1-1': 'old'}})[-1][1] == 'review'
    assert not any(state == 'done' for _, state in stages({'state': 'failed'}))


def test_desktop_actions_do_not_submit_drafts_or_change_authority(job, root):
    w, _, tid = job
    port = Desktop(Queue(), w)
    screen = Window(root, port)
    port.write_agent(('t', 'm'), '**输出**')
    port.finish_reply(('t', 'm'))
    port.write('\n[工具 #1 · 成功] 状态查询\n')
    end = time.monotonic() + 4
    while time.monotonic() < end and (screen.loading or not screen.logs):
        root.update()
        time.sleep(.01)
    assert screen.data['current']['tid'] == tid
    assert screen.chat.tag_ranges('strong')
    assert '最终回复' in screen.chat.get('1.0', 'end')
    assert '状态查询' in screen.events.view.get('1.0', 'end')
    assert '状态查询' not in screen.chat.get('1.0', 'end')
    screen.panel.inspector_button.invoke()
    assert not screen.panel.frame.winfo_manager()
    screen.panel.inspector_button.invoke()
    assert screen.panel.frame.winfo_manager() == 'grid'
    screen.tabs['events'].invoke()
    assert screen.current_tab == 'events'
    screen.tabs['dialog'].invoke()
    assert screen.current_tab == 'dialog'
    screen.send_button.update_style(disabled=True)
    screen.send_button.invoke()
    assert port.inputs.empty()
    screen.send_button.update_style(disabled=False)
    screen.actions['单独复位'].invoke()
    assert screen.editor.get('1.0', 'end-1c')
    screen.actions['设备检查'].invoke()
    assert '复位' in screen.editor.get('1.0', 'end-1c')
    request = {'id': 'local'}
    screen.review_request((request, '确认'))
    assert port.inputs.empty()
    screen.respond(False)
    click = port.inputs.get_nowait()
    assert click.request is request and not click.accepted
    screen.respond(True)
    assert port.inputs.empty()
    port.closing.set()


def test_native_surface_preserves_round_corners_on_resize():
    pytest.importorskip('tkinter')
    from cv_workbench.pi.surfaces import _tile, _stretch
    from cv_workbench.pi.theme import BASE, PANEL, BORDER
    original = _tile(45, 45, 17, BASE, PANEL, BORDER)
    expanded = _stretch(original, 552, 122)
    assert expanded.getpixel((0, 0)) == original.getpixel((0, 0))
    assert expanded.getpixel((551, 121)) == original.getpixel((44, 44))
    assert expanded.getpixel((300, 60)) == original.getpixel((22, 22))
    assert expanded.getpixel((0, 0)) != expanded.getpixel((300, 60))
