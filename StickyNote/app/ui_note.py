"""One sticky-note window."""
from __future__ import annotations

import calendar as _calendar
import colorsys
import gc
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageGrab, ImageTk

import geom
import holidays
import shortcuts
import texts
import perf
import winapi
from icon import draw_icon
from store import (BIN_DAY_CHOICES, CURSOR_COLORS, CUSTOM_COLORS, EMPTY_TITLE, INLINE, LIST_SORTS, MARK_KINDS,
                   PIN_LIMIT_MAX, SNAP_GAPS, STYLES, TIDY_ORDERS, Note, NoteStore, Pad, Prefs)
from texts import tr
from caret import GlideCaret
from rail_calm import CalmRail
from shots import capture
from ui_picture import *  # noqa: F401,F403  (the parts before this one)

animate_ = animate                 # (minimize / restore take an ``animate`` argument of their own)


# --------------------------------------------------------------------------- a page change's frames
def fade_to(img, rgb, k):
    """``img`` faded ``k`` (0..1) of the way to the colour ``rgb``: one table, no picture of it (a blend
    with a page of the colour read twice as many pixels, v1.2.17)."""
    if k <= 0:
        return img
    if k >= 1:
        return Image.new("RGB", img.size, rgb)
    lut = []
    for c in rgb:
        lut.extend(round(v + (c - v) * k) for v in range(256))
    return img.point(lut)


def scaled_page(img, s, rgb):
    """``img`` scaled ``s`` about its middle, its own size, on the colour ``rgb`` (smaller): grown, only
    the part that shows is drawn (it was drawn whole and cut by pasting, v1.2.17)."""
    if abs(s - 1.0) < 1e-3:
        return img
    w, h = img.size
    sw, sh = max(1, round(w * s)), max(1, round(h * s))
    if s > 1:                               # (placed as the whole grown picture was: the same look)
        x, y = (sw - w) - (sw - w) // 2, (sh - h) - (sh - h) // 2
        kx, ky = w / sw, h / sh
        return img.resize((w, h), Image.BILINEAR, box=(x * kx, y * ky, (x + w) * kx, (y + h) * ky))
    out = Image.new("RGB", (w, h), rgb)
    out.paste(img.resize((sw, sh), Image.BILINEAR), ((w - sw) // 2, (h - sh) // 2))
    return out


class WholeFrame:
    """A page change's whole-note picture, kept for its drill: the page area pasted in a frame, its rail
    and top bar going from the old page's (``full``) to the new one's (``chrome``) in the parts that
    differ only (the title, a mark), the Undo bar (``holes``) as it showed. One picture for the drill:
    it copied and blended the whole note a frame, 5-7 MB at its peak (v1.2.17)."""

    def __init__(self, full, area, holes=()):
        self.full, self.area = full, area             # (area: the page area's box in it)
        self.pic = full.copy()
        self.holes = [(full.crop(b), b[:2]) for b in holes]
        self.chrome, self.parts, self.t = full, [], 0.0

    def _parts_of(self, chrome):
        """The boxes outside the page area where ``chrome`` differs from the old page's picture."""
        W, H = self.full.size
        a, b, a2, b2 = self.area
        out = []
        for band in ((0, 0, W, b), (0, b2, W, H), (0, b, a, b2), (a2, b, W, b2)):
            if band[2] <= band[0] or band[3] <= band[1]:
                continue
            box = ImageChops.difference(self.full.crop(band), chrome.crop(band)).getbbox()
            if box is not None:
                out.append((band[0] + box[0], band[1] + box[1], band[0] + box[2], band[1] + box[3]))
        return out

    def frame(self, img, t, chrome):
        if chrome is not None and chrome is not self.chrome and chrome.size == self.full.size:
            self.chrome, self.parts = chrome, self._parts_of(chrome)
        if self.chrome is not self.full and t != self.t:
            self.t = t
            for box in self.parts:
                part = Image.blend(self.full.crop(box), self.chrome.crop(box), t) if t < 1 else self.chrome.crop(box)
                self.pic.paste(part, box[:2])
        self.pic.paste(img, self.area[:2])
        for part, at in self.holes:
            self.pic.paste(part, at)
        return self.pic


# --------------------------------------------------------------------------- minimized sticker
STICKER_H = 34                  # a minimized note's sticker on the desktop (px at 100 %)
STICKER_W = (96, 180)           # ... its width fits the title, within these (px at 100 %)
STICKER_DRAG = 4                # ... a press that moves this far is a drag, not a click (px at 100 %)
STICKER_FADE_MS = anim.FAST 


class ClipBatch:
    """One resize frame's frozen notes (NoteWindow.clip_to): their windows sized in one
    DeferWindowPos, then painted in one pass, the ones that grew (a window just made bigger shows
    white or black until painted) and the ones that shrank (their picture's pieces moved in)."""

    def __init__(self):
        self.moves, self.wins = [], []

    def size(self, nw, x, y, w, h):
        try:
            hwnd = winapi.hwnd_of(nw.win) if nw.win.winfo_ismapped() else 0
        except tk.TclError:
            return
        self.moves.append((nw, hwnd, int(x), int(y), int(w), int(h)))
        self.wins.append(nw.win)

    def run(self):
        moves, self.moves = self.moves, []
        wins, self.wins = self.wins, []
        if not moves:
            return
        batch = [(hwnd, x, y, w, h) for _nw, hwnd, x, y, w, h in moves if hwnd]
        if batch:
            winapi.defer_move(batch)
        for nw, _hwnd, x, y, w, h in moves:
            try:
                nw.win.geometry(f"{w}x{h}+{x}+{y}")     # (Tk's own record of it)
            except tk.TclError:
                pass
        winapi.paint_now(*wins)


SETTINGS_PICS_KEPT = 4      # pictures of Settings kept for the app (a few colours and sizes in use)


class MiniSticker:
    """A minimized note stays on the desktop as a small sticker in its color, where its
    top-left corner was: a click brings the note back (NoteWindow.restore), a drag moves the
    sticker. It has no taskbar button of its own (the minimized note keeps one)."""

    def __init__(self, nw: NoteWindow):
        self.nw = nw
        app, px, win = nw.app, nw.app.px, nw.win
        fill = nw.note.color
        ink = ink_for(win, fill)
        edge = _mix(win, fill, ink, 0.25)
        top = self.top = tk.Toplevel(app.root)
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg=TIP_KEY)
        try:
            top.attributes("-transparentcolor", TIP_KEY)
        except tk.TclError:
            pass
        font = tkfont.Font(top, font=ui_font(9, True))
        padx, h = px(12), px(STICKER_H)
        lo, hi = px(STICKER_W[0]), px(STICKER_W[1])
        text = memo_title(nw.note).split("\n")[0].strip() or tr("untitled")
        if font.measure(text) > hi - 2 * padx:
            while text and font.measure(text + "…") > hi - 2 * padx:
                text = text[:-1]
            text += "…"
        w = min(max(font.measure(text) + 2 * padx, lo), hi)
        cv = self.cv = tk.Canvas(top, width=w, height=h, bg=TIP_KEY, bd=0, highlightthickness=0,
                                 cursor="hand2")
        cv.pack()
        self._photos = {
            False: ImageTk.PhotoImage(_rounded_card(w, h, px(8), fill, edge), master=top),
            True: ImageTk.PhotoImage(_rounded_card(w, h, px(8), _mix(win, fill, ink, 0.08), edge), master=top),
        }
        self._card = cv.create_image(0, 0, anchor="nw", image=self._photos[False])
        cv.create_text(padx, h // 2, anchor="w", text=text, fill=ink, font=font)
        cv.bind("<Enter>", lambda e: cv.itemconfigure(self._card, image=self._photos[True]))
        cv.bind("<Leave>", lambda e: cv.itemconfigure(self._card, image=self._photos[False]))
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._motion)
        cv.bind("<ButtonRelease-1>", self._release)
        Tooltip(cv, tr("tip_sticker"))
        self._start = None
        self._moved = False

        p = nw.pad
        x = p.x if p.x is not None else win.winfo_rootx()
        y = p.y if p.y is not None else win.winfo_rooty()
        area = app.area_of((x, y, x + w, y + h))
        if area is not None:                # stays on its note's screen
            x = min(max(x, area[0]), area[2] - w)
            y = min(max(y, area[1]), area[3] - h)
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.attributes("-alpha", 0.0)
        top.deiconify()
        top.attributes("-topmost", p.pinned)
        fade(top, "show", 0.0, p.alpha, STICKER_FADE_MS)

    def _press(self, e):
        self._start = (e.x_root, e.y_root, self.top.winfo_x(), self.top.winfo_y())
        self._moved = False

    def _motion(self, e):
        if self._start is None:
            return
        x0, y0, wx, wy = self._start
        dx, dy = e.x_root - x0, e.y_root - y0
        if not self._moved and max(abs(dx), abs(dy)) < self.nw.app.px(STICKER_DRAG):
            return
        self._moved = True
        self.top.geometry(f"+{wx + dx}+{wy + dy}")

    def _release(self, _e):
        clicked = self._start is not None and not self._moved
        self._start = None
        if clicked:
            self.nw.restore()

    def destroy(self):
        try:
            stop_animation(self.top, "show")
            self.top.destroy()
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- note window
TYPING_SYNC_MS = 250            # the stored memo catches up with the typing after this pause


class NoteWindow:
    def __init__(self, app: App, pad: Pad, note: Note, fade_in=False, show=True):
        self.app, self.pad, self.note = app, pad, note
        self.look_version = 0               # bumped whenever what it shows changes (its kept picture: shots)
        if perf.ENABLED:
            perf.perf.track_window(self)
        self._closing = False
        self.sticker: MiniSticker | None = None     # shown on the desktop while minimized
        self.minimized = False              # hidden, standing in as its sticker (minimize / restore)
        self._hooked = False               # the taskbar hook is in (show)
        self.rolling = False                # rolling up into the taskbar (or back): its pad waits (_on_configure)
        self.view = "home"
        self.calendar: CalendarPopup | None = None
        self._jobs = {}
        self._drag = self._resize = None
        self._group: list = []          # while dragging: (window, dx, dy) of the notes moving along
        self._loading = False

        px = app.px
        win = self.win = tk.Toplevel(app.root)
        win.withdraw()
        win.overrideredirect(True)
        self.colors = Colors.of(win, note.color)

        # Windows 11: DWM rounds the corners and draws the shadow; else a 1 px border (win's bg)
        self.edge = 0 if winapi.can_round() else 1
        self._rounded = False               # asked DWM once the window is shown (show)
        self.frame = tk.Frame(win, bd=0)
        self._pack_frame()

        # ---- the C look: a rail down the left side with the note's controls, and the date row
        # along the top of the rest (the memo, or the list / settings / bin pages under it)
        rail = self.rail = tk.Frame(self.frame, bd=0, width=px(RAIL_W), cursor="fleur")
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        self.rail_top = tk.Frame(rail, bd=0, cursor="fleur")
        self.rail_top.pack(side="top", fill="x", pady=(px(RAIL_PAD), 0))
        self.rail_sep = tk.Frame(self.rail_top, width=px(16), height=1, bd=0)    # nav | format
        self.rail_sep_create = tk.Frame(self.rail_top, width=px(16), height=1, bd=0)    # create | views (item 21)
        main = self.main = tk.Frame(self.frame, bd=0)
        main.pack(side="left", fill="both", expand=True)

        def rail_button(glyph, command, tip, master=None, **kw):
            def act():                      # (phase 11: not in the moment the rail came back under the pointer)
                calm = getattr(self, "rail_calm", None)
                if calm is None or calm.armed():
                    command()
            return IconButton(master or self.rail_top, app, glyph, act, tip, width=RAIL_BUTTON[0],
                              height=RAIL_BUTTON[1], box=RAIL_ICON_BOX, **kw)
        self.btn_memo = rail_button(GLYPH["add"], self.new_memo, tr("tip_new_memo"))
        self.btn_window = rail_button(GLYPH["open_window"], lambda: app.new_window(self), tr("tip_new_window"))
        # (item 21: Windows' own "open in a new window", not a second + beside the new memo's)
        self.btn_list = rail_button(GLYPH["list"], self.show_list, tr("tip_list"))
        self.btn_cal = rail_button(GLYPH["calendar"], self.toggle_calendar, tr("tip_calendar"))
        self.btn_pin = rail_button(GLYPH["on_top"], self.toggle_pin, tr("tip_pin"))
        self.nav_buttons = (self.btn_memo, self.btn_window, self.btn_list, self.btn_cal, self.btn_pin)
        # the format buttons: in the rail while the memo text has the focus
        self.btn_bold = rail_button(GLYPH["bold"], lambda: self.toggle_format("b"), tr("tip_bold"))
        self.btn_italic = rail_button(GLYPH["italic"], lambda: self.toggle_format("i"), tr("tip_italic"))
        self.btn_underline = rail_button(GLYPH["underline"], lambda: self.toggle_format("u"), tr("tip_underline"))
        self.btn_strike = rail_button(GLYPH["strike"], lambda: self.toggle_format("s"), tr("tip_strike"))
        self.btn_bullets = rail_button(GLYPH["bullets"], self.toggle_bullets, tr("tip_bullets"))
        self.btn_todo = rail_button(GLYPH["todo"], self.toggle_todo, tr("tip_todo"))
        self.btn_picture = rail_button(GLYPH["picture"], self.pick_images, tr("tip_picture"))
        self.format_buttons = (self.btn_bold, self.btn_italic, self.btn_underline, self.btn_strike,
                               self.btn_bullets, self.btn_todo, self.btn_picture)
        self.btn_more = rail_button(GLYPH["more"], self._more_menu, tr("tip_more"), master=rail)
        self.btn_more.pack(side="bottom", pady=(0, px(RAIL_PAD)))
        self.btn_settings = rail_button(GLYPH["gear"], self.show_settings, tr("tip_settings"), master=rail)
        self.btn_settings.pack(side="bottom")
        self.btn_settings.badge = bool(getattr(app, "update_dot", False))   # (a newer version, not now: v1.2.21)
        self.update_card = None             # its popup beside the gear (update_card.py)
        self.btn_settings.bind("<Enter>", lambda e: self._later(          # (resting on it: Settings made now,
            "prefetch_settings", SETTINGS_PREFETCH_MS, self._prefetch_settings), add="+")    # not at the click)
        self.btn_settings.bind("<Leave>", lambda e: self._drop_job("prefetch_settings"), add="+")   # (v1.2.6, the user: Settings out of the menu, at every size;
                                                # MIN_H leaves room for it and every view button)
        # a short note gives these up first, in this order: they are in the ⋯ menu then. The format
        # buttons go first (B/I/U/S have keys); the calendar button goes last (Q3)
        self.give_way = (self.btn_picture, self.btn_strike, self.btn_underline, self.btn_italic, self.btn_bold,
                         self.btn_bullets, self.btn_todo, self.btn_pin, self.btn_list, self.btn_window,
                         self.btn_cal)
        self._rail_state: tuple | None = None   # the rail buttons shown, in order
        self._rail_hidden: tuple = ()           # ... and those that would show if there were room
        self._editing = False                   # the memo text has the focus: the format buttons show
        self._cover = None                      # the picture standing in while a group resizes
        self._clip = None                       # ... and the box it shows while it does (clip_to)
        self._wide = False                      # Settings shows in a bigger window (the pad keeps its size)
        self._dot_due = False                   # phase 10 K: typed since the last saved dot
        self._dot_state = self._dot_fill = self._dot_at = None     # "flash" / "failed", its colour, place

        bar = self.bar = tk.Frame(main, bd=0, height=self._row_h())
        bar.pack(fill="x")
        bar.pack_propagate(False)
        self.btn_back = IconButton(bar, app, GLYPH["back"], self.go_back, tr("tip_back"), width=30,
                                   height=DATE_ROW_H - 2)
        self.btn_close = IconButton(bar, app, GLYPH["close"], self._close_click, tr("tip_close"), width=34,
                                    height=DATE_ROW_H - 2)
        self.btn_close.pack(side="right")      # (item 20: it reaches the window's edge: a flick to the corner hits it)
        # minimize, left of the close button (picked option B, 2026-11-27): "Top bar only" folds
        self.btn_min = IconButton(bar, app, GLYPH["minimize"], self._min_click, tr("menu_minimize"), width=30,
                                  height=DATE_ROW_H - 2)
        self.btn_min.pack(side="right")
        # the memo's colour, left of − (phase 11: colour from the note, not only in Settings)
        self.btn_color = ColorDot(bar, app, self.color_menu, tr("tip_color"), width=30, height=DATE_ROW_H - 2)
        self.btn_color.pack(side="right", anchor="n")     # (its tab hangs from the note's top edge)
        # today's day, big, with the month and weekday beside it (folded: the memo's lines; on
        # another page: its name), drawn in one canvas: see _draw_row
        self.row = tk.Canvas(bar, width=1, height=1, bd=0, highlightthickness=0, cursor="fleur")
        self.row.pack(side="left", fill="both", expand=True)
        self.row.bind("<Configure>", lambda e: self._draw_row())
        self._num_font = tkfont.Font(win, family=UI_BOLD, size=-px(DATE_NUM_PX), weight="bold")
        self._small_font = tkfont.Font(win, family=UI_FONT, size=-px(DATE_SMALL_PX))
        self._title_font = tkfont.Font(win, family=UI_BOLD, size=-px(DATE_SMALL_PX), weight="bold")
        self._narrow: dict = {}             # font name -> its narrowest glyph's width (fit_text)
        self.date_tip = Tooltip(self.row, tr("tip_date"))
        self.rail_buttons = self.nav_buttons + self.format_buttons + (self.btn_settings, self.btn_more)
        self.buttons = self.rail_buttons + (self.btn_back, self.btn_min, self.btn_close)
        # the date row and the rail's empty part move the note (and the notes snapped to it);
        # double-click on the date row folds it up / unfolds it; right-click: the note's menu
        for w in (bar, self.row, rail, self.rail_top):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_end)
            w.bind("<Button-3>", self._top_menu)
        for w in (bar, self.row):
            w.bind("<Double-Button-1>", lambda e: self.toggle_collapse())

        # ---- pages
        self.views = tk.Frame(self.main, bd=0)
        self.views.pack(fill="both", expand=True)
        self.home = tk.Frame(self.views, bd=0)
        self.header_var = tk.StringVar(win)
        self.header_entry = tk.Entry(self.home, textvariable=self.header_var,
                                     bd=0, relief="flat", highlightthickness=0)
        self.header_preedit = EntryPreedit(self.header_entry)      # (Korean: the syllable being typed shows)
        self.header_hint = EntryHint(self.header_entry, tr("hint_title"), self.header_var)   # (empty: "Title")
        self.header_sep = tk.Frame(self.home, height=1, bd=0)
        self.viewer = ImageViewer(self)
        self.body = tk.Text(self.home, wrap="word", undo=True, bd=0, relief="flat", height=TEXT_MIN_LINES,
                            highlightthickness=0, padx=px(10), pady=px(6),
                            spacing1=px(1), spacing3=px(1))
        for tag in ("b", "i", "bi", "u", "s", "bullet", "todo", "todo_box", "todo_done"):   # later tags win
            self.body.tag_configure(tag)
        self._pending: set | None = None    # formats picked with nothing selected: for what is typed next
        self._raw = 0                       # > 0 while the app itself edits the text
        _watch_text(self.body, self._text_event)
        # the Korean syllable being typed, drawn at the cursor in the memo's font and colors
        self.preedit = tk.Label(self.body, bd=0, padx=0, pady=0)
        self.body.bind("<KeyPress>", lambda e: self.win.after_idle(self._show_preedit), add="+")
        self.body.bind("<KeyRelease>", lambda e: self._show_preedit(), add="+")
        self.body.bind("<FocusOut>", lambda e: self.preedit.place_forget(), add="+")

        # "+ Add picture" under the text of an image memo: each picture is a new tab
        self.add_bar = tk.Canvas(self.home, height=px(26), bd=0, highlightthickness=0, cursor="hand2")
        self.add_bar.bind("<Configure>", lambda e: self._draw_add_bar())
        self.add_bar.bind("<Enter>", lambda e: self._draw_add_bar(hover=True))
        self.add_bar.bind("<Leave>", lambda e: self._draw_add_bar())
        self.add_bar.bind("<ButtonRelease-1>", lambda e: self.add_inline_pictures())
        self._inline: dict = {}             # embedded image name in the text -> (file name, PhotoImage)
        # a period memo: a thin band like the calendar's, "11/10 ~ 11/13 · 4일" (click: the calendar)
        self.period_band = tk.Canvas(self.home, height=px(18), bd=0, highlightthickness=0, cursor="hand2")
        self.period_band.bind("<Configure>", lambda e: self._draw_period_band())
        self.period_band.bind("<ButtonRelease-1>", lambda e: self.show_period())
        Tooltip(self.period_band, tr("tip_period_band"))
        Tooltip(self.add_bar, tr("tip_add_picture_bar"))
        self.list_view = ListView(self)
        self._settings_view = self._bin_view = None     # made the first time they are opened

        # ---- undo bar, shown for a while after a memo goes to the bin
        self._undo_note: Note | None = None
        self._notice = False
        # (a rounded dark card, not a hard-edged bar: a canvas with a smooth card picture behind the
        # text and the button, which sit in toast_box)
        self.toast = tk.Canvas(self.main, bd=0, highlightthickness=0)
        self.toast_box = tk.Frame(self.toast, bd=0)
        self.toast.create_window(px(TOAST_INSET), px(TOAST_INSET), window=self.toast_box, anchor="nw")
        self.toast_text = tk.Label(self.toast_box, text=tr("toast_moved"), font=(UI_FONT, 9),
                                   padx=px(8), pady=px(4))
        self.toast_text.pack(side="left")
        self._undo_action = None
        self._made = None                   # (memo, its undo): made just now here, Ctrl+Z takes it back
        self.undo_button = FlatButton(self.toast_box, "", self._toast_undo)       # an undo icon
        self.undo_button.configure(padx=px(7))
        self.undo_button.pack(side="left", padx=(0, px(4)))
        self.undo_button.tooltip = Tooltip(self.undo_button, tr("undo"))

        # ---- resize grip, bottom-right
        g = px(12)
        self.grip = tk.Canvas(self.frame, width=g, height=g, bd=0, highlightthickness=0, cursor="size_nw_se")
        self._place_grip()
        self.grip.bind("<ButtonPress-1>", self._resize_start)
        self.grip.bind("<B1-Motion>", self._resize_move)
        self.grip.bind("<ButtonRelease-1>", self._drag_end)
        for seq in ("<Motion>", "<Leave>"):     # (pages: the grip comes and goes with the pointer)
            win.bind(seq, self._grip_follow, add="+")

        # ---- events
        self._trace_ids = [(self.header_var,       # removed in destroy(): a trace keeps this window alive
                            self.header_var.trace_add("write", lambda *a: self._sync_soon()))]
        self.header_entry.bind("<Return>", lambda e: (self.body.focus_set(), "break")[1])
        self.body.bind("<<Modified>>", self._on_body_modified)
        self.body.bind("<<Selection>>", lambda e: self._update_format_buttons())
        self.body.bind("<<Selection>>", lambda e: self.app.clock.request(self._light_selection), add="+")
                                            # (once a frame: a drag sends one at every move)
        self.body.bind("<Return>", self.newline)
        self.body.bind("<BackSpace>", self.backspace)
        self._key_binds: list = []          # (widget, sequence) bound for the keys of shortcuts.ACTIONS
        self.bind_keys()                    # (bold ... reopen: the keys the user chose, v1.2.18)
        self.body.bind("<Control-z>", self._ctrl_z)
        self.body.bind("<Control-Lock-Z>", lambda e: self._ctrl_z(e) or (self.body.event_generate("<<Undo>>"),
                                                                          "break")[1])
        for w in (self.body, self.header_entry):     # Caps Lock: copy, cut and select all as without it
            for k, virtual in (("C", "<<Copy>>"), ("X", "<<Cut>>"), ("A", "<<SelectAll>>")):
                w.bind(f"<Control-Lock-{k}>", lambda e, w=w, v=virtual: (w.event_generate(v), "break")[1])
        # to-do lines: click the box to tick it; the line under the mouse shows undo / remove
        self.body.bind("<Button-1>", self._todo_click, add="+")
        self.body.bind("<Motion>", self._todo_hover, add="+")
        self.body.bind("<Leave>", lambda e: self._later("todo_hover", 80, self._todo_hover_check), add="+")
        self.body.bind("<MouseWheel>", lambda e: self._hide_todo_icons(), add="+")
        self.body_scroll = OverlayScroll(self.body, app, units=3)     # a theme-colored thumb while it scrolls
        self.caret = GlideCaret(self)       # phase 10 A/B: a caret that glides and breathes
        self.rail_calm = CalmRail(self)     # phase 11: the rail fades away while the note rests
        self.body_scroll.on_scroll = lambda: (self.caret.follow_soon(jump=True), self._boxes_soon())
        self._box_pool: list = []           # to-do boxes drawn smooth over the box characters (_draw_boxes)
        self.body.bind("<Configure>", lambda e: self._boxes_soon(), add="+")
        self.body_scroll.wheel_to = self._body_wheel
        self.body.bind("<MouseWheel>", self._body_wheel, add="+")    # (phase 10: it glides)
        self._todo_row = None
        self._body_cursor = "xterm"         # changed only when it must: setting it again makes it flicker
        self.todo_undo = tk.Label(self.body, bd=0, cursor="hand2")
        self.todo_remove = tk.Label(self.body, bd=0, cursor="hand2")
        self.todo_undo.bind("<ButtonRelease-1>", lambda e: self._todo_row and self.set_done(self._todo_row, False))
        self.todo_remove.bind("<ButtonRelease-1>", lambda e: self._todo_row and self.remove_todo(self._todo_row))
        for icon, glyph, mirror in ((self.todo_undo, "undo", True), (self.todo_remove, "remove", False)):
            icon.bind("<Enter>", lambda e, i=icon, g=glyph, m=mirror: paint_glyph(app, i, GLYPH[g], self.colors.fg,
                                                                                   mirror=m))
            icon.bind("<Leave>", lambda e, i=icon, g=glyph, m=mirror: (
                paint_glyph(app, i, GLYPH[g], self.colors.muted, mirror=m), self._later("todo_hover", 80,
                                                                                        self._todo_hover_check)))
        Tooltip(self.todo_undo, tr("tip_todo_undo"))
        Tooltip(self.todo_remove, tr("tip_todo_remove"))
        self.body.bind("<Configure>", lambda e: self._todo_row and self._later(     # (item 15: the text
            "todo_follow", 0, lambda: self._todo_row and self._show_todo_icons(self._todo_row)), add="+")  # re-laid
        for w in (self.body, self.header_entry, win):
            w.bind("<Control-v>", self._paste)
            w.bind("<Control-V>", self._paste)
        # a memo picked in the calendar (clicked there, nothing typed or clicked here since): Delete
        # bins it even when the keys stayed with this note; any other key or a click here unpicks it
        self.body.bind("<Delete>", self._delete_picked, add="+")
        self.body.bind("<Button-3>", lambda e: (self._text_menu(e.x_root, e.y_root), "break")[1])
        for seq in ("<Key>", "<ButtonPress-1>"):
            self.body.bind(seq, lambda e: self.calendar.unpick() if self.calendar else None, add="+")
        win.bind("<Escape>", self._escape)
        for key in ("<Shift-F10>", "<App>"):    # (item 14: a menu from the keyboard, as in Windows)
            self.body.bind(key, lambda e: (self._menu_key(text=True), "break")[1])
            win.bind(key, lambda e: (self._menu_key(text=False), "break")[1])
        win.bind("<MouseWheel>", self._wheel)
        win.bind("<Configure>", self._on_configure)
        win.bind("<FocusIn>", lambda e: setattr(app, "last_note", self), add="+")    # (App._bring_notes)
        win.bind("<FocusIn>", self._focus_in, add="+")     # the format buttons follow the memo's focus
        # Taskbar "Close window" and Alt+F4 send WM_CLOSE. Without this Tk just destroys the
        # window and the app runs on with nothing on screen, blocking the next start.
        win.protocol("WM_DELETE_WINDOW", self.close)
        winapi.hook_ime(win.winfo_id())     # Korean: keep the last syllable, no white IME box
        for w in (self.body, self.header_entry, self.list_view.search_entry):
            _finish_typing_first(w)
            # no white IME box over a picture memo (or anywhere): said again at every focus
            w.bind("<FocusIn>", lambda e: winapi.hide_ime_box(self.win.winfo_id()), add="+")

        win.geometry(f"{pad.width}x{pad.height}+{pad.x}+{pad.y}")
        self._arrange_chrome(pad.width, pad.height)
        tab, open_calendar = pad.tab, pad.calendar
        self._load_note(note)
        self._show_view("home")
        if fade_in:                         # a new or reopened note fades in (OPEN_FADE_MS)
            win.attributes("-alpha", 0.0)
        self._first = (tab, fade_in)
        if show:                            # (show False: App.new_window shows it at the next frame)
            self.first_show()

    def first_show(self):
        """The note on the screen for the first time: laid out, painted, fading in. Opened while
        other notes move, it comes a frame after its widgets were built (App.new_window): the two
        cost some 9 and 10 ms, and together they missed the frame of what was moving (v1.2.12)."""
        first, self._first = getattr(self, "_first", None), None
        if first is None:
            return
        tab, fade_in = first
        self.show(focus=False)
        note = self.note
        if note.style == "image" and 0 < tab < len(note.images):    # the picture it was showing
            self.switch_tab(tab)
        self._built = True              # (App.open_calendars / set_language open the calendar, once every window is there)
        self._later("ready_settings", SETTINGS_AHEAD_MS, lambda: self.app.clock.idle(self._ready_settings))
        if self.pad.collapsed:              # it was folded up when the app closed
            self._apply_collapsed()
        if fade_in:
            fade(self.win, "fade", 0.0, self.pad.alpha, OPEN_FADE_MS)

    # ---- pages -----------------------------------------------------------------
    @property
    def settings_view(self) -> SettingsView:
        """The settings page, made the first time it is needed (some 100 widgets each note
        need not have before it is opened)."""
        if self._settings_view is None:
            sv = self._settings_view = SettingsView(self)
            sv.recolor(self.colors)             # (its pages' entries are hooked when made: settings_pages)
        return self._settings_view

    def end_covers(self):
        """It is about to move or resize: a slide's picture over it (the rail's, a page change's,
        Settings' grow card) is a window of its own that would stay behind; it goes now."""
        try:
            self.rail_calm._end_cover()
            self._end_page_change()
        except (AttributeError, tk.TclError):
            pass
        self._end_grow_cover()

    def _end_grow_cover(self):
        top, self._grow_top = getattr(self, "_grow_top", None), None
        if top is not None:
            stop_animation(top, "alpha")
            try:
                top.destroy()
            except tk.TclError:
                pass
            if getattr(top, "_see", None) is not None:  # (the note was hidden under it: back at once)
                stop_animation(self.win, "fade")
                try:
                    self._apply_alpha()
                except tk.TclError:
                    pass

    def _drop_job(self, key):
        job = self._jobs.pop(key, None)
        if job is not None:
            try:
                self.win.after_cancel(job)
            except tk.TclError:
                pass

    def _prefetch_settings(self):
        """The pointer rests on the gear: Settings' page is made now, while nothing moves, so the click
        only shows it (made at the click, some 100 ms of its ~150 widgets ran before the note grew
        and its first frames missed, the user: not smooth, v1.2.12). Kept as long as if left."""
        if self.view == "settings" or self._closing or self.app.moving or self.app.clock.busy:
            return
        if self.view == "home":             # (the memo's picture too, for the page change's slide: taken at
            self.app.shots.shot(self)       # the click, ~20 ms of it, v1.2.14; the pointer is on the gear,
                                            # outside the page area the slide shows)
        if self._settings_view is None:
            self.settings_view              # (made: the property)
            self._later("free_settings", SETTINGS_KEEP_MS, self._free_settings)

    def _ready_settings(self):
        """Made ahead, the app quiet (SETTINGS_AHEAD_MS after the note shows): its first opening only shows
        it. Shown notes only; one note at a time (several at the app's start: a little apart)."""
        if (self._settings_view is not None or self.view == "settings" or self._closing or self.minimized
                or self.pad.collapsed or self.app.moving):
            return
        try:
            if not self.win.winfo_ismapped():
                return
        except tk.TclError:
            return
        now = time.monotonic()
        if now - getattr(self.app, "_settings_made_at", 0.0) < 0.3:    # (another note's just now: a little later)
            self._later("ready_settings", 300, lambda: self.app.clock.idle(self._ready_settings))
            return
        self.app._settings_made_at = now
        self.settings_view                  # (made: the property)

    def _free_settings(self):
        """Settings left a while ago (SETTINGS_KEEP_MS): a view whose pages were opened goes (some 2-3 MB of
        widgets; the list made again ahead, SETTINGS_AHEAD_MS). The list alone (a dozen widgets: v1.2.14)
        is kept, so the next opening only shows it."""
        sv = self._settings_view
        if sv is None or self.view == "settings" or self._closing:
            return
        if not dict(sv.pages):
            return
        self._settings_view = None
        sv.release()
        try:
            sv.frame.destroy()
        except tk.TclError:
            pass
        self.app.clock.idle(gc.collect)     # (widgets in cycles: freed now the app is quiet)
        self._later("ready_settings", SETTINGS_AHEAD_MS, lambda: self.app.clock.idle(self._ready_settings))

    @property
    def bin_view(self) -> BinView:
        if self._bin_view is None:
            self._bin_view = BinView(self)
            self._bin_view.recolor(self.colors)
        return self._bin_view

    def _show_view(self, view, animate=True):
        if self.pad.collapsed and getattr(self, "_built", False):   # e.g. a day clicked in the calendar
            self.toggle_collapse()
        old_view = getattr(self, "view", view)
        if view != old_view and getattr(self, "_tip_up", False):   # (a one-time tip is for the page it
            self.hide_undo()                                        # came on: it covered other pages' rows)
        calm = getattr(self, "rail_calm", None)
        if calm is not None and calm.hidden and view != "home":    # pages keep the rail: back at once, before
            calm.show(cover=False)          # the page change takes its picture (phase 11)
        resize = self._wide and view != "settings"          # (the window changes size: no slide)
        held = self._hold_for_shrink() if resize and animate and view != old_view else None
        before = self._page_area_picture() if view != old_view and animate and not resize else None
        if before is None and held is None:     # (a change running: its picture taken over by the next,
            self._end_page_change()             # v1.2.16; a held picture: the drill back takes it over)
        forward = PAGE_DEPTH.get(view, 1) >= PAGE_DEPTH.get(old_view, 0)
        self.view = view
        if view == "settings":              # (kept while it is used; freed a while after it is left)
            job = self._jobs.pop("free_settings", None)
            if job is not None:
                self.win.after_cancel(job)
        elif self._settings_view is not None:
            self._later("free_settings", SETTINGS_KEEP_MS, self._free_settings)
        PopupMenu.close_current()
        self.list_view.hide_preview()
        for page in (self.list_view, self._settings_view, self._bin_view):
            if page is not None:
                page.frame.pack_forget()
        self.home.pack_forget()
        self._show_close()
        if view == "home":
            self.btn_back.pack_forget()
            self.home.pack(fill="both", expand=True)
        else:                               # the date row: back, the page's name, close; the rail stays
            if not self.btn_back.winfo_manager():
                self.btn_back.pack(side="left", before=self.row)
            page = (self.list_view if view == "list" else self.settings_view if view == "settings"   # (only the
                    else self.bin_view)     # page shown: a dict of all three made Settings at every first page,
                                            # ~150 widgets, ~300 ms, measured in the final pass)
            page.frame.pack(fill="both", expand=True)
        if resize:                          # (the pages swapped first, then the window its own size again:
            self._end_wide()                # shrunk first, Settings showed squeezed into it, the user, v1.2.12)
        self._arrange_chrome()              # (the format buttons are the memo's)
        self.bump_look()
        if not self.pad.collapsed:
            self._place_grip()              # (none on Settings)
        tk.Misc.tkraise(self.grip)
        self._place_toast()
        self.caret.follow_soon(jump=True)
        self.rail_calm.check_soon()         # (pages: it shows; back on the memo: it may rest again)
        if before is not None:              # (the drill's pipeline: in the note's own window when see-through,
            self._drill(before, forward, style="slide")    # each frame shown in its tick, v1.2.16)
        elif held is not None:
            self._drill_from_held(held)

    def _hold_for_shrink(self):
        """Leaving Settings on a small note (its window grown for it): Settings' picture, cropped to the
        note's own box, put up where the note will be before the window shrinks, so the shrink shows it,
        not the memo being drawn; the drill back to the memo takes it over (_drill_from_held). It was a
        cut (v1.2.16, transition_bench). None: a cut still (Animations off, folded, a cover up...)."""
        if (not getattr(self, "_built", False) or self.app.clock.mode == "off" or self.pad.collapsed
                or self._cover is not None or getattr(self, "_page_cover", None) is not None
                or getattr(self, "_grow_top", None) is not None or self.app.moving
                or self.app.motion.drives(self.pad.id)):
            return None
        try:
            if not self.win.winfo_ismapped() or self.win.state() != "normal":
                return None
            wx, wy = self.win.winfo_rootx(), self.win.winfo_rooty()
            shot = capture(self.win, drawn=True)
        except tk.TclError:
            return None
        x0, y0, x1, y1 = _pad_box(self.pad)
        w, h = x1 - x0, y1 - y0
        if shot is None or w < 2 or h < 2:
            return None
        whole = shot.convert("RGB").crop((x0 - wx, y0 - wy, x0 - wx + w, y0 - wy + h))
        c = self.colors
        try:
            if self.pad.alpha < 0.999:      # (see-through: in the note's own window, as the drill's)
                hold = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=c.bg, width=w, height=h)
                hold._photo = ImageTk.PhotoImage(whole, master=hold)
                hold.create_image(0, 0, anchor="nw", image=hold._photo)
                hold.place(x=0, y=0, width=w, height=h)
                tk.Misc.tkraise(hold)
                hold._inside = True
            else:                           # (solid: a window of its own, up and painted first)
                hold = tk.Toplevel(self.win)
                hold.withdraw()
                hold.overrideredirect(True)
                cv = tk.Canvas(hold, bd=0, highlightthickness=0, bg=c.bg, width=w, height=h)
                cv.pack(fill="both", expand=True)
                hold._photo = ImageTk.PhotoImage(whole, master=hold)
                cv.create_image(0, 0, anchor="nw", image=hold._photo)
                hold.geometry(f"{w}x{h}+{x0}+{y0}")
                hold.attributes("-topmost", bool(self.pad.pinned))
                hold.deiconify()
                if self.edge == 0:
                    winapi.clip_box(hold, w, h, self.app.px(8))
                hold.lift(self.win)
                hold.update_idletasks()
                winapi.paint_now(hold)
                winapi.flush_drawing()
            hold._kind = "hold"
        except tk.TclError:
            return None
        self._page_cover = hold
        return hold, whole

    def _drill_from_held(self, held):
        """The window the note's size again (Settings left): the drill back to the memo from Settings'
        picture, taking the held picture over."""
        hold, whole = held
        if getattr(self, "_page_cover", None) is not hold:
            return
        try:
            self.win.update_idletasks()     # (the memo laid out at its size, under the picture)
            v = self.views
            bx, by = v.winfo_rootx() - self.win.winfo_rootx(), v.winfo_rooty() - self.win.winfo_rooty()
            box = (bx, by, bx + v.winfo_width(), by + v.winfo_height())
        except tk.TclError:
            self._end_page_change()
            return
        if whole.size != (self.win.winfo_width(), self.win.winfo_height()) or box[2] - box[0] < 2:
            self._end_page_change()
            return
        self._full_shot = whole
        self._drill((whole.crop(box), box), False, style="drill")

    # ---- moving between pages: the new one slides in 12 px and fades (picked option D) -------
    def _page_area_picture(self):
        """The page area as it shows now, (image, box in the window), when a page change may be
        animated: built, showing, not folded or frozen or rolling, Animations not Off. Else None."""
        clock = self.app.clock
        try:
            if (not getattr(self, "_built", False) or clock.mode == "off" or self.pad.collapsed
                    or self._cover is not None or getattr(self, "_rolling_cover", None) is not None
                    or self.app.moving or self.app.motion.drives(self.pad.id)     # (gliding: it would stay
                                                                                  # behind, v1.2.7 review)
                    or not self.win.winfo_ismapped() or self.win.state() != "normal"):
                return None
            v = self.views
            x, y = v.winfo_rootx() - self.win.winfo_rootx(), v.winfo_rooty() - self.win.winfo_rooty()
            box = (x, y, x + v.winfo_width(), y + v.winfo_height())
        except tk.TclError:
            return None
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return None
        run = getattr(self, "_page_cover", None)
        if getattr(run, "_last", None) is not None and getattr(run, "_box", None) == box:
            self._full_shot = run._last_full    # (a drill running: its frame showing now, where the next
            return run._last.copy(), box        # one starts; the note under it is already the new page)
        shot = (self.app.shots.peek(self) if self.view == "home" else None) or self.app.shots.fresh(self, keep=False, drawn=True)
        if shot is None:                    # (the memo's picture kept if still current: v1.2.14)
            return None
        self._full_shot = shot             # (the whole note: the drill's rail and top bar, v1.2.14)
        img = shot.crop(box).convert("RGB")
        bg = tuple(round(v * 255) for v in _rgb(self.win, self.colors.bg))
        draw = ImageDraw.Draw(img)
        for x0, y0, x1, y1 in self._page_overlays():  # (the Undo / tip bar stays live: not in the picture)
            draw.rectangle((x0 - box[0], y0 - box[1], x1 - box[0] - 1, y1 - box[1] - 1), fill=bg)
        return img, box

    def _page_overlays(self):
        """Where (in the window) what floats over the pages shows: the Undo / notice / tip bar."""
        out = []
        try:
            wx, wy = self.win.winfo_rootx(), self.win.winfo_rooty()
            for w in (getattr(self, "toast", None),):
                if w is not None and w.winfo_exists() and w.winfo_ismapped():
                    x, y = w.winfo_rootx() - wx, w.winfo_rooty() - wy
                    out.append((x, y, x + w.winfo_width(), y + w.winfo_height()))
        except tk.TclError:
            pass
        return out

    def _drill(self, before, forward, style="drill"):
        """Settings' list <-> a setting's page, drilled (the user's pick C among five previews, v1.2.14):
        the page shown grows a little (shrinks, going back) and fades into the page's colour, then the
        new one comes up from 94 % (from 104 %, back) and grows to its place. One picture a frame in a
        window over the page area, handed to Windows in its own tick (an idle callback waited while the
        mouse moved). Not click-through: a click-through layered window's picture never reached the
        screen (the user's recording: the note vanished, then the page was just there); a press on it
        ends the drill and goes to the page under it. The new page's picture comes from the note itself once it is laid
        out under it; none in time (or not new yet): the live page shows as the drill ends. A see-through
        note draws it in its own window, on a canvas over its widgets (a second window blanked at each
        hand-over, the user's recordings), each frame shown by the note's alpha nudged under and back,
        as the rail's; the new page's picture is taken with that canvas lowered, the alpha unchanged
        (a layered window shows nothing new till then). A solid note: a window of its own over it."""
        old, box = before
        if style == "slide":                # (the memo, list and bin pages: the old one slides PAGE_SHIFT px
            shift = 0 if self.app.clock._instant("move") else self.app.px(PAGE_SHIFT)   # away and fades)
            self._page_move = shift if forward else -shift
        prev, self._page_cover = getattr(self, "_page_cover", None), None   # (one running: kept up till
        if prev is not None:                                                # this one shows, then gone)
            for key in ("page", "alpha", "drill"):
                stop_animation(prev, key)
        try:
            return self._drill_now(old, box, forward, prev, style)
        finally:
            if prev is not None and self._page_cover is not prev:
                if self._page_cover is None:
                    self._close_cover(prev)     # (none up instead: the note as it is, composed)
                else:
                    try:
                        prev.destroy()
                    except tk.TclError:
                        pass

    def _drill_now(self, old, box, forward, prev, style="drill"):
        c, clock = self.colors, self.app.clock
        moves = not clock._instant("move")
        w, h = old.size
        page = tuple(v // 257 for v in self.win.winfo_rgb(c.bg))
        corner = self.app.px(8) if self.edge == 0 else 0
        full, self._full_shot = getattr(self, "_full_shot", None), None
        try:                                # the whole note, its rail and top bar from its picture: hidden
            W, H = self.win.winfo_width(), self.win.winfo_height()      # under a page-sized one, they went
        except tk.TclError:                                             # for the drill (the user's recording)
            return
        whole = full is not None and full.size == (W, H)
        if whole:
            full = full.convert("RGB")
            if corner:
                fill_corners(full, corner + 1, page)
        ox, oy = (box[0], box[1]) if whole else (0, 0)     # (where the page area sits in the window's picture)
        if self.pad.alpha < 0.999:
            return self._drill_inside(old, box, forward, full if whole else None, page, moves, prev, style)
        try:
            x0, y0 = self.win.winfo_rootx(), self.win.winfo_rooty()
            if not whole:
                x0, y0 = x0 + box[0], y0 + box[1]
            cw, ch = (W, H) if whole else (w, h)
            top = tk.Toplevel(self.win)
            top.withdraw()
            top.overrideredirect(True)
            top.configure(bg=c.bg)
            cv = tk.Canvas(top, bd=0, highlightthickness=0, bg=c.bg, width=cw, height=ch)
            cv.pack(fill="both", expand=True)
            first = full.copy() if whole else old
            if whole:
                first.paste(old, (ox, oy))
            photo = ImageTk.PhotoImage(first, master=top)
            cv.create_image(0, 0, anchor="nw", image=photo)
            top._photo, top._kind, top._before, top._after, top._box = photo, "drill", old, None, box
            top._style = style
            top._chrome = full if whole else None   # (the rail and top bar: the new page's once taken)
            top._last, top._last_full = old, first      # (the frame showing: where a next drill starts)
            top.geometry(f"{cw}x{ch}+{x0}+{y0}")
            top._see, top._alpha = None, 0.999      # (layered: shown anew by its alpha)
            top.attributes("-alpha", top._alpha)
            top.attributes("-topmost", bool(self.pad.pinned))
            top.deiconify()
            cv.bind("<ButtonPress>", lambda e: self._drill_press(e))
            cv.bind("<ButtonRelease>", lambda e: self._drill_release(e))
            self.win.update_idletasks()
            dx, dy = (0, 0) if whole else (box[0], box[1])
            holes = [(a - dx, b - dy, a2 - dx, b2 - dy) for a, b, a2, b2 in self._page_overlays()]
            if corner or holes:                         # its corners rounded as the note's, the Undo bar through
                winapi.clip_box(top, cw, ch, corner, holes=holes)
            top.lift(self.win)
            top.update_idletasks()
            winapi.paint_now(top)
            winapi.flush_drawing()
            own0 = round(top._alpha * 255)              # shown anew now: Windows shows a layered window's
            top.attributes("-alpha", max(0.0, (own0 - DRILL_NUDGE + 0.25) / 255))  # picture only when its
            top.attributes("-alpha", top._alpha)        # alpha changes
        except tk.TclError:
            try:
                top.destroy()
            except (tk.TclError, UnboundLocalError):
                pass
            return
        self._page_cover = top
        blank = Image.new("RGB", (w, h), page)
        own = round(top._alpha * 255)
        state = {"nudge": False, "tries": 0, "frame": 0}
        whole_frame = WholeFrame(full, (ox, oy, ox + w, oy + h)) if whole else None

        def take():                         # the new page's picture, from the note (laid out under the cover)
            if top._after is not None:
                return
            state["tries"] += 1
            try:
                self.win.update_idletasks()
                shot = capture(self.win, drawn=True)    # (its own drawing: ~2 ms, PrintWindow 14, v1.2.16)
            except tk.TclError:
                return
            if shot is None:
                return
            pic = shot.convert("RGB").crop((box[0], box[1], box[0] + w, box[1] + h))
            if pic.size != (w, h) or ImageChops.difference(pic, old).getbbox() is None:
                return                      # (not drawn anew yet: the old page still)
            if max(hi for _lo, hi in pic.getextrema()) < 16:
                return                      # (black: no picture of it here; the live page at the end)
            top._after = pic
            if whole and shot.size == (W, H):           # (its rail and top bar: the new page's name now)
                chrome = shot.convert("RGB")
                if corner:
                    fill_corners(chrome, corner + 1, page)
                top._chrome = chrome

        total = PAGE_MS if style == "slide" else DRILL_MS
        state["started"] = False

        def step(k):
            if self._page_cover is not top:
                return
            if not state["started"]:        # (its first frame: the new page laid out and painted under it,
                state["started"] = True     # its picture taken; in a frame of the clock's, which so stays
                try:                        # busy: quiet-time work never runs before the first frame)
                    self.win.update_idletasks()
                    winapi.paint_now(self.win)
                except tk.TclError:
                    return
                if self._page_cover is not top:
                    return
                take()
            ms = min(total, k * total + DRILL_LEAD_MS)      # (drawn where it is as it lands: a frame on)
            state["frame"] += 1
            if top._after is None and state["tries"] < 6 and state["frame"] % 2 == 0:
                take()
            img, t = self._page_frame(style, forward, moves, ms, total, old, top._after, blank)
            top._t = t                       # (how far the new page has come in)
            top._last, top._last_full = img, None
            if whole_frame is not None:     # (the whole note: its rail and top bar round the page area; the
                img = top._last_full = whole_frame.frame(img, t, top._chrome)  # list's title till the page
            photo.paste(img)                # comes, then the page's with it, v1.2.14)
            try:                            # (on the screen in this tick: drawn, handed over, composed anew)
                cv.update_idletasks()
                winapi.flush_drawing()
                state["nudge"] = not state["nudge"]
                top.attributes("-alpha", max(0.0, (own - (DRILL_NUDGE if state["nudge"] else 0) + 0.25) / 255))
            except tk.TclError:
                pass
        animate(top, "drill", total, step, lambda: self._drill_done(top), ease=lambda t: t, kind="fade")

    def _drill_inside(self, old, box, forward, full, page, moves, prev=None, style="drill"):
        """The drill on a see-through note, in its own window (see _drill): a canvas over its widgets,
        the whole note's picture on it (``full``; None: the page area's only), shown a frame at a time
        by the note's alpha nudged DRILL_NUDGE under and back. The note never hides, no second window
        is composed: nothing to blank at a hand-over, at any transparency."""
        w, h = old.size
        try:
            W, H = (self.win.winfo_width(), self.win.winfo_height()) if full is not None else (w, h)
            ox, oy = (box[0], box[1]) if full is not None else (0, 0)
            if getattr(prev, "_inside", False) and prev.winfo_exists():
                cv = prev                   # (the running drill's canvas: no frame without one over the note)
                cv.delete("all")
                cv.configure(bg=self.colors.bg, width=W, height=H)
            else:
                cv = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg, width=W, height=H)
            first = full.copy() if full is not None else old.copy()
            if full is not None:
                first.paste(old, (ox, oy))
            photo = ImageTk.PhotoImage(first, master=cv)
            cv.create_image(0, 0, anchor="nw", image=photo)
            cv.place(x=box[0] - ox, y=box[1] - oy, width=W, height=H)
            tk.Misc.tkraise(cv)
        except tk.TclError:
            return
        cv._photo, cv._kind, cv._before, cv._after, cv._box = photo, "drill", old, None, box
        cv._chrome, cv._see, cv._inside, cv._style = full, None, True, style
        cv._last, cv._last_full = old, (first if full is not None else None)
        run = cv._run = object()
        holes = [(a - (box[0] - ox), b - (box[1] - oy), a2 - (box[0] - ox), b2 - (box[1] - oy))
                 for a, b, a2, b2 in self._page_overlays()]      # (the Undo bar: as it showed, over it)
        stop_animation(self.win, "fade")
        own = round(self.pad.alpha * 255)
        state = {"nudge": False, "tries": 0, "frame": 0}
        self._page_cover = cv
        cv.bind("<ButtonPress>", lambda e: self._drill_press(e))
        cv.bind("<ButtonRelease>", lambda e: self._drill_release(e))
        blank = Image.new("RGB", (w, h), page)
        whole_frame = WholeFrame(full, (ox, oy, ox + w, oy + h), holes) if full is not None else None

        def present():                      # (drawn, handed over, composed anew: in this tick)
            try:
                cv.update_idletasks()
                winapi.flush_drawing()
                state["nudge"] = not state["nudge"]
                self.win.attributes("-alpha", max(0.0, (own - (DRILL_NUDGE if state["nudge"] else 0) + 0.25) / 255))
            except tk.TclError:
                pass
        present()

        def take():                         # the new page, under the canvas lowered a moment: the alpha
            if cv._after is not None or cv._run is not run:     # unchanged meanwhile, the screen never
                return                                          # shows it
            state["tries"] += 1
            try:                            # drawn by Tk alone (its widgets told they show): a Windows
                tk.Misc.lower(cv)           # repaint reached the screen as it finished, the page half
                self.win.update_idletasks() # painted over the list (the user's screenshot, v1.2.14)
                for _ in range(2):          # (twice: a page only mapped again has its widgets mapped in
                    self._expose_all(cv)    # the first pass, by its canvas: drawn in the second; once, the
                    self.win.update_idletasks()     # picture was the list, the same page again, v1.2.14)
                winapi.flush_drawing()
                shot = capture(self.win, drawn=True)   # (its own drawing: the composed copy still the old)
            except tk.TclError:
                shot = None
            finally:
                try:                        # (back up and redrawn at once: Windows' own repaints, handled
                    if cv.winfo_exists():   # later, find the canvas over the page)
                        tk.Misc.tkraise(cv)
                        cv.event_generate("<Expose>", x=0, y=0, width=cv.winfo_width(), height=cv.winfo_height())
                        cv.update_idletasks()
                        winapi.flush_drawing()
                except tk.TclError:
                    pass
            if shot is None or self._page_cover is not cv or cv._run is not run:
                return
            pic = shot.convert("RGB").crop((box[0], box[1], box[0] + w, box[1] + h))
            if pic.size != (w, h) or ImageChops.difference(pic, old).getbbox() is None:
                return                      # (not drawn anew yet: the old page still)
            if max(hi for _lo, hi in pic.getextrema()) < 16:
                return                      # (black: no picture of it here; the live page at the end)
            cv._after = pic
            if full is not None and shot.size == (W, H):    # (its rail and top bar: the new page's name now)
                chrome = shot.convert("RGB")
                for a, b, a2, b2 in holes:                  # (the Undo bar as it was, not the canvas's)
                    chrome.paste(full.crop((a, b, a2, b2)), (a, b))
                cv._chrome = chrome

        total = PAGE_MS if style == "slide" else DRILL_MS
        state["started"] = False

        def step(k):
            if self._page_cover is not cv or cv._run is not run:
                return
            if not state["started"]:        # (its first frame: the new page's picture taken, in a frame of
                state["started"] = True     # the clock's: it stays busy, quiet-time work waits)
                take()
                if self._page_cover is not cv or cv._run is not run:
                    return
            ms = min(total, k * total + DRILL_LEAD_MS)      # (drawn where it is as it lands: a frame on)
            state["frame"] += 1
            if cv._after is None and state["tries"] < 6 and state["frame"] % 2 == 0:
                take()
            img, t = self._page_frame(style, forward, moves, ms, total, old, cv._after, blank)
            cv._t = t                       # (how far the new page has come in)
            cv._last, cv._last_full = img, None
            if whole_frame is not None:     # (the list's title till the page comes, then the page's with it:
                img = cv._last_full = whole_frame.frame(img, t, cv._chrome)    # the list under the new title
                                            # read as Settings again, v1.2.14)
            try:
                photo.paste(img)
            except tk.TclError:
                return
            present()
        animate(cv, "drill", total, step, lambda: self._drill_done(cv), ease=lambda t: t, kind="fade")

    def _page_frame(self, style, forward, moves, ms, total, old, after, blank):
        """One frame of a page change's page area at ``ms`` of ``total``, and how far the new page is
        in (0..1). "drill": the old page grows a little (shrinks, going back) and fades into the page's
        colour while the new one comes up from 94 % (from 104 %, back). "slide": the old page slides
        _page_move px away and fades over the new one (the memo, list and bin pages, option D)."""
        if style == "slide":
            s = min(1.0, ms / total)
            fade = anim.smoothstep(s)
            base = after if after is not None else blank
            dx = -round(self._page_move * anim.ease_out(s))
            moved = base.copy()
            moved.paste(old, (dx, 0))
            return Image.blend(moved, base, fade), (fade if after is not None else 0.0)
        page = blank.getpixel((0, 0))
        out = anim.ease_out(min(1.0, ms / DRILL_OUT_MS))
        t = 0.0
        if after is not None and ms >= DRILL_IN_AT_MS:
            t = anim.ease_out((ms - DRILL_IN_AT_MS) / (total - DRILL_IN_AT_MS))
        if out < 1:                         # (the old page: only while it shows, a third of the drill)
            g = (1 + DRILL_GROW * out if forward else 1 - (1 - DRILL_FROM) * out) if moves else 1.0
            img = fade_to(scaled_page(old, g, page), page, out)
        else:
            img = None
        if t > 0:
            z = (DRILL_FROM + (1 - DRILL_FROM) * t if forward else 1 + DRILL_GROW * (1 - t)) if moves else 1.0
            new = scaled_page(after, z, page)
            img = Image.blend(img, new, t) if img is not None else fade_to(new, page, 1 - t)
        return (img if img is not None else blank), t

    def _expose_all(self, skip):
        """Every widget showing in the note (but ``skip``) told it shows: Tk draws it at its next idle
        pass, itself, with no Windows repaint (which reaches a see-through window's screen at once)."""
        todo = [self.win]
        while todo:
            w = todo.pop()
            for c in w.winfo_children():
                if c is skip or isinstance(c, (tk.Toplevel, tk.Menu)):
                    continue
                try:
                    if not c.winfo_ismapped():
                        continue
                    c.event_generate("<Expose>", x=0, y=0, width=c.winfo_width(), height=c.winfo_height())
                except tk.TclError:
                    continue
                todo.append(c)

    def _drill_press(self, e):
        """A press on the drill's picture: held while the drill runs, done on what is under it as it ends
        (the user's interlock, v1.2.14: ending the drill at the press showed the list at once, then the
        next drill, "the same again"; dropped, a click would be lost)."""
        cover = getattr(self, "_page_cover", None)
        if cover is not None:
            cover._held = [e.x_root, e.y_root, e.num, None]
        return "break"

    def _drill_release(self, e):
        held = getattr(getattr(self, "_page_cover", None), "_held", None)
        if held is not None and held[2] == e.num:
            held[3] = (e.x_root, e.y_root)
        return "break"

    def _drill_done(self, cover):
        """The drill over: the note as it is, then a press held meanwhile done (and its release)."""
        held = getattr(cover, "_held", None)
        if self._page_cover is cover:
            self._end_page_change()
        if held is not None:
            self.win.after(1, lambda: self._replay_press(*held))

    def _replay_press(self, x, y, num, release):
        try:
            self.win.update_idletasks()
            under = self.win.winfo_containing(x, y)
            if under is None or under.winfo_toplevel() is not self.win:
                return
            ux, uy = under.winfo_rootx(), under.winfo_rooty()
            under.event_generate(f"<ButtonPress-{num}>", x=x - ux, y=y - uy, rootx=x, rooty=y)
            if release is not None:             # (to the widget pressed, as Tk sends a release)
                rx, ry = release
                under.event_generate(f"<ButtonRelease-{num}>", x=rx - ux, y=ry - uy, rootx=rx, rooty=ry)
        except tk.TclError:
            pass

    def _end_page_change(self):
        cover, self._page_cover = getattr(self, "_page_cover", None), None
        self._close_cover(cover)

    def _close_cover(self, cover):
        """A page change's picture gone, the note as it is shown (composed anew, in the note)."""
        if cover is not None:
            stop_animation(cover, "page")
            stop_animation(cover, "alpha")
            stop_animation(cover, "drill")
            if getattr(cover, "_inside", False):  # (in the note: gone, the live page painted, then composed
                try:                                # anew by its alpha nudged under and back)
                    cover.destroy()
                    self.win.update_idletasks()
                    winapi.paint_now(self.win)
                    winapi.flush_drawing()
                    own = round(self.pad.alpha * 255)
                    self.win.attributes("-alpha", max(0.0, (own - DRILL_NUDGE + 0.25) / 255))
                    self._apply_alpha()
                except tk.TclError:
                    pass
                return
            try:
                cover.destroy()
            except tk.TclError:
                pass

    def show_home(self):
        self._show_view("home")
        self.body.focus_set()

    def show_list(self, day=None):
        self.sync_from_widgets()
        self.list_view.day = day
        self.list_view.refresh()
        self._show_view("list")
        self.list_view.search_entry.focus_set()

    def show_bin(self):
        self.sync_from_widgets()
        self.bin_view.refresh()
        self._show_view("bin")

    def go_back(self):
        """Back arrow / Esc: the bin returns to the list, an open setting to the settings
        list, everything else to the memo."""
        if self.view == "settings" and self.settings_view.close():
            return
        if self.view == "bin":
            self.show_list()
        else:
            self.show_home()

    def show_settings(self):
        if self.update_card is not None:    # (gone to Settings: the popup has said it)
            self.update_card.close()
        self.sync_from_widgets()
        folded = self.pad.collapsed
        grow = not self._wide and (folded or self._settings_box() is not None)
        early = grow and not folded and not self.rolling and not self.app.motion.drives(self.pad.id)
        cover = None
        if early:                           # the bigger window first: the page is laid out once, at its own
            old = (self.win.winfo_rootx(), self.win.winfo_rooty())     # size, not at the note's and then again
            box = self._settings_box()      # (measured: most of the open), under a card of its new size. The
            self._end_grow_cover()          # card first, the note's picture taken at its own size: made after,
            see = self.pad.alpha < 0.999    # its picture laid the grown window out first, ~190 ms of black
            grower = self._grow_hold if see else self._grow_cover       # (the user, v1.2.7). See-through: in
            cover = self._grow_top = grower(box, old) if box is not None else None   # the note's own window
            self._widen_for_settings()      # (a card window over a hidden note was a hand-over: v1.2.16)
            if cover is not None and (not self._wide or tuple(self._wide_box) != tuple(box)):
                self._end_grow_cover()      # (it grew elsewhere after all: no card in the wrong place)
                cover = None
            if cover is not None and not see:
                try:
                    cover.lift(self.win)    # (growing lifted the note: the card over it again, at once)
                    x, y, w, h = self._wide_box
                    self.win.update_idletasks()     # (its pending layout run under the card: the size takes
                    self.win.geometry(f"{w}x{h}+{x}+{y}")   # there, not the place; the place asked again)
                except tk.TclError:
                    cover = None
            if cover is not None:
                self._frames_to_size()
        self.settings_view.sync()           # (made now, the first time: ~200 ms; growing, under the card, which is
                                            # up first: the note answers the click at once, v1.2.8)
        self._show_view("settings", animate=not grow)      # (growing: no slide over the old size)
        self.settings_view.reset()
        if cover is not None:               # the drill into Settings from the card, at once (it faded after an
            self._drill_from_card(cover)    # idle pass: 193 ms to its first frame, none while the mouse moved)
        if grow and not early:
            self._widen_when_still()

    def _frames_to_size(self):
        """The grown window's frames at its new size before Settings goes in, the memo out first (under
        the card: nothing of it shows). Tk hands a window's new size to its frames only as it handles
        the window's own <Configure>, later: Settings put in meanwhile was laid out and drawn at the old
        width, then the rail's, then its own (260, 222, 282 px: some 70 ms of every opening, v1.2.17)."""
        try:
            self.home.pack_forget()         # (not laid out at the grown size for nothing)
            calm = getattr(self, "rail_calm", None)
            if calm is not None and calm.hidden:
                calm.show(cover=False)      # (the rail, as on every page but the memo: its room taken now)
            self.win.update_idletasks()     # (the window's size taken; its frames still the old one's)
            W, H = self.win.winfo_width(), self.win.winfo_height()
            if (W, H) == tuple(self._wide_box[2:]):     # (handed on now: _on_configure reads the window)
                self.win.event_generate("<Configure>", width=W, height=H, when="now")
                self.win.update_idletasks()     # (the frames, empty, to that size: Settings put in after)
        except tk.TclError:
            pass

    def _grow_cover(self, box, old):
        """The note grows for Settings: a card of the new size in the note's colour, the note's picture
        where it is, in a window over it, while the window grows and Settings is laid out under it (the
        grown part showed black until then, ~0.2 s the first time: the user). None: nothing to show."""
        if box is None or self.app.clock.mode == "off":
            return None
        try:
            if not self.win.winfo_ismapped() or self.win.state() != "normal":
                return None
            x, y, w, h = box
            card = self._card_picture(box, old, self.app.shots.fresh(self, keep=False, drawn=True))
            if card is None:
                return None
            px, page = self.app.px, self.colors.bg
            top = tk.Toplevel(self.win)
            top.withdraw()
            top.overrideredirect(True)
            cv = tk.Canvas(top, bd=0, highlightthickness=0, width=w, height=h, bg=page)
            cv.pack(fill="both", expand=True)
            top._photo = ImageTk.PhotoImage(card, master=top)
            cv.create_image(0, 0, anchor="nw", image=top._photo)
            top._img, top._see = card, None
            top.geometry(f"{w}x{h}+{x}+{y}")
            top.attributes("-topmost", bool(self.pad.pinned))
            top.deiconify()
            if self.edge == 0:
                winapi.clip_box(top, w, h, px(8))
            top.lift(self.win)
            top.update_idletasks()
            winapi.paint_now(top)
            winapi.flush_drawing()
            return top
        except (tk.TclError, ValueError, OSError):
            return None

    def _card_picture(self, box, old, shot):
        """The note grown to ``box``: its picture where it is (``old``: its top left now) on a card of the
        page's colour, the size of the grown window. None without a picture."""
        if shot is None:
            return None
        x, y, w, h = box
        page = tuple(c // 257 for c in self.win.winfo_rgb(self.colors.bg))
        shot = shot.convert("RGB")
        fill_corners(shot, self.app.px(8) + 1, page)    # (outside DWM's rounding: black; the page's there)
        card = Image.new("RGB", (w, h), page)
        card.paste(shot, (old[0] - x, old[1] - y))
        return card

    def _grow_hold(self, box, old):
        """A see-through note grows for Settings: the card's picture on a canvas in the note's own window
        (no window over a hidden note: a hand-over between two windows blanked, v1.2.14), placed so its
        note part lies where the note is now; the drill into Settings takes it over (_drill_from_card) as
        the window has grown. None: nothing to show."""
        if box is None or self.app.clock.mode == "off":
            return None
        try:
            if not self.win.winfo_ismapped() or self.win.state() != "normal":
                return None
            card = self._card_picture(box, old, capture(self.win, drawn=True))
            if card is None:
                return None
            x, y, w, h = box
            hold = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg, width=w, height=h)
            hold._photo = ImageTk.PhotoImage(card, master=hold)
            hold.create_image(0, 0, anchor="nw", image=hold._photo)
            hold.place(x=x - old[0], y=y - old[1], width=w, height=h)
            tk.Misc.tkraise(hold)
        except (tk.TclError, ValueError, OSError):
            return None
        hold._img, hold._see, hold._inside, hold._kind = card, None, True, "hold"
        return hold

    def _drill_from_card(self, card):
        """The grown window laid out under the card: the drill into Settings from the card's picture
        (the card window, or the see-through note's own canvas, taken over by the drill's cover)."""
        if getattr(self, "_grow_top", None) is not card:
            return
        self._grow_top = None
        self._end_page_change()
        try:
            self.win.update_idletasks()     # (the grown size and Settings laid out: under the card)
            W, H = self.win.winfo_width(), self.win.winfo_height()
        except tk.TclError:
            W = H = 0
        img = card._img
        if img.size != (W, H):              # (not the size it grew to: Settings as it is)
            try:
                card.destroy()
            except tk.TclError:
                pass
            self._apply_alpha()
            return
        self._page_cover = card
        self._full_shot = None
        self._drill((img, (0, 0, W, H)), True, style="drill")

    def show_update_card(self, new_version):
        """A newer version: the popup beside the gear (once a version; App._update_heard)."""
        if self.update_card is not None:
            self.update_card.close()
        from update_card import UpdateCard
        self.update_card = UpdateCard(self, new_version)

    def show_update(self):
        """Settings, with the Update page open (the popup's button)."""
        self.show_settings()
        self.settings_view.open("set_update", animated=False)

    def show_keys(self):
        """Keys and gestures (U1): Settings, with that page open."""
        self.show_settings()
        self.settings_view.open("set_keys", animated=False)

    def _settings_box(self):
        """Where a small note shows Settings: at least SETTINGS_MIN_W x SETTINGS_MIN_H, inside its
        screen's work area. It grows right and down from where it is; at a right or bottom edge (a
        corner) it grows left or up instead, its far edges staying put; with its calendar docked on
        the right, it grows left. None when the note is big enough (or folded, or not shown)."""
        p, px = self.pad, self.app.px
        if p.collapsed or self.minimized or self.rolling or self.win.state() != "normal":
            return None
        x0, y0, x1, y1 = _pad_box(p)
        w, h = max(x1 - x0, px(SETTINGS_MIN_W)), max(y1 - y0, px(SETTINGS_MIN_H))
        if (w, h) == (x1 - x0, y1 - y0):
            return None
        ax0, ay0, ax1, ay1 = self.app.area_of((x0, y0, x1, y1))
        w, h = min(w, ax1 - ax0), min(h, ay1 - ay0)
        cal = self.calendar
        y = max(ay0, min(y0, ay1 - h))
        others = [_pad_box(o.pad) for o in self.app.windows.values()     # (what it would cover: the other
                  if o is not self and not o._closing and not o.minimized]  # notes; its own docked calendar
        if cal is not None and cal.target_box is not None and not cal.docked:   # moves aside: _redock_calendar)
            others.append(tuple(cal.target_box))
        gap = self.app._gap()

        def covered(x):                     # how much of the others it covers, a snap gap round each
            box = (x, y, x + w, y + h)
            return sum(max(0, min(box[2], b[2] + gap) - max(box[0], b[0] - gap))
                       * max(0, min(box[3], b[3] + gap) - max(box[1], b[1] - gap)) for b in others)
        # right from where it is, or left from its right edge: the side with room (the user: it ran
        # into the next note), inside the work area; a tie: right (left when its calendar is there)
        right, left = max(ax0, min(x0, ax1 - w)), max(ax0, min(x1 - w, ax1 - w))
        first, second = (left, right) if cal is not None and cal.docked and cal.side == "right" else (right, left)
        x = second if covered(second) < covered(first) else first
        return x, y, w, h

    def _widen_when_still(self):
        """Widen for Settings once the note is still (a folded one unfolds first). Left Settings
        meanwhile: the notes it had moved aside go home."""
        if self._closing:
            return
        if self.view != "settings":
            if not self.rolling and not self.app.motion.drives(self.pad.id):
                self.app.give_back(toward=_pad_box(self.pad))
            return
        if self.rolling or self.app.motion.drives(self.pad.id):
            self._later("widen", 40, self._widen_when_still)
            return
        self._widen_for_settings()

    def _widen_for_settings(self):
        """Show Settings in the bigger window (_settings_box): only the window grows, so the pad
        (its saved size, its place among the others, its links) stays as it is; it shows over its
        neighbours until Settings closes (_end_wide)."""
        box = self._settings_box()
        if box is None or self._wide:
            return
        self._wide, self._wide_box = True, box
        x, y, w, h = box
        self._wide_pending = True           # a <Configure> before this size takes (its docked calendar
        self.win.geometry(f"{w}x{h}+{x}+{y}")   # placed) must not end wide (the user: it froze after a
        self.win.lift()                     # drag). Not update_idletasks: that laid out and drew the
                                            # whole window at once, 170 ms of the Settings open (measured)
        self.bump_look()
        self._redock_calendar()             # its docked calendar beside the window seen, not under it
        self._room_for_wide()

    def _room_for_wide(self):
        """The notes the bigger window would cover move aside (the user: Settings at its size must not
        cover them); they go back when it closes (_end_wide)."""
        x, y, w, h = self._wide_box
        box = (x, y, x + w, y + h)
        cal = self.calendar
        if cal is not None and cal.docked and cal.target_box is not None:
            box = geom.union([box, tuple(cal.target_box)])   # (the pair: its calendar beside the window)
        self.app.make_room_for(self.pad.id, box)

    def dock_box(self):
        """The box its docked calendar sits beside: Settings' bigger window while it shows, else the
        pad's own box."""
        if self._wide and getattr(self, "_wide_box", None):
            x, y, w, h = self._wide_box
            return x, y, x + w, y + h
        return _pad_box(self.pad)

    def _shift_wide(self, dx, dy):
        """Settings' bigger window glides by (dx, dy) (its calendar expanding by a screen edge needs the
        room); the pad stays where it is."""
        if not self._wide:
            return
        x, y, w, h = self._wide_box
        self._wide_box = (x + dx, y + dy, w, h)
        win, clock = self.win, anim.clock_of(self.win)
        try:
            x0, y0 = win.winfo_rootx(), win.winfo_rooty()
        except tk.TclError:
            return
        clock.tween(win, "wide_shift", (x + dx, y + dy), anim.glide_ms(math.hypot(dx, dy)),
                    read=lambda: (float(x0), float(y0)), frm=(x0, y0),
                    write=lambda v: win.winfo_exists() and clock.move(win, round(v[0]), round(v[1])))

    def _redock_calendar(self):
        """Its docked calendar glides to its side of dock_box (Settings opened or closed, the window
        moved): it moves; other notes stay where they are (the user's call)."""
        cal = self.calendar
        if cal is None or not cal.docked or cal.target_box is None or getattr(cal, "_closing", False):
            return
        # the rule of a view click: its side kept, big only as far as the room there, else mini (in
        # Settings it alone moves). A freer plan hopped above, or stood off, back in a bottom corner.
        p, was_big = self.pad, cal.expanded
        flags = (p.calendar_hold, p.calendar_auto_big)
        try:
            cal._click_view_now("big" if was_big else "mini")
        except tk.TclError:
            return
        if cal.expanded == was_big:         # (not a click of the user's: their choice flags stay as they were)
            p.calendar_hold, p.calendar_auto_big = flags

    def _settle_wide(self, off):
        """Settings' bigger window let go after a drag: it stays as it is, beside the pad as it was
        held, inside the pad's work area; if the drop glided the pad (so it shrank), it grows again."""
        if self.view != "settings" or self._closing:
            return
        if not self._wide:
            self._widen_when_still()
            return
        _x, _y, w, h = self._wide_box
        box = _pad_box(self.pad)
        ax0, ay0, ax1, ay1 = self.app.area_of(box)
        x = max(ax0, min(box[0] + off[0], ax1 - w))
        y = max(ay0, min(box[1] + off[1], ay1 - h))
        self._wide_box = (x, y, w, h)
        try:
            if (self.win.winfo_rootx(), self.win.winfo_rooty()) != (x, y):
                self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass
        self._redock_calendar()

    def _end_wide(self, back=True):
        """Settings closes (or the note folds, goes away, is dragged): the window is the pad again.
        ``back``: the notes it moved aside go home now (Motion.run: not inside its plan; they go once
        it is still and not wide again, _widen_when_still)."""
        if not self._wide:
            return
        self._wide = False
        stop_animation(self.win, "wide_shift")      # (its shift glide would put the window back out)
        x0, y0, x1, y1 = _pad_box(self.pad)
        try:
            self.win.geometry(f"{x1 - x0}x{y1 - y0}+{x0}+{y0}")
        except tk.TclError:
            return
        self._sized(x1 - x0, y1 - y0)       # (the date row, the rail, a picture: for its own size again)
        self.bump_look()
        if self.app.motion.busy():          # (inside a plan that moves it: once it is still)
            self.app.motion.when_still(self._redock_calendar)
        else:
            self._redock_calendar()
        if back and not self._closing:      # the notes it moved aside go home (where free)
            self.app.give_back(toward=(x0, y0, x1, y1))

    def toggle_settings(self):
        if self.view == "settings":
            self.show_home()
        else:
            self.show_settings()

    def _wheel(self, event):
        if self.view == "list":
            self.list_view.wheel(event)
        elif self.view == "settings":
            self.settings_view.wheel(event)
        elif self.view == "bin":
            self.bin_view.area.wheel(event)

    # ---- memos -------------------------------------------------------------------
    def _load_note(self, note: Note):
        self._made = None                   # (another memo: none just made here)
        self._loading = True
        if self._dot_state != "failed":         # (phase 10 K: another memo, no dot of the last one's)
            self._dot_due, self._dot_state = False, None
            self._draw_dot()
        try:
            self.note = note
            self.pad.note_id = note.id
            self.viewer.reset()                     # back to the first picture: its text is note.body
            self.pad.tab = 0
            self._fill_text(note.body, note.marks, note.inline)
            self.header_var.set(note.header)
        finally:
            self._loading = False
        self.win.title(memo_title(note))
        self._layout()
        self.apply_look()
        self._update_format_buttons()

    def _fill_text(self, body, marks, inline=()):
        self.preedit.place_forget()
        self._hide_todo_icons()
        self.body.delete("1.0", "end")          # pictures in the old text go too
        self._inline = {}
        self._pending = None
        _fill_rich_text(self.body, body, marks, inline, self._embed_picture)
        self._refresh_combined()
        self._refresh_bullets()
        self.body.edit_reset()
        self.body.edit_modified(False)

    def _fill_body(self, body, marks, inline=()):
        """Put another text (another picture's tab) in the editor."""
        self._loading = True
        try:
            self._fill_text(body, marks, inline)
        finally:
            self._loading = False
        self._update_format_buttons()

    # ---- picture tabs: every picture of an image memo has its own text ------------
    @property
    def tab(self) -> int:
        return self.viewer.index if self.note.style == "image" and self.note.images else 0

    def switch_tab(self, index):
        if self.note.style != "image" or not 0 <= index < len(self.note.images):
            return
        if index != self.viewer.index:
            self.app.finish_typing()
            self.sync_from_widgets()                # keep what was typed in the tab being left
            self.viewer.index = self.pad.tab = index
            self._fill_body(*self.note.tab_text(index))
            self.app.request_save()
            self.bump_look()
        self.viewer.render(follow=True)

    def step_tab(self, delta):
        if self.view == "home":
            self.switch_tab(self.viewer.index + delta)

    # ---- pictures inside the text ("+ Add picture" under it) ------------------------
    def _inline_width(self):
        px = self.app.px
        width = (self.body.winfo_width() if self.body.winfo_width() > 1
                 else self.pad.width - 2 * self.edge - px(RAIL_W))
        return max(px(60), width - 2 * int(self.body.cget("padx")) - px(6))

    def _inline_photo(self, name):
        photo = _picture_photo(self.app, name, (self._inline_width(), 100_000), self.body)
        if photo is None:                       # missing file: a plain box keeps its place
            photo = ImageTk.PhotoImage(Image.new("RGB", (self.app.px(120), self.app.px(60)), self.colors.well),
                                       master=self.body)
        return photo

    def _embed_picture(self, index, name):
        photo = self._inline_photo(name)
        key = self.body.image_create(index, image=photo, align="top", pady=self.app.px(3))
        self._inline[key] = (name, photo)

    def _rescale_inline(self):
        """The window changed width: fit the pictures in the text to it again."""
        self.bump_look()
        for _key, value, index in self.body.dump("1.0", "end", image=True):
            if value in self._inline:
                name, _old = self._inline[value]
                photo = self._inline_photo(name)
                self.body.image_configure(index, image=photo)
                self._inline[value] = (name, photo)       # the old one is no longer shown: free it

    def _content(self):
        """The text as stored: each picture in it becomes INLINE, and its file name is listed."""
        parts, names = [], []
        for key, value, _index in self.body.dump("1.0", "end-1c", text=True, image=True):
            if key == "text":
                parts.append(value)
            elif key == "image" and value in self._inline:
                parts.append(INLINE)
                names.append(self._inline[value][0])
        return "".join(parts), names

    def add_inline_pictures(self):
        """Put pictures under this tab's text (one per line); typing goes on below them."""
        self._choose_pictures(self.add_inline_picture)

    def add_inline_picture(self, image):
        name = self.app.store.add_image(image)
        b = self.body

        def change():
            last = b.dump("end-2c", "end-1c", text=True, image=True)
            if last and not (last[-1][0] == "text" and last[-1][1].endswith("\n")):
                b.insert("end-1c", "\n", ())
            self._embed_picture("end-1c", name)
            b.insert("end-1c", "\n", ())
        self._edit(change)
        b.mark_set("insert", "end-1c")
        b.see("end")
        self.sync_from_widgets()
        b.focus_set()

    def _show_preedit(self):
        """Show the syllable the Korean IME is putting together right at the cursor, as if it
        were already in the text (the IME's own box is turned off: winapi.hook_ime). While a
        syllable is being typed this checks again a few times a second; otherwise it rests."""
        try:
            typing = self.view == "home" and self.win.focus_get() is self.body
        except (KeyError, tk.TclError):
            typing = False
        text = winapi.composition(self.win.winfo_id()) if typing else ""
        box = self.body.bbox("insert") if text else None
        self.caret.composing(bool(box))
        if not box:
            self.preedit.place_forget()
            return
        c = self.colors
        fmt = self._formats_at_cursor()
        font = self._preedit_font_for("b" in fmt, "i" in fmt)
        self._preedit_font = font
        x, y, _w, h = box
        shown = (text, box, font, c.bg, c.fg)
        if shown != getattr(self, "_preedit_last", None) or not self.preedit.winfo_ismapped():
            self._preedit_last = shown
            self.preedit.configure(text=text, font=font, bg=c.bg, fg=c.fg)
            self.preedit.place(x=x, y=y, height=h, bordermode="ignore")   # bbox counts from the outer edge
            self.caret.follow()             # (after the syllable, gliding as it grows)
        self._later("preedit", 120, self._show_preedit)

    def _preedit_font_for(self, bold: bool, italic: bool) -> tkfont.Font:
        """The underlined font the syllable being typed is shown in, made once per style
        (it was made anew at every key and every 120 ms check)."""
        n = self.note
        key = (n.font_family, n.font_size, bold, italic)
        fonts = self.__dict__.setdefault("_preedit_fonts", {})
        font = fonts.get(key)
        if font is None:
            font = fonts[key] = tkfont.Font(self.win, family=n.font_family, size=n.font_size, underline=True,
                                            weight="bold" if bold else "normal",
                                            slant="italic" if italic else "roman")
        return font

    def _draw_period_band(self):
        self.bump_look()
        cv, c, px, note = self.period_band, self.colors, self.app.px, self.note
        cv.configure(bg=c.bg)
        cv.delete("all")
        if not note.end_date:
            return
        w, h = cv.winfo_width(), int(cv.cget("height"))
        if w <= 1:
            w = self.pad.width - px(18)
        cv.create_rectangle(0, 0, w - 1, h - 1, fill=shade(cv, c.bg, 1), outline=shade(cv, note.color, 2))
        x = px(5)
        if self.app.icons.available:
            self._band_photo = self.app.icons.photo(GLYPH["calendar"], c.fg, px(11))
            cv.create_image(x, h / 2, anchor="w", image=self._band_photo)
            x += px(15)
        days = (date.fromisoformat(note.end_date) - date.fromisoformat(note.date)).days + 1
        self.period_text = f"{_span_label(note)} · {tr('period_days', n=days)}"
        cv.create_text(x, h / 2, anchor="w", text=self.period_text, fill=c.fg, font=(UI_FONT, 8))

    def update_period_band(self):
        """The band shows while the memo is a period (it may become one, or stop, in the calendar)."""
        if bool(self.note.end_date) != bool(self.period_band.winfo_manager()):
            self._layout()
        elif self.note.end_date:
            self._draw_period_band()

    def show_period(self):
        """Click on the band: the calendar at the period's month, the memo picked."""
        note = self.note
        if not note.end_date:
            return
        if self.calendar is None:
            self.toggle_calendar()
        cal = self.calendar
        d = date.fromisoformat(note.date)
        cal.month, cal.selected, cal._picked = (d.year, d.month), note.date, note
        cal.draw()

    def _draw_add_bar(self, hover=False):
        self.bump_look()
        cv, c, px = self.add_bar, self.colors, self.app.px
        cv.configure(bg=c.bg)
        cv.delete("all")
        w, h = cv.winfo_width(), int(cv.cget("height"))
        if w <= 1:
            w = self.pad.width - px(18)
        cv.create_rectangle(1, 1, w - 2, h - 2, dash=(3, 2), outline=c.muted if hover else c.border,
                            fill=c.hover if hover else c.bg)
        ink = c.fg if hover else c.muted    # the picture icon, then its words (a typed "+" read as the
        text = tr("add_picture_bar")        # thumbnails' +, which adds a tab: a different thing)
        f = font_of(self.win, (UI_FONT, 9))
        box = px(SMALL_ICON_BOX)
        icon = self.app.icons.photo(GLYPH["picture"], ink, box) if self.app.icons.available else None
        span = f.measure(text) + (box + px(6) if icon else 0)
        x = (w - span) / 2
        if icon:
            cv._icon = icon
            cv.create_image(x, h / 2, anchor="w", image=icon)
            x += box + px(6)
        cv.create_text(x, h / 2, anchor="w", text=text, fill=ink, font=(UI_FONT, 9))

    def open_note(self, note: Note) -> NoteWindow:
        """Show ``note`` here at home. If another window already shows it, bring that one up instead."""
        if note is self.note:
            self.show_home()
            return self
        other = self.app.window_for(note.id)
        if other is not None and other is not self:
            other.show()
            other.show_home()
            return other
        self.sync_from_widgets()
        leaving = self.note
        self._load_note(note)
        self.show_home()
        if leaving.is_empty:
            self.app.discard_note(leaving)
        self.app.request_save()
        self.app.refresh_lists()
        return self

    def new_memo(self, date=None) -> Note:
        """Keep the current memo in the list and start a blank one in this window."""
        self.sync_from_widgets()
        if self.note.is_empty:          # nothing to keep: reuse the blank memo
            note, day, end = self.note, self.note.date, self.note.end_date
            if self.note.end_date:      # (a period it was made for is not this one's)
                self.note.end_date = None
            if date and date != self.note.date:
                self.note.date = date
                self._touch()
            if (day, end) != (note.date, note.end_date):
                self.offer_unmake(note, lambda: self._day_back(note, day, end))
            self.show_home()
            return self.note
        before = self.note
        note = self.app.blank_note(self.note, date=date)
        self.open_note(note)
        self.offer_unmake(note, lambda: self._unmake(note, before))
        return note

    def offer_unmake(self, note, undo, text=None):
        """``note`` was just made here: Ctrl+Z in it, before anything is typed, runs ``undo`` (v1.2.18);
        with ``text`` the bottom bar offers the same Undo. Either one, once."""
        def run():
            if self._made is not None and self._made[0] is note:
                self._made = None
            undo()
        self._made = (note, run)
        if text:
            self.show_undo_action(text, run)

    def _ctrl_z(self, _event=None):
        """Ctrl+Z in the text: a memo just made, nothing typed in it yet, is taken back; else the
        text's own undo."""
        made = self._made
        if made is None or made[0] is not self.note:
            return None
        self.sync_from_widgets()
        n = self.note                       # (nothing written: a period's days are not its words)
        written = any(t.strip() for t in n.texts) or n.header.strip() or n.images or n.all_inline
        if written or self.body.edit("canundo") or self.body.edit("canredo"):
            self._made = None               # (typed in: its own undo from now on)
            return None
        if self._undo_action is made[1]:
            self.hide_undo()                # (its Undo in the bar is done)
        made[1]()
        return "break"

    def _unmake(self, note, before):
        """A blank memo made here goes; the memo shown before comes back (or, up in another note now,
        the latest one no note shows)."""
        if self.note is not note or not note.is_empty:
            return
        app = self.app
        free = (before is not note and not before.deleted and before.id in app.notes
                and app.window_for(before.id) is None)
        back = before if free else app._latest_unshown()
        if back is None:
            return
        self.open_note(back)                # (the blank memo it leaves is forgotten: open_note)
        if self.calendar:
            self.calendar.draw()

    def _day_back(self, note, day, end):
        """A blank memo given a day (or a period) here gets its own back."""
        if self.note is not note or not note.is_empty:
            return
        note.date, note.end_date = day, end
        self._touch()
        self.app.refresh_lists()
        if self.calendar:
            self.calendar.draw()

    # ---- bin -----------------------------------------------------------------------
    def trash_current(self):
        """Move to the bin (the rail's ⋯, Ctrl+D). A blank memo has nothing to keep, so nothing happens."""
        self.sync_from_widgets()
        if not self.note.is_empty:
            self.trash_note(self.note)

    def trash_note(self, note: Note):
        shot = self._page_picture() if note is self.note else None
        if self.app.trash_note(note.id):
            if shot is not None:
                self._fly_to_bin(*shot)
            self.show_undo(note)

    def _page_picture(self):
        """The memo page as it shows now, for the deletion animation: (image, x, y) in this window's
        pixels, cut from the note's picture (shots: not the screen, so nothing over the note shows
        in it); None off the home page, folded, hidden, or when no picture can be had."""
        try:
            if self.view != "home" or self.pad.collapsed or not self.home.winfo_ismapped():
                return None
            x0 = self.home.winfo_rootx() - self.win.winfo_rootx()
            y0 = self.home.winfo_rooty() - self.win.winfo_rooty()
            w, h = self.home.winfo_width(), self.home.winfo_height()
            if w < 8 or h < 8:
                return None
            shot = self.app.shots.fresh(self, keep=False)
            if shot is None:
                return None
            return shot.crop((x0, y0, x0 + w, y0 + h)), x0, y0
        except Exception:
            return None

    def _fly_to_bin(self, img, x, y):
        """Deletion (option 1, "휴지통으로 빨려들기"): the memo's picture shrinks into the rail's ⋯
        (where "move to the bin" is), speeding up as it goes (DELETE_FLY_MS), over the next memo
        already in place (only the picture's own box is covered); then ⋯ gives a little bounce."""
        top, btn = self.win, self.btn_more
        try:
            bx = btn.winfo_rootx() - top.winfo_rootx() + btn.winfo_width() / 2
            by = btn.winfo_rooty() - top.winfo_rooty() + btn.winfo_height() / 2
            w0, h0 = img.size
            cv = self._fly_canvas = tk.Canvas(top, bd=0, highlightthickness=0, width=w0, height=h0,
                                              bg=self.colors.bg)     # (the frame its size lags: the page's colour)
            cv._photo = ImageTk.PhotoImage(img, master=cv)      # the one picture every frame pastes into
            pic = cv.create_image(0, 0, anchor="nw", image=cv._photo)
            cv.place(x=x, y=y)
            tk.Misc.tkraise(cv)
        except tk.TclError:
            return
        half = img.resize((max(1, w0 // 2), max(1, h0 // 2)), Image.BOX)   # smaller frames scale from these
        quarter = half.resize((max(1, w0 // 4), max(1, h0 // 4)), Image.BOX)
        sx, sy = x + w0 / 2, y + h0 / 2
        tkphoto = cv._photo._PhotoImage__photo                  # (Tk's photo under it: its size is set)

        def step(t):
            e = t * t                                       # speeds up into the bin
            s = 1 - 0.95 * e
            w, h = max(2, round(w0 * s)), max(2, round(h0 * s))
            cx, cy = sx + (bx - sx) * e, sy + (by - sy) * e
            src = img if s > 0.5 else half if s > 0.25 else quarter
            tkphoto.configure(width=w, height=h)
            cv._photo.paste(src.resize((w, h), Image.BILINEAR))    # (no new PhotoImage a frame)
            cv.configure(width=w, height=h)
            cv.place(x=round(cx - w / 2), y=round(cy - h / 2))

        def done():
            try:
                cv.destroy()
            except tk.TclError:
                return
            self._bin_bounce()
        anim.clock_of(cv).animate(cv, "fly", DELETE_FLY_MS, step, done, ease=lambda t: t)

    def _bin_bounce(self):
        """The rail's ⋯: a little bounce as a memo lands in it."""
        btn = self.btn_more
        base = getattr(btn, "_rest_box", btn.box)
        btn._rest_box = base

        def step(k):
            btn.box = base * (1 + 0.3 * math.sin(math.pi * k)) if k < 1 else base
            btn._draw()
        anim.clock_of(btn).animate(btn, "bounce", anim.FAST, step, ease=lambda t: t)

    def show_undo(self, note: Note):
        self._unstick()
        self._notice = False
        self._undo_note = note
        self.toast_text.configure(text=tr("toast_moved"))
        self.undo_button.pack(side="left", padx=(0, self.app.px(4)))
        self._place_toast()
        self._later("toast", UNDO_MS, self.hide_undo)

    def show_undo_action(self, text, action, tip=None):
        """A message in the bottom bar with Undo (its tooltip ``tip``, else "Undo"), which calls
        ``action``."""
        self._unstick()
        self.undo_button.tooltip.text = tip or tr("undo")
        self._undo_note, self._notice, self._undo_action = None, True, action
        self.toast_text.configure(text=text)
        self.undo_button.pack(side="left", padx=(0, self.app.px(4)))
        self._place_toast()
        self._later("toast", UNDO_MS, self.hide_undo)

    def show_sticky(self, text, action, glyph, tip):
        """A message in the bottom bar that stays until hide_undo (saving fails, Q8); its button
        (``glyph``, tooltip ``tip``) runs ``action``."""
        self.hide_undo(resume=False)
        self._sticky = True
        self._undo_note, self._notice, self._undo_action = None, True, action
        self.toast_text.configure(text=text)
        self._sticky_glyph = glyph
        paint_glyph(self.app, self.undo_button, glyph, self.colors.bg, box=ICON_BOX)
        self.undo_button.tooltip.text = tip
        self.undo_button.pack(side="left", padx=(0, self.app.px(4)))
        self._place_toast()

    def show_tip(self, key) -> bool:
        """A one-time tip (U1, picked style A): the dark bottom bar with ×, for TIP_MS. Once ever
        per ``key`` (store.TIPS); a save-failed notice is not covered. True if it showed."""
        if getattr(self, "_sticky", False) and "toast" not in self._jobs:
            return False                    # (saving fails: that notice stays)
        if self.pad.collapsed or self._closing:
            return False                    # (folded: no room for the bar; the tip waits)
        if not self.app.tip_once(key):
            return False
        self.show_sticky(tr(f"once_{key}"), lambda: None, GLYPH["close"], tr("close_tip"))
        self._later("toast", TIP_MS, self.hide_undo)
        self._tip_up = True                 # (a page change takes it away: it covered their rows)
        return True

    def _unstick(self):
        """A sticky message gives way: the button is Undo again."""
        if getattr(self, "_sticky", False):
            self._sticky = False
            paint_glyph(self.app, self.undo_button, GLYPH["undo_action"], self.colors.bg, box=ICON_BOX)
            self.undo_button.tooltip.text = tr("undo")

    def _toast_undo(self):
        action = self._undo_action
        if action is None:
            self.undo_trash()
            return
        self.hide_undo()
        action()

    def show_notice(self, text):
        """A short message in the bottom bar (no Undo)."""
        self._unstick()
        self._undo_note, self._notice = None, True
        self.toast_text.configure(text=text)
        self.undo_button.pack_forget()
        self._place_toast()
        self._later("toast", NOTICE_MS, self.hide_undo)

    def _place_toast(self):
        if self._undo_note is None and not self._notice:
            return
        self.bump_look()
        px = self.app.px
        width = self.main.winfo_width() if self.main.winfo_width() > 1 else self.pad.width - px(RAIL_W)
        room = width - px(24) - (self.undo_button.winfo_reqwidth() + px(4) if self.undo_button.winfo_manager() else 0)
        self.toast_text.configure(wraplength=max(px(80), room - 2 * px(10)), justify="left")
        if self.view == "list":
            lift = self.list_view.bin_row.winfo_reqheight() + px(10)
        else:
            lift = 0
        y, toast = -(px(12) + lift), self.toast
        self._shape_toast()
        self._later("toast_ground", TOAST_RISE_MS + 40, self._ground_toast)   # (once it rests: its corners)
        if toast.place_info():              # already showing (e.g. another page): just move it
            stop_animation(toast, "rise")
            toast.place(relx=0.5, rely=1.0, y=y, anchor="s")
        else:                               # rises TOAST_RISE px into place
            rise = px(TOAST_RISE)
            animate(toast, "rise", TOAST_RISE_MS,
                    lambda k: toast.place(relx=0.5, rely=1.0, y=y + round(rise * (1 - k)), anchor="s"))
        tk.Misc.tkraise(toast)

    def _shape_toast(self):
        """The card fits what it says now: the canvas that size, its smooth rounded picture behind."""
        px, c = self.app.px, self.colors
        try:
            self.toast_box.update_idletasks()
            inset = px(TOAST_INSET)
            w = self.toast_box.winfo_reqwidth() + 2 * inset
            h = self.toast_box.winfo_reqheight() + 2 * inset
        except tk.TclError:
            return
        self.toast.configure(width=w, height=h, bg=self._toast_ground())
        self.toast._photo = soft_card_photo(self.app, w, h, min(px(TOAST_RADIUS), h // 2), c.fg)
        self.toast.delete("card")
        self.toast.tag_lower(self.toast.create_image(0, 0, anchor="nw", image=self.toast._photo, tags=("card",)))

    def _toast_ground(self):
        """What the card sits on (its corners blend into it): the page, until _ground_toast finds out."""
        return self.colors.bg

    def _ground_toast(self):
        """The card's corners take the colour of what is under them where it came to rest (a card, a
        list row: the page's colour left a light spot there, the user saw it)."""
        t = self.toast
        try:
            if not t.winfo_ismapped():
                return
            x0, y0, w, h = t.winfo_rootx(), t.winfo_rooty(), t.winfo_width(), t.winfo_height()
        except tk.TclError:
            return
        seen = []
        for x, y in ((x0 + 1, y0 + 1), (x0 + w - 2, y0 + 1), (x0 + 1, y0 + h - 2), (x0 + w - 2, y0 + h - 2)):
            under = self._under(self.main, x, y)
            try:
                seen.append(str(under.cget("bg")))
            except (tk.TclError, AttributeError):
                pass
        if seen:
            ground = max(set(seen), key=seen.count)
            if ground != str(t.cget("bg")):
                t.configure(bg=ground)

    def _under(self, widget, x, y):
        """The deepest shown widget under (x, y) in ``widget``, the bottom bar itself left out."""
        for child in reversed(widget.winfo_children()):
            if child is self.toast:
                continue
            try:
                if (child.winfo_ismapped() and child.winfo_rootx() <= x < child.winfo_rootx() + child.winfo_width()
                        and child.winfo_rooty() <= y < child.winfo_rooty() + child.winfo_height()):
                    return self._under(child, x, y)
            except tk.TclError:
                continue
        return widget

    def hide_undo(self, resume=True):
        """The bottom bar goes. While saving fails (Q8) its notice comes back in its place."""
        self._unstick()
        if getattr(self, "rail_calm", None) is not None:
            self.rail_calm.check_soon()         # (the notice held the rail)
        job = self._jobs.pop("toast", None)
        if job is not None:
            self.win.after_cancel(job)
        self._undo_note, self._notice, self._undo_action = None, False, None
        self._tip_up = False
        stop_animation(self.toast, "rise")
        if self.toast.place_info():         # (it showed: the look changes)
            self.toast.place_forget()
            self.bump_look()
        if resume and getattr(self.app, "_save_notice", False) and not self._closing \
                and not self.pad.collapsed:
            self.show_sticky(tr("save_failed"), self.app.open_folder, GLYPH["folder"], tr("open_folder"))

    def undo_trash(self):
        note = self._undo_note
        self.hide_undo()
        if note is None or self.app.restore_note(note.id) is None:
            return
        if self.view == "home":
            self.open_note(note)

    # ---- visibility --------------------------------------------------------------
    def show(self, focus=True):
        if self.minimized:
            self.restore()                  # unrolls, then the app returns the note to its place
        else:
            self.win.deiconify()
        self.app.space_changed()
        self.win.update_idletasks()
        # no taskbar button of its own: owned by the app's one (App._make_taskbar_proxy), it
        # comes forward with it
        winapi.set_owner(self.win, self.app.proxy)
        if not self._hooked:                # the taskbar's minimize / restore: the app animates them
            self._hooked = True
            winapi.disable_transitions(self.win)
            winapi.hook_syscommand(self.win, self.app._syscommands, self.app.wake_sys)
        if not self._rounded:
            self._rounded = True
            if self.edge == 0 and not winapi.round_corners(self.win):
                self.edge = 1               # DWM said no: square corners and the 1 px border
                self._pack_frame()
        if self.edge == 0:                  # (DWM's edge in the note's own, active or not: apply_look too)
            winapi.set_border_color(self.win, self.colors.frame)
        self.win.attributes("-topmost", self.pad.pinned)
        self.win.lift()
        if focus:
            self.body.focus_force()

    def _on_page(self) -> bool:
        """The list, settings or bin page shows (not the memo, not folded to its strip)."""
        return self.view != "home" and not self.pad.collapsed

    def _close_click(self):
        """×: on a page it closes the page, back to the memo (the user: Settings had no close
        button; Q7 had hidden it, as × closed the whole note there). On the memo it closes the note."""
        if self._on_page():
            self.show_home()
        else:
            self.close()

    def close_tip(self) -> str:
        if self._on_page():
            return tr("tip_close_page")
        return tr("tip_close_last" if len(self.app.windows) <= 1 else "tip_close")

    def _show_close(self):
        """× always shows: on a page it goes back to the memo, on the memo it closes the note."""
        if not self.btn_close.winfo_manager():
            self.btn_close.pack(side="right", before=self.btn_min)
        self.btn_close.tooltip.text = self.close_tip()
        dot = self.view == "home" and not self.pad.collapsed    # (the colour dot: the memo's, unfolded)
        if dot and not self.btn_color.winfo_manager():
            self.btn_color.pack(side="right", after=self.btn_min, anchor="n")
        elif not dot and self.btn_color.winfo_manager():
            self.btn_color.pack_forget()

    def close(self):
        if self._closing:
            return
        self.sync_from_widgets()
        cal = self.calendar
        if cal is not None and not cal.docked:      # an undocked calendar stays, with another note
            heir = self.app.calendar_heir(self) or next(
                (w for w in self.app.windows.values() if w is not self and not w._closing), None)
            if heir is not None:
                cal.rehome(heir)
        self._hand_over_calendar()
        self.app._held_cal.pop(self.pad.id, None)
        self.app.close_window(self)

    def _tile_drop(self, dropped):
        """Auto layout, a note let go after a drag. A plain drag of a tile moved the whole grid
        (#6A, #23A): the grid takes the home it was dropped at, or goes to the screen the pointer
        is on. Alt pulls the note out (free); Ctrl over a tile swaps; a free note let go over a
        tile rejoins (#25A) (App.drop_tile)."""
        app, pad = self.app, self.pad
        pt = getattr(self, "_drag_pt", None) or (pad.x, pad.y)
        xy = (dropped or {}).get(self, (pad.x, pad.y))
        key = getattr(self, "_grid_key", None)
        if key is not None:
            dx, dy = xy[0] - self._drag_from[0], xy[1] - self._drag_from[1]
            if dx == 0 and dy == 0:
                app.arrange()
                return
            keys = app.area_keys()
            if keys[app._screen_index((*pt, *pt))] != key:      # (the pads go back; drop_grid moves them over)
                for w, (x, y) in (dropped or {}).items():
                    w.pad.x, w.pad.y = x - dx, y - dy
                app.space_changed()
                app.drop_grid(key, pt)
                return
            for w, (x, y) in (dropped or {}).items():
                w.pad.x, w.pad.y = x, y
            app.space_changed()
            home0 = self._grid_home0
            app.move_grid(key, (home0[0] + dx, home0[1] + dy), before=self._grid_before)
            return
        mods = set()
        if self._drag_alt:
            mods.add("alt")
        if getattr(self, "_drag_ctrl", False):
            mods.add("ctrl")
        if self._drag_alt or pad.free:      # it stays where it was let go
            pad.x, pad.y = xy
            app.space_changed()
        app.drop_tile(self, pt, mods)

    def set_size(self, w, h):
        """Make the note ``w`` x ``h`` (the resize path of the grip and the menu): one grow in drag
        mode (its neighbours are pushed, the growth stops at the screen's edge); its docked
        calendar matches it and may change its view in that same plan."""
        p, app, px = self.pad, self.app, self.app.px
        x0, y0 = _pad_box(p)[:2]
        w, h = max(int(w), px(MIN_W)), max(int(h), px(MIN_H))
        note = (x0, y0, x0 + w, y0 + h)
        cal = self.calendar
        if cal is not None and cal.docked and cal.target_box is not None:
            cal.refit(note, mode="drag")
        else:
            app.grow({p.id: note}, "drag", "resized")

    def _hand_over_calendar(self):
        """Closing or minimizing: a note snapped to the docked calendar takes it over (it
        stays where it is); with none, it closes with this note as before."""
        heir = self.app.calendar_heir(self)
        if heir is not None:
            cal = self.calendar
            cal.rehome(heir)
            cal.place()

    def _delete_picked(self, _event=None):
        cal = self.calendar
        if cal is not None and cal._picked is not None:
            return cal._delete_key()
        self.win.after_idle(self._show_preedit)     # what the plain <KeyPress> binding does
        return None

    def fade_out(self, done):
        """Fade the note (and its calendar) out, then ``done()``. It takes no input meanwhile."""
        self._end_wide()
        self._closing = True
        PopupMenu.close_current()
        self.list_view.hide_preview()
        wins = [self.win]
        if self.calendar:
            cal = self.calendar
            cal._closing = True
            for key in ("slide", "alpha"):
                stop_animation(cal.top, key)
            wins.append(cal.top)
        for cover in (self.rail_calm._cover, getattr(self, "_page_cover", None),
                      getattr(self, "_grow_top", None)):
            try:                            # a slide's picture still over it fades out with it (it
                if (cover is not None and cover.winfo_exists()      # stayed, then went at once); one in
                        and cover.winfo_toplevel() is cover):       # the note's own window fades with it
                    wins.append(cover)
            except tk.TclError:
                pass
        page_cover = getattr(self, "_page_cover", None)
        if getattr(page_cover, "_inside", False):
            stop_animation(page_cover, "drill")         # (its frames set the note's alpha: not over the fade)
        self.app.space_changed()            # closing: neither takes up space any more
        stop_animation(self.win, "fade")
        starts = [_alpha(w) for w in wins]
        try:
            self.win.attributes("-disabled", True)
        except tk.TclError:
            pass

        clock = anim.clock_of(self.win)
        for w, a in zip(wins, starts):          # (an exit: it speeds up as it goes, no turning back)
            clock.tween(w, "alpha", 0.0, CLOSE_FADE_MS, read=lambda a=a: a,
                        write=lambda v, w=w: w.winfo_exists() and w.attributes("-alpha", v),
                        ease=anim.ease_in, frm=a, done=done if w is self.win else None)

    def bump_look(self):
        """What the note shows changed: its kept picture is no longer current (shots)."""
        self.look_version += 1
        thumb = getattr(self.app, "thumb_soon", None)
        if thumb is not None:
            thumb()                         # (the taskbar preview may show it)
        shots = getattr(self.app, "shots", None)
        if shots is not None:
            shots.stale(self)

    def _pack_frame(self):
        self.frame.pack(fill="both", expand=True, padx=self.edge, pady=self.edge)
        if hasattr(self, "bar"):
            self.bar.configure(height=self._row_h())

    def _place_grip(self):
        """Bottom right; a little in from the corner when DWM rounds it (else the round cuts it). Not on
        Settings: it has its own size there and is not resized (the user's call, 2026-11-28)."""
        view = getattr(self, "view", "home")
        if view == "settings":
            self.grip.place_forget()
            return
        if view in ("list", "bin") and not self._grip_near():   # pages: only when the pointer comes to
            self.grip.place_forget()                            # the corner (it sat on their buttons)
            return
        inset = 0 if self.edge else self.app.px(3)
        self.grip.place(relx=1, rely=1, anchor="se", x=-inset, y=-inset)
        tk.Misc.tkraise(self.grip)

    def _grip_near(self) -> bool:
        """The pointer is in the note's bottom-right corner (or a resize is going on)."""
        if self._resize:
            return True
        try:
            x, y = self.win.winfo_pointerxy()
            wx, wy = self.win.winfo_rootx(), self.win.winfo_rooty()
            w, h = self.win.winfo_width(), self.win.winfo_height()
        except tk.TclError:
            return False
        reach = self.app.px(GRIP_REACH)
        return wx + w - reach <= x < wx + w and wy + h - reach <= y < wy + h

    def _grip_follow(self, _event=None):
        """On a page, the grip shows only near the corner: placed or taken away as the pointer moves."""
        if getattr(self, "view", "home") in ("list", "bin") and not self.pad.collapsed:
            if self._grip_near() != bool(self.grip.winfo_manager()):
                self._place_grip()

    def _row_h(self):
        """The date row's height: with the window's edge, a folded note is DATE_ROW_H tall."""
        return self.app.px(DATE_ROW_H) - 2 * self.edge

    def _roll_geometry(self, h, dy=0):
        p = self.pad
        cover = getattr(self, "_rolling_cover", None)
        if cover is not None and winapi.clip_height(self.win, p.width, round(h)):
            # rolling with its picture: the window stays as big as the picture, its region shows the
            # top h px (the region first, so the window never shows more than h, even as it grows);
            # ``dy`` slides it down (minimize: as it rolls, B5)
            geo = f"{p.width}x{cover.full_h}+{p.x}+{p.y + round(dy)}"
            if getattr(self, "_roll_geo", None) != geo:
                self._roll_geo = geo
                self.win.geometry(geo)
            return
        if getattr(self, "_roll_geo", None) is not None:
            winapi.clip_height(self.win)
            self._roll_geo = None
        self.win.geometry(f"{p.width}x{round(h)}+{p.x}+{p.y + round(dy)}")

    def _shot(self):
        """A picture of the whole note as it shows now (taken now: shots.fresh), or None."""
        return self.app.shots.fresh(self)

    def _kept_shot(self, height):
        """Its kept picture at its own width and ``height`` (the last roll's), if still current."""
        return self.app.shots.peek(self, (self.pad.width, height))

    def _roll_cover(self, img):
        """While it rolls (ROLL_MS), a picture of the whole note stands in, anchored at the top: the
        window only clips it, and nothing inside is laid out again at every frame (a long memo
        made the frames uneven)."""
        if img is None or getattr(self, "_rolling_cover", None) is not None:
            return
        cover = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg)
        cover._photo = ImageTk.PhotoImage(img, master=cover)
        cover.create_image(0, 0, anchor="nw", image=cover._photo)
        cover.place(x=0, y=0, width=img.width, height=img.height)      # full size: the window just clips it
        cover.full_h = img.height
        tk.Misc.tkraise(cover)
        self.frame.pack_forget()
        self._rolling_cover = cover

    def _drop_roll_cover(self, height=None):
        """The widgets back, the window ``height`` px tall (given: before its region goes)."""
        cover = getattr(self, "_rolling_cover", None)
        if cover is None:
            return
        self._rolling_cover = None
        if height is not None:
            p = self.pad
            self._size_now(p.x, p.y, p.width, round(height))
        if getattr(self, "_roll_geo", None) is not None:
            winapi.clip_height(self.win)
            self._roll_geo = None
        self._pack_frame()
        cover.destroy()

    def _size_now(self, x, y, w, h):
        """The window exactly (x, y, w, h) now, not at Tk's next idle as geometry() does: a window
        region about to go must never show the window bigger than this, even for a frame."""
        hwnd = winapi.hwnd_of(self.win)
        try:
            if hwnd and self.win.winfo_ismapped():
                winapi.defer_move([(hwnd, int(x), int(y), int(w), int(h))])
            self.win.geometry(f"{int(w)}x{int(h)}+{int(x)}+{int(y)}")    # (Tk's own record of it)
        except tk.TclError:
            pass

    def _min_click(self):
        """The minimize button on the date row: a double-click counts once (the first click folds it,
        "Top bar only"; the second must not then send it to the taskbar)."""
        now = time.monotonic()
        if now - getattr(self, "_min_at", -1.0) < DOUBLE_CLICK_MS / 1000:
            return
        self._min_at = now
        self.minimize_button()

    def minimize_button(self):
        """The minimize button. "Top bar only" (Settings): an open note folds up to its top bar
        (as a double-click does); a folded one goes away for real (back from the taskbar)."""
        if self.app.prefs.minimize_style == "bar" and not self.pad.collapsed and not self.rolling:
            self.toggle_collapse()
            return
        self.minimize()

    def minimize(self, animate: bool = True):
        """Roll up to the top bar while (overlapping) it slides down and fades: one MINIMIZE_MS curve, then
        minimize for real. ``rolling`` keeps the pad's saved size out of it (_on_configure)."""
        if self.rolling or self.minimized:
            return
        self._end_wide()
        if self.rail_calm._cover is not None or getattr(self, "_page_cover", None) is not None:
            self.rail_calm._end_cover()     # (a slide's picture would stay behind, over where it was;
            self._end_page_change()         # the roll's picture is of the note as it is now)
            try:
                self.win.update_idletasks()
            except tk.TclError:
                return
        cal = self.calendar
        if cal is None or cal.docked:       # an undocked calendar stays on its own meanwhile
            self._hand_over_calendar()
            cal = self.calendar
            if cal is not None and cal.target_box is not None:  # C4: the room stays held while it is minimized
                self.app._held_cal[self.pad.id] = tuple(cal.target_box)
            self.close_calendar(remember=True)
        win, p, px = self.win, self.pad, self.app.px
        alpha = p.alpha

        shown = _shown_h(p)                 # (folded: its bar)

        def finish():
            try:
                self._roll_geometry(shown)
                win.withdraw()              # back from the app's one taskbar button, or its sticker
                self.minimized = True
                win.attributes("-alpha", alpha)
            except tk.TclError:
                return
            self._drop_roll_cover(shown)
            self.rolling = False
            if self.app.prefs.minimize_style == "sticker":
                self._show_sticker()
            self.app.note_minimized(self)
            self.app.space_changed()
            self.app.arrange_soon()         # auto layout: the others close up

        mode = self.app.clock.mode          # (B9: Off just goes; Reduced fades, no roll and no picture)
        if not animate or mode == "off":
            self.rolling = True
            finish()
            return
        self.rolling = True
        if mode == "reduced":
            fade(win, "fade", alpha, 0.0, CLOSE_FADE_MS, done=finish, ease=anim.ease_in)
            return
        bar, slide = min(shown, self.collapsed_height()), px(40)
        self._roll_cover(self._shot())

        def step(t):                        # one curve (B5): it rolls up, and from a third of the way
            h = shown + (bar - shown) * anim.ease_out(min(1.0, t / 0.6))    # its bar slides down and
            u = anim.ease_in(max(0.0, (t - 0.35) / 0.65))                   # fades, speeding up as it goes
            self._roll_geometry(h, slide * u)
            win.attributes("-alpha", alpha * (1 - u))
        animate_(win, "roll", MINIMIZE_MS, step, finish, ease=lambda t: t)

    def restore(self, animate: bool = True):
        """The reverse of minimize, one MINIMIZE_MS curve: the bar slides up and fades in while it unrolls; then the app
        returns the note to its place (return_note)."""
        if self.rolling or not self.minimized:
            return
        self._hide_sticker()
        win, p, px = self.win, self.pad, self.app.px
        alpha = p.alpha
        shown = _shown_h(p)
        bar, slide = min(shown, self.collapsed_height()), px(40)
        self.rolling = True

        def finish():
            try:
                self._roll_geometry(shown)
                win.attributes("-alpha", alpha)
                win.attributes("-topmost", p.pinned)
                win.lift()
            except tk.TclError:
                return
            self._drop_roll_cover(shown)
            self.rolling = False
            self.app._held_cal.pop(p.id, None)
            self.app.space_changed()
            self.app.return_note(self, "restore")

        win.attributes("-alpha", 0.0)
        mode = self.app.clock.mode          # (B9: Off just comes back; Reduced fades in, no roll)
        animate = animate and mode != "off"
        if animate and mode == "reduced":
            self._roll_geometry(shown)
            win.deiconify()
            self.minimized = False
            fade(win, "fade", 0.0, alpha, OPEN_FADE_MS, done=finish)
            return
        if animate:                         # its picture from when it went, if it still looks that way
            self._roll_cover(self._kept_shot(shown))
        self._roll_geometry(bar if animate else shown, slide if animate else 0)
        win.deiconify()
        self.minimized = False
        if not animate:
            finish()
            return

        def step(t):                        # one curve (B5): the bar slides up and fades in, and from 40 %
            u = anim.ease_out(min(1.0, t / 0.65))                                # of the way it unrolls
            h = bar + (shown - bar) * anim.ease_out(max(0.0, (t - 0.4) / 0.6))
            self._roll_geometry(h, slide * (1 - u))
            win.attributes("-alpha", alpha * u)
        animate_(win, "roll", MINIMIZE_MS, step, finish, ease=lambda t: t)

    def _show_sticker(self):
        self._hide_sticker()
        try:
            self.sticker = MiniSticker(self)
        except tk.TclError:
            self.sticker = None

    def _hide_sticker(self):
        if self.sticker is not None:
            self.sticker.destroy()
            self.sticker = None

    def destroy(self, later=False):
        """Close for good. ``later``: the window (faded out already) is hidden now and destroyed
        once nothing moves; taking a note's widgets down costs more than a frame (B4)."""
        self._hide_sticker()
        if "sync" in self._jobs and self.win.winfo_exists():    # typed just before: keep it
            self.sync_from_widgets()
        self.close_calendar(remember=True)
        self.list_view.hide_preview()
        self.cancel_jobs()
        self.caret.close()
        self.rail_calm.close()
        stop_animation(self.win, "fade")
        stop_animation(self.win, "roll")
        stop_animation(self.win, "flash")
        self.app.motion.window_gone(self.pad.id)    # a glide in progress: the pad keeps where it got
        anim.clock_of(self.win).drop_owner(self.win)
        self._release()
        if not self.win.winfo_exists():
            return
        if later:
            win = self.win
            win.withdraw()
            self.app.clock.quiet(lambda: win.winfo_exists() and win.destroy())
            return
        self.win.destroy()

    def _release(self):
        """Let go of what would keep this window (and its pictures) alive once it is closed:
        variable traces live in Tcl and hold their callbacks, and through them this window."""
        for var, name in self._trace_ids:
            try:
                var.trace_remove("write", name)
            except tk.TclError:
                pass
        self._trace_ids = []
        self.list_view.release()
        if self._settings_view is not None:
            self._settings_view.release()
        self.viewer.release()
        self.app.shots.drop(self)
        self._inline = {}
        if self.app.last_note is self:
            self.app.last_note = None

    def cancel_jobs(self):
        for job in self._jobs.values():
            try:
                self.win.after_cancel(job)
            except tk.TclError:
                pass
        self._jobs.clear()

    def _later(self, key, ms, fn):
        if key in self._jobs:
            self.win.after_cancel(self._jobs[key])
        self._jobs[key] = self.win.after(ms, lambda: (self._jobs.pop(key, None), fn()))

    # ---- calendar ---------------------------------------------------------------------
    def toggle_calendar(self):
        """One calendar at a time: opened here while another note has it, it moves over to this note."""
        if self.calendar:
            self.close_calendar()
        else:
            other = self.app.calendar_elsewhere(self)
            if other is not None:
                other.close_calendar()
            self.make_calendar("user")
            self.show_tip("calendar")

    def _key_action(self, action):
        """What ``action``'s key does here (shortcuts.ACTIONS)."""
        if action in ("bold", "italic", "underline", "strike"):
            self.toggle_format({"bold": "b", "italic": "i", "underline": "u", "strike": "s"}[action])
        elif action == "bullets":
            self.toggle_bullets()
        elif action == "todo":
            self.toggle_todo()
        elif action in ("prev_picture", "next_picture"):
            self.step_tab(-1 if action == "prev_picture" else 1)
        elif action == "new_memo":
            self.new_memo()
        elif action == "new_window":
            self.app.new_window(self)
        elif action == "close":
            self.close()
        elif action == "reopen":
            self.app.reopen_closed(self)
        elif action == "trash" and self.view == "home":
            self.trash_current()

    def bind_keys(self):
        """The keys of shortcuts.ACTIONS bound here, as the user chose them (again after a change,
        v1.2.18). The memo's own (bold ... to-do) in its text; the note's in the text, the title and the
        window, each "break": a text box's own key (Ctrl+D, Ctrl+T ...) never runs as well. A default
        given up does nothing in the text (no text box key of its own wakes)."""
        for w, seq in self._key_binds:
            try:
                w.unbind(seq)
            except tk.TclError:
                pass
        self._key_binds = []
        chosen = self.app.prefs.shortcuts
        in_use = {shortcuts.current(chosen, a) for a in shortcuts.ACTIONS}
        for action, default in shortcuts.ACTIONS.items():
            combo = shortcuts.current(chosen, action)
            where = (self.body,) if action in shortcuts.IN_TEXT else (self.body, self.header_entry, self.win)
            for w in where:
                for seq in shortcuts.sequences(combo):
                    w.bind(seq, lambda e, a=action: (self._key_action(a), "break")[1])
                    self._key_binds.append((w, seq))
            if default not in in_use:
                for w in (self.body, self.header_entry):
                    for seq in shortcuts.sequences(default):
                        w.bind(seq, lambda e: "break")
                        self._key_binds.append((w, seq))

    def _escape(self, _event=None):
        """Esc: a drag in its calendar stops (the keys stayed here, v1.2.18), else back to home."""
        if self.calendar and self.calendar.cancel_drag() == "break":
            return "break"
        if self.view != "home":
            self.go_back()
        return None

    def make_calendar(self, how="user"):
        """Open its calendar: built withdrawn, planned and shown by CalendarPopup.open (after
        self.calendar is set, so the plan sees it)."""
        self.calendar = cal = CalendarPopup(self)
        self.pad.calendar = True
        cal.open(how)
        self.app.arrange_soon()             # auto layout: the calendar takes a column
        self.app.request_save()
        self.app.calendar_buttons()

    def user_moved(self, moved: bool = False) -> None:
        """The user dragged (``moved``), resized or folded this note: what the calendar made it
        give up is its own now (P4), and it leaves its pile. ``own_size`` stays."""
        self.pad.cal_mark = None
        self.pad.stacked = False
        p, app = self.pad, self.app
        if not moved or p.own_size is None:
            return
        # P6: shrunk to fit, it grows back to its own size when the user next moves it, where the
        # new spot has room (a note with a docked calendar keeps what it has)
        if self.calendar is not None and self.calendar.docked:
            return
        x, y = _pad_box(p)[:2]
        ow, oh = p.own_size
        want = (x, y, x + ow, y + (oh if not p.collapsed else _shown_h(p)))
        if (ow, oh) == (p.width, p.height):
            p.own_size = None
            return
        if geom.is_free(want, app.usable(), [s.box for s in app.space({p.id})], app._gap()):
            p.own_size = None
            app.apply({p.id: want})

    def close_calendar(self, remember=False):
        """Close the calendar. The user closing it is remembered; a window closing or the
        app quitting keeps it marked open, so it comes back with the note."""
        if self.calendar:
            last = self.calendar.target_box
            self.calendar.destroy(animated=not remember)    # the user closing it: slides back in
            self.calendar = None
            self.app.space_changed()
            if not remember:
                self.pad.calendar = False
                self.app.request_save()
                if last is not None:
                    self.app.give_back(toward=tuple(last))
            self.app.calendar_buttons()
            self.app.arrange_soon()

    def update_date(self):
        self._draw_row()
        self.bump_look()
        if self.calendar:
            self.calendar.draw()

    def _focus_in(self, event):
        if event.detail in ("NotifyVirtual", "NotifyNonlinearVirtual"):
            return                          # (on its way to the widget that gets it)
        editing = event.widget is self.body
        if editing != self._editing:
            self._editing = editing
            self._arrange_chrome()

    def rail_shown(self) -> tuple:
        """The rail's buttons showing now, top to bottom (⋯ not counted: it always shows)."""
        return self._rail_state or ()

    def rail_hidden(self) -> tuple:
        """The rail's buttons that would show if there were room: in the ⋯ menu instead."""
        return self._rail_hidden

    def _arrange_chrome(self, width=None, height=None):
        """The rail and the date row for the note's size and state. Folded up: no rail, the date
        row is the whole note. Else the rail shows what fits, top to bottom (give_way: the first
        to go into the ⋯ menu), with the format buttons while the memo text has the focus."""
        self.btn_cal.set_active(self.calendar is not None)   # (icons C: open, its icon on the chip)
        p, px, win = self.pad, self.app.px, self.win
        if width is None:
            width = win.winfo_width() if win.winfo_width() > 1 else p.width
        self._show_close()
        if p.collapsed:                     # (no back arrow either: the strip shows the memo)
            if self.rail.winfo_manager():
                self.rail.pack_forget()
            self.btn_back.pack_forget()
            self._rail_state, self._rail_hidden = None, ()
            self._draw_row(width)
            return
        if height is None:                  # the note's own height: the window may not have caught up
            height = p.height               # yet (just unfolded, or a glide setting out)
        calm = getattr(self, "rail_calm", None)
        if calm is not None and calm.hidden:    # phase 11, resting: the memo has the rail's room
            if self.rail.winfo_manager():
                self.rail.pack_forget()
        elif not self.rail.winfo_manager():
            self.rail.pack(side="left", fill="y", before=self.main)
        if self.view != "home" and not self.btn_back.winfo_manager():
            self.btn_back.pack(side="left", before=self.row)
        wanted = list(self.nav_buttons)     # (the calendar button too while another note has the
                                            # calendar: clicking it moves the calendar over, Q3)
        if self._editing and self.view == "home":
            wanted += self.format_buttons
        bh, gap = px(RAIL_BUTTON[1]), px(RAIL_GAP)
        room = height - 2 * self.edge - 2 * px(RAIL_PAD) - 2 * bh      # under the top pad, above the gear and ⋯

        create = (self.btn_memo, self.btn_window)

        def need(bs):
            both = any(b in self.format_buttons for b in bs) and any(b in self.nav_buttons for b in bs)
            split = any(b in create for b in bs) and any(b in self.nav_buttons and b not in create for b in bs)
            return len(bs) * bh + (gap if both else 0) + (gap if split else 0)
        show = list(wanted)
        for b in self.give_way:
            if need(show) <= room:
                break
            if b in show and b is not self.btn_memo:
                show.remove(b)
        shown = tuple(show)
        self._rail_hidden = tuple(b for b in wanted if b not in shown)
        if shown != getattr(self, "_rail_seen", None):     # (folding and back: the same look)
            self._rail_seen = shown
            self.bump_look()
        if shown != self._rail_state:
            self._rail_state = shown
            for b in self.nav_buttons + self.format_buttons:
                b.pack_forget()
            self.rail_sep.pack_forget()
            self.rail_sep_create.pack_forget()
            nav = any(b in self.nav_buttons for b in shown)
            made = any(b in create for b in shown)
            views = next((v for v in shown if v in self.nav_buttons and v not in create), None)
            pad = ((gap - 1) // 2, gap - 1 - (gap - 1) // 2)
            for b in shown:
                if b is views and made:     # (item 21: "create" apart from "views")
                    self.rail_sep_create.pack(side="top", pady=pad)
                if b is next((f for f in shown if f in self.format_buttons), None) and nav:
                    self.rail_sep.pack(side="top", pady=pad)
                b.pack(side="top")
        self._draw_row(width)

    def _narrowest(self, font):
        name = str(font)
        if name not in self._narrow:
            self._narrow[name] = min(font.measure(c) for c in " i.·l")
        return self._narrow[name]

    def _draw_row(self, width=None):
        """The date row: today's day, big, and the month and weekday beside it, on one baseline.
        Folded up: the day, then what the memo says, cut to fit. On another page: its name (after
        the back arrow). Nothing is ever laid over the close button or cut off mid-letter."""
        cv, px, c, p = self.row, self.app.px, self.colors, self.pad
        if width is None:
            width = self.win.winfo_width() if self.win.winfo_width() > 1 else p.width
        folded = p.collapsed
        page = self.view != "home" and not folded
        self._dot_at = None
        room = width - 2 * self.edge - self.btn_close.winfo_reqwidth() - self.btn_min.winfo_reqwidth() - px(4)
        if not folded and not page:         # (the colour dot beside − on the memo: phase 11)
            room -= self.btn_color.winfo_reqwidth()
        if not folded and self.rail.winfo_manager():      # (resting, phase 11: no rail beside the row)
            room -= px(RAIL_W)
        if page:
            room -= self.btn_back.winfo_reqwidth()
        h = self._row_h()
        cv.delete("all")
        if page:
            f = self._title_font
            sv = self._settings_view if self.view == "settings" else None
            opened = sv.opened if sv is not None else None
            name = tr(opened).split(" (")[0] if opened else tr(f"title_{self.view}")
            text = fit_text(name, room - px(6), f.measure, self._narrowest(f))
            cv.create_text(px(2), h / 2, anchor="w", text=text, font=f, fill=c.fg, tags=("text",))
            if opened and text == name:         # a setting's page: its name, then where it is, quieter
                sf = self._small_font
                x = px(2) + f.measure(text) + px(6)
                crumb = tr("title_settings")
                if x + sf.measure(crumb) <= room:
                    cv.create_text(x, h / 2, anchor="w", text=crumb, font=sf, fill=c.muted, tags=("text",))
            self.date_tip.text = tr("tip_grab")
            return
        num, small = texts.date_row(date.today())
        nf, sf = self._num_font, self._small_font
        base = round(h / 2 + 0.36 * px(DATE_NUM_PX))       # the digits' ink centred in the row
        x = px(10)                          # in line with the memo's text under it
        cv.create_text(x, base - nf.metrics("ascent"), anchor="nw", text=num, font=nf, tags=("text",),
                       fill=c.fg if folded else c.muted_text)   # (item 19: quieter than the memo's title;
        x += nf.measure(num) + px(6)                            # folded, it leads the strip with the memo)
        hint = None
        if folded:                          # what the memo says, cut to fit (cached: runs at every resize)
            lines = self._fold_lines()      # (the first fold's hint goes after it, quieter, where it
            full = " · ".join(lines)        # fits: the memo's own words always show; the user saw them go)
            tip = "  " + tr("once_fold") if getattr(self, "_fold_tip", False) else ""
            key = (full, tip, room - x, str(sf))
            fit = getattr(self, "_fold_fit", None)
            if fit is None or fit[0] != key:
                words = fit_text(full, room - x, sf.measure, self._narrowest(sf))
                if tip and words == full and sf.measure(full + tip) <= room - x:
                    fit = self._fold_fit = (key, words, tip)
                elif tip:                   # (short of room: the words cut so the hint still shows)
                    short = fit_text(full, room - x - sf.measure(tip), sf.measure, self._narrowest(sf))
                    keep = bool(short) and short != "…"
                    fit = self._fold_fit = (key, short if keep else words, tip if keep else "")
                else:
                    fit = self._fold_fit = (key, words, "")
            text, fill, hint = fit[1], c.fg, fit[2]
            shown = "\n".join(lines[:6]) + ("\n…" if len(lines) > 6 else "")
            self.date_tip.text = tr("tip_folded", text=shown)
        else:
            text, fill = fit_text(small, room - x, sf.measure, self._narrowest(sf)), c.muted_text
            self.date_tip.text = tr("tip_date")
        if text and text != "…":
            cv.create_text(x, base - sf.metrics("ascent"), anchor="nw", text=text, font=sf, fill=fill,
                           tags=("text",))
            if hint:
                cv.create_text(x + sf.measure(text), base - sf.metrics("ascent"), anchor="nw", text=hint,
                               font=sf, fill=c.muted_text, tags=("text", "hint"))
        if not folded:                      # phase 10 K: the saved dot's place, after the date
            end = x + (sf.measure(text) if text and text != "…" else 0) + px(7)
            self._dot_at = (end, base - sf.metrics("ascent") + sf.metrics("linespace") // 2)
            self._draw_dot()

    # ---- phase 10 K: the saved dot --------------------------------------------------------------
    def saved(self, ok):
        """A save ended (App._save_result). Failed: the dot shows red on a note with typing not yet
        saved, and stays. Worked: a red dot goes; a note typed in gets the dot once no key came for
        SAVED_DOT_PAUSE_MS (typing on puts it off: no dot at every autosave while typing)."""
        if not ok:
            if self._dot_due:
                job = self._jobs.pop("saved_dot", None)     # (a flash due from an earlier save: not now)
                if job is not None:
                    self.win.after_cancel(job)
                stop_animation(self.row, "saved_dot")
                self._dot_state, self._dot_fill = "failed", self.colors.danger
                self._draw_dot()
            return
        if self._dot_state == "failed":
            self._dot_state = None
            self._draw_dot()
        if self._dot_due:
            self._later("saved_dot", SAVED_DOT_PAUSE_MS, self._flash_dot)

    def _flash_dot(self):
        self._dot_due = False
        if self.view != "home" or self.pad.collapsed or self._dot_at is None or self._closing:
            return
        c = self.colors
        ink = readable(self.row, c.muted, c.bg, MARK_CONTRAST)
        self._dot_state = "flash"

        def step(k):                        # 9 steps of the fade (a smooth dot a step: a small cache)
            q = round(math.sin(math.pi * k) * 8) / 8
            fill = _mix(self.row, c.bg, ink, q)
            if fill != self._dot_fill:
                self._dot_fill = fill
                self._draw_dot()

        def done():
            if self._dot_state == "flash":
                self._dot_state = None
                self._draw_dot()
        animate(self.row, "saved_dot", SAVED_DOT_MS, step, done, ease=lambda t: t, kind="fade")

    def _draw_dot(self):
        """The dot as it is now (_draw_row redraws everything: it puts it back)."""
        cv = self.row
        cv.delete("saved")
        if self._dot_state is None or self._dot_at is None or self._dot_fill is None:
            return
        x, y = self._dot_at
        self._dot_photo = dot_photo(self.app, self._dot_fill, self._dot_fill, self.app.px(SAVED_DOT))   # (smooth)
        cv.create_image(x, y, image=self._dot_photo, tags=("saved",))

    def row_texts(self) -> list[str]:
        """What the date row shows, left to right (tests, the perf tools)."""
        return [self.row.itemcget(i, "text") for i in self.row.find_withtag("text")]

    def _fold_lines(self) -> list[str]:
        """The memo's text lines (title, then the rest; pictures counted) for a folded note."""
        n = self.note
        lines = [n.header.strip()] if n.style == "header" and n.header.strip() else []
        for _image, body, _marks, _inline in n.tabs():     # (a to-do's box is not words: it goes)
            lines += [s for s in (line.replace(INLINE, "").replace(TODO, "").replace(DONE, "").strip()
                                  for line in body.split("\n")) if s]
        if n.images and n.style == "image":
            lines.append(tr("folded_pictures", n=len(n.images)))
        return lines or [tr("untitled")]

    # ---- look --------------------------------------------------------------------------
    def apply_look(self):
        n, p = self.note, self.pad
        win = self.win
        c = self.colors = Colors.of(win, n.color)
        # the rail: the note's color a shade toward its ink; a strong color (a pale page) keeps
        # the color itself there, as its top bar did
        rail_bg = c.color if c.tinted else _mix(win, c.bg, c.fg, 0.07)
        rc = self.rail_colors = Colors.of(win, rail_bg, solid=True)
        win.configure(bg=c.frame)           # (seen only as the 1 px border: edge 1)
        for w in (self.frame, self.main, self.views, self.home, self.bar, self.row):
            w.configure(bg=c.bg)
        for w in (self.rail, self.rail_top):
            w.configure(bg=rc.bg)
        self.rail_sep.configure(bg=rc.border)
        self.rail_sep_create.configure(bg=rc.border)
        for b in self.rail_buttons:
            b.recolor(rc, strong=(b is self.btn_pin and p.pinned))
        for b in (self.btn_back, self.btn_min, self.btn_close):
            b.recolor(c)
        self.btn_color.set(n.color, c)
        if self.edge == 0:                  # (DWM draws the edge: in the note's, not Windows' active / inactive)
            winapi.set_border_color(self.win, c.frame)
        self.rail_calm.recolor()
        self._draw_row()
        cursor = self.app.cursor_color(c.bg)        # the main theme color's opposite
        self.header_entry.configure(bg=c.bg, fg=c.fg, insertbackground=cursor,
                                    selectbackground=c.select, selectforeground=c.fg,
                                    font=(n.font_family, n.font_size + 3, "bold"))
        self.header_hint.update()           # ("Title" in the new colours and font)
        self.header_sep.configure(bg=c.bg)  # space only under the title, no rule (picked 2026-11-28)
        self.viewer.recolor(c)
        self.body.configure(bg=c.bg, fg=c.fg, insertbackground=cursor,   # (the selection: lit by "selshow",
                            selectbackground=c.bg, selectforeground=c.fg,       # under the text only; Tk's own lit
                            inactiveselectbackground=c.bg, font=(n.font_family, n.font_size))   # whole lines)
        self.body.tag_configure("selshow", background=c.select, foreground=c.fg)
        self.caret.recolor(cursor, c.bg)
        self.caret.follow_soon(jump=True)   # (a new font: a new height)
        self.body_scroll.recolor(c.bg)
        fam, size = n.font_family, n.font_size
        self.body.tag_configure("b", font=(fam, size, "bold"))
        self.body.tag_configure("i", font=(fam, size, "italic"))
        self.body.tag_configure("bi", font=(fam, size, "bold", "italic"))
        self.body.tag_configure("u", underline=True)
        self.body.tag_configure("s", overstrike=True)
        self.body.tag_configure("bullet", lmargin2=tkfont.Font(self.win, font=(fam, size)).measure(BULLET))
        box_font = (BOX_FONT, size + 1)
        self.body.tag_configure("todo", lmargin2=tkfont.Font(self.win, font=box_font).measure(TODO[0])
                                + tkfont.Font(self.win, font=(fam, size)).measure(" "))
        self.body.tag_configure("todo_box", font=box_font, foreground=c.bg)    # (unseen: a smooth box over it)
        self._boxes_soon()                  # (the boxes in the new colours and size)
        self.body.tag_configure("todo_done", overstrike=True, foreground=c.muted)    # done: crossed out, faint
        for icon in (self.todo_undo, self.todo_remove):
            icon.configure(bg=c.bg)
        paint_glyph(self.app, self.todo_undo, GLYPH["undo"], c.muted, mirror=True)
        paint_glyph(self.app, self.todo_remove, GLYPH["remove"], c.muted)
        self._draw_add_bar()
        self._draw_grip()
        for page in (self.list_view, self._settings_view, self._bin_view):
            if page is not None:            # (the others take the colors when they are made)
                page.recolor(c)
        toast_hover = _mix(self.win, c.fg, c.bg, 0.2)
        self.toast.configure(bg=c.bg)
        self.toast_box.configure(bg=c.fg)
        self.toast_text.configure(bg=c.fg, fg=c.bg)
        self.undo_button._bg, self.undo_button._hover = c.fg, toast_hover
        self.undo_button.configure(bg=c.fg, fg=c.bg)
        glyph = self._sticky_glyph if getattr(self, "_sticky", False) else GLYPH["undo_action"]
        paint_glyph(self.app, self.undo_button, glyph, c.bg, box=ICON_BOX)
        if self.toast.place_info():         # (showing: its card in the new colours)
            self._shape_toast()
        if self.period_band.winfo_manager():
            self._draw_period_band()
        self.win.attributes("-alpha", p.alpha)
        self.win.attributes("-topmost", p.pinned)
        self.btn_pin.set_active(p.pinned)       # (icons C: on, it sits on its chip)
        if self.calendar:
            self.calendar.recolor(self.app.calendar_colors(self))
            self.calendar.apply_alpha()
            self.calendar.top.attributes("-topmost", p.pinned)
        self.bump_look()

    def _draw_grip(self):
        g, c = self.grip, self.colors
        g.configure(bg=c.bg)
        g.delete("all")
        size = int(g.cget("width"))
        dot = max(2, size // 6)
        step = dot + 1
        for row in range(3):                 # a small triangle of dots in the corner
            for col in range(3 - row):
                x, y = size - (col + 1) * step, size - (row + 1) * step
                g.create_rectangle(x, y, x + dot, y + dot, fill=c.border, outline="")

    def set_color(self, color):
        self.note.color = color.upper()
        self._touch()
        self.apply_look()

    def set_font(self, family=None, size=None):
        if family:
            self.note.font_family = family
        if size:
            self.note.font_size = max(6, min(72, int(size)))
        self._touch()
        self.apply_look()

    def set_transparency(self, percent):
        """Transparency is one setting for every note (App.set_transparency)."""
        self.app.set_transparency(percent, source=self)

    def _apply_alpha(self):
        self.win.attributes("-alpha", self.pad.alpha)
        if self.list_view.preview is not None:
            self.list_view.preview.top.attributes("-alpha", self.pad.alpha)
        if self.calendar:
            self.calendar.apply_alpha()

    def toggle_pin(self):
        self.pad.pinned = not self.pad.pinned
        self.btn_pin.set_active(self.pad.pinned)     # (icons C: keep on top shows it is on)
        self.app.request_save()
        self.apply_look()

    # ---- styles --------------------------------------------------------------------------
    def set_style(self, style):
        """Change this memo's layout. New memos will use it too, even after a restart."""
        if style not in STYLES:
            return
        self.sync_from_widgets()
        old = self.tab
        self.note.style = style
        self.app.prefs.last_style = style
        if self.tab != old:                         # leaving the picture tabs: show the first text
            self._fill_body(*self.note.tab_text(self.tab))
        self._layout()
        self._touch()

    def _layout(self):
        px = self.app.px
        for w in (self.header_entry, self.header_sep, self.viewer.frame, self.add_bar, self.body,
                  self.period_band):
            w.pack_forget()
        style = self.note.style
        if style == "image" and self.note.images:
            self.add_bar.pack(side="bottom", fill="x", padx=px(8), pady=(px(2), px(6)))
            self._draw_add_bar()
        # packed before the header / picture: when the note is small, they give way, not the text
        self.body.pack(side="bottom", fill="both", expand=True)
        if self.note.end_date:              # above the header / picture
            self.period_band.pack(side="top", fill="x", padx=px(8), pady=(px(4), px(2)))
            self._draw_period_band()
        if style == "header":
            self.header_entry.pack(side="top", fill="x", padx=px(10), pady=(px(2), px(4)))
            self.header_sep.pack(side="top", fill="x", padx=px(10))
        elif style == "image":
            self.viewer.frame.pack(side="top", fill="x", padx=px(8), pady=(px(2), px(4)))
            self.viewer.render(follow=True)
        tk.Misc.tkraise(self.grip)
        self.bump_look()

    def _style_menu(self, x=None, y=None):
        menu = PopupMenu(self.app, self.win, self.colors)
        for style in STYLES:
            menu.add(tr(f"style_{style}"), lambda s=style: self.set_style(s), checked=style == self.note.style)
        if x is None:
            b = self.btn_more
            x, y = b.winfo_rootx() + b.winfo_width(), b.winfo_rooty()
        menu.popup(x, y)

    def _more_menu(self, x=None, y=None) -> PopupMenu:
        """The rail's ⋯: the same menu as a right-click on the top row (U2), then the rail buttons
        a short note has no room for, in the rail's order."""
        if x is None:
            b = self.btn_more
            x, y = b.winfo_rootx() + b.winfo_width(), b.winfo_rooty()
        return self._note_menu(x, y, rail=True)

    def _rail_items(self, menu):
        """The rail buttons a short note has no room for (its ⋯ shows them)."""
        fmt = [b for b in self.rail_hidden() if b in self.format_buttons]   # (the view buttons: _note_menu)
        if fmt:                             # the text's formats: one row of icons
            menu.icon_row([(b.glyph, b._command, b.active, b.tooltip.text.split("\n")[0]) for b in fmt])

    def _text_menu(self, x, y) -> PopupMenu:
        """Right-click in the memo text: cut, copy, paste, select all, bullets and to-do (U2)."""
        b = self.body
        menu = PopupMenu(self.app, self.frame)
        menu.add(tr("menu_cut"), lambda: b.event_generate("<<Cut>>"), icon=GLYPH["cut"], key="Ctrl+X")
        menu.add(tr("menu_copy"), lambda: b.event_generate("<<Copy>>"), icon=GLYPH["copy"], key="Ctrl+C")
        menu.add(tr("menu_paste"), lambda: self._paste() or b.event_generate("<<Paste>>"),
                 icon=GLYPH["paste"], key="Ctrl+V")
        menu.add(tr("menu_select_all"), lambda: b.event_generate("<<SelectAll>>"), icon=GLYPH["select_all"],
                 key="Ctrl+A")
        menu.separator()
        menu.add(tr("tip_bullets").split(" (")[0], self.toggle_bullets, icon=GLYPH["bullets"], key="Ctrl+Shift+L")
        menu.add(tr("tip_todo").split("\n")[0].split(" (")[0], self.toggle_todo, icon=GLYPH["todo"],
                 key="Ctrl+Shift+C")
        menu.popup(x, y)
        return menu

    # ---- images -----------------------------------------------------------------------------
    def add_image(self, image):
        """Store a PIL image as one more picture of this memo and show it. The first
        picture keeps the memo's text; every later one is a new tab with its own text."""
        name = self.app.store.add_image(image)
        self.sync_from_widgets()
        old = self.tab
        self.viewer.index = self.note.add_image(name)
        self.note.style = "image"
        if self.tab != old:
            self._fill_body(*self.note.tab_text(self.tab))
        self._layout()
        self._touch()

    def remove_image(self, index=None):
        """Remove one picture (the shown one by default) and delete its file. Its text
        moves to the tab next to it, so nothing typed is lost."""
        index = self.viewer.index if index is None else index
        if not 0 <= index < len(self.note.images):
            return
        self.sync_from_widgets()
        name = self.note.remove_image(index)
        self.viewer.forget(name)
        self.app.store.remove_image(name)
        if index < self.viewer.index or self.viewer.index >= len(self.note.images):
            self.viewer.index = max(0, self.viewer.index - 1)
        self._fill_body(*self.note.tab_text(self.tab))
        self._layout()
        self._touch()

    def pick_images(self):
        """Add pictures as new tabs (the + tile, the picture button)."""
        self._choose_pictures(self.add_image)

    def _choose_pictures(self, add):
        """Ask for picture files and hand each to ``add`` as a Pillow image."""
        paths = filedialog.askopenfilenames(parent=self.win, title=tr("choose_pictures"),
                                            filetypes=((tr("files_images"), IMAGE_PATTERNS), (tr("files_all"), "*.*")))
        failed = []
        for path in paths:
            try:
                add(_open_image(path))
            except Exception:
                failed.append(os.path.basename(path))
        if failed:
            messagebox.showerror(tr("app_title"), tr("could_not_open") + "\n" + "\n".join(failed), parent=self.win)

    def _image_menu(self, event, index=None):
        menu = PopupMenu(self.app, self.win, self.colors)
        menu.add(tr("menu_add_pictures"), self.pick_images, icon=GLYPH["picture"])
        menu.add(tr("menu_paste_picture"), self._paste, icon=GLYPH["paste"], key="Ctrl+V")
        if index is not None:
            menu.add(tr("menu_open_picture"), lambda: self._open_image_file(index), icon=GLYPH["open_window"])
            menu.separator().add(tr("menu_remove_picture"), lambda: self.remove_image(index), danger=True,
                                 icon=GLYPH["remove"])
        menu.popup(event.x_root, event.y_root)

    def _open_image_file(self, index):
        if 0 <= index < len(self.note.images):
            path = self.app.store.image_path(self.note.images[index])
            if path.exists() and hasattr(os, "startfile"):
                os.startfile(path)

    def _paste(self, _event=None):
        if self.note.style != "image" or self.view != "home":
            return None
        image = _clipboard_image()
        if image is None:
            return None
        self.add_image(image)
        return "break"

    # ---- edits ----------------------------------------------------------------------------------
    def _body_wheel(self, e):
        """Phase 10: a notch scrolls the memo text three lines, gliding (Reduced and Off: at once); a
        notch meanwhile goes on from where the glide was going. The text never bounces."""
        b = self.body
        line = int(b.tk.call("font", "metrics", b.cget("font"), "-linespace"))
        glide = getattr(self, "_wheel_glide", None)
        if glide is None:
            glide = self._wheel_glide = WheelGlide(b, lambda n: b.yview_scroll(n, "pixels"))
        glide.add((-1 if e.delta > 0 else 1) * 3 * line)
        return "break"

    @perf.timed("body_modified")
    def _on_body_modified(self, _event=None):
        if not self.body.edit_modified():
            return
        self.body.edit_modified(False)
        if not getattr(self, "_loading", False):   # typed: a saved dot is due after the next save and a pause
            self._dot_due = True
            job = self._jobs.pop("saved_dot", None)
            if job is not None:
                self.win.after_cancel(job)
        b = self.body
        count = int(b.index("end-1c").split(".")[0])
        row = int(b.index("insert").split(".")[0])
        lo, hi = row - 1, row + 1                   # the lines around the cursor, and those typed into
        t, self._touched = getattr(self, "_touched", None), None
        if t:
            lo, hi = min(lo, t[0] - 1), max(hi, t[1] + 1)
        before, self._line_count = getattr(self, "_line_count", None), count
        if before is None or abs(count - before) > hi - lo:
            self._refresh_bullets()                 # (more lines came or went than those: an undo, say)
            self._refresh_combined()
        else:
            self._refresh_bullets(max(1, lo), min(count, hi))
        self._sync_soon()

    def _sync_soon(self):
        """While typing, the stored memo catches up once the typing pauses: reading a long
        memo back (some 5 ms for 3000 lines) twice at every key made typing heavy. Whatever
        needs it at once (saving, switching memos, the list, closing) calls sync_from_widgets."""
        self.bump_look()                    # (typed: what it shows changed)
        self._later("sync", TYPING_SYNC_MS, self.sync_from_widgets)

    def sync_from_widgets(self):
        job = self._jobs.pop("sync", None)          # caught up now: no need to wait
        if job is not None:
            self.win.after_cancel(job)
        if self._loading:
            return
        (body, inline), header = self._content(), self.header_var.get()
        changed = self.note.set_tab_text(self.tab, body, self._read_marks(len(body)), inline)
        if header != self.note.header:
            self.note.header, changed = header, True
        if changed:
            self._touch()

    # ---- text formats ---------------------------------------------------------------------------
    def _text_event(self, what, *args):
        if what == "inserted":
            self._typed(*args)
        elif what == "deleted":             # the line it joined at is re-tagged (_on_body_modified)
            row = int(str(args[0]).split(".")[0])
            t = getattr(self, "_touched", None)
            self._touched = (min(row, t[0]), max(row, t[1])) if t else (row, row)
        elif what == "moved" and not self._raw:
            self._pending = None
            self._update_format_buttons()

    def _typed(self, start, end):
        """New text gets the format picked for typing, or the one of the text before it."""
        if self._raw or self._loading:
            return
        fmt = self._pending if self._pending is not None else self._formats_before(start, end)
        for kind in MARK_KINDS:
            (self.body.tag_add if kind in fmt else self.body.tag_remove)(kind, start, end)
        first, last = int(str(start).split(".")[0]), int(str(self.body.index(end)).split(".")[0])
        t = getattr(self, "_touched", None)         # (the lines <<Modified>> re-tags: _on_body_modified)
        self._touched = (min(first, t[0]), max(last, t[1])) if t else (first, last)
        self._refresh_combined(first, last)
        self._update_format_buttons()
        self._sync_soon()

    def _formats_before(self, index, after=None):
        b = self.body
        if b.compare(index, ">", "1.0"):
            names = b.tag_names(f"{index} -1c")
        else:                                       # at the very start: take the text that follows
            names = b.tag_names(after or index)
        return {k for k in MARK_KINDS if k in names}

    def _formats_at_cursor(self):
        if self.body.tag_ranges("sel"):
            return {k for k in MARK_KINDS if self._covered(k, "sel.first", "sel.last")}
        if self._pending is not None:
            return set(self._pending)
        return self._formats_before("insert")

    def _covered(self, kind, start, end):
        """Is every character from ``start`` to ``end`` in ``kind``?"""
        b = self.body
        pos, r = b.index(start), b.tag_ranges(kind)
        if not b.compare(pos, "<", end):
            return False
        for s, e in zip(r[0::2], r[1::2]):
            if b.compare(s, "<=", pos) and b.compare(e, ">", pos):
                pos = b.index(e)
                if b.compare(pos, ">=", end):
                    return True
        return False

    def toggle_format(self, kind):
        """Bold / italic / underline / strikethrough: the selection, or what is typed next."""
        b = self.body
        if self.view != "home":
            return "break"
        span = None
        if b.tag_ranges("sel"):
            on = not self._covered(kind, "sel.first", "sel.last")
            (b.tag_add if on else b.tag_remove)(kind, "sel.first", "sel.last")
            self._refresh_combined()
            self.sync_from_widgets()
            span = (b.index("sel.first"), b.index("sel.last"))
        else:
            self._pending = self._formats_at_cursor() ^ {kind}
        self._update_format_buttons()
        self._confirm(dict(zip(MARK_KINDS, self.format_buttons))[kind], *(span or ()))
        b.focus_set()
        return "break"

    def _tag_spans(self, tag, start, end):
        """``tag``'s ranges cut to start..end (a range that begins before start included)."""
        b, out = self.body, []
        prev = b.tag_prevrange(tag, start)
        if prev and b.compare(prev[1], ">", start):
            out.append((start, prev[1]))
        at = start
        while True:
            r = b.tag_nextrange(tag, at, end)
            if not r:
                break
            out.append(r)
            at = r[1]
        return [(s_, e_ if b.compare(e_, "<", end) else end) for s_, e_ in out]

    def _refresh_combined(self, first=None, last=None):
        """Text that is both bold and italic needs its own font: tag "bi". ``first``..``last``:
        only those lines (typing), else the whole text."""
        b = self.body
        start, end = ("1.0", "end") if first is None else (f"{first}.0", f"{last}.end")
        b.tag_remove("bi", start, end)
        if first is None:
            bold, ital = b.tag_ranges("b"), b.tag_ranges("i")
            bold, ital = list(zip(bold[0::2], bold[1::2])), list(zip(ital[0::2], ital[1::2]))
        else:
            bold, ital = self._tag_spans("b", start, end), self._tag_spans("i", start, end)
        for s1, e1 in bold:
            for s2, e2 in ital:
                s = s1 if b.compare(s1, ">", s2) else s2
                e = e1 if b.compare(e1, "<", e2) else e2
                if b.compare(s, "<", e):
                    b.tag_add("bi", s, e)

    def _refresh_bullets(self, first=None, last=None):
        """Bulleted and to-do lines wrap under their text, not under the mark; a to-do's box
        is drawn in the box font, and a done to-do is crossed out in a faint color.
        ``first``..``last``: only those lines (typing), else every line."""
        b = self.body
        start, end, row0 = ("1.0", "end", 1) if first is None else (f"{first}.0", f"{last}.end", first)
        for tag in ("bullet", "todo", "todo_box", "todo_done"):
            b.tag_remove(tag, start, end)
        text = b.get("1.0", "end-1c") if first is None else b.get(start, end)
        for row, line in enumerate(text.split("\n"), start=row0):
            if line.startswith(BULLET):
                b.tag_add("bullet", f"{row}.0", f"{row}.end")
            elif line.startswith((TODO, DONE)):
                b.tag_add("todo", f"{row}.0", f"{row}.end")
                b.tag_add("todo_box", f"{row}.0", f"{row}.1")
                if line.startswith(DONE):
                    b.tag_add("todo_done", f"{row}.2", f"{row}.end")
        self._boxes_soon()                  # (the smooth boxes over them follow)

    def _boxes_soon(self):
        if "boxes" not in self._jobs:
            self._jobs["boxes"] = self.win.after_idle(self._draw_boxes)

    def _draw_boxes(self):
        """Each to-do on show gets a smooth box over its box character, which stays in the text (the
        editing reads it) but in the page's colour. A press on a box goes on to the text at that spot,
        so ticking, its cursor and its hover work as they did."""
        self._jobs.pop("boxes", None)
        b, px, c = self.body, self.app.px, self.colors
        used = 0
        try:
            shown = b.winfo_ismapped()
            first = int(b.index("@0,0").split(".")[0]) if shown else 1
            last = int(b.index(f"@0,{b.winfo_height()}").split(".")[0]) if shown else 0
        except tk.TclError:
            return
        if shown:
            linespace = font_of(b, (BOX_FONT, self.note.font_size + 1)).metrics("linespace")
            ascent = font_of(b, (self.note.font_family, self.note.font_size)).metrics("ascent")
            pad_x, pad_y = int(b.cget("padx")), int(b.cget("pady"))
            size = max(px(9), round(linespace * 0.62))
            accent = readable(b, accent_color(b, self.app.theme_colors().color, c.bg), c.bg, MARK_CONTRAST)
            tick = "#FFFFFF" if contrast(b, accent, "#FFFFFF") >= MARK_CONTRAST else "#202020"
            for row in range(first, last + 1):
                mark = b.get(f"{row}.0", f"{row}.2")
                if mark not in (TODO, DONE):
                    continue
                box, line = b.bbox(f"{row}.0"), b.dlineinfo(f"{row}.0")
                if not box or not line:
                    continue
                x, _y, w, _h = box
                side = min(size, max(px(7), round(w * 0.85)))   # (inside the box character's width: the text
                middle = line[1] + line[4] - round(ascent * 0.38)   # starts right after it), centred on
                top = middle - side // 2                            # the letters' middle, not the baseline
                if used == len(self._box_pool):
                    lbl = tk.Label(b, bd=0, padx=0, pady=0, cursor="hand2")
                    for seq in ("<ButtonPress-1>", "<ButtonRelease-1>", "<Motion>"):
                        lbl.bind(seq, lambda e, s=seq, l=lbl: self._box_forward(e, s, l))
                    self._box_pool.append(lbl)
                lbl = self._box_pool[used]
                used += 1
                done = mark == DONE
                lbl._photo = todo_box_photo(self.app, side, done, c.muted, accent, tick, c.bg)
                lbl.configure(image=lbl._photo, bg=c.bg)
                lbl.place(x=x + max(0, (w - side) // 2) - pad_x, y=top - pad_y)    # (place counts inside
                                                                                    # the text's padding, bbox not)
        for lbl in self._box_pool[used:]:
            lbl.place_forget()

    def _box_forward(self, e, seq, lbl):
        """A press, release or move on a drawn box: the text's own, at the same spot."""
        try:
            x, y = e.x + lbl.winfo_x(), e.y + lbl.winfo_y()
            self.body.event_generate(seq, x=x, y=y, rootx=e.x_root, rooty=e.y_root, state=e.state)
        except tk.TclError:
            pass
        return "break"

    def _line_mark(self, row):
        """The mark a line starts with (BULLET, TODO or DONE), or None."""
        start = self.body.get(f"{row}.0", f"{row}.2")
        return start if start in LINE_MARKS else None

    def _edit(self, change):
        self._raw += 1
        try:
            change()
        finally:
            self._raw -= 1

    def _after_edit(self):
        self._refresh_bullets()
        self._refresh_combined()
        self.sync_from_widgets()
        self._update_format_buttons()
        self.caret.follow_soon()            # (a code edit moves the insert point without a key)

    def _line_rows(self):
        b = self.body
        if not b.tag_ranges("sel"):
            row = int(b.index("insert").split(".")[0])
            return range(row, row + 1)
        first, last = (b.index(i).split(".") for i in ("sel.first", "sel.last"))
        end = int(last[0]) - (last[1] == "0" and int(last[0]) > int(first[0]))
        return range(int(first[0]), end + 1)

    def toggle_bullets(self):
        """Bullets on the cursor's line or the selected lines; off if they all have one."""
        return self._toggle_line_mark(BULLET, (BULLET,))

    def toggle_todo(self):
        """To-do boxes on the cursor's line or the selected lines; off if they all are to-dos."""
        return self._toggle_line_mark(TODO, (TODO, DONE))

    def _confirm(self, button, start=None, end=None):
        """Phase 10 I: a format, bullets or a to-do switched: its rail button pulses once (only when
        the rail shows it: in ⋯ or with the rail hidden, the tint alone tells), and the changed text
        (start..end) is tinted a moment, fading into the selection or the page. Off: neither."""
        if self.app.clock.mode == "off":
            return
        if button in self.rail_shown() and not self.rail_calm.hidden:
            button.pulse()
        if start is None:
            return
        b, c = self.body, self.colors
        b.tag_remove("confirm", "1.0", "end")
        b.tag_add("confirm", start, end)
        b.tag_raise("confirm")
        strong = _mix(b, c.select, c.fg, 0.22)

        def step(k):
            under = c.select if b.tag_ranges("sel") else c.bg
            b.tag_configure("confirm", background=_mix(b, strong, under, k))
        animate(b, "confirm", 2 * FORMAT_CONFIRM_MS, step, lambda: b.tag_remove("confirm", "1.0", "end"), kind="fade")

    def _toggle_line_mark(self, mark, kind):
        b = self.body
        if self.view != "home":
            return "break"
        rows = self._line_rows()
        has = {r: self._line_mark(r) for r in rows}
        on = not all(has[r] in kind for r in rows)

        def change():
            for r in rows:
                if on and has[r] in kind:
                    continue
                if has[r]:                                   # a bullet becomes a to-do and back
                    b.delete(f"{r}.0", f"{r}.2")
                if on:
                    b.insert(f"{r}.0", mark, ())            # () = no tags: plain, whatever is around it
        self._edit(change)
        self._after_edit()
        self._update_format_buttons()
        self._confirm(self.btn_bullets if mark == BULLET else self.btn_todo,
                      f"{min(rows)}.0", f"{max(rows)}.end")
        b.focus_set()
        return "break"

    # ---- to-do lines ------------------------------------------------------------------------
    def _todo_text(self, row):
        """What a to-do line says, without its box."""
        return self.body.get(f"{row}.2", f"{row}.end").strip()

    def set_done(self, row, done):
        """Tick (or untick) the to-do on line ``row``. An empty to-do cannot be ticked."""
        mark = self._line_mark(row)
        if mark not in (TODO, DONE) or (mark == DONE) == done:
            return
        if done and not self._todo_text(row):
            return
        b = self.body
        self._edit(lambda: (b.delete(f"{row}.0", f"{row}.1"), b.insert(f"{row}.0", (DONE if done else TODO)[0], ())))
        self._after_edit()
        self._show_todo_icons(row)
        tour = getattr(self.app, "tour", None)
        if done and tour is not None:       # the welcome memo's to-do starts the tour (backlog 5)
            self.win.after_idle(lambda: tour.ticked(self))
        if done:                            # dark for a moment, then fading to the done gray
            c = self.colors
            b.tag_remove("done_fade", "1.0", "end")
            b.tag_add("done_fade", f"{row}.2", f"{row}.end")
            b.tag_raise("done_fade")
            animate(b, "done_fade", DONE_FADE_MS,
                    lambda k: b.tag_configure("done_fade", foreground=_mix(b, c.fg, c.muted, k)),
                    lambda: b.tag_remove("done_fade", "1.0", "end"), kind="fade")
        else:                               # unticked: from the done gray back to the ink (phase 10 D)
            c = self.colors
            b.tag_remove("done_fade", "1.0", "end")
            b.tag_configure("done_fade", foreground=c.muted)
            b.tag_add("done_fade", f"{row}.2", f"{row}.end")
            b.tag_raise("done_fade")
            animate(b, "done_fade", DONE_FADE_MS,
                    lambda k: b.tag_configure("done_fade", foreground=_mix(b, c.muted, c.fg, k)),
                    lambda: b.tag_remove("done_fade", "1.0", "end"), kind="fade")

    def remove_todo(self, row):
        """Take the to-do line ``row`` out; Undo in the bottom bar puts it back."""
        b = self.body
        if self._line_mark(row) not in (TODO, DONE):
            return
        text = b.get(f"{row}.0", f"{row}.end")
        marks = [[k, s, e] for k, s, e in self._read_marks(10 ** 9)
                 if self._offset(f"{row}.0") <= s < self._offset(f"{row}.end")]
        start = self._offset(f"{row}.0")
        last = b.compare(f"{row}.end", "==", "end-1c")
        first, end = (f"{row}.0 -1c", f"{row}.end") if last and row > 1 else (f"{row}.0", f"{row + 1}.0")
        self._edit(lambda: b.delete(first, end))
        self._hide_todo_icons()
        self._after_edit()
        note, tab = self.note, self.tab

        def put_back():
            if self.note is not note or self.tab != tab:
                return
            at = f"{min(row, int(b.index('end-1c').split('.')[0]) + 1)}.0"
            if b.compare(at, ">", "end-1c"):
                self._edit(lambda: b.insert("end-1c", "\n" + text, ()))
            else:
                self._edit(lambda: b.insert(at, text + "\n", ()))
            base = self._offset(f"{row}.0")
            for kind, s, e in marks:
                b.tag_add(kind, f"1.0+{base + s - start} indices", f"1.0+{base + e - start} indices")
            self._after_edit()
        self.show_undo_action(tr("toast_todo_removed"), put_back)

    def _todo_row_at(self, x, y):
        row = int(self.body.index(f"@{x},{y}").split(".")[0])
        info = self.body.dlineinfo(f"{row}.0")
        last = self.body.bbox(f"{row}.end")
        bottom = (last[1] + last[3]) if last else (info[1] + info[3] if info else 0)
        if info is None or not info[1] <= y < bottom:
            return None
        return row if self._line_mark(row) in (TODO, DONE) else None

    def _on_box(self, row, x):
        box = self.body.bbox(f"{row}.0") if row else None
        return bool(box) and box[0] - 2 <= x <= box[0] + box[2] + 4

    def _todo_click(self, event):
        """A click on a to-do's box ticks or unticks it (and does not move the cursor).
        An empty to-do's box puts the cursor on the line instead, ready to type."""
        row = self._todo_row_at(event.x, event.y)
        if not self._on_box(row, event.x):
            return None
        if self._line_mark(row) == TODO and not self._todo_text(row):
            self.body.mark_set("insert", f"{row}.end")
            self.body.focus_set()
            self._update_format_buttons()
            return "break"
        self.set_done(row, self._line_mark(row) == TODO)
        return "break"

    def _todo_hover(self, event):
        row = self._todo_row_at(event.x, event.y)
        clickable = self._on_box(row, event.x) and (self._line_mark(row) == DONE or bool(self._todo_text(row)))
        cursor = "hand2" if clickable else "xterm"
        if cursor != self._body_cursor:                 # only on a change: setting it again flickers
            self._body_cursor = cursor
            self.body.configure(cursor=cursor)
        if row is None:
            self._hide_todo_icons()
        elif row != self._todo_row:
            self._show_todo_icons(row)

    def _todo_hover_check(self):
        """The mouse left the text: keep the icons only while it is on them."""
        x, y = self.win.winfo_pointerxy()
        under = self.win.winfo_containing(x, y)
        if under not in (self.body, self.todo_undo, self.todo_remove):
            self._hide_todo_icons()

    def _show_todo_icons(self, row):
        """Remove (and, when done, undo) at the right end of the to-do line ``row``."""
        self.bump_look()
        info = self.body.dlineinfo(f"{row}.0")
        if info is None or self._line_mark(row) not in (TODO, DONE):
            self._hide_todo_icons()
            return
        px = self.app.px
        size = px(22)
        y = info[1] + (info[3] - size) // 2
        right = -(px(6) + size)             # from the text's right edge: they follow it (item 15: they
        self.todo_remove.place(relx=1.0, x=right, y=y, width=size, height=size, bordermode="ignore")   # stayed
        if self._line_mark(row) == DONE:                                   # at the old width when the rail hid)
            self.todo_undo.place(relx=1.0, x=right - size, y=y, width=size, height=size, bordermode="ignore")
        else:
            self.todo_undo.place_forget()
        self._todo_row = row

    def _hide_todo_icons(self):
        self.bump_look()
        self.todo_undo.place_forget()
        self.todo_remove.place_forget()
        self._todo_row = None

    def newline(self, _event=None):
        """Enter on a bulleted (or to-do) line starts the next one; on an empty one it ends the list."""
        b = self.body
        row = b.index("insert").split(".")[0]
        line = b.get(f"{row}.0", f"{row}.end")
        mark = self._line_mark(row)
        if b.tag_ranges("sel") or not mark or b.compare("insert", "<", f"{row}.2"):
            return None
        if not line[2:].strip() and b.compare("insert", "==", f"{row}.end"):
            self._edit(lambda: b.delete(f"{row}.0", f"{row}.2"))
        else:
            fmt = self._formats_at_cursor()
            nxt = TODO if mark == DONE else mark                # a new to-do starts not done
            self._edit(lambda: b.insert("insert", "\n" + nxt, ()))
            self._pending = fmt
        b.see("insert")
        self._after_edit()
        return "break"

    def backspace(self, _event=None):
        """Backspace right after a bullet (or a to-do box) takes it away."""
        b = self.body
        if b.tag_ranges("sel"):
            return None
        row, col = b.index("insert").split(".")
        if col != "2" or not self._line_mark(row):
            return None
        self._edit(lambda: b.delete(f"{row}.0", f"{row}.2"))
        self._after_edit()
        return "break"

    def _light_selection(self):
        """The selection lit under the written text only (v1.2.14, the user: Ctrl+A lit whole lines to
        the note's edge): Tk paints a selected line break to the right margin, so its own selection is
        in the page's colour and "selshow" lights the selected characters, line by line, not the breaks."""
        b = self.body
        try:
            b.tag_remove("selshow", "1.0", "end")
            r = [str(i) for i in b.tag_ranges("sel")]
            if r:                           # (all of it lit, then its line breaks not: a few calls, not
                b.tk.call(b._w, "tag", "add", "selshow", *r)        # a few a line, v1.2.14 review)
                breaks = []
                for first, last in zip(r[::2], r[1::2]):
                    for i in b.tk.splitlist(b.tk.call(b._w, "search", "-all", "--", chr(10), first, last)):
                        breaks += [str(i), f"{i} + 1 chars"]
                if breaks:
                    b.tk.call(b._w, "tag", "remove", "selshow", *breaks)
            b.tag_raise("selshow")
        except tk.TclError:
            pass

    def _update_format_buttons(self):
        self.caret.follow_soon()            # (the insert point moved: a key, a click, code)
        was = tuple(b.active for b in self.format_buttons)
        fmt = self._formats_at_cursor()
        for kind, button in zip(MARK_KINDS, self.format_buttons):
            button.set_active(kind in fmt)
        mark = self._line_mark(self.body.index("insert").split(".")[0])
        self.btn_bullets.set_active(mark == BULLET)
        self.btn_todo.set_active(mark in (TODO, DONE))
        if tuple(b.active for b in self.format_buttons) != was:    # (a caret move alone: the same look)
            self.bump_look()

    def _read_marks(self, length):
        """The formats in the text, as [kind, start, end] character offsets."""
        b, out = self.body, []
        for kind in MARK_KINDS:
            r = b.tag_ranges(kind)
            for s, e in zip(r[0::2], r[1::2]):
                start, end = self._offset(s), min(length, self._offset(e))
                if start < end:
                    out.append([kind, start, end])
        return out

    def _offset(self, index):
        """Position in the stored text: a picture in the text counts as one (INLINE)."""
        return int(self.body.tk.call(self.body._w, "count", "-indices", "1.0", index) or 0)

    def _touch(self):
        self.note.modified = datetime.now().isoformat(timespec="seconds")
        self.win.title(memo_title(self.note))
        self.app.request_save()

    # ---- move / resize ------------------------------------------------------------------------------
    def _drag_start(self, event):
        self.rail_calm._end_cover()         # (phase 11: a fading picture would stay where the note was)
        stop_animation(self.win, "wide_shift")      # (Settings' shift glide: the drag has the window now)
        self.date_tip.hide()
        self.app.moving = True              # docked calendars keep their side while things move
        for w in self.app.group_windows(self.pad.id):
            w.stop_glide()
        self._snap_id = self._snap_hold = None
        self._snap_res, self._snap_mode, self._snap_at, self._snap_done = (0.0, 0.0), (None, None), None, False
        self._snap_vel, self._snap_seen_v, self._snap_raw = (0.0, 0.0), (0.0, 0.0), None   # (B8: the spring)
        self._snap_shown = (self.pad.x, self.pad.y)                                 # (B8: _ease_snap)
        self._throw = [(time.perf_counter(), event.x_root, event.y_root)]          # (B8: _release_velocity)
        self._drag = (event.x_root - self.win.winfo_rootx(), event.y_root - self.win.winfo_rooty())
        self._wide_off = None
        if self._wide:                      # Settings' bigger window: it moves as it is (the user: it shrank
            p = self.pad                    # under the pointer); the pad goes along under it, the drag
            self._wide_off = (self.win.winfo_rootx() - p.x, self.win.winfo_rooty() - p.y)     # works on the pad
            self._drag = (event.x_root - p.x, event.y_root - p.y)
        self._pointer = None
        self._drag_from, self._drag_alt = (self.pad.x, self.pad.y), bool(event.state & 0x20000)
        self._drag_ctrl, self._drag_pt, self._grid_key = bool(event.state & 0x4), (event.x_root, event.y_root), None
        # the notes snapped to this one (and to those, and so on) move along, keeping their
        # places around it, like a docked calendar. Alt held, the switch off, or a tile in auto
        # layout: this note alone (App.drag_group).
        ids = self.app.drag_group(self.pad.id, bool(event.state & 0x20000))
        self._group = [(w, w.pad.x - self.pad.x, w.pad.y - self.pad.y)
                       for w in self.app.group_windows(self.pad.id, ids) if w is not self]
        app = self.app
        if app.prefs.auto_layout and not self.pad.free and not self._drag_alt and not self._drag_ctrl:
            i = app._screen_index(_pad_box(self.pad))     # a plain tile drag moves the whole grid (#6A, #23A)
            self._grid_key = key = app.area_keys()[i]
            last = app._grid_last.get(key)
            self._grid_home0 = tuple(last[0].home) if last is not None else (self.pad.x, self.pad.y)
            self._group = [(w, w.pad.x - self.pad.x, w.pad.y - self.pad.y)
                           for w in app._grid_windows(i, shown_only=True) if w is not self]
            self._grid_before = app.layout_of(list(app.windows) + ([CAL] if app._open_calendar() is not None else []))
        # an undocked calendar linked to the group moves along too, as dragging it moves them
        self._cal_along = None
        cal = app._open_calendar()
        if (cal is not None and CAL in ids and not cal.docked and cal.target_box is not None
                and getattr(self, "_grid_key", None) is None and cal.top.winfo_ismapped()):
            app.motion.cancel({CAL})
            b = cal.target_box
            self._cal_along = (cal, b[0] - self.pad.x, b[1] - self.pad.y, b[2] - b[0], b[3] - b[1])
        # docked calendars ride with their notes, in the frame's one window batch (B6): their
        # offsets from where their notes are now
        self._cal_offsets = {}
        for w in [self] + [o for o, _dx, _dy in self._group]:
            w.end_covers()                  # (a slide's picture stays where it was: the user saw it)
            c = w.calendar
            if c is not None and c.docked and getattr(c, "_xy", None) and c.top.winfo_ismapped():
                self._cal_offsets[w] = (c._xy[0] - w.pad.x, c._xy[1] - w.pad.y)
        if self._group or self._cal_along:      # moving together: one theme-color line around them
            self.app.ring_source = self
            self.app.ring.show(self._live_ring_boxes(), self.win, self.pad.alpha)

    def _top_menu(self, event):
        """Right-click on the top row: what the icons, double-clicks and Alt do, in one menu."""
        return self._note_menu(event.x_root, event.y_root)

    def _note_menu(self, x, y, rail=False) -> PopupMenu:
        """The note's one menu (right-click on the top row, and ⋯ with ``rail``: plus the format
        buttons a short note has no room for). v1.2.6 (the user's trim): only what no button on
        screen does; a view button shows here only while the note is too short for it."""
        app = self.app
        menu = PopupMenu(app, self.frame).swatches(self._swatch_colors(), self.note.color, self.set_color)
        if app.can_reopen():
            menu.add(tr("menu_reopen"), lambda: app.reopen_closed(self), icon=GLYPH["undo_action"],
                     key="Ctrl+Shift+T")
        shown = self.rail_shown()
        for b, key, cmd, checked in (
                (self.btn_window, "menu_new_window", lambda: app.new_window(self), None),
                (self.btn_list, "menu_list", self.show_list, None),
                (self.btn_cal, "menu_calendar", self.toggle_calendar, self.calendar is not None),
                (self.btn_pin, "menu_on_top", self.toggle_pin, self.pad.pinned)):
            if b not in shown:              # (folded, or too short for it: the rail has no room)
                menu.add(tr(key), cmd, icon=b.glyph, checked=checked)
        if any(w.pad.pinned for w in app.windows.values() if w is not self):
            menu.add(tr("menu_unpin_all"), app.unpin_all, icon=GLYPH["on_top"])
        menu.separator()
        menu.add(tr("menu_style"), lambda: self._style_menu(x, y), icon=GLYPH["style"])
        if self.view == "home":
            menu.add(tr("menu_trash"), self.trash_current, icon=GLYPH["trash"], key="Ctrl+D")
        menu.separator()
        menu.add(tr("menu_expand" if self.pad.collapsed else "menu_collapse"), self.toggle_collapse,
                 icon=GLYPH["fold_down" if self.pad.collapsed else "fold_up"], key=tr("key_double_click"))
        shown_notes = [w for w in app.windows.values() if w.win.state() == "normal"]
        if any(not w.pad.collapsed for w in shown_notes) and len(shown_notes) > 1:
            menu.add(tr("menu_fold_all"), lambda: app.fold_all(True), icon=GLYPH["fold_up"])
        if any(w.pad.collapsed for w in shown_notes):
            menu.add(tr("menu_unfold_all"), lambda: app.fold_all(False), icon=GLYPH["fold_down"])
        menu.add(tr("menu_tidy"), lambda: self._tidy_menu(x, y), icon=GLYPH["tidy"])
        if len(app.group_of(self.pad.id)) > 1:
            menu.add(tr("menu_detach"), lambda: app.detach(self), icon=GLYPH["cut"])
        if self.pad.collapsed:              # (folded: no rail, so no gear; Settings stays reachable)
            menu.separator()
            menu.add(tr("menu_settings"), self.show_settings, icon=GLYPH["gear"])
        if rail:
            self._rail_items(menu)
        menu.popup(x, y)
        return menu

    def _menu_key(self, text):
        """Shift+F10 / the Menu key: in the memo text, its menu at the caret; else the note's menu
        under the top row. The menu takes the keys (↑ ↓ Enter, Esc)."""
        try:
            if text and self.view == "home":
                b = self.body.bbox("insert") or (0, 0, 0, 0)
                x, y = self.body.winfo_rootx() + b[0], self.body.winfo_rooty() + b[1] + b[3]
                return self._text_menu(x, y)
            r = self.row
            return self._note_menu(r.winfo_rootx() + self.app.px(8), r.winfo_rooty() + r.winfo_height())
        except tk.TclError:
            return None

    def _swatch_colors(self):
        """The 10 colours, then the personal ones (Settings), each once."""
        base = [c.upper() for _n, c in PALETTE]
        out = list(base)
        for c in self.app.prefs.custom_colors:
            if c.upper() not in out:
                out.append(c.upper())
        return out

    def color_menu(self):
        """The colour dot (phase 11): the palette under it; a click sets the memo's colour."""
        d = self.btn_color
        menu = PopupMenu(self.app, self.frame).swatches(self._swatch_colors(), self.note.color, self.set_color)
        menu.alpha(self.pad.transparency, self.app.prefs.transparency_all, self.set_transparency,   # (v1.2.19:
                   lambda on: self.app.set_transparency_all(on, self))                             # under them)
        menu.popup(d.winfo_rootx(), d.winfo_rooty() + d.winfo_height())
        return menu

    def _tidy_menu(self, x, y):
        """"Tidy up notes…": every note on this screen into neat columns, in one of the sizes."""
        app = self.app
        menu = PopupMenu(app, self.frame)
        for key in ("small", "medium", "large"):
            menu.add(tr(f"tidy_{key}"), lambda k=key: app.tidy(self, k), icon=("size", key))
        if app.prefs.note_size:
            menu.add(tr("tidy_default"), lambda: app.tidy(self, "default"), icon=GLYPH["note"])
        menu.add(tr("tidy_keep"), lambda: app.tidy(self, "keep"), icon=GLYPH["tidy"])
        menu.separator()
        size = [self.pad.width, self.pad.height]      # (v1.2.6: here, beside the size it sets; it was in
        menu.add(tr("menu_default_size"), lambda: app.set_note_size(self),      # the note menu)
                 checked=app.prefs.note_size == size, icon=GLYPH["fit"])
        menu.separator()

        def order(o):                       # pick the order, then the size (the menu comes back)
            app.prefs.tidy_order = o
            app.request_save()
            self._tidy_menu(x, y)
        for o in TIDY_ORDERS:
            menu.add(tr(f"tidy_order_{o}"), lambda o=o: order(o), checked=app.prefs.tidy_order == o)
        menu.popup(x, y)

    def _live_ring_boxes(self):
        """Each moving note's box where the drag put it, and its docked calendar's where that
        is now: on whichever side it went (it changes side near the screen's edge)."""
        dropped = getattr(self, "_dropped", None) or {}
        boxes = []
        for w in [self] + [o for o, _dx, _dy in getattr(self, "_group", ())]:
            if not w.win.winfo_exists():
                continue
            x, y = dropped.get(w, (w.pad.x, w.pad.y))
            off = getattr(w, "_wide_off", None) if w._wide else None
            if off is not None:             # Settings' bigger window: the line goes round what is seen
                _bx, _by, ww, wh = w._wide_box
                boxes.append((x + off[0], y + off[1], x + off[0] + ww, y + off[1] + wh))
            else:
                boxes.append((x, y, x + w.pad.width, y + _shown_h(w.pad)))
            cal = w.calendar
            if cal is not None and cal.docked and getattr(cal, "_xy", None) and cal.top.winfo_ismapped():
                off = getattr(self, "_cal_offsets", {}).get(w)
                ox, oy = off or (cal._xy[0] - w.pad.x, cal._xy[1] - w.pad.y)    # placed from the same pad
                cw, ch = cal.top.winfo_width(), cal.top.winfo_height()
                boxes.append((x + ox, y + oy, x + ox + cw, y + oy + ch))
        along = getattr(self, "_cal_along", None)
        if along is not None and along[0].target_box is not None:
            boxes.append(tuple(along[0].target_box))
        return boxes

    def _drag_parts(self, x, y, group):
        """Each piece that moves with the drag, were this note at (x, y): the notes, their
        docked calendars, and an undocked calendar that came along."""
        boxes = []
        for w, ox, oy in [(self, 0, 0)] + list(group):
            if not w.win.winfo_exists():
                continue
            bx, by = x + ox, y + oy
            boxes.append((bx, by, bx + w.pad.width, by + _shown_h(w.pad)))
            cal = w.calendar
            if cal is not None and cal.docked and getattr(cal, "_xy", None) and cal.top.winfo_ismapped():
                cx, cy = bx + cal._xy[0] - w.pad.x, by + cal._xy[1] - w.pad.y
                boxes.append((cx, cy, cx + cal.top.winfo_width(), cy + cal.top.winfo_height()))
        along = getattr(self, "_cal_along", None)
        if along is not None:
            _cal, ox, oy, cw, ch = along
            boxes.append((x + ox, y + oy, x + ox + cw, y + oy + ch))
        return boxes

    def _snapped(self, x, y, group):
        """(x, y) after the magnet (App.snap) for the whole dragged shape; the id it snapped
        to is kept in ``_snap_id`` (the drop links to it)."""
        parts = self._drag_parts(x, y, group)
        shape = geom.union(parts)
        ids = {self.pad.id} | {w.pad.id for w, _dx, _dy in group}
        if getattr(self, "_cal_along", None) is not None:
            ids.add(CAL)
        sx, sy, sid = self.app.snap(shape, ids, parts=parts)
        nx, ny, sid = self.app.hold_snap(self, (x, y), (x + sx - shape[0], y + sy - shape[1]), sid)
        self._snap_id = sid
        return nx, ny

    def _drag_move(self, event):
        """The pointer moved: noted, and applied once at the next display frame (_apply_drag)."""
        if self._drag:
            self._pointer = (event.x_root, event.y_root, event.state)
            now = time.perf_counter()
            throw = getattr(self, "_throw", [])
            throw.append((now, event.x_root, event.y_root))
            while len(throw) > 2 and now - throw[0][0] > THROW_WINDOW_S:
                throw.pop(0)
            self._throw = throw
            self.app.clock.request(self._apply_drag)

    def _flush_gesture(self):
        """Let go before the next frame came: the last pointer is applied now, and its window moves
        are done (the drop reads where they are). A snap still easing in lands there now (B8)."""
        clock = self.app.clock
        for fn in (self._apply_drag, self._apply_resize):
            if clock.take(fn):
                fn()
        if self._drag and getattr(self, "_pointer", None) is not None and any(getattr(self, "_snap_res", ())):
            self._snap_done = True
            self._apply_drag()
        clock.flush_moves()

    def _ease_snap(self, raw, target):
        """B8: where the drag shows the note, the magnet's changes eased. ``target`` is where the
        pointer puts it (``raw``), snapped. On an axis whose snap changes (it engages, lets go,
        or lines up with something else) the note goes on from where it showed, at the speed it
        had, and the rest (shown - target) eases away on a critically damped spring (SNAP_SETTLE_S:
        90 % in 180 ms). It starts from the note's own speed (still across the hand's motion: it
        speeds up gently instead of jumping off, which read as a bump, v1.2.11) and never passes
        the target (its speed toward it is capped so: no overshoot into the neighbour). The
        pointer's own motion is never lagged: a free drag follows it exactly and a held snap holds
        still. While a rest is left it asks for the next frame itself (the pointer may be still);
        let go, the rest goes at once (_snap_done)."""
        now = time.perf_counter()
        prev = self._snap_shown
        if self._snap_done:
            self._snap_res, self._snap_vel = (0.0, 0.0), (0.0, 0.0)
        else:
            at = self._snap_at
            dt = max(0.001, (now - at) if at is not None else self.app.clock._period())
            w = SNAP_SPRING_W
            e = math.exp(-w * dt)
            prev_raw = self._snap_raw or raw
            res, vel, modes = [], [], []
            for i in (0, 1):
                mode = target[i] if target[i] != raw[i] else None      # (snapped on this axis, to there)
                r, v = self._snap_res[i], self._snap_vel[i]
                if mode != self._snap_mode[i] and prev is not None:
                    r = float(prev[i] - target[i])          # (on from where it showed ...)
                    goal_v = 0.0 if mode is not None else (raw[i] - prev_raw[i]) / dt
                    v = self._snap_seen_v[i] - goal_v       # (... at the speed it had)
                    v = max(v, -w * r) if r > 0 else min(v, -w * r) if r < 0 else 0.0   # (never past it)
                r, v = (r + (v + w * r) * dt) * e, (v - w * (v + w * r) * dt) * e
                if abs(r) < 1.0 and abs(v) < 40.0:     # (the last pixel: not frames of hovering)
                    r = v = 0.0
                res.append(r)
                vel.append(v)
                modes.append(mode)
            self._snap_res, self._snap_vel, self._snap_mode = tuple(res), tuple(vel), tuple(modes)
            dt_seen = dt
        shown = (target[0] + round(self._snap_res[0]), target[1] + round(self._snap_res[1]))
        if prev is not None and not self._snap_done:
            self._snap_seen_v = tuple((shown[i] - prev[i]) / dt_seen for i in (0, 1))
        self._snap_at, self._snap_raw, self._snap_shown = now, raw, shown
        if any(self._snap_res):
            self.app.clock.request(self._apply_drag)
        return shown

    def _release_velocity(self, samples=None):
        """The pointer's speed at the release (px/s): over its last THROW_WINDOW_S; none when that
        is shorter than THROW_MIN_S (a still hand, or a click)."""
        if samples is None:                 # (now, where it last was: a hand held still is no throw)
            samples = list(getattr(self, "_throw", []))
            if samples:
                samples.append((time.perf_counter(),) + tuple(samples[-1][1:]))
        samples = list(samples)
        if len(samples) < 2:
            return 0.0, 0.0
        t1, x1, y1 = samples[-1]
        first = next((s for s in samples if t1 - s[0] <= THROW_WINDOW_S + 1e-9), samples[0])
        t0, x0, y0 = first
        span = t1 - t0
        if span < THROW_MIN_S:
            return 0.0, 0.0
        return (x1 - x0) / span, (y1 - y0) / span

    @perf.timed("drag_move")
    def _apply_drag(self):
        """Once a frame: the dragged note (and those moving with it) where the last pointer puts
        it, snapped; all of them in the frame's one window batch."""
        if not self._drag or getattr(self, "_pointer", None) is None:
            return
        px_, py_, state = self._pointer
        dx, dy = self._drag
        x, y = px_ - dx, py_ - dy
        group = getattr(self, "_group", [])
        self._snap_id = None
        self._drag_pt = (px_, py_)
        raw = (x, y)
        off = getattr(self, "_wide_off", None) if self._wide else None   # (Settings' bigger window: no snap
        if off is None and not state & 0x20000 and getattr(self, "_grid_key", None) is None:   # to a box not seen)
            x, y = self._snapped(x, y, group)     # (Alt held: move freely)
        if off is None and getattr(self, "_snap_res", None) is not None:
            x, y = self._ease_snap(raw, (x, y))   # (a snap eases in and out: B8)
        clock = self.app.clock
        clock.move(self.win, x + (off[0] if off else 0), y + (off[1] if off else 0))
        self._dropped = {self: (x, y)}              # where the drag put each (winfo_rootx can lag behind)
        for w, ox, oy in group:
            if w.win.winfo_exists():
                clock.move(w.win, x + ox, y + oy)
                self._dropped[w] = (x + ox, y + oy)
        for w, (ox, oy) in getattr(self, "_cal_offsets", {}).items():
            if w in self._dropped and w.calendar is not None and w.calendar.docked:
                wx, wy = self._dropped[w]
                w.calendar.ride(wx + ox, wy + oy)   # (in this batch: <Configure> then finds it there)
        along = getattr(self, "_cal_along", None)
        if along is not None:
            cal, ox, oy, cw, ch = along
            cal.nw.pad.calendar_pos = [x + ox, y + oy]    # (place() puts an undocked one there)
            cal.move_to((x + ox, y + oy, x + ox + cw, y + oy + ch))
        if group or along is not None:
            self.app.ring.move(self._live_ring_boxes())

    def _place(self, nw, x, y, w=None, h=None):
        """Tell Windows only what changed (each change redraws that note), in the frame's one batch."""
        nw._end_wide()                      # (Settings' bigger window: the pad's box again)
        box = (x, y, w, h)
        if self._geometries.get(nw) != box:
            self._geometries[nw] = box
            self.app.clock.move(nw.win, x, y, w, h)

    def _resize_start(self, event):
        wide = self._wide
        self._end_wide()
        w, h = (self.pad.width, self.pad.height) if wide else (self.win.winfo_width(), self.win.winfo_height())
        self._resize = (event.x_root, event.y_root, w, h)
        self._pointer = None
        self._resize_area = self.app.area_of(_pad_box(self.pad))
        self._geometries = {}
        self.app.moving = True
        for w in self.app.group_windows(self.pad.id):
            w.stop_glide()
        # snapped notes keep the layout: the same row takes the new height, the same column
        # the new width, and the notes beyond are pushed along (no gaps, no overlaps).
        # Alt held (or the menu switch off, or a tile in auto layout): this note alone.
        ids = self.app.drag_group(self.pad.id, bool(event.state & 0x20000))
        self._resize_box = _pad_box(self.pad)
        self._resize_group = [(w, _pad_box(w.pad)) for w in self.app.group_windows(self.pad.id, ids)
                              if w is not self]
        calm = self.rail_calm                           # (its rail mid-slide, or laid out anew just now)
        sliding = calm._cover is not None or time.monotonic() - getattr(calm, "laid_at", 0.0) < 0.3
        for w in [self] + [w for w, _b in self._resize_group]:
            w.end_covers()
        # the boxes at the start: what Undo goes back to, and what the one plan at the release is made from
        self._resize_before = self.app.layout_of([i for i, w in self.app.windows.items() if not w._closing])
        self._resize_shapes = self.app.space()
        self._now = {}                      # id -> the box the drag has put it at (the pads follow later)
        self._live = {}                     # notes the drag moves along live (pushed in line): window -> box at start
        cal = self.calendar
        self._resize_solo = (not self._resize_group and not self.app.prefs.auto_layout
                             and not (cal is not None and cal.docked))
        if self._resize_solo:
            self.app.outlines()             # (its window is made now, at the press: not inside a frame)
        if self._resize_group:              # the same line as when they move together
            self.app.ring.show([self._resize_box] + [b for _w, b in self._resize_group], self.win, self.pad.alpha)
            self.freeze()                   # (smooth: see freeze; the text wraps when let go)
            a0, b0, a1, b1 = self._resize_box
            for o, (l, t, r, b) in self._resize_group:  # those in its row or column will change size: their
                if min(r, a1) - max(l, a0) > 0 or min(b, b1) - max(t, b0) > 0:     # pictures go in now, at
                    o.freeze()              # the press, where nothing moves yet (not at the first frame)
        elif not self.pad.collapsed and not sliding:    # (a picture taken as the rail's slide ended showed
                                            # its strip unpainted, the old text twice: then it resizes live)
            self.freeze()                   # alone too: Tk laid the note's ~70 widgets out again at every step,
                                            # a frame's time on its own (measured, v1.2.8: ~28 ms a step); its
                                            # picture stands in, and it is laid out once, at the release
            # (v1.2.11: no window made as big as the screen any more: Windows 11 draws a window's shadow
            # round its real size, a faint larger copy of the note while resizing; clip_to keeps it near)

    def _resize_move(self, event):
        """The pointer moved: noted, and applied once at the next display frame (_apply_resize)."""
        if self._resize:
            self._pointer = (event.x_root, event.y_root, event.state)
            self.app.clock.request(self._apply_resize)

    @perf.timed("resize_move")
    def _apply_resize(self):
        """Once a frame: the note as big as the last pointer makes it; the notes resized or pushed
        along (a group), or the live plan (one note), in the frame's one window batch."""
        if self._resize and getattr(self, "_pointer", None) is not None:
            x0, y0, w0, h0 = self._resize
            px = self.app.px
            w = max(px(MIN_W), w0 + self._pointer[0] - x0)
            h = max(px(MIN_H), h0 + self._pointer[1] - y0)
            dw, dh = w - w0, h - h0
            a0, b0, a1, b1 = self._resize_box
            slack = px(2)
            group = getattr(self, "_resize_group", ())
            if group and (dw > 0 or dh > 0):    # the group may not grow bigger than the screen
                left, top, right, bottom = self._resize_area        # (let go, it slides back in)
                boxes = [self._resize_box] + [bx for _o, bx in group]
                room_w = (right - left) - (max(bx[2] for bx in boxes) - min(bx[0] for bx in boxes))
                room_h = (bottom - top) - (max(bx[3] for bx in boxes) - min(bx[1] for bx in boxes))
                dw, dh = min(dw, max(0, room_w)), min(dh, max(0, room_h))
                w, h = w0 + dw, h0 + dh
            if getattr(self, "_resize_solo", False):
                w, h = self._follow_live(a0, b0, w, h)
            batch = ClipBatch()                 # (the frozen notes' windows sized together, painted once)
            if self._cover is not None:         # (frozen: its picture laid out for the size, the window
                self.clip_to(a0, b0, w, h, batch)   # that size and painted at once: no white strip)
            else:
                self._place(self, a0, b0, w, h)
            boxes = [(a0, b0, a0 + w, b0 + h)]
            self._now[self.pad.id] = boxes[0]
            for o, (l, t, r, b) in group:
                if not o.win.winfo_exists():
                    continue
                x, y, ow, oh = l, t, r - l, b - t
                if min(r, a1) - max(l, a0) > 0:         # same column: the same width
                    ow += dw
                elif l >= a1 - slack:                   # right of it: pushed along
                    x += dw
                if min(b, b1) - max(t, b0) > 0:         # same row: the same height
                    if not o.pad.collapsed:
                        oh += dh
                elif t >= b1 - slack:                   # under it: pushed along
                    y += dh
                ow = max(px(MIN_W), ow)
                if o.pad.collapsed:
                    o.pad.width = ow
                else:
                    oh = max(px(MIN_H), oh)
                if (ow, oh) != (r - l, b - t) or o._cover is not None:
                    o.freeze()                  # its size changes: a picture is redrawn, not its widgets
                if o._cover is not None:
                    o.clip_to(x, y, ow, oh, batch)  # (its picture: no layout of its widgets each frame, B3)
                else:
                    self._place(o, x, y, ow, oh)
                boxes.append((x, y, x + ow, y + (_shown_h(o.pad) if o.pad.collapsed else oh)))
                self._now[o.pad.id] = (x, y, x + ow, y + oh)
            batch.run()                         # (sized together, then one paint)
            if group:
                self.app.ring.move(boxes)
                self.app.space_changed()        # (a folded one's width is set on its pad)

    def _finish_resize(self, members):
        """The release of a resize: the new size is the notes' own (no grow-back), and everything
        runs as one grow in drag mode against the boxes at the start (Undo: back to those)."""
        app = self.app
        if getattr(app, "_outlines", None) is not None:
            app._outlines.hide()
        start, changes = self._resize_before, {}
        for pid, b in self._now.items():    # the pads take where the drag put each (Configure may lag behind)
            nw = app.windows.get(pid)
            if nw is not None:
                p = nw.pad
                p.x, p.y, p.width = b[0], b[1], b[2] - b[0]
                if not p.collapsed:
                    p.height = b[3] - b[1]
                p.target = None
        app.space_changed()
        for w in members:
            b = _pad_box(w.pad)
            s0 = start.get(w.pad.id)
            if s0 is not None and (s0[2] - s0[0], s0[3] - s0[1]) != (b[2] - b[0], b[3] - b[1]):
                w.pad.own_size = None
            changes[w.pad.id] = b
        if len(members) > 1:
            label = "resized_together" if app.prefs.resize_hint_seen else "resized_alt_hint"
            app.prefs.resize_hint_seen = True
        else:
            label = "resized"
        app.grow(changes, "drag", label, shapes=self._resize_shapes, before=start, offer=len(members) > 1)

    def _follow_live(self, a0, b0, w, h):
        """A single note's resize, live (P2, P3): the plan for this size, from the boxes at the
        start. The notes pushed in line follow at once; what the plan would relocate or squeeze
        shows as an outline until the release. Returns the size the edge allows."""
        app = self.app
        shapes = self._resize_shapes
        plan = app.plan_resize({self.pad.id: (a0, b0, a0 + w, b0 + h)}, shapes)
        allowed = plan.allowed.get(self.pad.id)
        if allowed is not None:
            w, h = allowed[2] - a0, allowed[3] - b0
        by_id = {s.id: s for s in shapes}
        outlines, still = [], set()
        for sid, nb in plan.boxes.items():
            s, nw = by_id.get(sid), self.app.windows.get(sid)
            if sid == self.pad.id or s is None:
                continue
            same_size = (nb[2] - nb[0], nb[3] - nb[1]) == (s.box[2] - s.box[0], s.box[3] - s.box[1])
            if (nw is not None and s.kind == "note" and same_size and sid not in plan.relocated
                    and nw.win.winfo_exists()):
                self._live[nw] = s.box
                still.add(nw)
                self._now[sid] = nb
                self._place(nw, nb[0], nb[1])
            elif nb != s.box:
                outlines.append(nb)
        for nw, start in list(self._live.items()):          # no longer pushed: back to where it was
            if nw not in still:
                del self._live[nw]
                self._now.pop(nw.pad.id, None)
                if nw.win.winfo_exists():
                    self._place(nw, start[0], start[1])
        if outlines:
            app.outlines().show(outlines)
        else:
            app.outlines().hide()
        app.space_changed()
        return w, h

    def _drag_end(self, _event=None):
        if winapi.painting():               # (let go while a frame paints (paint_now handles window events):
            self.win.after(0, lambda: self._drag_end(_event))   # after that frame, not in the middle of it)
            return
        self._flush_gesture()               # (the last pointer, if its frame had not come yet)
        wide_off = getattr(self, "_wide_off", None) if self._drag else None
        self._wide_off = None
        dropped = getattr(self, "_dropped", None) if self._drag else None   # (off the screen: back in)
        if dropped:                         # the pads take where the drag put them now: the windows'
            for w, (x, y) in dropped.items():   # <Configure> may come later, and the links made at the
                if w.win.winfo_exists() and not w.rolling and not self.app.motion.drives(w.pad.id):
                    w.pad.x, w.pad.y = x, y     # drop (and the check that prunes them) read the pads
            self.app.space_changed()
        along, self._cal_along = getattr(self, "_cal_along", None), None
        if along is not None:               # the calendar that came along keeps its new spot
            cal = along[0]
            if cal.target_box is not None and cal.nw is not None:
                cal.nw.pad.calendar_pos = list(cal.target_box[:2])
                cal.place()                     # (back inside its screen, if it went past the edge)
                self.app.space_changed()
        if self._group or along is not None:
            self.app.ring.hide()
        resized = getattr(self, "_resize_group", None) if self._resize else None
        if resized:                         # a group resize: off the screen now? back in, like a drag
            members = [self] + [w for w, _b in resized if w.win.winfo_exists()]
            for w in members:
                w.thaw()
            self.app.ring.hide()
            self.win.update_idletasks()
            dropped = {w: (w.pad.x, w.pad.y) for w in members}
            before = self._resize_before
        if self._resize and not resized:    # one note resized past the screen's edge: back in
            if self._cover is not None:     # (a page resized as a picture: its widgets back, at the new size)
                self.thaw()
            self.win.update_idletasks()
            dropped = {self: (self.pad.x, self.pad.y)}
        tiles = self.app.prefs.auto_layout and (self._drag or self._resize) and not resized
        if tiles and self._resize and not self.pad.collapsed:   # resized: the tiles take its size
            self.app.prefs.auto_cell = [self.pad.width, self.pad.height]
        if self._drag and not self._resize and getattr(self, "_dropped", None) and not tiles:
            places = {w: xy for w, xy in self._dropped.items() if w.win.winfo_exists()}
            # let go over a calendar (not their own): beside it, like snapped there (3B)
            if self.app.off_calendars(places):
                dropped = None              # they glide there, on the screen already
        was_drag = bool(self._drag)
        note_resized = bool(self._resize) and not resized and not tiles
        moved_ids = [self.pad.id] + [w.pad.id for w, _dx, _dy in self._group]     # the dragged shape
        if was_drag and getattr(self, "_drag_from", None) != (self.pad.x, self.pad.y):
            for i in moved_ids:             # the user moved them: P4 no longer gives their room back
                if i in self.app.windows:
                    self.app.windows[i].user_moved(moved=True)
        elif self._resize:
            for w in [self] + [w for w, _b in (resized or ())]:
                w.user_moved(moved=False)
        plain_members = None                # a resize (single or group) with no docked calendar: one grow
        if self._resize and not tiles:
            plain_members = [self] + [w for w, _b in (resized or ()) if w.win.winfo_exists()]
            if any(w.calendar is not None and w.calendar.docked for w in plain_members):
                plain_members = None
        snapped_to, self._snap_id = getattr(self, "_snap_id", None), None
        push = None                         # a group let go: what it overlaps slides out, as soon as it lands (B5)
        if was_drag and (self._group or along is not None) and not tiles:
            ids = set(moved_ids)
            push = lambda: self.app.push_clear(ids)     # noqa: E731
        self._drag = self._resize = None
        self._group, self._dropped, self._resize_group = [], None, []
        self.app.ring_source = None
        self.app.moving = False
        for w in self.app.windows.values():     # now they may pick the side clear of other notes
            if w.calendar is not None and w.calendar.docked and not self.app.motion.drives(w.pad.id):
                w.calendar.place()
        if note_resized and self.calendar is not None and self.calendar.docked:
            self.calendar.settle_view()     # a resized note: its calendar matches it, the view by the stretch rule
        if tiles:                           # auto layout: into the tiles (a drag: swap places)
            if was_drag:
                self._tile_drop(dropped)
            else:
                self.pad.own_size = None
                self.app.arrange()
        elif plain_members:                 # P1-P3: pushes and the edge, from the boxes at the start
            self._finish_resize(plain_members)
        elif dropped:                       # notes of the group left off the screen glide back in
            places = {w: xy for w, xy in dropped.items() if w.win.winfo_exists()}
            if was_drag:                    # a user drag unstacks it (P5)
                for w in places:
                    w.pad.stacked = False
            ids = {w.pad.id for w in places} | ({CAL} if along is not None else set())   # (it came along)
            throw = self._release_velocity() if was_drag and wide_off is None else None
            self.app.settle_drop(ids, places=places, anchor=self, velocity=throw if throw and any(throw) else None)
        if resized and not plain_members and self.app.layout_of([w.pad.id for w in members]) != before:  # Undo (after any bring_back, an apply); the first time also how to avoid it
            prefs = self.app.prefs
            label = "resized_together" if prefs.resize_hint_seen else "resized_alt_hint"
            prefs.resize_hint_seen = True
            self.app.offer_undo(before, label, self)
        if was_drag and snapped_to is not None and not tiles:   # M2: a snapped drop links to what it snapped to
            self.win.update_idletasks()     # (the pads take where the windows are)
            self.app.space_changed()
            if self.app.link_drop(moved_ids, snapped_to):
                self.show_tip("link")       # the first link ever: how to move one alone (U1)
        self.app.settle_links()             # (links that no longer touch break: Alt, a drag to somewhere else)
        self.app.request_save()
        if push is not None:
            self.app.motion.when_still(push)
        if wide_off is not None:
            self._settle_wide(wide_off)

    # ---- group resize: a picture stands in for the widgets ---------------------------
    def freeze(self):
        """Resized along with a group, a note would redraw its ~30 widgets at every step of
        the mouse (some 25 ms each; six notes made the resize lag). Instead a picture of it
        stands in, drawn at the new size: the rail down the left (its buttons at the top, ⋯ at the
        bottom), the date row's day at the left and × at the right, the text where it was, the grip
        in the corner. thaw() brings the widgets back (the text wraps to the new size then)."""
        if self._cover is not None or not self.win.winfo_ismapped():
            return
        shot = self.app.shots.shot(self)        # (taken ahead for linked notes: no wait at the first frame)
        if shot is None:
            return
        w, h = shot.size
        e = self.edge
        img = shot.crop((e, e, w - e, h - e))
        fw, fh = img.size
        fx, fy = self.frame.winfo_rootx(), self.frame.winfo_rooty()

        def box(wd):
            x, y = wd.winfo_rootx() - fx, wd.winfo_rooty() - fy
            return x, y, x + wd.winfo_width(), y + wd.winfo_height()
        rail = self.rail.winfo_width() if self.rail.winfo_ismapped() else 0
        row = box(self.bar)[3]
        close = (box(self.btn_color)[0] if self.btn_color.winfo_ismapped()   # (the dot, - and x: the right-hand
                 else box(self.btn_min)[0] if self.btn_min.winfo_ismapped()  # piece)
                 else box(self.btn_close)[0] if self.btn_close.winfo_ismapped() else fw)
        more = box(self.btn_more)[1] if rail else fh
        grip = box(self.grip) if self.grip.winfo_ismapped() else (fw, fh, fw, fh)
        page_rgb = tuple(v // 257 for v in self.win.winfo_rgb(self.colors.bg))
        if e == 0:                          # (the shot's corners: black on the screen outside DWM's rounding)
            r = self.app.px(8) + 1
            rail_img = fill_corners(img.copy(), r, tuple(v // 257 for v in self.win.winfo_rgb(self.rail.cget("bg"))))
            img = fill_corners(img.copy(), r, page_rgb)
        else:
            rail_img = img
        if grip[2] > grip[0]:               # (the grip has a piece of its own: not in the text's, where it
            img = img.copy()                # stayed mid-note as the note grew)
            grip_pic = img.crop(grip)
            ImageDraw.Draw(img).rectangle((grip[0], grip[1], grip[2] - 1, grip[3] - 1), fill=page_rgb)
        else:
            grip_pic = None
        cover = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg)
        bars = []
        if rail:
            bars.append((cover.create_rectangle(0, 0, 0, 0, width=0, fill=self.rail.cget("bg"), tags=("rail",)),
                         lambda W, H: (0, 0, rail, H)))
        photos, pieces = [], []

        def piece(crop, where, tag=(), src=None):
            if crop[2] - crop[0] > 0 and crop[3] - crop[1] > 0:
                pic = src if src is not None and crop is grip else (src or img).crop(crop)
                photos.append(ImageTk.PhotoImage(pic, master=cover))
                pieces.append((cover.create_image(0, 0, anchor="nw", image=photos[-1], tags=tag), where))
        piece((rail, row, fw, fh), lambda W, H: (rail, row))                        # the text
        piece((rail, 0, close, row), lambda W, H: (rail, 0))                        # the date
        piece((close, 0, fw, row), lambda W, H: (W - (fw - close), 0), ("close",))  # ×
        piece((0, 0, rail, more), lambda W, H: (0, 0), src=rail_img)                # the rail's buttons
        piece((0, more, rail, fh), lambda W, H: (0, H - (fh - more)), src=rail_img)  # ... and its ⋯
        if grip_pic is not None:                                                     # the resize grip
            piece(grip, lambda W, H: (W - (fw - grip[0]), H - (fh - grip[1])), src=grip_pic)

        def lay(W, H):
            for item, where in bars + pieces:
                cover.coords(item, *where(W, H))
        cover.bind("<Configure>", lambda e: lay(e.width, e.height))
        lay(fw, fh)
        cover.lay = lay
        self._cover, self._cover_photos = cover, photos
        cover.place(x=e, y=e, relwidth=1, relheight=1, width=-2 * e, height=-2 * e)
        self.frame.pack_forget()

    def _cover_alive(self):
        try:
            return self._cover is not None and bool(self._cover.winfo_exists())
        except tk.TclError:
            return False

    def clip_to(self, x, y, w, h, batch=None):
        """Frozen in a resize (B3): the note at the box (x, y, w, h) as its picture (its widgets are
        not laid out at every frame: a group of 16 ran at 36 fps). The picture's pieces are laid out
        for the new size first, then the window is made that size and painted at once (a window
        just made bigger shows white or black until painted), so one paint shows it right. The
        window is exactly the note: no bigger window shown through a region (Windows 11 draws its
        shadow under the whole window, and it showed through as faint boxes beside the notes,
        v1.2.11), and so no region at all: DWM rounds its corners, smooth (v1.2.12). ``batch``: a
        ClipBatch for the frame: every note's window sized in one DeferWindowPos, then all painted
        in one pass (each note sized and painted on its own, twice, took 12 ms a frame for three).
        The pad says the box shown (a docked calendar follows it). thaw() lays the widgets out."""
        self._end_wide()
        cover = self._cover
        if cover is not None and not self._cover_alive():     # (its picture gone under it: the widgets back, the
            self.thaw()                                 # window its box; a resize step that failed here
            cover = None                                # left a big window behind, v1.2.11)
        if cover is None:
            self.app.clock.move(self.win, x, y, w, h)
            return
        own = batch is None
        if own:
            batch = ClipBatch()
        real = getattr(self, "_clip_real", None) or (self.win.winfo_width(), self.win.winfo_height())
        if self._clip is None:                  # the cover stays as big as the window: its pieces are
            cover.unbind("<Configure>")         # laid out here, for the size shown, not on <Configure>
        if self._clip is None or tuple(self._clip[2:]) != (w, h):
            e = self.edge
            cover.lay(w - 2 * e, h - 2 * e)     # (first: the one paint below shows them where they go)
            self._sized_late = True             # (laid out for its size when thawed)
        if (w, h) != tuple(real):
            self.app.clock._moves.pop(id(self.win), None)   # (a move still due this frame: this one wins)
            batch.size(self, x, y, w, h)
        else:
            self.app.clock.move(self.win, x, y)
        self._clip_real = (w, h)
        self._clip = (x, y, w, h)
        p = self.pad
        p.x, p.y, p.width = x, y, w
        if not p.collapsed:
            p.height = h
        self.app.space_changed()
        if self.calendar is not None and self.calendar.docked:
            self.calendar.place()
        if own:
            batch.run()

    def thaw(self):
        if self._cover is None:
            return
        clip, self._clip, self._clip_real = self._clip, None, None
        if clip is not None:                    # the window that box again, then no region (the
            x, y, w, h = clip                   # region last: it never shows the big window)
            self._size_now(x, y, w, h)
            winapi.clip_height(self.win)
        self._pack_frame()
        cover, self._cover, self._cover_photos = self._cover, None, None
        try:
            cover.destroy()
        except tk.TclError:
            pass
        if getattr(self, "_sized_late", False):     # resized while frozen: laid out for its size now
            self._sized_late = False
            self._sized(self.pad.width)

    # ---- folding up to the top bar --------------------------------------------------
    def collapsed_height(self):
        """A folded note is its date row: DATE_ROW_H, its edge included (= PILE_STEP)."""
        return self.app.px(DATE_ROW_H)

    def _apply_collapsed(self, shoot=False, geometry=True):
        """Show the folded / unfolded state (pad.collapsed) without moving other notes. ``shoot``:
        a fold of a note that shows (not one built folded) first takes its picture, as it is
        painted, for the unfold to roll. ``geometry`` False: the window keeps its height (it is
        rolling there: the roll's end calls this again)."""
        self.caret.follow_soon(jump=True)   # (folded: hidden; unfolded: back)
        p = self.pad
        if p.collapsed and shoot:
            try:
                painted = (self.win.winfo_ismapped() and self.win.state() == "normal" and self._cover is None
                           and getattr(self, "_rolling_cover", None) is None
                           and self.win.winfo_height() == p.height)
            except tk.TclError:
                painted = False
            if painted:
                self.app.shots.fresh(self)
        if p.collapsed:
            self.hide_undo()
            self.list_view.hide_preview()
            self.views.pack_forget()
            self.grip.place_forget()
            p.shown_height = self.collapsed_height()
            if geometry:
                self.win.geometry(f"{p.width}x{p.shown_height}")
        else:
            self.views.pack(fill="both", expand=True)
            self._place_grip()
            tk.Misc.tkraise(self.grip)
            if geometry:
                self.win.geometry(f"{p.width}x{p.height}")
        self.app.space_changed()            # folded: as tall as its date row
        self._arrange_chrome(p.width)
        if self.calendar and geometry:          # (rolling: placed when the roll ends, not over it)
            self.calendar.place()

    def toggle_collapse(self, instant=False):
        """Fold the note up to its top bar, or unfold it. The notes stacked under it (snapped)
        move up to close the gap, and back down when it unfolds. ``instant``: they jump
        (folding many at once). The first fold ever: the strip says how to unfold (U1)."""
        p = self.pad
        if self._closing or self.win.state() != "normal":
            return
        self.end_covers()                   # (a page's or the rail's picture over it: not over the folded strip)
        self._end_wide()
        if self.app.prefs.auto_layout and not p.free:    # the tiles close up / make room
            self._fold_tip_for(not p.collapsed)
            p.collapsed = not p.collapsed
            self._apply_collapsed(shoot=True)
            self.app.request_save()
            self.app.arrange_soon()
            return
        self.user_moved(moved=False)
        if self.rolling:
            return
        self._fold_tip_for(not p.collapsed)
        if instant or not self.win.winfo_ismapped() or self.app.clock.mode != "full":   # (B9: no roll)
            self.app.set_folded([self], not p.collapsed)     # one plan: closes up linked / pushes (no Undo)
            self.app.request_save()
        elif not p.collapsed:
            self._fold_rolling()
        else:
            self._unfold_rolling()

    def _fold_tip_for(self, folding):
        """The first fold ever: the strip says how to unfold, for TIP_MS (U1). Unfolding ends it."""
        if not folding:
            self._end_fold_tip()
        elif self.app.tip_once("fold"):
            self._fold_tip, self._fold_fit = True, None
            self._later("fold_tip", TIP_MS, self._end_fold_tip)

    def _end_fold_tip(self):
        """The fold tip goes: the strip shows what the memo says again."""
        job = self._jobs.pop("fold_tip", None)
        if job is not None:
            self.win.after_cancel(job)
        if getattr(self, "_fold_tip", False):
            self._fold_tip, self._fold_fit = False, None
            self._draw_row()

    def _fold_rolling(self):
        """Fold up: the note rolls up to its top bar (ROLL_MS) while the plan runs (the notes
        under it close up at the same time: one motion, B5). A note the plan moves itself just
        folds."""
        p, win = self.pad, self.win
        bar = self.collapsed_height()
        full = p.height
        self.rolling = True
        self._roll_cover(self._shot())
        stop_animation(win, "roll")
        self.app.set_folded([self], True, rolling=True)

        def done():
            self._drop_roll_cover(bar)
            self.rolling = False
            self._apply_collapsed()
            self.app.request_save()
        if self.app.motion.drives(p.id):
            done()
            return
        animate(win, "roll", ROLL_MS, lambda k: self._roll_geometry(full + (bar - full) * k), done)

    def _unfold_rolling(self):
        """Unfold: the plan first (what is under it makes room), then the note rolls down from
        its top bar to its height. A note the plan moves (not enough room under it) just opens."""
        p, win = self.pad, self.win
        bar = win.winfo_height()
        img = self._kept_shot(p.height)         # taken as it showed, when it folded (none: the widgets roll)
        self.rolling = True
        self._roll_cover(img)
        self._roll_geometry(bar)                # (with the picture: only the bar shows, whatever comes)
        self.app.set_folded([self], False)
        if self.app.motion.drives(p.id):        # moved by the plan: it just opens
            self._drop_roll_cover(p.height)
            self.rolling = False
            self.app.request_save()
            return
        self._roll_geometry(bar)

        def done():
            self._drop_roll_cover(p.height)
            self.rolling = False
            self.app.request_save()
        animate(win, "roll", ROLL_MS, lambda k: self._roll_geometry(bar + (p.height - bar) * k), done)

    def glide_to(self, x, y, ms=None, start_at=None):
        """Move the note to (x, y) smoothly (ease-out), its docked calendar following: one item
        of app.motion, on its one clock. ``start_at``: where it starts, when the window is not
        there now (a new note sliding out from behind its parent)."""
        p = self.pad
        self.app.motion.run({p.id: (x, y, x + p.width, y + _shown_h(p))}, ms=ms,
                            starts=None if start_at is None else {p.id: tuple(start_at)})

    def stop_glide(self):
        """Stop sliding where it is now (the user takes hold of it); its docked calendar too."""
        self.app.motion.cancel({self.pad.id})

    def flash(self):
        """"Here it is" (a new or reopened note): the date row starts in the main theme color
        and fades back to the note's own (FLASH_MS). The rail keeps its shade."""
        win, c = self.win, self.colors
        start = _mix(win, accent_color(win, self.app.theme_colors().bg, c.bg), c.bg, 0.15)
        plain = (self.bar, self.row)
        buttons = (self.btn_back, self.btn_min, self.btn_close, self.btn_color)

        last = [None]

        def step(t):                        # smoothstep: stays colored a little, lets go, settles (B7)
            color = _mix(win, start, c.bg, anim.smoothstep(t))
            if color != last[0]:            # (the last stretch is often the same color: no configure)
                last[0] = color
                for w in plain + buttons:
                    w.configure(bg=color)

        def done():
            for w in plain:
                w.configure(bg=c.bg)
            for b in buttons:
                b.configure(bg=b._rest())
        animate(win, "flash", FLASH_MS, step, done, ease=lambda t: t, kind="fade")

    def _on_configure(self, event):
        if event.widget is not self.win:
            return
        # moved or resized, also by Windows (minimized from the taskbar, or shown again): no
        # <Map>/<Unmap> binding for that, as ShowWindow (winapi.minimize) runs those at once,
        # inside a ctypes call that let go of the GIL
        self.app.space_changed()
        if self._clip is not None:              # a group resize shows it through a region: the pad
            return                              # is what clip_to says, not the window's real size
        if self._wide:                          # Settings' bigger window: laid out, the pad kept
            size = (self.win.winfo_width(), self.win.winfo_height())
            if size == tuple(self._wide_box[2:]):
                self._wide_pending = False
                if size != getattr(self, "_wide_laid", None) and self.win.state() == "normal":
                    self._wide_laid = size
                    self._sized(*size)
                return
            if getattr(self, "_wide_pending", False):     # (its size not taken yet: an older <Configure>)
                return
            self._wide, self._wide_laid = False, None    # sized by something else: the pad rules again
        if self.win.state() != "normal":
            return
        if self.app.screens_pending and not self.app.moving:
            # the monitors changed and are not taken in yet: what Windows did to the window is not
            # saved. A drag or resize by the user is (its docked calendar follows it): the flag can
            # stay up a while at start, as the taskbar and monitors settle, and the calendar would
            # stay behind while its outline went along with the note
            return
        if self.app.motion.drives(self.pad.id) or self.rolling:
            return                          # moved by a plan: Motion writes the pad (and moves the calendar)
        p = self.pad
        geo = (self.win.winfo_rootx(), self.win.winfo_rooty(),
               self.win.winfo_width(), self.win.winfo_height())
        if p.collapsed:                     # folded up: the height kept is the unfolded one
            geo = geo[:3] + (p.height,)
        if geo == (p.x, p.y, p.width, p.height):
            return
        resized = (geo[2], geo[3]) != (p.width, p.height)
        p.x, p.y, p.width, p.height = geo
        if not self.app.moving:             # (a drag or resize saves once, when it lets go)
            self.app.request_save()
        if self.calendar:                   # a docked calendar follows its note, also mid-drag
            self.calendar.place()
        if resized:
            if self._cover is not None:     # a picture stands in: laid out once, when thawed
                self._sized_late = True
            else:
                self._sized(geo[2])

    def _sized(self, width, height=None):
        """Its size changed (resized, or a glide got there): the date fits again, and the grab
        strip, picture and inline pictures are drawn for it."""
        self._arrange_chrome(width, height)
        if self.note.style == "image":
            self._later("image", 120, self.viewer.render)
        if self._inline:
            self._later("inline", 200, self._rescale_inline)


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
