"""Local Tk console. Only the Pi host may send an instruction to the agent."""
from queue import Empty, Queue
from threading import Event, Thread
import os

from ..errors import WorkbenchError
from .approval_policy import cv_request
from .desk import ApprovalClick
from .rich_text import Transcript
from .theme import (FONT, INK, MUTED, ACCENT, BASE, SELECTED, BORDER, OUTLINE, PAPER, ERROR, PANEL, SUBTLE)
from .questions import Question
from .presentation import clean

RESET = '请只执行本次会话的启动复位，返回复位回执，不要导入计划或启动实验。'
CHECK = '请检查当前设备连接、会话、复位和任务状态，只读查询，不要启动实验。'
REPLAY = '按已有计划重放本地模拟数据，分析完成后结束。'


class Desktop:
    interactive = True
    failure = None

    def __init__(self, inputs, workbench, *, replay=False, demo=False):
        self.inputs, self.workbench, self.replay = inputs, workbench, replay
        self.demo = demo
        self.updates = Queue()
        self.ready, self.closing = Event(), Event()
        self.pending = None

    def write(self, text):
        self.updates.put(('text', text))

    def write_agent(self, key, text):
        self.updates.put(('agent', (key, text)))

    def finish_reply(self, key):
        self.updates.put(('reply', key))

    def draft(self, text):
        self.updates.put(('draft', text))

    def authorization(self, request):
        if request is self.pending:
            return
        self.pending = request
        action = cv_request(request) if request else None
        if (action and action[0] == 'cv_campaign_authorize'
                and not (request['params'].get('requestedSchema') or {}).get('properties')):
            message = clean(Question(request, self.workbench).prompt())
            self.updates.put(('approval', (request, message)))
        else:
            self.updates.put(('approval', None))

    def _run(self):
        try:
            import tkinter as tk
            root = tk.Tk()
            try:
                screen = Window(root, self)
                self.ready.set()
                root.mainloop()
            finally:
                root.destroy()
                # Release all Tk variables on their creating thread.
                screen = root = None
                import gc
                gc.collect()
        except Exception as exc:
            self.failure = str(exc)
        finally:
            self.ready.set()
            if not self.closing.is_set():
                self.inputs.put('/quit')

    def __enter__(self):
        self.thread = Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self.ready.wait(12) or self.failure:
            self.closing.set()
            raise WorkbenchError('WINDOW_START_FAILED','Pi 图形窗口启动失败，可使用终端入口',reason=self.failure)
        return self

    def __exit__(self, *_):
        self.closing.set()
        self.thread.join(timeout=4)


class Window:
    def __init__(self, root, port):
        from . import widgets as ui
        import tkinter as tk
        self.root, self.port = root, port
        self.ticket = self.selected = self.stamp = None
        self.compact = self.collapsed = self.browsing = self.inspector_hidden = False
        self.quit_sent = self.loading = self.reload = self.report_running = False
        self.data = {'history': []}
        self.logs = 0
        self.task_root = port.workbench.workspace.root / 'tasks'
        machine = port.workbench.workspace.machine
        simulated = machine.get('kind') == 'simulated'
        root.title('Pi  ·  CV 实验工作台' + ('（本地模拟）' if simulated else ''))
        root.geometry(f'{min(1450, root.winfo_screenwidth()-40)}x{min(890, root.winfo_screenheight()-80)}')
        root.minsize(920, 650)
        root.configure(bg=BASE)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.report_callback_exception = self.show_error
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        self.large_type = root.winfo_fpixels('1i') > 112
        left = ui.frame(root, PAPER, width=278 if self.large_type else 256)
        left.grid(row=0, column=0, sticky='nsew')
        left.pack_propagate(False)
        self.left = left
        brand = ui.frame(left, padx=13, height=52)
        brand.pack(fill='x')
        brand.pack_propagate(False)
        ui.icon(brand, 'lab', INK, 19).pack(side='left', padx=(4, 9))
        ui.label(brand, 'Pi 实验工作台', 11, INK, True).pack(side='left')
        ui.button(brand, '收起历史', self.toggle_history, glyph='panel', quiet=True).pack(side='right')
        self.mode = ('离线回放 · 无模型与设备' if port.replay else '离线模拟 · 无真实仪器' if port.demo
                     else '本地模拟' if simulated else '真实仪器工作区')
        device = ui.frame(left, padx=16, pady=15)
        device.pack(side='bottom', fill='x')
        ui.icon(device, 'monitor', MUTED).pack(side='left', padx=(1, 9))
        ui.label(device, self.mode, 10, INK).pack(side='left')
        ui.label(device, str(machine.get('machine_id', ''))[:16], 9, MUTED).pack(side='right')
        quick = ui.frame(left, padx=12)
        quick.pack(fill='x', pady=(1, 10))
        ui.button(quick, '任务目录', self.open_folder, glyph='folder', quiet=True).pack(side='left')
        ui.button(quick, '执行记录', lambda: self.show('events'), glyph='history', quiet=True).pack(side='left', padx=5)
        ui.button(quick, '打开实验报告', self.open_report, glyph='report', quiet=True).pack(side='left')
        ui.button(quick, '刷新记录', self.refresh, glyph='refresh', quiet=True).pack(side='right')
        if not port.demo and not port.replay:
            ui.button(quick, '选择 JSON', self.choose, glyph='new', quiet=True).pack(side='right', padx=4)
        if not port.demo and not port.replay:
            controls = ui.frame(left, padx=12, pady=5)
            controls.pack(side='bottom', fill='x')
            ui.button(controls, '中断回答', lambda: self.send('/interrupt'), fg=MUTED,
                      glyph='stop', size=9, padx=5).pack(side='top' if self.large_type else 'left', anchor='w')
            ui.button(controls, '暂停后续实验', lambda: self.send('暂停后续实验'), fg=ACCENT,
                      glyph='pause', size=9, padx=5).pack(side='top' if self.large_type else 'right', anchor='w')
        self.live = ui.button(left, '返回最新一轮', self.follow, fg=ACCENT, glyph='back')
        caption = ui.frame(left, padx=17, pady=5)
        caption.pack(fill='x')
        ui.icon(caption, 'eye', MUTED).pack(side='left', padx=(0, 8))
        ui.label(caption, '实验历史', 10, INK, True).pack(side='left')
        self.count = ui.label(caption, '', 9, MUTED)
        self.count.pack(side='right')
        self.history = ui.History(left, self.select)

        center = ui.frame(root)
        center.grid(row=0, column=1, sticky='nsew')
        header = ui.frame(center, height=52, padx=15)
        header.pack(fill='x')
        header.pack_propagate(False)
        self.menu = ui.button(header, '实验历史', self.toggle_history, glyph='panel', quiet=True)
        self.topic = ui.label(header, '循环伏安实验', 11, INK, True)
        self.tabs = {}
        self.pages = {}
        self.current_tab = None
        for key, caption, glyph in [('round', '本轮详情', 'list'), ('events', '执行记录', 'history'),
                                    ('dialog', '对话', 'chat')]:
            tab = ui.button(header, caption, lambda k=key: self.show(k), fg=MUTED, glyph=glyph, size=9,
                            padx=7, height=30)
            tab.pack(side='right', padx=1)
            self.tabs[key] = tab
        self.topic.pack(side='left', padx=(7, 2))
        foot = ui.frame(center, padx=20, pady=11)
        foot.pack(side='bottom', fill='x')
        self.review = ui.Surface(foot, PAPER, 13, BORDER, pad=(12, 10))
        self.scope = ui.readout(self.review.body, PAPER, height=5)
        ui.button(self.review.body, '拒绝', lambda: self.respond(False), fg=ERROR).pack(side='right')
        self.accept = ui.button(self.review.body, '同意本次范围', lambda: self.respond(True), SELECTED, INK, bold=True)
        self.accept.pack(side='right', padx=8)
        self.status_bar = bar = ui.frame(foot)
        bar.pack(fill='x', pady=(0, 4))
        self.state = ui.label(bar, '等待输入', 9, MUTED)
        self.state.pack(side='left', padx=(5, 2))
        self.activity = ui.label(bar, '', 9, SUBTLE)
        self.activity.pack(side='left', padx=9)
        shell = ui.Surface(foot, PANEL, 17, BORDER, pad=(11, 10))
        shell.pack(fill='x')
        compose = shell.body
        self.editor = tk.Text(compose, height=3, width=12, wrap='char', bg=PANEL, fg=INK,
                              insertbackground=INK, font=(FONT, 11), relief='flat', undo=True, padx=6, pady=4,
                              highlightthickness=0, bd=0, selectbackground=SELECTED, selectforeground=INK)
        self.editor.pack(fill='x')
        self.placeholder = ui.label(compose, '描述实验目标，或继续向 Pi 提问…' if not port.replay else '输入回放指令…',
                                    11, SUBTLE, cursor='xterm')
        self.placeholder.bind('<Button-1>', lambda _: self.editor.focus_set())
        self.editor.bind('<<Modified>>', self.update_hint)
        self.update_hint()
        self.editor.bind('<Return>', self.enter)
        self.editor.bind('<Shift-Return>', lambda _: None)
        self.editor.bind('<FocusIn>', lambda _: shell.outline(OUTLINE))
        self.editor.bind('<FocusOut>', lambda _: shell.outline(BORDER))
        tools = ui.frame(compose)
        tools.pack(fill='x', pady=(4, 0))
        self.send_button = ui.button(tools, '发送', self.submit, glyph='send_up', quiet=True,
                                     bg=SELECTED, fg=MUTED, radius=14, height=30)
        self.send_button.pack(side='right')
        if port.replay:
            commands = [('完整对话', '对话'), ('工具时间线', '步骤'), ('复位回执', '复位'), ('文件路径', '/files')]
        elif port.demo:
            commands = [('单独复位', RESET), ('设备检查', CHECK), ('重放并分析', REPLAY), ('最近结果', '/results')]
        else:
            commands = [('选择 JSON', None), ('单独复位', RESET), ('设备检查', CHECK), ('文件路径', '/files')]
        self.actions = {}
        for (caption, value), glyph in zip(commands, ('new', 'reset', 'device', 'link')):
            action = (self.choose if value is None else
                      lambda value=value: self.send(value) if port.replay or value.startswith('/') else self.fill(value))
            b = ui.button(tools, caption, action, fg=INK, size=9, glyph=glyph if not port.demo else None,
                          quiet=not (port.demo or port.replay or value is None), height=30, padx=5)
            b.pack(side='left', padx=(0, 4))
            self.actions[caption] = b
        if not (port.replay or port.demo):
            ui.label(tools, 'Pi Agent', 10, MUTED).pack(side='right', padx=13)
        hint = ('只读回放 · 可输入“步骤”“对话”或“复位”' if port.replay else
                '固定指令 · 每个模拟会话限一轮' if port.demo else
                'Enter 发送     Shift + Enter 换行     关闭窗口不会停止仪器')
        self.hint_text = hint
        self.hint = ui.label(foot, hint, 9, SUBTLE)
        self.hint.pack(anchor='w', pady=(6, 0), padx=5)
        self.compact_controls = None
        if not port.demo and not port.replay:
            self.compact_controls = ui.frame(bar)
            ui.button(self.compact_controls, '中断回答', lambda: self.send('/interrupt'), fg=MUTED,
                      size=9, glyph='stop', height=26).pack(side='left')
            ui.button(self.compact_controls, '暂停后续实验', lambda: self.send('暂停后续实验'), fg=ACCENT,
                      size=9, glyph='pause', height=26).pack(side='left')
        for key in self.tabs:
            pane = ui.frame(center, padx=15, pady=4)
            text = ui.readout(pane, BASE)
            self.pages[key] = (pane, Transcript(text))
        self.dialog = self.pages['dialog'][1]
        self.chat = self.dialog.view
        self.events = self.pages['events'][1]
        self.details = self.pages['round'][1]
        self.show('dialog')
        self.events.section('运行轨迹', '工具调用、任务回执和分析进度按接收顺序排列。')
        self.panel = ui.Inspector(root, self)
        self.refresh()
        self.root.after(50, self.tick)
        self.root.after(2500, self.poll_records)
        self.root.bind('<Configure>', self.resize)

    def toggle_inspector(self):
        if self.compact and self.browsing:
            self.browsing = self.inspector_hidden = False
        else:
            self.inspector_hidden = not self.inspector_hidden
        self.layout()

    def resize(self, event):
        if event.widget is not self.root:
            return
        compact = event.width < (1220 if self.large_type else 1100)
        if self.compact != compact:
            self.compact = compact
            self.browsing = False
            self.layout()
        self.panel.frame.configure(width=(324 if self.large_type else 288) if event.width < 1190
                                   else (354 if self.large_type else 314))
        self.update_topic()

    def update_topic(self):
        sample = self.data.get('current', {}).get('name')
        short = self.root.winfo_width() < 1160 and self.large_type
        text = 'CV 实验' if short else '循环伏安实验'
        self.topic.configure(text=(sample + '  /  ' + text) if sample and not short else text)

    def layout(self):
        hide = not self.browsing if self.compact else self.collapsed
        if hide:
            self.left.grid_remove()
            self.menu.pack(side='left', before=self.topic)
        else:
            self.menu.pack_forget()
            self.left.grid()
        if self.inspector_hidden or (self.compact and self.browsing):
            self.panel.frame.grid_remove()
            self.panel.inspector_button.update_style(fill=BASE)
        else:
            self.panel.frame.grid()
            self.panel.inspector_button.update_style(fill=PANEL)
        if self.compact_controls:
            if hide:
                self.compact_controls.pack(side='right', before=self.activity)
            else:
                self.compact_controls.pack_forget()
        hint = self.hint_text
        if hide and self.large_type and not (self.port.replay or self.port.demo):
            hint = 'Enter 发送    关闭窗口不会停止仪器'
        self.hint.configure(text=(self.mode.split(' · ')[0] + '     ' if hide else '') + hint)

    def toggle_history(self):
        if self.compact:
            self.browsing = not self.browsing
        else:
            self.collapsed = not self.collapsed
        self.layout()

    def update_hint(self, _event=None):
        if self.editor.get('1.0', 'end-1c'):
            self.placeholder.place_forget()
            if hasattr(self, 'send_button'):
                self.send_button.update_style(fill='#eae4df', fg=ACCENT)
        else:
            self.placeholder.place(in_=self.editor, x=10, y=5)
            if hasattr(self, 'send_button'):
                self.send_button.update_style(fill=SELECTED, fg=MUTED)
        self.editor.edit_modified(False)

    def show(self, key):
        if self.current_tab:
            self.pages[self.current_tab][0].pack_forget()
        self.current_tab = key
        for name, btn in self.tabs.items():
            btn.update_style(fill=PANEL if key == name else BASE, fg=INK if key == name else MUTED)
        self.pages[key][0].pack(fill='both', expand=True)
        if key == 'dialog':
            self.editor.focus_set()

    def show_error(self, kind, error, tb):
        self.append('\n[错误] ' + str(error) + '\n')

    def follow(self):
        self.selected = None
        self.browsing = False
        self.layout()
        self.show('dialog')
        self.refresh()

    def select(self, tid):
        self.selected = tid
        self.show('round')
        self.refresh()
        if self.compact:
            self.browsing = False
            self.layout()

    def refresh(self, *, force=True):
        if self.loading:
            self.reload |= force
            return
        self.loading = True
        # Worker owns no Tk objects. Reading or hashing a large file must not block user input.
        Thread(target=_snapshot, args=(self.port, self.selected, None if force else self.stamp), daemon=True).start()

    def poll_records(self):
        self.refresh(force=False)
        self.root.after(2500, self.poll_records)

    def records(self, payload):
        selected, data, error = payload
        self.loading = False
        if selected == self.selected and data is not None:
            self.data, self.stamp = data, data['stamp']
            rows = data['history']
            current = data.get('current', {})
            self.count.configure(text=f'{len(rows)} 轮')
            self.history.update(rows, current.get('tid'))
            if selected is not None:
                self.live.pack(fill='x', before=self.history.outer, padx=13, pady=(0, 8))
            else:
                self.live.pack_forget()
            self.panel.display(data, pinned=bool(selected))
            self.update_topic()
            from .lab_view import describe
            describe(data, self.details.view, self.details)
        if error and selected == self.selected:
            self.stamp = None
            self.history.update([], None)
            self.count.configure(text='读取失败')
            self.details.view.configure(state='normal')
            self.details.view.delete('1.0', 'end')
            self.details.notice('无法刷新本地记录', error, 'error')
            self.data = {'history': []}
            self.panel.failed(error)
        if self.reload or selected != self.selected:
            self.reload = False
            self.refresh()

    def copy_folder(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(str(self.task_root))
        self.append('\n[本地工作区] 已复制任务根目录。\n')

    def open_folder(self):
        os.startfile(str(self.task_root))

    def open_report(self):
        if self.report_running:
            return
        if not self.data.get('current'):
            self.show('dialog')
            self.append('[实验报告] 尚无可用的实验记录。')
            return
        self.report_running = True
        self.panel.report.update_style(disabled=True)
        Thread(target=_open_report, args=(self.port, self.data['current']['campaign']), daemon=True).start()

    def choose(self):
        from tkinter.filedialog import askopenfilename
        workspace = self.port.workbench.workspace
        location = askopenfilename(parent=self.root, title='选择已有实验计划', initialdir=str(workspace.allowed_inputs[0]),
                                   filetypes=[('实验计划','*.json')])
        if location:
            path = workspace.input_file(location)
            self.fill(f'请导入计划“{path}”，先核对点位和参数，暂不启动实验。')

    def fill(self,text):
        if self.editor.get('1.0','end-1c').strip():
            self.append('\n[草稿] 已保留当前输入。可复制以下内容\n'+text+'\n')
            return
        self.editor.insert('1.0',text)
        self.editor.focus_set()

    def enter(self,event):
        if event.state & 1:
            return
        self.submit()
        return 'break'

    def submit(self):
        line = self.editor.get('1.0','end-1c').strip()
        if line:
            self.show('dialog')
            self.editor.delete('1.0','end')
            self.send(line)

    def send(self,line):
        if not self.quit_sent:
            self.port.inputs.put(line)

    def respond(self,accepted):
        if self.ticket is not None:
            request = self.ticket
            self.review_request(None)
            self.send(ApprovalClick(request,accepted))

    def review_request(self,pair):
        self.ticket = None
        self.review.pack_forget()
        self.state.configure(text='等待输入')
        if pair:
            self.show('dialog')
            self.ticket, prompt = pair
            self.scope.configure(state='normal')
            self.scope.delete('1.0','end')
            self.scope.insert('end',prompt)
            self.scope.configure(state='disabled')
            self.review.pack(side='top',fill='x',before=self.status_bar)
            self.state.configure(text='请核对本次授权')

    def append(self, text):
        import re
        if not text.strip():
            return
        match = re.match(r'^\[([^\]\n]+)\]\s*(.*)', text.strip(), re.S)
        label, message = match.groups() if match else ('工作台', text.strip())
        is_error = label == '错误' or any(k in text for k in ('· 失败', '曲线漏登记', '曲线重复登记'))
        if label.startswith('工具') or label in ('实验进度', '会话', '进度', '数据与分析进度',
                                               '自动推进', '回合接续', '模拟进度'):
            self.logs += 1
            self.tabs['events'].update_style(text=f'执行记录 {self.logs}')
            self.events.notice(label, message, 'error' if is_error else 'meta')
            if label == '会话':
                self.state.configure(text='本轮回答结束' if message.startswith('本轮回答结束') else message[:18])
                self.activity.configure(text='')
            else:
                self.activity.configure(text=message.split('｜')[0][:20])
            if label in ('实验进度', '会话') or '本机v9分析已返回' in text:
                self.refresh(force=False)
            if not is_error and '中断' not in message and '失败' not in message:
                return
        if is_error or label in ('需要你的答复', '你'):
            self.show('dialog')
        if label == '系统' and message.startswith('CV工作台已就绪') and not (self.port.replay or self.port.demo):
            self.events.notice(label, message)
            self.dialog.welcome()
        else:
            role = 'error' if is_error else 'user' if label == '你' else 'meta'
            self.dialog.notice(label, message, role)

    def tick(self):
        if self.port.closing.is_set():
            self.root.quit()
            return
        try:
            for _ in range(120):
                try:
                    kind, value = self.port.updates.get_nowait()
                except Empty:
                    break
                if kind == 'text':
                    self.append(value)
                elif kind == 'agent':
                    self.dialog.delta(*value)
                elif kind == 'reply':
                    self.dialog.finish_reply(value)
                elif kind == 'draft':
                    self.fill(value)
                elif kind == 'approval':
                    self.review_request(value)
                elif kind == 'records':
                    self.records(value)
                elif kind == 'report':
                    self.report_running = False
                    self.panel.report.update_style(disabled=False)
                    if value:
                        os.startfile(str(value))
                    else:
                        self.append('[错误] 无法生成报告，请检查工作区文件和日志。')
            self.dialog.flush()
        finally:
            self.root.after(65, self.tick)

    def close(self):
        self.send('/quit')
        self.quit_sent = True
        self.state.configure(text='正在退出对话')


def _snapshot(port, selected, stamp):
    try:
        from .lab_view import snapshot
        data = snapshot(port.workbench, selected, stamp)
        port.updates.put(('records', (selected, data, None)))
    except Exception as exc:
        port.updates.put(('records', (selected, None, str(exc))))


def _open_report(port, campaign):
    from ..reporting import refresh
    port.updates.put(('report', refresh(port.workbench, campaign)))
