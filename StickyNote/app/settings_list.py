"""Settings' list on one canvas (v1.2.14, the user: "load fast and smoothly regardless of the size
of the note"). The groups, their cards and their rows are canvas items, laid out by moving them, not
some 170 widgets Tk measured and placed each time (130-210 ms a Settings open); only the quick
controls (switches, choice chips, the stepper) stay widgets, in their rows. It looks as the widget
list did: the same sizes and places, measured from it (spec 2026-11-30-settings-ready-design.md).
"""
from __future__ import annotations

import tkinter as tk

from texts import tr
from ui_common import (_mix, GLYPH, ICON_BOX, MARK_CONTRAST, SECTION_ICON_BOX, UI_FONT, Colors, Tooltip, dot_photo,
                       fit_text, font_of, readable, ui_font)

PRESS_MS = 90                   # a row held down: it deepens and its arrow nudges toward its page this long
LETGO_MS = 140                  # ... let go of without opening (the pointer moved off): back this long
PRESS_NUDGE = 3                 # the arrow's nudge, px (scaled)

LABEL_PAD = 3                   # Tk's own room round a Label's text (its border 2 + pad 1): the widget list's
                                # text sat this far in, so the drawn one does too (screen px, not scaled)


class Row:
    """One setting's row: where it is (canvas y) and its items."""
    __slots__ = ("key", "quick", "top", "bottom", "bg", "icon", "name", "value", "dot", "chev", "line",
                 "full", "help", "control", "window", "stacked", "cut")

    def __init__(self, key):
        self.key, self.quick = key, False
        self.top = self.bottom = 0
        self.bg = self.icon = self.name = self.value = self.dot = self.chev = self.line = None
        self.full, self.help, self.control, self.window = "", "", None, None
        self.stacked = self.cut = False


class SettingsList:
    def __init__(self, sv, area, groups, quick, colors, icons, help_keys, make_control, name_of):
        from ui_common import ScrollArea  # noqa: F401  (the area: ScrollArea(items=True))
        self.sv, self.app, self.area = sv, sv.app, area
        # its own canvas, as tall as the list, in the scroll area's frame: scrolling moves that frame as
        # one window, only the strip coming in drawn (the area's canvas scrolling these items redrew them
        # all, 4-7 ms a frame against ~1, measured, v1.2.14)
        cv = self.cv = tk.Canvas(area.inner, bd=0, highlightthickness=0, height=1)
        cv.pack(fill="x")
        self.rows: dict[str, Row] = {}
        self.groups: list = []              # (caption, edge, card, strips, keys)
        self.height, self.width = 0, 0
        self.tip_text = ""
        self._hover: Row | None = None
        self._tip_at = None                 # (row key, part) the tip is for
        self._laid = None                   # (the width and values it was laid out for)
        self._photos: dict = {}
        self.rings: dict = {}               # key -> its colour dot's ring (readable on the card)
        self._colors, self._icons = colors, icons
        self._glyphs = self.app.icons.available
        f = self.font = (UI_FONT, 9)
        self.cap_font = ui_font(9, True)
        self.measure = font_of(cv, f).measure
        self._line_h = font_of(cv, f).metrics("linespace") + 2 * LABEL_PAD
        self._cap_h = font_of(cv, self.cap_font).metrics("linespace") + 2 * LABEL_PAD
        tag = ("content",)

        def rect():
            return cv.create_rectangle(0, 0, 0, 0, width=0, tags=tag)

        def glyph():
            if self._glyphs:
                return cv.create_image(0, 0, tags=tag)
            return cv.create_text(0, 0, font=(self.app.icon_font, max(6, round(ICON_BOX * 0.7))), tags=tag)

        for group, keys in groups:
            cap = cv.create_text(0, 0, anchor="w", text=tr(group), font=self.cap_font, tags=tag)
            edge, card = rect(), rect()
            strips = [rect() for _ in range(3)]
            self.groups.append((cap, edge, card, strips, keys))
            for i, key in enumerate(keys):
                r = self.rows[key] = Row(key)
                r.quick = key in quick
                if i:
                    r.line = rect()
                r.bg = rect()
                r.icon = glyph()
                r.full = name_of(key)
                r.name = cv.create_text(0, 0, anchor="w", text=r.full, font=f, tags=tag)
                if r.quick:
                    r.help = tr(help_keys[key])
                    r.control = make_control(cv, key)
                    r.window = cv.create_window(0, 0, window=r.control, anchor="e", tags=tag)
                else:
                    r.value = cv.create_text(0, 0, anchor="e", text="", font=f, tags=tag)
                    r.chev = glyph()
                    if key in colors:
                        r.dot = cv.create_image(0, 0, tags=tag)
        self.tip = Tooltip(cv, "")
        self.tip.box = self._tip_box
        cv.bind("<Configure>", lambda e: self.layout(e.width), add="+")
        cv.bind("<Motion>", self._motion, add="+")
        cv.bind("<Leave>", self._leave, add="+")
        cv.bind("<ButtonPress-1>", self._press, add="+")
        cv.bind("<ButtonRelease-1>", self._release, add="+")
        self._pressed: Row | None = None
        self._nudge = 0.0                   # how far the pressed row's arrow has moved (px)
        self._press_u = 0.0                 # how far into its press it is (0 at rest, 1 held)
        self._press_goal = 0.0

    # ---- asking
    def text(self, item) -> str:
        return self.cv.itemcget(item, "text")

    def row_at(self, x, y) -> Row | None:
        """The row under canvas point (x, y)."""
        for r in self.rows.values():
            x0, y0, x1, y1 = self.cv.coords(r.bg) or (0, 0, 0, 0)
            if x0 <= x < x1 and y0 <= y < y1:
                return r
        return None

    def show(self, key):
        """Scroll just enough that ``key``'s row is fully seen (its control is shown only then: Tk
        keeps a canvas's windows out of sight while they are)."""
        r, cv = self.rows[key], self.area.canvas
        self.area.stop_glide()
        view, first = cv.winfo_height(), cv.canvasy(0)
        total = max(1, self.height)
        if r.top < first:
            cv.yview_moveto(r.top / total)
        elif r.bottom > first + view:
            cv.yview_moveto(max(0, r.bottom - view) / total)

    # ---- laying out
    def layout(self, width=None) -> int:
        """Every item to its place for ``width`` px (the canvas's): the widget list's sizes and places.
        Returns the content's height."""
        cv, px = self.cv, self.app.px
        width = int(width if width is not None else self.width)
        if width <= 1:
            return self.height
        sig = (width, tuple(self.text(r.value) if r.value is not None else r.control.winfo_reqwidth()
                            for r in self.rows.values()))
        if sig == self._laid:               # (as it is: an opening, a sync, a resize to the same width
            return self.height              # each asked again, some 3 ms a time)
        self._laid = sig
        self.width = width
        pad = px(14)
        x0, x1 = pad, width - pad                       # (the cards: the page's side room each side)
        edge = px(1)
        rx0, rx1 = x0 + edge, x1 - edge                 # (the rows: inside the card's 1 px edge)
        rw = rx1 - rx0
        icon_w, chev_w, dot_w = px(ICON_BOX), px(SECTION_ICON_BOX), px(11)
        line_h = max(2 * px(7) + icon_w, self._line_h)  # (a row's first line: the icon with its room)
        name_x = rx0 + px(10) + icon_w + px(8)          # (the name's Label's left)
        y = 0
        for cap, edge_i, card, strips, keys in self.groups:
            y += pad
            cv.coords(cap, x0 + LABEL_PAD, y + self._cap_h / 2)
            y += self._cap_h + px(5)
            top = y
            y += edge
            for i, key in enumerate(keys):
                r = self.rows[key]
                if r.line is not None:
                    cv.coords(r.line, rx0 + px(10), y, rx1 - px(10), y + 1)
                    y += 1
                r.top = y
                cy = y + line_h / 2
                cv.coords(r.icon, rx0 + px(10) + icon_w / 2, cy)
                cv.coords(r.name, name_x + LABEL_PAD, cy)
                bottom = y + line_h
                if r.quick:
                    cw, ch = r.control.winfo_reqwidth(), r.control.winfo_reqheight()
                    need = icon_w + px(8) + self.measure(r.full) + 2 * LABEL_PAD + px(12) + cw + px(20)
                    r.stacked = rw < need
                    if r.stacked:               # (a narrow row: the choice on a second line, under the name)
                        cv.itemconfigure(r.window, anchor="nw")
                        cv.coords(r.window, name_x, bottom)
                        bottom += ch + px(8)
                    else:
                        cv.itemconfigure(r.window, anchor="e")
                        cv.coords(r.window, rx1 - px(10), cy)
                else:
                    chev_x1 = rx1 - px(10)
                    cv.coords(r.chev, chev_x1 - chev_w / 2 + (self._nudge if r is self._pressed else 0), cy)
                    value_x1 = chev_x1 - chev_w - px(4)
                    cv.coords(r.value, value_x1 - LABEL_PAD, cy)
                    value_w = self.measure(self.text(r.value)) + 2 * LABEL_PAD
                    room = rw - icon_w - px(8) - value_w - chev_w - px(12) - px(20)
                    if r.dot is not None:
                        dot_x = int(value_x1 - value_w - px(5) - dot_w)    # (where the widget list's
                        dot_y = int(y + (line_h - dot_w) // 2)                # dot canvas sat: its picture
                        cv.coords(r.dot, dot_x + dot_w // 2, dot_y + dot_w // 2)   # at its middle, to the pixel)
                        room -= dot_w + px(5)
                    shown = fit_text(r.full, room, self.measure, self.measure(".")) if room > 0 else "…"
                    r.cut = shown != r.full
                    if shown != self.text(r.name):
                        cv.itemconfigure(r.name, text=shown)
                cv.coords(r.bg, rx0, y, rx1, bottom)
                r.bottom = y = bottom
            y += edge
            cv.coords(edge_i, x0, top, x1, y)
            cv.coords(card, rx0, top + edge, rx1, y - edge)
            for strip in strips:
                cv.coords(strip, x0, y, x1, y + 1)
                y += 1
        y += pad                                        # (room under the last card)
        self.height = y
        if int(cv.cget("height")) != y:
            cv.configure(height=y)
        return y

    # ---- colours and values
    def recolor(self, c, k, ink, words):
        """The note's colours: ``k`` the cards' (rest, lit, edge, strips), ``ink`` the icons',
        ``words`` the values'."""
        cv, px = self.cv, self.app.px
        self._ink = ink
        cv.configure(bg=c.bg)
        for cap, edge, card, strips, _keys in self.groups:
            cv.itemconfigure(cap, fill=c.muted_text)
            cv.itemconfigure(edge, fill=k.edge)
            cv.itemconfigure(card, fill=k.rest)
            for strip, color in zip(strips, k.rest_strips):
                cv.itemconfigure(strip, fill=color)
        for r in self.rows.values():
            if r.line is not None:
                cv.itemconfigure(r.line, fill=c.line)
            cv.itemconfigure(r.bg, fill=k.lit if r is self._hover else k.rest)
            cv.itemconfigure(r.name, fill=c.fg)
            self._paint_glyph(r.icon, self._icons[r.key], ink, ICON_BOX)
            if not r.quick:
                cv.itemconfigure(r.value, fill=words)
                self._paint_glyph(r.chev, GLYPH["unfold"], ink, SECTION_ICON_BOX)

    def _paint_glyph(self, item, glyph, fg, box):
        if self._glyphs:
            self.cv.itemconfigure(item, image=self.app.icons.photo(glyph, fg, self.app.px(box)))
        else:
            self.cv.itemconfigure(item, text=glyph, fill=fg)

    def sync_values(self, value_of, color_of, k):
        """Each row's value now (and its colour's dot), then the names cut anew to the room left."""
        cv = self.cv
        for r in self.rows.values():
            if r.quick:
                continue
            text = value_of(r.key)
            if text != self.text(r.value):
                cv.itemconfigure(r.value, text=text)
            if r.dot is not None:
                color = color_of(r.key)
                size = self.app.px(11)
                ring = readable(cv, Colors.of(cv, color, solid=True).border, k.rest, MARK_CONTRAST)
                photo = dot_photo(self.app, color, ring, size, 1)   # (a ring: shows on its own colour)
                self._photos[r.key], self.rings[r.key] = photo, ring
                cv.itemconfigure(r.dot, image=photo)
        self.layout()

    # ---- the pointer
    def _motion(self, e):
        cv = self.cv
        x, y = cv.canvasx(e.x), cv.canvasy(e.y)
        r = self.row_at(x, y)
        hover = r if r is not None and not r.quick else None
        if hover is not self._hover:
            k = self.sv._card_colors()
            if self._hover is not None:
                cv.itemconfigure(self._hover.bg, fill=k.rest)
            if hover is not None:
                cv.itemconfigure(hover.bg, fill=k.lit)
            self._hover = hover
            cv.configure(cursor="hand2" if hover is not None else "")
            if self._pressed is not None:
                self._press_paint(self._press_u)        # (its press on its own base: lit, or rest off it)
        p = self._pressed
        if p is not None and not p.quick and e.state & 0x100:  # (held: off its row it lets go, back on it
            goal = 1.0 if r is p else 0.0                       # presses again, as a button does)
            if goal != self._press_goal:
                self._press_to(goal, PRESS_MS if goal else LETGO_MS)
        self._tip_for(r, x, y)

    def _leave(self, _e=None):
        if self._hover is not None:
            try:
                self.cv.itemconfigure(self._hover.bg, fill=self.sv._card_colors().rest)
                self.cv.configure(cursor="")
            except tk.TclError:
                pass
            self._hover = None
        self._tip_for(None, 0, 0)

    def _press(self, e):
        self._unpress_now()
        r = self._pressed = self.row_at(self.cv.canvasx(e.x), self.cv.canvasy(e.y))
        if r is not None and not r.quick:   # (the press answers from the mouse going down: the row deepens,
            self._press_to(1.0, PRESS_MS)   # its arrow nudges toward its page; the page's wait is in it)

    def _release(self, e):
        r = self.row_at(self.cv.canvasx(e.x), self.cv.canvasy(e.y))
        pressed = self._pressed
        if r is not None and not r.quick and r is pressed:     # (the row pressed: a press on one and a
            self.sv.open(r.key)                                 # release on another opened that one)
            self._unpress_now()             # (under the page now: at rest when the list comes back)
        elif pressed is not None and not pressed.quick:
            self._press_to(0.0, LETGO_MS, done=self._unpress_now)
        else:
            self._pressed = None

    # ---- the press (2026-12-13, the user's pick C)
    def _press_to(self, u, ms, done=None):
        clock = self.app.clock
        self._press_goal = u
        clock.tween(self.cv, "press", u, ms, read=lambda: self._press_u, write=self._press_paint,
                    done=done, kind="move")

    def _press_paint(self, u):
        r = self._pressed
        if r is None or r.quick:
            return
        self._press_u = u = max(0.0, min(1.0, float(u)))
        k = self.sv._card_colors()
        cv = self.cv
        cv.itemconfigure(r.bg, fill=_mix(cv, k.lit if r is self._hover else k.rest, k.pressed, u))
        dx = u * self.app.px(PRESS_NUDGE) - self._nudge
        if dx:
            cv.move(r.chev, dx, 0)
            self._nudge += dx

    def _unpress_now(self):
        """The pressed row at rest at once (lit if the mouse is on it)."""
        r = self._pressed
        self.app.clock.stop(self.cv, "press")
        if r is not None and not r.quick:
            try:
                if self._nudge:
                    self.cv.move(r.chev, -self._nudge, 0)
                k = self.sv._card_colors()
                self.cv.itemconfigure(r.bg, fill=k.lit if r is self._hover else k.rest)
            except tk.TclError:
                pass
        self._pressed, self._nudge, self._press_u, self._press_goal = None, 0.0, 0.0, 0.0

    # ---- tips: a quick row's help on its name and icon, a cut name's whole text on it
    def _tip_for(self, r, x, y):
        at, text = None, ""
        if r is not None:
            for part in (r.name, r.icon) if r.quick else (r.name,):
                box = self.cv.bbox(part)
                if box and box[0] <= x < box[2] and r.top <= y < r.bottom:
                    at = (r.key, part)
                    text = r.help if r.quick else (r.full if r.cut else "")
                    break
        if at == self._tip_at:
            return
        self._tip_at, self.tip_text = at, text
        self.tip.hide()
        self.tip.text = text
        if text:
            self.tip._schedule()

    def _tip_box(self):
        cv = self.cv
        if self._tip_at is None:
            return cv.winfo_rootx(), cv.winfo_rooty(), cv.winfo_width(), cv.winfo_height()
        x0, y0, x1, y1 = cv.bbox(self._tip_at[1])
        return (cv.winfo_rootx() + int(x0 - cv.canvasx(0)), cv.winfo_rooty() + int(y0 - cv.canvasy(0)),
                int(x1 - x0), int(y1 - y0))
