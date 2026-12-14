"""Reuse prompt_toolkit widgets for independent input and streaming conversation areas."""
import asyncio
from queue import Empty, Queue
import sys
import threading

from ..errors import WorkbenchError


class Terminal:
    def __init__(self, inputs, *, input_stream=None, output_stream=None, interactive=None, toolkit_input=None, toolkit_output=None):
        self.inputs = inputs
        self.input_stream = input_stream or sys.stdin
        self.output_stream = output_stream or sys.stdout
        self.interactive = (self.input_stream.isatty() and self.output_stream.isatty()) if interactive is None else interactive
        self.toolkit_input, self.toolkit_output = toolkit_input, toolkit_output
        self.pending = Queue()
        self.ready = threading.Event()
        self.loop = self.app = self.output = self.input = None
        self.failure = None
        self.closing = False

    def write(self, text):
        if not self.interactive:
            self.output_stream.write(text); self.output_stream.flush()
        else:
            self.pending.put(text)
            if self.loop and not self.loop.is_closed(): self.loop.call_soon_threadsafe(self._drain)

    def draft(self, text):
        """Only fill an empty editor. Never submit or replace unsent text."""
        def fill():
            if self.input.text:
                self.write('\n[草稿] 保留当前输入，可复制以下内容\n' + text + '\n')
                return
            from prompt_toolkit.document import Document
            self.input.buffer.set_document(Document(text, len(text)))
            self.app.invalidate()
        self.loop.call_soon_threadsafe(fill)

    def _drain(self):
        chunks = []
        while True:
            try: chunks.append(self.pending.get_nowait())
            except Empty: break
        if chunks:
            from prompt_toolkit.document import Document
            text = (self.output.text + "".join(chunks))[-160_000:]
            self.output.buffer.set_document(Document(text, len(text)), bypass_readonly=True)
            self.app.invalidate()

    def _run(self):
        try:
            if not self.interactive:
                self.ready.set()
                for line in self.input_stream:
                    value = line.rstrip("\r\n")
                    self.inputs.put(value)
                    if value == "/quit": return
                self.inputs.put("/quit")
                return
            from prompt_toolkit import Application
            from prompt_toolkit.key_binding import KeyBindings
            from prompt_toolkit.layout import HSplit, Layout, Window
            from prompt_toolkit.layout.controls import FormattedTextControl
            from prompt_toolkit.layout.dimension import Dimension
            from prompt_toolkit.lexers import Lexer
            from prompt_toolkit.mouse_events import MouseEventType
            from prompt_toolkit.styles import Style
            from prompt_toolkit.widgets import Frame, TextArea
            class Roles(Lexer):
                def lex_document(self, document):
                    def line(index):
                        text = document.lines[index]
                        style = "class:user" if text.startswith("[你]") else "class:agent" if text.startswith("Agent ›") else "class:error" if "· 失败" in text or text.startswith("[错误]") else "class:tool" if text.startswith("[工具") else ""
                        return [(style, text)]
                    return line
            self.output = TextArea(read_only=True, scrollbar=True, wrap_lines=True, lexer=Roles(), height=Dimension(min=4, preferred=22))
            def accept(buffer):
                if buffer.text.strip(): self.inputs.put(buffer.text)
                return False
            self.input = TextArea(height=Dimension(min=1, preferred=2, max=4), wrap_lines=True,
                                  prompt="你 › ", multiline=False, accept_handler=accept)
            bindings = KeyBindings()
            toolbar = []
            def shortcut(key, label, command):
                @bindings.add(key)
                def send(event):
                    self.inputs.put(command)
                def click(event):
                    if event.event_type == MouseEventType.MOUSE_UP:
                        self.inputs.put(command)
                toolbar.extend([('class:action', f' {key.upper()} {label} ', click), ('', ' ')])
            shortcut('f1', '帮助', '/help')
            shortcut('f2', '选计划', '/plans')
            shortcut('f3', '最近结果', '/results')
            shortcut('f4', '文件位置', '/files')
            shortcut('f5', '监管状态', '监管状态')
            @bindings.add("c-c")
            def interrupt(event): self.inputs.put("/interrupt")
            @bindings.add("c-q")
            def quit_(event): self.inputs.put("/quit")
            @bindings.add("c-d")
            def eof(event):
                if not self.input.text: self.inputs.put("/quit")
            @bindings.add("pageup")
            def pageup(event): self.output.buffer.cursor_up(count=10)
            @bindings.add("pagedown")
            def pagedown(event): self.output.buffer.cursor_down(count=10)
            root = HSplit([
                Window(FormattedTextControl(lambda: getattr(self, 'title', '  CV   /   Pi 实验工作台     ·     自然语言对话')), style="class:header", height=1),
                Window(FormattedTextControl(toolbar), height=Dimension(min=1, max=2), wrap_lines=True),
                self.output,
                Frame(self.input, title="实验目标或追问 · Enter 发送"),
                Window(FormattedTextControl(" PgUp / PgDn 翻阅    Ctrl+C 中断回答    Ctrl+Q 退出    退出不会停机"), height=1),
            ])
            self.app = Application(layout=Layout(root, focused_element=self.input), key_bindings=bindings,
                    full_screen=True, mouse_support=True, input=self.toolkit_input, output=self.toolkit_output,
                    style=Style.from_dict({"header": "bg:#10364a #e1fbff bold", "action":"bg:#195f63 #ffffff bold",
                        "frame.border":"#558a94", "user": "ansicyan bold", "agent": "ansigreen bold",
                        "tool": "ansiyellow", "error": "ansired bold"}))
            def started():
                self.loop = asyncio.get_running_loop()
                self._drain(); self.ready.set()
            self.app.run(pre_run=started, handle_sigint=False)
        except Exception as exc:
            self.failure = str(exc)
            self.ready.set()
        finally:
            if not self.closing: self.inputs.put("/quit")

    def __enter__(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self.ready.wait(10) or self.failure:
            raise WorkbenchError("TERMINAL_START_FAILED", "交互终端启动失败，请检查终端和prompt_toolkit依赖", reason=self.failure)
        return self

    def __exit__(self, *_):
        self.closing = True
        if self.loop and not self.loop.is_closed():
            def stop():
                self._drain()
                if self.app.is_running: self.app.exit()
            self.loop.call_soon_threadsafe(stop)
        self.thread.join(timeout=3)
