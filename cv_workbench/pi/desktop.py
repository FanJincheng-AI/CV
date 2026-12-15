"""Local Tk console. Only the Pi host may send an instruction to the agent."""
from queue import Empty, Queue
from threading import Event, Thread
import os

from ..errors import WorkbenchError
from .approval_policy import cv_request
from .desk import ApprovalClick, results
from .questions import Question
from .presentation import clean

RESET = '请只执行本次会话的启动复位，返回复位回执，不要导入计划或启动实验。'
CHECK = '请检查当前设备连接、会话、复位和任务状态，只读查询，不要启动实验。'
REPLAY = '按已有计划重放本地模拟数据，分析完成后结束。'
BG, INK, TEAL, MUTED = '#f0f4f7', '#172e45', '#007469', '#53697b'
WHITE, PALE = '#ffffff', '#e0f3ed'
FONT = 'Microsoft YaHei UI'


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
        import tkinter as tk
        from tkinter.scrolledtext import ScrolledText
        self.root, self.port = root, port
        self.ticket = None
        self.quit_sent = False
        self.task_root = port.workbench.workspace.root / 'tasks'
        root.title('Pi  ·  CV 实验工作台')
        root.geometry('1180x780')
        root.minsize(920, 650)
        root.configure(bg=BG)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.report_callback_exception = self.show_error

        def frame(parent, bg=WHITE, **kw):
            return tk.Frame(parent, bg=bg, **kw)

        def label(parent, value, size=10, color=INK, bold=False, **kw):
            return tk.Label(parent, text=value, bg=parent['bg'], fg=color, anchor='w',
                            font=(FONT,size,'bold' if bold else 'normal'), **kw)

        def button(parent, caption, action, bg=BG, fg=INK):
            return tk.Button(parent, text=caption, command=action, cursor='hand2', relief='flat',
                             font=(FONT,10,'bold'), bg=bg, fg=fg, padx=10, pady=7, bd=0,
                             activebackground='#c4e5de', activeforeground=INK)

        head = frame(root, INK, padx=23, pady=15)
        head.pack(fill='x')
        label(head,'Pi    /    CV 实验工作台',15,WHITE,True).pack(side='left')
        mode = '离线回放   ·   无模型与设备' if port.replay else 'Pi 对话   ·   '+str(port.workbench.workspace.machine.get('machine_id','本地工作区'))
        if port.demo:
            mode = '离线模拟   ·   固定指令   /   无网络与真实仪器'
        label(head,mode,10,'#97e3ce',True).pack(side='right')
        body = frame(root,BG,padx=16,pady=16)
        body.pack(fill='both',expand=True)
        body.columnconfigure(0,weight=1)
        body.rowconfigure(0,weight=1)
        center = frame(body,padx=18,pady=14)
        center.grid(row=0,column=0,sticky='nsew',padx=(0,14))
        side = frame(body,padx=16,pady=14,width=346)
        side.grid(row=0,column=1,sticky='ns')
        side.pack_propagate(False)
        title = frame(center)
        title.pack(fill='x')
        label(title,'实验对话',14,INK,True).pack(side='left')
        self.state = label(title,'回放就绪' if port.replay else '等待输入',10,TEAL,True)
        self.state.pack(side='right')
        tools = frame(center)
        tools.pack(fill='x',pady=(12,8))
        if port.replay:
            commands = [('完整对话','对话'),('工具时间线','步骤'),('复位回执','复位'),('文件路径','/files')]
        elif port.demo:
            commands = [('单独复位',RESET),('设备检查',CHECK),('重放并分析',REPLAY),('最近结果','/results')]
        else:
            commands = [('选择 JSON',None),('单独复位',RESET),('设备检查',CHECK),('文件路径','/files')]
        self.actions = {}
        for caption, value in commands:
            action = (self.choose if value is None else
                      lambda value=value: self.send(value) if port.replay or value.startswith('/') else self.fill(value))
            self.actions[caption] = button(tools,caption,action,PALE,TEAL)
            self.actions[caption].pack(side='left',padx=(0,6))

        foot = frame(center)
        foot.pack(side='bottom',fill='x')
        hint = '只读回放   ·   输入「步骤」「对话」或「复位」' if port.replay else 'Enter 发送    Shift + Enter 换行    关闭窗口不会停止仪器'
        if port.demo:
            hint = '点击上方指令填入草稿，按 Enter 发送。每个模拟会话限一轮。'
        self.hint = label(foot,hint,9,MUTED)
        self.hint.pack(anchor='w',pady=5)
        compose = frame(foot,BG,padx=10,pady=10)
        compose.pack(fill='x')
        self.send_button = button(compose,'发送',self.submit,TEAL,WHITE)
        self.send_button.pack(side='right',padx=(9,0))
        self.editor = tk.Text(compose,height=3,width=12,wrap='char',bg=BG,fg=INK,insertbackground=TEAL,
                              relief='flat',font=(FONT,11),undo=True)
        self.editor.pack(side='left',expand=True,fill='x')
        self.editor.bind('<Return>',self.enter)
        self.editor.bind('<Shift-Return>',lambda _:None)
        self.editor.focus_set()

        self.review = frame(foot,'#fff3d8',padx=9,pady=8)
        self.scope = ScrolledText(self.review, height=5, width=20, wrap='char', font=(FONT,10),
                                  bg='#fff3d8', fg='#65430b', relief='flat')
        self.scope.pack(fill='x')
        self.reject = button(self.review,'拒绝',lambda:self.respond(False))
        self.reject.pack(side='right')
        self.accept = button(self.review,'同意本次范围',lambda:self.respond(True),TEAL,WHITE)
        self.accept.pack(side='right',padx=8)

        self.chat = ScrolledText(center,wrap='char',font=(FONT,11),state='disabled',relief='flat',
                                 fg=INK,bg=WHITE,spacing1=3,spacing3=3,width=20,height=6,padx=6)
        self.chat.pack(fill='both',expand=True)
        self.chat.tag_configure('user',background='#ebf2ff',foreground='#224d86',spacing1=8,spacing3=8)
        self.chat.tag_configure('tool',foreground=MUTED,font=(FONT,10))
        self.chat.tag_configure('error',foreground='#a4352a')
        self.chat.tag_configure('agent',foreground=TEAL,font=(FONT,11,'bold'))
        label(side,'任务与结果',13,INK,True).pack(anchor='w')
        label(side,'当前工作区  /  最近五项本地记录',9,MUTED).pack(anchor='w',pady=(4,12))
        if not port.replay and not port.demo:
            bar = frame(side)
            bar.pack(fill='x',side='bottom',pady=(9,0))
            button(bar,'中断回答',lambda:self.send('/interrupt')).pack(side='left')
            button(bar,'暂停后续实验',lambda:self.send('暂停后续实验'),'#fff0e8','#9e4223').pack(side='right')
        label(side,'结果按任务号隔离，下载文件位于 download。',9,MUTED,wraplength=300).pack(side='bottom',fill='x',pady=(8,0))
        row=frame(side)
        row.pack(fill='x',side='bottom',pady=(8,0))
        button(row,'复制路径',self.copy_folder).pack(side='left')
        button(row,'打开任务目录',self.open_folder).pack(side='right')
        button(side,'刷新结果',self.refresh,PALE,TEAL).pack(side='bottom',fill='x',pady=(8,0))
        self.summary=ScrolledText(side,height=6,width=22,wrap='char',bg='#f6f8fa',fg=INK,
                                  font=(FONT,10),relief='flat',padx=10,pady=10,spacing3=5)
        self.summary.pack(fill='both',expand=True)
        self.refresh()
        root.after(50,self.tick)

    def show_error(self, kind, error, tb):
        self.append('\n[错误] '+str(error)+'\n')

    def refresh(self):
        summary = results(self.port.workbench)
        self.summary.configure(state='normal')
        self.summary.delete('1.0','end')
        self.summary.insert('end',summary)
        self.summary.configure(state='disabled')

    def copy_folder(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(str(self.task_root))
        self.append('\n[本地工作区] 已复制任务根目录。\n')

    def open_folder(self):
        os.startfile(str(self.task_root))

    def choose(self):
        from tkinter.filedialog import askopenfilename
        workspace = self.port.workbench.workspace
        location = askopenfilename(parent=self.root, title='选择已有实验计划', initialdir=str(workspace.allowed_inputs[0]),
                                   filetypes=[('实验计划','*.json')])
        if location:
            path = workspace.input_file(location)
            self.fill(f'“{path}”')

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
        if pair:
            self.ticket, prompt = pair
            self.scope.configure(state='normal')
            self.scope.delete('1.0','end')
            self.scope.insert('end',prompt)
            self.scope.configure(state='disabled')
            self.review.pack(side='top',fill='x',before=self.hint)
            self.state.configure(text='请核对本次授权')

    def append(self,text):
        if not text:
            return
        trimmed=text.lstrip()
        style = ('error' if any(k in text for k in ('[错误]','· 失败','曲线漏登记','曲线重复登记'))
                 else 'user' if trimmed.startswith('[你]') else 'agent' if trimmed.startswith('Agent ›')
                 else 'tool' if trimmed.startswith('[') else '')
        bottom = self.chat.yview()[1] > .98
        self.chat.configure(state='normal')
        self.chat.insert('end',text,style)
        if int(self.chat.index('end-1c').split('.')[0]) > 4000:
            self.chat.delete('1.0','501.0')
        self.chat.configure(state='disabled')
        if bottom:
            self.chat.see('end')
        if trimmed.startswith('[会话]'):
            self.state.configure(text=trimmed[4:][:19])
        if '本机v9分析已返回' in text or trimmed.startswith(('[实验进度]', '[会话] 本轮回答结束')):
            self.refresh()

    def tick(self):
        if self.port.closing.is_set():
            self.root.quit()
            return
        for _ in range(120):
            try:
                kind,value = self.port.updates.get_nowait()
            except Empty:
                break
            if kind == 'text':
                self.append(value)
            elif kind == 'draft':
                self.fill(value)
            elif kind == 'approval':
                self.review_request(value)
        self.root.after(60,self.tick)

    def close(self):
        self.send('/quit')
        self.quit_sent=True
        self.state.configure(text='正在退出对话')
