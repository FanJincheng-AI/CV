"""Render Markdown as selectable native text. Never interpret HTML, run commands or load URLs."""
from functools import lru_cache

from .theme import FONT, MONO, INK, MUTED, STRONG, BORDER, PAPER, PANEL, ERROR, SUCCESS, ACCENT


@lru_cache(maxsize=1)
def parser():
    from markdown_it import MarkdownIt
    return MarkdownIt('commonmark', {'html': False, 'maxNesting': 30}).enable(['table', 'strikethrough'])


def configure(view):
    view.configure(font=(FONT, 11), foreground=INK, spacing1=3, spacing2=5, spacing3=3,
                   exportselection=False, selectbackground='#e5ded2', selectforeground=INK)
    for kind, bg, fg in (('trace', PANEL, MUTED), ('reply', '#e0efec', '#205b54')):
        view.tag_configure(kind + '-heading', background=bg, foreground=fg, font=(FONT, 10, 'bold'),
                           lmargin1=10, lmargin2=10, rmargin=6, spacing1=7, spacing3=7)
    view.tag_configure('trace-body', foreground=MUTED, font=(FONT, 10), lmargin1=12, lmargin2=12, rmargin=12)
    view.tag_configure('reply-body', background='#f0f7f5', foreground=INK,
                       lmargin1=12, lmargin2=12, rmargin=12, spacing1=5, spacing3=5)
    for key, color in (('agent', STRONG), ('user', MUTED), ('error', ERROR), ('meta', MUTED)):
        view.tag_configure(key, font=(FONT, 10, 'bold'), foreground=color, spacing1=14, spacing3=3)
    view.tag_configure('request', foreground=INK, wrap='word', rmargin=26, spacing1=5, spacing3=6)
    view.tag_configure('note', foreground=MUTED, font=(FONT, 10))
    view.tag_configure('issue', foreground=ERROR)
    view.tag_configure('gap', font=(FONT, 4), spacing1=0, spacing3=0)
    view.tag_configure('welcome', font=(FONT, 18, 'bold'), spacing1=24, spacing3=12)
    view.tag_configure('item', lmargin1=6, lmargin2=24)
    view.tag_configure('quote', lmargin1=14, lmargin2=14, foreground=MUTED, background=PAPER)
    view.tag_configure('strong', font=(FONT, 11, 'bold'))
    view.tag_configure('em', font=(FONT, 11, 'italic'))
    view.tag_configure('strike', overstrike=True)
    view.tag_configure('link', foreground=SUCCESS, underline=True)
    view.tag_configure('code', font=(MONO, 11), background=PANEL, foreground=ACCENT)
    view.tag_configure('block', font=(MONO, 11), background=PANEL, lmargin1=12, lmargin2=12)
    view.tag_configure('rule', foreground=BORDER, font=(FONT, 7))
    for level, size in enumerate((16, 14, 12), 1):
        view.tag_configure('h'+str(level), font=(FONT, size, 'bold'), spacing1=10, spacing3=6)
    view.tag_configure('thead', font=(FONT, 10, 'bold'), background=PANEL, foreground=STRONG,
                       spacing1=6, spacing3=6)
    view.tag_configure('tcell', font=(FONT, 10), spacing1=5, spacing3=5)
    view.tag_configure('alt', background=PAPER)
    view.tag_raise('sel')


def _inline(token):
    styles = []
    for node in token.children or ():
        kind = node.type
        if node.nesting == 1:
            styles.append({'s_open': 'strike', 'em_open': 'em', 'strong_open': 'strong',
                           'link_open': 'link'}.get(kind, ''))
        elif node.nesting == -1:
            if styles:
                styles.pop()
        elif kind in ('softbreak', 'hardbreak'):
            yield '\n', ()
        elif kind == 'code_inline':
            yield node.content, ('code',)
        elif kind == 'image':
            yield node.content or '图片', ('note',)
        elif node.content:
            yield node.content, tuple(s for s in styles if s)


def _table(view, rows, width):
    """Tab stops use measured CJK widths. Stack a wide table instead of colliding columns."""
    from tkinter import font
    if not rows or not rows[0]:
        return
    measure = font.Font(root=view, font=(FONT, 10, 'bold')).measure
    widths = [max(measure(row[i]) for row in rows) + 15 for i in range(len(rows[0]))]
    if sum(widths) > width:
        for row in rows[1:] or rows:
            for name, value in zip(rows[0], row):
                view.insert('end', name + '　', 'strong', value + '\n', 'tcell')
            view.insert('end', '\n', 'gap')
        return
    offset, stops = 0, []
    for size in widths[:-1]:
        offset += size + (width - sum(widths)) // len(widths)
        stops.append(offset)
    tab = 'tabs-' + '-'.join(map(str, stops))
    view.tag_configure(tab, tabs=tuple(stops), lmargin1=7, lmargin2=7)
    for i, row in enumerate(rows):
        tags = ('thead', tab) if i == 0 else ('tcell', tab, 'alt' if i % 2 == 0 else 'plain')
        view.insert('end', '\t'.join(row) + '\n', tags)


def markdown(view, source):
    tokens = parser().parse(source)
    width = max(260, view.winfo_width() - 38)
    lists, style, table = [], [], None
    for token in tokens:
        kind = token.type
        if kind == 'table_open':
            table = []
        elif kind == 'table_close':
            _table(view, table, width)
            table = None
        elif table is not None:
            if kind == 'tr_open':
                table.append([])
            if kind == 'inline':
                table[-1].append(''.join(s for s, _ in _inline(token)).replace('\t', ' ').replace('\n', ' '))
        elif kind in ('heading_open', 'blockquote_open'):
            style.append('quote' if kind == 'blockquote_open' else 'h' + str(min(int(token.tag[1]), 3)))
        elif kind in ('heading_close', 'blockquote_close'):
            style.pop()
        elif kind in ('bullet_list_open', 'ordered_list_open'):
            lists.append(None if kind == 'bullet_list_open' else int(token.attrGet('start') or 1))
        elif kind in ('bullet_list_close', 'ordered_list_close'):
            lists.pop()
        elif kind == 'list_item_open':
            prefix = '•  ' if lists[-1] is None else str(lists[-1]) + '.  '
            if lists[-1] is not None:
                lists[-1] += 1
            view.insert('end', '　' * (len(lists)-1) + prefix, ('item', 'agent-bullet'))
        elif kind == 'inline':
            block = tuple(style) + (('item',) if lists else ())
            for text, tags in _inline(token):
                view.insert('end', text, block + tags)
            view.insert('end', '\n', block)
        elif kind == 'paragraph_close' and not token.hidden:
            view.insert('end', '\n', 'gap')
        elif kind in ('code_block', 'fence'):
            if token.info:
                view.insert('end', token.info.strip() + '\n', 'note')
            view.insert('end', token.content.rstrip('\n') + '\n', 'block')
        elif kind == 'hr':
            view.insert('end', '─' * min(55, width // 12) + '\n', 'rule')


def _render(view, source, style):
    start = view.index('end-1c')
    try:
        markdown(view, source)
    except Exception:
        # Keep the response readable even on a partially upgraded desktop.
        import logging
        logging.getLogger(__name__).exception('Markdown 渲染失败，显示纯文本')
        view.delete(start, 'end-1c')
        view.insert('end', source + '\n', 'plain')
    view.tag_add(style, start, 'end-1c')


class Transcript:
    """Only the open message is reparsed. Earlier messages remain selectable and scrollable."""
    def __init__(self, view):
        self.view = view
        self.key = None
        self.last_key = None
        self.source = ''
        self.dirty = False
        configure(view)
        view.tag_configure('agent-bullet', foreground=MUTED)

    def _finish(self, bottom):
        t = self.view
        if int(t.index('end-1c').split('.')[0]) > 4000:
            cut = '501.0'
            if self.key is not None and t.compare(cut, '>', 'message_heading'):
                cut = 'message_heading'
            t.delete('1.0', cut)
        t.configure(state='disabled')
        if bottom:
            t.see('end')

    def notice(self, label, message, role='meta', *, formatted=False):
        self.flush()
        self.key, self.source = None, ''
        t = self.view
        bottom = t.yview()[1] > .98
        t.configure(state='normal')
        t.insert('end', label + '\n', role)
        if message and formatted:
            _render(t, message, 'trace-body')
        elif message:
            tag = {'user': 'request', 'error': 'issue', 'meta': 'note'}.get(role, 'plain')
            t.insert('end', message.strip('\n') + '\n', tag)
        self._finish(bottom)

    def section(self, label, message='', *, reply=False):
        """Render a labelled block of saved evidence without inventing a chat message."""
        self.flush()
        self.key, self.source = None, ''
        t = self.view
        bottom = t.yview()[1] > .98
        t.configure(state='normal')
        kind = 'reply' if reply else 'trace'
        if t.compare('end-1c', '>', '1.0'):
            t.insert('end', '\n', 'gap')
        t.insert('end', label + '\n', kind + '-heading')
        if message:
            if reply:
                _render(t, message, 'reply-body')
            else:
                t.insert('end', message.strip('\n') + '\n', 'trace-body')
        self._finish(bottom)

    def welcome(self):
        t = self.view
        t.configure(state='normal')
        t.insert('end', '循环伏安实验\n', 'welcome')
        t.insert('end', '选择 JSON', 'strong', ' 导入初始方案，核对样品和参数后，用一句话描述实验目标。\n')
        t.insert('end', '目标示例\n', 'agent')
        t.insert('end', '对左1-1 样品做最多 3 轮 CV 实验，尽可能减小氧化峰与还原峰的电位差，并汇总各轮结果。\n', 'quote')
        t.insert('end', '实验过程中\n', 'agent')
        t.insert('end', '在“执行记录”查看工具调用，在“本轮详情”核对参数和分析结果。\n'
                        '需要接手时可输入“我来接管”，交还时输入“把控制权交还给 Agent”。\n', 'note')
        self._finish(True)

    def delta(self, key, text):
        if not text:
            return
        if self.key != key:
            self.section('运行轨迹　·　Pi Agent')
            self.key = self.last_key = key
            self.view.mark_set('message_heading', 'end-2l linestart')
            self.view.mark_gravity('message_heading', 'left')
            self.view.mark_set('message_start', 'end-1c')
            self.view.mark_gravity('message_start', 'left')
        self.source += text
        self.dirty = True

    def finish_reply(self, key):
        """Promote only the confirmed message. Keep its Markdown and the other entries intact."""
        if key != self.last_key:
            return
        self.flush()
        t = self.view
        bottom = t.yview()[1] > .98
        t.configure(state='normal')
        t.delete('message_heading', 'message_heading lineend')
        t.insert('message_heading', '最终回复　·　Pi Agent', 'reply-heading')
        t.tag_remove('trace-heading', 'message_heading', 'message_start')
        t.tag_add('reply-heading', 'message_heading', 'message_start')
        t.tag_remove('trace-body', 'message_start', 'message_end')
        t.tag_add('reply-body', 'message_start', 'message_end')
        self.key = self.last_key = None
        self.source = ''
        self._finish(bottom)

    def flush(self):
        if not self.dirty:
            return
        t = self.view
        bottom = t.yview()[1] > .98
        t.configure(state='normal')
        t.delete('message_start', 'end-1c')
        _render(t, self.source, 'trace-body')
        t.mark_set('message_end', 'end-1c')
        t.mark_gravity('message_end', 'left')
        self.dirty = False
        self._finish(bottom)
