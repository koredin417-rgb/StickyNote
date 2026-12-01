"""The bin's page: memos moved to the bin, restored or deleted for good (split from ui_views.py,
v1.2.25)."""
from __future__ import annotations

import tkinter as tk
import math
from datetime import datetime, timedelta
import texts
from store import EMPTY_TITLE
from texts import tr
from ui_common import *  # noqa: F401,F403
from list_cards import *  # noqa: F401,F403


# --------------------------------------------------------------------------- bin page
class BinView:
    """Memos moved to the bin, newest first. Each can be restored or deleted for good;
    after BIN_DAYS days they are deleted automatically."""

    def __init__(self, nw: NoteWindow):
        self.nw, self.app = nw, nw.app
        px = self.app.px
        self._order: list[str] = []
        self._armed: dict = {}          # key -> (after job, button, its colors, label, its text and color)
        self.notices: dict = {}         # note id -> the card's "n days left" label (says "click again" when armed)
        self.buttons: dict = {}         # note id -> (restore button, delete button)
        self.frame = tk.Frame(nw.views, bd=0)
        self.head = tk.Frame(self.frame, bd=0)
        self.head.pack(fill="x", padx=px(10), pady=(px(2), px(6)))
        self.info = tk.Label(self.head, text=tr("bin_info", days=BIN_DAYS),
                             font=(UI_FONT, 9), anchor="w")
        self.info.pack(side="left")
        self.empty_btn = IconButton(self.head, self.app, GLYPH["trash"], self.empty_bin, tr("bin_empty_button"),
                                    height=24)
        self.area = ScrollArea(self.frame, self.app)
        self.area.canvas.pack(fill="both", expand=True)

    def memos(self):
        return sorted((n for n in self.app.notes.values() if n.deleted), key=lambda n: n.deleted, reverse=True)

    def titles(self):
        return [self.app.notes[i].title for i in self._order if i in self.app.notes]

    def refresh(self):
        c, px = self.nw.colors, self.app.px
        self._disarm_all()
        for child in self.area.inner.winfo_children():
            child.destroy()
        self.buttons, self.cards = {}, {}     # (note id -> its card's canvas)
        notes = self.memos()
        self._order = [n.id for n in notes]
        self.notices = {}
        if notes:
            self.empty_btn.pack(side="right")
        else:
            self.empty_btn.pack_forget()
            empty_page(self.app, self.area.inner, c, GLYPH["trash"], tr("bin_is_empty"))
        for note in notes:
            self._card(note)
        self.area.to_top()

    @staticmethod
    def time_left(note) -> str:
        try:
            gone = datetime.fromisoformat(note.deleted) + timedelta(days=BIN_DAYS)
        except (TypeError, ValueError):
            return ""
        days = max(0, math.ceil((gone - datetime.now()).total_seconds() / 86400))
        return texts.days_left(days)

    def _card(self, note):
        """A memo in the bin, drawn as the list's cards are (v1.2.6, item 12): the title first, a few
        lines, then a quiet "n days left · date"; the paper lift, and restore and delete for good as
        icons that show under the mouse. One canvas, as the list's (v1.2.8)."""
        px, app = self.app.px, self.app
        c = Colors.of(self.frame, note.color)
        page = self.nw.colors.bg
        k = card_colors(self.frame, note.color, page)
        avail = self.area.canvas.winfo_width()
        if avail <= 1:                  # page not shown yet: use the window's width
            avail = (self.nw.win.winfo_width() if self.nw.win.winfo_width() > 1 else self.nw.pad.width) - 2
        W = max(px(150), avail)
        lv = self.nw.list_view
        cv = tk.Canvas(self.area.inner, bg=page, bd=0, highlightthickness=0, width=W, height=1, takefocus=0)
        cv.pack(fill="x")
        one, ring = px(1), px(1)
        x0, x1, y0 = px(10), W - px(10), one
        ix, rx = x0 + ring + px(8), x1 - ring - px(6)
        tw = max(px(40), x1 - ring - px(8) - ix)
        ring_item = cv.create_rectangle(x0, y0, x1, y0 + 1, width=0, fill=k.rest, tags=("lift",))
        body = cv.create_rectangle(x0 + ring, y0 + ring, x1 - ring, y0 + 2, width=0, fill=k.rest, tags=("lift",))

        def text(x, y, s, font, fill, **kw):
            item = cv.create_text(x, y + 1, anchor="nw", text=s, font=font, fill=fill, tags=("lift",), **kw)
            b = cv.bbox(item)
            return item, x + font_of(cv, font).measure(s), (b[3] - b[1] + 2 if b else
                                                             font_of(cv, font).metrics("linespace") + 2)
        icon = px(SMALL_ICON_BOX)
        top = y0 + ring + px(6)
        title_font = (note.font_family, 10, "bold")
        row_h = max(font_of(cv, title_font).metrics("linespace") + 2, icon)
        delete_x = rx - icon
        restore_x = delete_x - px(CARD_ICON_GAP) - icon
        room = rx - ix - 2 * (icon + 2 * px(CARD_ICON_PAD)) - px(CARD_ICON_GAP) + px(8)
        headed = note.style == "header" and note.header.strip()
        empty = not headed and note.title == EMPTY_TITLE
        title, _r, _h = text(ix, top, lv._fit_line(note.header.strip() if headed else memo_title(note), title_font,
                                                   room), title_font, k.muted if empty else k.fg)
        iy = top + (row_h - icon) // 2
        delete = cv.create_image(delete_x, iy, anchor="nw", tags=("lift",))
        restore = cv.create_image(restore_x, iy, anchor="nw", tags=("lift",))
        y = top + row_h
        if note.style == "image" and note.images:
            y = lv._card_pictures(cv, note, c, ix, y + px(2), tw)
        lines = note.preview_lines(4)
        if lines and not headed:
            lines.pop(0)
        for i, line in enumerate(lines[:3]):
            done = line.startswith("☑")
            font = (note.font_family, 9, "overstrike") if done else (note.font_family, 9)
            _it, _r, h = text(ix + 1, y + (px(2) if i == 0 else 0), line, font, k.muted if done else c.fg,
                              width=tw - 1)
            y += (px(2) if i == 0 else 0) + h
        y += px(3)
        small = (UI_FONT, 9)
        left, fx, fh = text(ix, y, self.time_left(note), small, k.muted)
        since, _fx, _fh = text(fx, y, " · " + _span_label(note), small, k.muted)
        self.notices[note.id] = _ItemText(cv, left, small, after=since)
        bottom = y + fh + px(7) + ring
        cv.coords(ring_item, x0, y0, x1, bottom)
        cv.coords(body, x0 + ring, y0 + ring, x1 - ring, bottom - ring)
        strips = [cv.create_rectangle(x0, bottom + i * one, x1, bottom + (i + 1) * one, width=0, fill=color,
                                      tags=("lift",)) for i, color in enumerate(k.rest_strips)]
        cv.configure(height=bottom + len(strips) * one + px(CARD_GAP))
        danger = readable(self.frame, c.danger, k.lit, MARK_CONTRAST)
        icons = [(delete, GLYPH["trash"], k.muted, danger, False), (restore, GLYPH["restore"], k.muted, k.fg, False)]
        lifts = cv.lifts = CardLift(app, cv, k, body, ring_item, strips, icons, title=title, rise=one)

        def click(event):
            item = cv.find_withtag("current")
            item = item[0] if item else None
            if item == delete and lifts.icons_shown:
                self.delete_forever(note)
            elif item == restore and lifts.icons_shown:
                self.restore(note)
        cv.bind("<Enter>", lambda e: lifts.to(CARD_LEVELS))
        cv.bind("<Leave>", lambda e: lifts.to(0))
        cv.bind("<ButtonRelease-1>", click)
        tip = Tooltip(cv, "")
        for item, key in ((delete, "delete_forever"), (restore, "restore")):
            def tip_on(e, item=item, key=key):
                b = cv.bbox(item)
                if b and cv.itemcget(item, "state") != "hidden":
                    tip.text = tr(key)
                    tip.box = lambda b=b: (cv.winfo_rootx() + b[0], cv.winfo_rooty() + b[1], b[2] - b[0], b[3] - b[1])
                    tip._schedule()

            def tip_off(e):
                tip.hide()
                tip.text, tip.box = "", None
            cv.tag_bind(item, "<Enter>", tip_on, add="+")
            cv.tag_bind(item, "<Leave>", tip_off, add="+")
            cv.tag_bind(item, "<Enter>", lambda e: cv.configure(cursor="hand2"), add="+")
            cv.tag_bind(item, "<Leave>", lambda e: cv.configure(cursor=""), add="+")
        self.buttons[note.id] = (restore, delete)
        self.cards[note.id] = cv

    def restore(self, note):
        self.app.restore_note(note.id)

    def delete_forever(self, note):
        if self._confirm(("delete", note.id), None, self.notices.get(note.id), tr("confirm_delete")):
            self.app.delete_forever(note.id)

    def empty_bin(self):
        if self._confirm(("empty",), self.empty_btn, self.info, tr("confirm_empty")):
            self.app.empty_bin()

    def _confirm(self, key, button, label, text) -> bool:
        """First click arms the button for CONFIRM_MS: it fills red, and ``label`` says
        "click again"; a second click within that time confirms."""
        if key in self._armed:
            self._disarm(key)
            return True
        job = self.frame.after(CONFIRM_MS, lambda: self._disarm(key))
        colors = (button._bg, button._hover, button._fg) if button is not None else None
        said = (label.cget("text"), label.cget("fg")) if label is not None else None
        self._armed[key] = (job, button, colors, label, said)
        danger = self.nw.colors.danger
        if button is not None:
            button._bg = button._hover = danger
            button._fg = "#FFFFFF"
            button.configure(bg=danger)
            button._draw()
        if label is not None:
            label.configure(text=text, fg=danger)
        return False

    def _disarm(self, key):
        job, button, colors, label, said = self._armed.pop(key, (None, None, None, None, None))
        if job is not None:
            try:
                self.frame.after_cancel(job)
            except tk.TclError:
                pass
        if button is not None and button.winfo_exists() and colors:
            button._bg, button._hover, button._fg = colors
            button.configure(bg=button._bg)
            button._draw()
        if label is not None and label.winfo_exists() and said:
            label.configure(text=said[0], fg=said[1])

    def _disarm_all(self):
        for key in list(self._armed):
            self._disarm(key)

    def recolor(self, c):
        for w in (self.frame, self.head):
            w.configure(bg=c.bg)
        self.info.configure(bg=c.bg, fg=c.muted_text)
        _danger_icon(self.empty_btn, c)
        self.area.recolor(c.bg)


def _danger_icon(button, c):
    """An icon button for deleting: drawn in the red of the colors ``c``."""
    button.recolor(c)
    button._fg = button.ink_color = c.danger
    button._draw()


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
