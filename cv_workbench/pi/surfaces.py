"""Small native controls for the desktop. All image and font objects live on the Tk thread."""
from functools import lru_cache
import tkinter as tk
from tkinter import font

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from .theme import FONT, INK, MUTED, PANEL, OUTLINE, SELECTED, SUBTLE, STRONG

# Windows ships Segoe MDL2 Assets. Fall back to the command label on other platforms.
GLYPHS = {
    'panel': '\ue700', 'new': '\ue710', 'folder': '\ue838', 'history': '\ue81c',
    'refresh': '\ue72c', 'chat': '\ue8bd', 'list': '\ue8fd', 'right': '\ue76c',
    'launch': '\ue8a7', 'pause': '\ue769', 'stop': '\ue71a', 'reset': '\ue72c',
    'copy': '\ue8c8', 'link': '\ue71b', 'monitor': '\ue7f4', 'details': '\ue946',
    'report': '\ue9d2', 'switch': '\ue8ab', 'lab': '\ue9d9', 'eye': '\ue7b3',
    'back': '\ue72b', 'device': '\ue770', 'send_up': '\ue74a'
}


def frame(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or parent['bg'], **kw)


def label(parent, value, size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=value, fg=color, bg=kw.pop('bg', parent['bg']), anchor='w',
                    bd=0, padx=0, pady=0, font=(FONT, size, 'bold' if bold else 'normal'), **kw)


def icon(parent, key, color=MUTED, size=15):
    text = GLYPHS[key] if has_icons(parent) else '·'
    return tk.Label(parent, text=text, fg=color, bg=parent['bg'], bd=0, padx=0, pady=0,
                    font=('Segoe MDL2 Assets', -size))


def has_icons(parent):
    root = parent._root()
    if not hasattr(root, '_has_mdl2'):
        root._has_mdl2 = 'Segoe MDL2 Assets' in font.families(root)
    return root._has_mdl2


@lru_cache(maxsize=96)
def _tile(w, h, radius, outer, fill, stroke=None, shade=0):
    """Rasterise edges above the display resolution. Cache pixels, never Tcl handles."""
    scale = 3
    w, h = w * scale, h * scale
    r, inset = radius * scale, shade * scale
    rect = (inset, inset, w - inset - 1, h - inset - 1)
    image = Image.new('RGB', (w, h), outer)
    if shade:
        mask = Image.new('L', (w, h))
        ImageDraw.Draw(mask).rounded_rectangle((inset, inset+5, w-inset-1, h-inset+4), r, fill=30)
        image.paste('#231f19', mask=mask.filter(ImageFilter.GaussianBlur(2.6*scale)))
    ImageDraw.Draw(image).rounded_rectangle(rect, radius=r, fill=fill, outline=stroke, width=scale)
    return image.resize((w//scale, h//scale), Image.Resampling.LANCZOS)


def _stretch(tile, width, height):
    """Extend the centre row/column while leaving the corner radii and shadow intact."""
    result = Image.new('RGB', (width, height))
    def segments(src, dst):
        if src == dst:
            return [(0, src, 0, dst)]
        edge = src // 2
        return [(0, edge, 0, edge), (edge, src-edge, edge, dst-edge), (src-edge, src, dst-edge, dst)]
    for l, r, x, x2 in segments(tile.width, width):
        for t, b, y, y2 in segments(tile.height, height):
            patch = tile.crop((l, t, r, b))
            result.paste(patch.resize((x2-x, y2-y), Image.Resampling.NEAREST), (x, y))
    return result


class Surface(tk.Frame):
    def __init__(self, parent, fill, radius, stroke=OUTLINE, shade=0, pad=(12, 10)):
        super().__init__(parent, bg=parent['bg'], bd=0)
        self.fill, self.radius, self.stroke, self.shade = fill, radius, stroke, shade
        self.layer = tk.Label(self, bd=0, bg=self['bg'], highlightthickness=0)
        self.layer.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = frame(self, fill)
        self.body.pack(fill='both', expand=True, padx=pad[0]+shade, pady=pad[1]+shade)
        self.bind('<Configure>', self.paint)
        self._size = None

    def paint(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        key = w, h, self.radius, self['bg'], self.fill, self.stroke, self.shade
        if self._size == key or min(w, h) < self.shade*2+2:
            return
        self._size = key
        # Cache just the corners for resizable panels. The middle is a flat fill.
        cap = self.radius + self.shade + 4
        width, height = min(w, 2*cap+1), min(h, 2*cap+1)
        pixels = _tile(width, height, *key[2:])
        if (width, height) != (w, h):
            pixels = _stretch(pixels, w, h)
        self.bg_image = ImageTk.PhotoImage(pixels, master=self)
        self.layer.configure(image=self.bg_image)

    def outline(self, color):
        self.stroke = color
        self.paint()


class Action(tk.Canvas):
    """Rounded pointer and keyboard target. The image remains behind its native text."""
    def __init__(self, parent, caption, command, bg=None, fg=INK, size=10, *,
                 glyph=None, quiet=False, radius=8, height=32, bold=False, padx=9, tip=None):
        super().__init__(parent, bg=parent['bg'], bd=0, highlightthickness=0,
                         cursor='hand2', takefocus=1, height=height)
        self.caption, self.command, self.fill, self.fg = caption, command, bg, fg
        self.tip = tip or caption
        self.glyph = GLYPHS.get(glyph) if has_icons(parent) else None
        self.quiet = bool(self.glyph and quiet)
        self.radius, self.padx = radius, padx
        self.style = font.Font(root=self, family=FONT, size=size, weight='bold' if bold else 'normal')
        self.hot = self.down = self.focused = self.disabled = False
        self.hint = self.timer = None
        self.resize()
        self.bind('<Configure>', self.paint)
        self.bind('<Enter>', self.enter)
        self.bind('<Leave>', self.leave)
        self.bind('<ButtonPress-1>', self.press)
        self.bind('<ButtonRelease-1>', self.release)
        self.bind('<FocusIn>', lambda _: self.highlight(True))
        self.bind('<FocusOut>', lambda _: self.highlight(False))
        self.bind('<Return>', lambda _: self.invoke())
        self.bind('<space>', lambda _: self.invoke())
        self.bind('<Unmap>', self.leave)

    def resize(self):
        width = self.winfo_reqheight() if self.quiet else self.style.measure(self.caption) + 2*self.padx
        if self.glyph and not self.quiet:
            width += 23
        self.configure(width=max(width, int(self['height'])))

    def update_style(self, *, text=None, fill=None, fg=None, disabled=None):
        if text is not None:
            self.caption = text
            self.resize()
        if fill is not None:
            self.fill = fill
        if fg is not None:
            self.fg = fg
        if disabled is not None:
            self.disabled = disabled
            self.configure(cursor='arrow' if disabled else 'hand2', takefocus=not disabled)
        self.paint()

    def paint(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if min(w, h) < 2:
            return
        outer = self['bg']
        self.delete('all')
        fill = self.fill or outer
        if self.down and not self.disabled:
            fill = '#dfdcd7'
        elif self.hot and not self.disabled:
            fill = SELECTED if fill != SELECTED else '#e4e1dc'
        if fill != outer or self.focused:
            self.bg_image = ImageTk.PhotoImage(_tile(w, h, self.radius, outer, fill,
                                                      SUBTLE if self.focused else None), master=self)
            self.create_image(0, 0, image=self.bg_image, anchor='nw')
        color = '#aaa79f' if self.disabled else STRONG if self.hot else self.fg
        mid = h // 2
        if self.glyph:
            self.create_text(w//2 if self.quiet else self.padx+8, mid, text=self.glyph,
                             font=('Segoe MDL2 Assets', -16), fill=color)
        if not self.quiet:
            self.create_text(self.padx + (23 if self.glyph else 0), mid, text=self.caption,
                             anchor='w', font=self.style, fill=color, tags='caption')

    def highlight(self, value):
        self.focused = value
        self.paint()

    def enter(self, _event):
        self.hot = True
        self.paint()
        if self.quiet and self.tip:
            self.timer = self.after(480, self.tooltip)

    def tooltip(self):
        self.timer = None
        if not self.hot:
            return
        root = self._root()
        self.hint = label(root, '  ' + self.tip + '  ', 9, PANEL, bg=STRONG)
        x = self.winfo_rootx() - root.winfo_rootx()
        y = self.winfo_rooty() - root.winfo_rooty()
        self.hint.place(x=max(6, min(x, root.winfo_width()-self.hint.winfo_reqwidth()-6)),
                        y=y-28 if y > 32 else y+self.winfo_height()+4, height=24)

    def clear_hint(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        if self.hint:
            self.hint.destroy()
            self.hint = None

    def leave(self, _event):
        self.hot = self.down = False
        self.clear_hint()
        self.paint()

    def press(self, _event):
        self.clear_hint()
        self.down = True
        self.paint()

    def release(self, event):
        pressed = self.down
        self.down = False
        self.paint()
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        if not self.disabled:
            return self.command()


button = Action
