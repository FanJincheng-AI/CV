"""Native, local-only experiment browser and inspector."""
import tkinter as tk
from tkinter import font

from PIL import Image, ImageDraw, ImageTk

from ..reporting import num
from .surfaces import Action, Surface, button, frame, icon, label
from .theme import (FONT, INK, MUTED, SUBTLE, ACCENT, BASE, PAPER, PANEL, SELECTED, SURFACE, BORDER,
                    OUTLINE, SUCCESS, WARN, ERROR, INFO)


class RoundButton(Action):
    def __init__(self, parent, record, active, select):
        self.record, self.active = record, active
        super().__init__(parent, record['name'], lambda: select(record['tid']),
                         SELECTED if active else PAPER, height=60, radius=9)
        self.configure(width=1)

    def paint(self, event=None):
        super().paint(event)
        w = self.winfo_width()
        if w < 12:
            return
        # Preserve the rounded background and render a two-line session row.
        self.delete('caption')
        r = self.record
        title = r['name']
        while len(title) > 2 and self.style.measure(title + '  ·  第 ' + str(r['number']) + ' 轮') > w-38:
            title = title[:-2] + '…'
        self.create_text(12, 18, anchor='w', text=title + '  ·  第 ' + str(r['number']) + ' 轮',
                         font=(FONT, 10, 'bold' if self.active else 'normal'), fill=INK)
        self.create_text(12, 41, anchor='w', text=r['rate'], font=(FONT, 9), fill=MUTED)
        status = r['status']
        fg = SUCCESS if status == '分析完成' else ACCENT if '复核' in status else MUTED
        if any(word in status for word in ('失败', '异常', '失效')):
            fg = ERROR
        self.create_text(w-12, 41, anchor='e', text=status[:10], font=(FONT, 9), fill=fg)
        if self.active:
            self.create_text(w-12, 18, text='●', anchor='e', fill=MUTED, font=(FONT, 7))


class ScrollThumb(tk.Canvas):
    """Compact scroll grip, drawn only while the document overflows."""
    def __init__(self, parent, target):
        super().__init__(parent, bg=parent['bg'], width=9, height=1, bd=0, highlightthickness=0)
        self.target = target
        self.first, self.last = 0., 1.
        self.bind('<Configure>', self.draw)
        self.bind('<ButtonPress-1>', self.press)
        self.bind('<B1-Motion>', self.drag)
        self.bind('<MouseWheel>', lambda e: target.yview_scroll(-3 if e.delta > 0 else 3, 'units'))

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        if self.first <= 0 and self.last >= 1:
            self.pack_forget()
        elif not self.winfo_manager():
            self.pack(side='right', fill='y', before=self.target)
        self.draw()

    def draw(self, _event=None):
        height = max(self.winfo_height()-8, 1)
        self.delete('all')
        self.create_line(5, 4+height*self.first, 5, 4+height*self.last, fill='#c5c3bd', width=5, capstyle='round')

    def press(self, event):
        where = event.y / max(1, self.winfo_height())
        self.offset = where-self.first if self.first <= where <= self.last else (self.last-self.first)/2
        self.drag(event)

    def drag(self, event):
        self.target.yview_moveto(event.y / max(1, self.winfo_height()) - self.offset)


def readout(parent, bg, height=3):
    area = frame(parent, bg)
    area.pack(fill='both', expand=True)
    text = tk.Text(area, width=1, height=height, wrap='char', bg=bg, relief='flat', bd=0, padx=5, pady=3,
                   state='disabled', font=(FONT, 10), highlightthickness=0, fg=INK)
    bar = ScrollThumb(area, text)
    text.configure(yscrollcommand=bar.set)
    text.pack(side='left', fill='both', expand=True)
    return text


class History:
    def __init__(self, parent, select):
        self.outer = frame(parent)
        self.outer.pack(fill='both', expand=True)
        self.select = select
        self.canvas = tk.Canvas(self.outer, bg=PAPER, bd=0, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill='both', expand=True)
        self.body = frame(self.canvas, padx=11)
        self.id = self.canvas.create_window(0, 0, window=self.body, anchor='nw')
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.id, width=e.width))
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<MouseWheel>', self.wheel)
        self.body.bind('<MouseWheel>', self.wheel)

    def wheel(self, event):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')

    def update(self, rows, selected):
        for child in self.body.winfo_children():
            child.destroy()
        if not rows:
            label(self.body, '还没有实验记录', 10, MUTED).pack(anchor='w', padx=6, pady=6)
            return
        campaigns = {}
        for row in rows:
            campaigns.setdefault(row['campaign'], []).append(row)
        for name, group in campaigns.items():
            title = label(self.body, name, 9, SUBTLE, wraplength=210, justify='left')
            title.pack(anchor='w', padx=11, pady=(11, 6))
            title.bind('<MouseWheel>', self.wheel)
            for row in group:
                b = RoundButton(self.body, row, selected == row['tid'], self.select)
                b.pack(fill='x', pady=2)
                b.bind('<MouseWheel>', self.wheel)
        if rows[0]['tid'] == selected:
            self.canvas.yview_moveto(0)


class Inspector:
    def __init__(self, root, owner):
        self.owner = owner
        self.data, self.index, self.row = {}, 0, None
        self.reference = False
        self.error = None
        rail = frame(root, BASE, padx=4)
        rail.grid(row=0, column=3, sticky='ns', pady=(8, 10))
        for key, title, action in (
                ('details', '展开或收起实验面板', owner.toggle_inspector),
                ('history', '执行记录', lambda: owner.show('events')),
                ('list', '本轮详情', lambda: owner.show('round')),
                ('report', '实验报告', owner.open_report),
                ('folder', '任务目录', owner.open_folder),
                ('copy', '复制任务目录路径', owner.copy_folder)):
            item = button(rail, title, action, glyph=key, quiet=True, fg=MUTED,
                          height=34, bg=PANEL if key == 'details' else BASE)
            item.pack(pady=(0, 6))
            if key == 'details':
                self.inspector_button = item
        self.frame = side = frame(root, BASE, width=314)
        side.grid(row=0, column=2, sticky='ns', pady=(43, 7))
        side.pack_propagate(False)
        shell = Surface(side, SURFACE, 15, OUTLINE, shade=7, pad=(13, 10))
        shell.pack(fill='both', expand=True)
        main = shell.body
        head = frame(main)
        head.pack(fill='x')
        self.caption = label(head, '实验概览', 11, INK, True)
        self.caption.pack(side='left')
        button(head, '刷新记录', owner.refresh, glyph='refresh', quiet=True, fg=MUTED, height=28).pack(side='right')
        self.round = label(main, '正在读取本地记录', 10)
        self.round.pack(anchor='w', pady=(9, 0))
        self.status = label(main, '', 9, MUTED)
        self.status.pack(anchor='w', pady=(4, 0))
        self.flow = tk.Canvas(main, bg=SURFACE, width=1, height=49, bd=0, highlightthickness=0)
        self.flow.pack(fill='x', pady=(4, 8))
        self.flow.bind('<Configure>', self.draw_steps)
        row = frame(main)
        row.pack(fill='x', pady=(3, 4))
        self.name = label(row, '样品曲线', 10, INK, True)
        self.name.pack(side='left')
        self.toggle = button(row, '看参比', self.switch, fg=MUTED, glyph='switch', height=28, size=9, padx=4)
        self.next = button(row, '切换样品', self.next_sample, glyph='right', quiet=True, height=28, fg=MUTED)
        self.sample = label(main, '', 9, MUTED)
        self.sample.pack(anchor='w')
        self.report = button(main, '打开实验报告', owner.open_report, bg=PANEL, fg=INK,
                             glyph='launch', radius=9, height=36)
        self.report.pack(side='bottom', fill='x', pady=(10, 0))
        self.report.update_style(disabled=True)
        self.warning = label(main, '', 9, ACCENT, wraplength=230, justify='left')
        self.values = frame(main)
        self.values.pack(side='bottom', fill='x', pady=(2, 3))
        self.metrics = []
        for i, name in enumerate(('峰电位差  ΔEp', '氧化峰  Epa', '还原峰  Epc')):
            row = frame(self.values)
            row.pack(fill='x', pady=4)
            label(row, name, 10, MUTED).pack(side='left')
            v = label(row, '—', 10, INK, not i)
            v.pack(side='right')
            self.metrics.append(v)
        self.plot = tk.Canvas(main, bg=SURFACE, width=1, height=1, highlightthickness=0, bd=0)
        self.plot.pack(fill='both', expand=True, pady=(4, 3))
        self.plot.bind('<Configure>', self.draw)
        self.tickfont = font.Font(root=root, family='Segoe UI', size=-14 if owner.large_type else -12)

    def failed(self, message):
        self.display({'history': []})
        self.status.configure(text='本地记录读取失败，请刷新', fg=ERROR)
        self.error = message
        self.draw()

    def display(self, data, pinned=False):
        self.error = None
        self.data, self.index, self.reference = data, 0, False
        self.caption.configure(text='历史回看' if pinned else '本轮实验')
        info = data.get('current')
        if info:
            limit = ' / ' + str(data['cap']) if data['cap'] else ''
            self.round.configure(text=f"{info['name']}     第 {info['number']}{limit} 轮")
            suffix = '已结案' if data.get('close', {}).get('finished') else '本地记录'
            self.status.configure(text=info['status'] + '  ·  ' + suffix, fg=ACCENT if data['warnings'] else MUTED)
        else:
            self.round.configure(text='尚无实验任务')
            self.status.configure(text='等待第一份任务回执', fg=MUTED)
        self.report.update_style(disabled=not info or self.owner.report_running)
        self.draw_steps()
        self.show_row()

    def next_sample(self):
        self.index = (self.index + 1) % len(self.data['measurements'])
        self.show_row()

    def switch(self):
        self.reference = not self.reference
        self.show_row()

    def show_row(self):
        rows = self.data.get('measurements') or []
        self.row = row = rows[self.index] if rows else None
        self.toggle.pack_forget()
        self.next.pack_forget()
        self.name.configure(text='参比曲线' if self.reference else '样品曲线')
        if row:
            self.toggle.update_style(text='看样品' if self.reference else '看参比')
            self.toggle.pack(side='right')
            if len(rows) > 1:
                self.next.pack(side='right')
            self.sample.configure(text=f"{row['position']}   /   通道 {row['channel']}" +
                                  ('' if self.reference else f"   /   {row['params'].get('扫描速率','—')} V/s"))
        else:
            self.sample.configure(text='原始电位与电流')
        pair = row['pair'] if row and not self.reference else {}
        for i, value in enumerate((row['gap'] if pair else None, pair.get('oxidation'), pair.get('reduction'))):
            self.metrics[i].configure(text=num(value, i > 0) + ' mV' if value is not None else '—')
        self.warning.pack_forget()
        if self.data.get('warnings'):
            note = str(self.data['warnings'][0])
            self.warning.configure(text=note[:42] + ('…' if len(note) > 42 else ''))
            self.warning.pack(side='bottom', fill='x', before=self.values, pady=(6, 0))
        self.draw()

    def draw_steps(self, _event=None):
        c = self.flow
        c.delete('all')
        steps = self.data.get('steps') or [(name, 'waiting') for name in ('任务提交', '仪器执行', '结果收集', '峰值分析')]
        dx = c.winfo_width() / 4
        colors = {'done': SUCCESS, 'active': INFO, 'review': WARN, 'error': ERROR}
        short = {'任务提交': '提交', '仪器执行': '执行', '结果收集': '收集', '峰值分析': '分析'}
        for i, (text, state) in enumerate(steps):
            x = (i+.5)*dx
            color = colors.get(state, OUTLINE)
            c.create_line(x-dx/2+2, 12, x+dx/2-2, 12, width=4, fill=color, capstyle='round')
            caption = short.get(text, text[:2]) if self.owner.large_type else text[:4]
            c.create_text(x, 32, text=caption, fill=MUTED if state == 'waiting' else INK, font=(FONT, 9))

    def draw(self, _event=None):
        c = self.plot
        c.delete('all')
        w, h = c.winfo_width(), c.winfo_height()
        if h < 60 or w < 125:
            return
        if not self.row:
            msg = '完成分析后显示曲线和峰值'
            if self.error or self.data.get('warnings'):
                msg = '数据不可用，请核对本轮记录'
            c.create_text(w/2, h/2, text=msg, font=(FONT, 10), fill=MUTED)
            return
        points = self.row['reference' if self.reference else 'sample']
        xs, ys = zip(*points)
        low, high = min(xs), max(xs)
        base, top = min(ys), max(ys)
        half = min((h-53)/2, w*.45)
        ylabels = [f'{top-n*(top-base)/2:.3g}' for n in range(3)]
        xlabels = [f'{low+n*(high-low)/2:.4g}' for n in range(3)]
        left = max(map(self.tickfont.measure, ylabels)) + 7
        right = w - self.tickfont.measure(xlabels[-1])/2 - 3
        start, end = h/2-half, h/2+half
        def px(v):
            return left + (right-left)*(v-low)/(high-low or 1)
        def py(v):
            return end - (end-start)*(v-base)/(top-base or 1)
        def tick(x, y, value, anchor):
            c.create_text(x, y, text=value, fill=MUTED, font=self.tickfont, anchor=anchor)
        scale = 3
        canvas = Image.new('RGB', (w*scale, h*scale), SURFACE)
        pen = ImageDraw.Draw(canvas)
        for n in range(3):
            x = left + n * (right-left)/2
            y = start + n * (end-start)/2
            pen.line((left*scale, y*scale, right*scale, y*scale), fill=BORDER, width=2)
            pen.line((x*scale, start*scale, x*scale, end*scale), fill=BORDER, width=2)
            tick(left-6, y, ylabels[n], 'e')
            tick(x, end+6, xlabels[n], 'n')
        tick(left, start-6, 'I / mA', 'sw')
        tick(right, start-6, 'E / mV', 'se')
        if not self.reference:
            for value in self.row['pair'].values():
                x = px(value)*scale
                for n in range(int(start*scale), int(end*scale), 15):
                    pen.line((x, n, x, n+7), fill='#c99372', width=3)
        pen.line([(px(x)*scale, py(y)*scale) for x, y in points],
                 fill=INFO if self.reference else SUCCESS, width=6, joint='curve')
        self.plot_image = ImageTk.PhotoImage(canvas.resize((w,h), Image.Resampling.LANCZOS), master=c)
        c.tag_lower(c.create_image(0, 0, image=self.plot_image, anchor='nw'))
