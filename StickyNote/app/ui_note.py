"""One sticky-note window."""
from __future__ import annotations

import gc
import time
import tkinter as tk
import tkinter.font as tkfont
import math
from datetime import date

from PIL import Image, ImageTk

import geom
import shortcuts
import texts
import perf
import winapi
from store import INLINE, STYLES, Note, Pad
from texts import tr
from caret import GlideCaret
from rail_calm import CalmRail
from shots import capture
from ui_picture import *  # noqa: F401,F403  (the parts before this one)
from note_drill import *  # noqa: F401,F403  (NoteWindow's parts, v1.2.22)
from note_text import *  # noqa: F401,F403  (NoteWindow's parts, v1.2.22)
from note_move import *  # noqa: F401,F403  (NoteWindow's parts, v1.2.22)

animate_ = animate                 # (minimize / restore take an ``animate`` argument of their own)


# --------------------------------------------------------------------------- minimized sticker
STICKER_H = 34                  # a minimized note's sticker on the desktop (px at 100 %)
STICKER_W = (96, 180)           # ... its width fits the title, within these (px at 100 %)
STICKER_DRAG = 4                # ... a press that moves this far is a drag, not a click (px at 100 %)
STICKER_FADE_MS = anim.FAST 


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
        elif self._moved:
            self.keep_on_screen()

    def keep_on_screen(self):
        """Inside its screen's work area (the nearest screen's, when its own is gone): dragged off, or its
        monitor unplugged (v1.2.26: it stayed off every screen, its note out of reach)."""
        try:
            t = self.top
            w, h, x, y = t.winfo_width(), t.winfo_height(), t.winfo_x(), t.winfo_y()
            area = self.nw.app.area_of((x, y, x + w, y + h))
            nx = min(max(x, area[0]), max(area[0], area[2] - w))
            ny = min(max(y, area[1]), max(area[1], area[3] - h))
            if (nx, ny) != (x, y):
                t.geometry(f"+{nx}+{ny}")
        except tk.TclError:
            pass

    def destroy(self):
        try:
            stop_animation(self.top, "show")
            self.top.destroy()
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- note window


class NoteWindow(PageChangeMixin, TextMixin, MoveMixin):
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

        def rail_button(glyph, command, tip, master=None, prepare=None, **kw):
            def act():                      # (phase 11: not in the moment the rail came back under the pointer)
                calm = self.rail_calm
                if calm is None or calm.armed():
                    command()
            return IconButton(master or self.rail_top, app, glyph, act, tip, width=RAIL_BUTTON[0],
                              height=RAIL_BUTTON[1], box=RAIL_ICON_BOX, prepare=prepare, **kw)
        self.btn_memo = rail_button(GLYPH["add"], self.new_memo, tr("tip_new_memo"))
        self.btn_window = rail_button(GLYPH["open_window"], lambda: app.new_window(self), tr("tip_new_window"))
        # (item 21: Windows' own "open in a new window", not a second + beside the new memo's)
        self.btn_list = rail_button(GLYPH["list"], self.show_list, tr("tip_list"),
                                    prepare=lambda: self._prefetch_list(now=True))     # (the press makes it)
        self.btn_list.bind("<Enter>", lambda e: self._later(        # (resting on it: made now, v1.2.27)
            "prefetch_list", PAGE_PREFETCH_MS, self._prefetch_list), add="+")
        self.btn_list.bind("<Leave>", lambda e: self._drop_job("prefetch_list"), add="+")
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
        self.btn_settings = rail_button(GLYPH["gear"], self.show_settings, tr("tip_settings"), master=rail,
                                        prepare=lambda: self._prefetch_settings(now=True))
        self.btn_settings.pack(side="bottom")
        self.btn_settings.badge = bool(getattr(app, "update_dot", False))   # (a newer version, not now: v1.2.21)
        self.update_card = None             # its popup beside the gear (update_card.py)
        self.btn_settings.bind("<Enter>", lambda e: self._later(          # (resting on it: Settings made now,
            "prefetch_settings", PAGE_PREFETCH_MS, self._prefetch_settings), add="+")    # not at the click)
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
        first, self._first = self._first, None
        if first is None:
            return
        tab, fade_in = first
        self.show(focus=False)
        note = self.note
        if note.style == "image" and 0 < tab < len(note.images):    # the picture it was showing
            self.switch_tab(tab)
        self._built = True              # (App.open_calendars / set_language open the calendar, once every window is there)
        self._later("ready_settings", SETTINGS_AHEAD_MS, lambda: self.app.clock.idle(self._ready_settings))
        self._later("ready_list", LIST_AHEAD_MS, lambda: self.app.clock.idle(self._ready_list))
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

    def _prefetch_settings(self, now=False):
        """The pointer rests on the gear: Settings' page is made now, while nothing moves, so the click
        only shows it (made at the click, some 100 ms of its ~150 widgets ran before the note grew
        and its first frames missed, the user: not smooth, v1.2.12). Kept as long as if left."""
        if self.view == "settings" or self._closing or self.app.moving or (not now and self.app.clock.busy):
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

    def _ready_list(self):
        """The memo list made ahead, unseen, once the app is quiet: its first opening then finds its rows,
        their colours and their text made (v1.2.27: 69 ms to the first frame cold, ~20 after). Once per
        note; not while it shows another page, is folded, minimized or moving."""
        lv = self.list_view
        if getattr(self, "_list_made", False) or self._closing or lv.live_cards():
            return                          # (made, or opened already: as warm)
        try:
            ready = (self.view == "home" and not self.minimized and not self.pad.collapsed
                     and not self.app.moving and self.win.winfo_ismapped())
        except tk.TclError:
            return
        if not ready:                       # (another page, folded, minimized, moving: a while later)
            self._later("ready_list", LIST_AHEAD_MS, lambda: self.app.clock.idle(self._ready_list))
            return
        self._make_list()

    def _make_list(self):
        """The list made now, unseen, and laid out (the ahead pass; a rest on its button; a press on it)."""
        lv = self.list_view
        self._list_made = True
        lv.day = None
        lv.refresh()
        lv._sync_window()                   # (the rows near the top: refresh leaves them to an idle pass)
        self._warm_page(lv.frame)

    def _prefetch_list(self, now=False):
        """Resting on the list button (``now``: pressed on it): the list made now, not at the click. The
        rows kept if nothing they show changed since (refresh), so a second rest costs only the layout."""
        if self.view != "home" or self._closing or self.minimized or self.pad.collapsed or self.app.moving:
            return
        if not now and self.app.clock.busy:     # (not into a running animation's frames: the click will)
            return
        self._make_list()

    def _prefetch_bin(self, now=False):
        """Resting on the list's bin link (``now``: pressed on it): the bin page made and laid out now."""
        if self.view != "list" or self._closing or self.app.moving or (not now and self.app.clock.busy):
            return
        bv = self.bin_view
        bv.refresh()
        self._warm_page(bv.frame)

    def _warm_page(self, frame):
        """A page shown once out of sight, at the size it will show at, and taken away again: its first
        showing laid it out and Windows made its widgets' windows then, inside the page change's first
        frame (the list: ~30 ms of a first click's 57, 6 of a later one's, v1.2.27). Placed past the page
        area's left edge, nothing of it shows."""
        try:
            if frame.winfo_ismapped():
                return
            v = self.views
            w, h = v.winfo_width(), v.winfo_height()
            calm = self.rail_calm
            if calm is not None and calm.hidden:    # (pages show the rail: they are that much narrower)
                w -= self.app.px(RAIL_W)
            if w < 2 or h < 2:
                return
            frame.place(in_=v, x=-w - self.app.px(40), y=0, width=w, height=h)
            self.win.update_idletasks()
            frame.place_forget()
        except tk.TclError:
            pass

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
            self._unfold_when_back()
        old_view = self.view
        if view != old_view and getattr(self, "_tip_up", False):   # (a one-time tip is for the page it
            self.hide_undo()                                        # came on: it covered other pages' rows)
        calm = self.rail_calm
        if calm is not None and calm.hidden and view != "home":    # pages keep the rail: back at once, before
            calm.show(cover=False)          # the page change takes its picture (phase 11)
        resize = self._wide and view != "settings"          # (the window changes size: no slide)
        held = self._hold_for_shrink() if resize and animate and view != old_view else None
        before = self._page_area_picture() if view != old_view and animate and not resize else None
        if before is None and held is None:     # (a change running: its picture taken over by the next,
            self._end_page_change()             # v1.2.16; a held picture: the drill back takes it over)
        forward = PAGE_DEPTH.get(view, 1) >= PAGE_DEPTH.get(old_view, 0)
        self.view = view
        self.btn_min.set_enabled(view != "settings")     # (v1.2.37, the user: no minimize on Settings)
        if view == "settings":              # (kept while it is used; freed a while after it is left)
            self._drop_job("free_settings")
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
        cv.create_text(x, h / 2, anchor="w", text=f"{_span_label(note)} · {tr('period_days', n=days)}", fill=c.fg,
                       font=(UI_FONT, 8))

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

    def _toast(self, text, ms, note=None, action=None, tip=None, button=True):
        """The bottom bar says ``text`` for ``ms``; with ``button``, Undo (its tooltip ``tip``, else
        "Undo") brings ``note`` back from the bin, or calls ``action``. Each message sets all of it: an
        earlier one's action never runs for this one's Undo (v1.2.22)."""
        self._unstick()
        self._undo_note, self._notice, self._undo_action = note, note is None, action
        self.undo_button.tooltip.text = tip or tr("undo")
        self.toast_text.configure(text=text)
        if button:
            self.undo_button.pack(side="left", padx=(0, self.app.px(4)))
        else:
            self.undo_button.pack_forget()
        self._place_toast()
        self._later("toast", ms, self.hide_undo)

    def show_undo(self, note: Note):
        """Moved to the bin: Undo brings it back."""
        self._toast(tr("toast_moved"), UNDO_MS, note=note)

    def show_undo_action(self, text, action, tip=None):
        """A message in the bottom bar with Undo (its tooltip ``tip``, else "Undo"), which calls
        ``action``."""
        self._toast(text, UNDO_MS, action=action, tip=tip)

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
        self._toast(text, NOTICE_MS, button=False)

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
        if self.rail_calm is not None:
            self.rail_calm.check_soon()         # (the notice held the rail)
        self._drop_job("toast")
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
        view = self.view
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
        if self.view in ("list", "bin") and not self.pad.collapsed:
            if self._grip_near() != bool(self.grip.winfo_manager()):
                self._place_grip()

    def _row_h(self):
        """The date row's height: with the window's edge, a folded note is DATE_ROW_H tall."""
        return self.app.px(DATE_ROW_H) - 2 * self.edge

    def _roll_xy(self):
        """Where the rolling window's top-left goes: its pad's, or, while a plan glides it, where the glide
        has it (the glide writes the pad only as it lands: v1.2.26, the roll put it back each frame)."""
        p = self.pad
        if self.app.motion.drives(p.id):
            b = self.app.clock.box_now(self.win)
            if b is not None:
                return b[0], b[1]
        return p.x, p.y

    def _roll_geometry(self, h, dy=0):
        p = self.pad
        x, y = self._roll_xy()
        cover = getattr(self, "_rolling_cover", None)
        if cover is not None and winapi.clip_height(self.win, p.width, round(h)):
            # rolling with its picture: the window stays as big as the picture, its region shows the
            # top h px (the region first, so the window never shows more than h, even as it grows);
            # ``dy`` slides it down (minimize: as it rolls, B5)
            geo = f"{p.width}x{cover.full_h}+{x}+{y + round(dy)}"
            if getattr(self, "_roll_geo", None) != geo:
                self._roll_geo = geo
                self.win.geometry(geo)
            return
        if getattr(self, "_roll_geo", None) is not None:
            winapi.clip_height(self.win)
            self._roll_geo = None
        self.win.geometry(f"{p.width}x{round(h)}+{x}+{y + round(dy)}")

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
            x, y = self._roll_xy()
            self._size_now(x, y, self.pad.width, round(height))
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
        (as a double-click does); a folded one goes away for real (back from the taskbar). Off on
        Settings (v1.2.37, the user: it came back at the note's size)."""
        if self.view == "settings":
            return
        if self.app.prefs.minimize_style == "bar" and not self.pad.collapsed and not self.rolling:
            self.toggle_collapse()
            return
        self.minimize()

    def minimize(self, animate: bool = True):
        """Roll up to the top bar while (overlapping) it slides down and fades: one MINIMIZE_MS curve, then
        minimize for real. ``rolling`` keeps the pad's saved size out of it (_on_configure)."""
        if self.rolling or self.minimized:
            return
        wide = self._wide and self.view == "settings"   # Settings' bigger window (the taskbar button, Win+M):
        if not wide:                        # it fades out at that size and is the pad again once hidden
            self._end_wide()                # (v1.2.37, the user: it came back at the note's size)
        card = self.update_card
        if card is not None:                # its update popup goes with it: back with a note on the screen
            card.close()                    # (v1.2.30: left alone, the note came back over it)
            self.app.update_card_due = card.version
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
                if wide:
                    win.withdraw()
                    self._end_wide()        # (hidden: no frame at the note's size)
                else:
                    self._roll_geometry(shown)
                    win.withdraw()          # back from the app's one taskbar button, or its sticker
                self.minimized = True
                win.attributes("-alpha", alpha)
            except tk.TclError:
                return
            self._drop_roll_cover(shown)
            self.rolling = False
            if self.app.prefs.minimize_style == "sticker":
                self._show_sticker()
            self.app.note_minimized(self)
            self.app.update_card_back()     # (its update popup, if it had one: to a note still shown)
            self.app.space_changed()
            self.app.arrange_soon()         # auto layout: the others close up

        mode = self.app.clock.mode          # (B9: Off just goes; Reduced fades, no roll and no picture)
        if not animate or mode == "off":
            self.rolling = True
            finish()
            return
        self.rolling = True
        if mode == "reduced" or wide:       # (Settings: no roll to the note's bar, it just fades)
            self._fade_then(alpha, 0.0, CLOSE_FADE_MS, finish, ease=anim.ease_in)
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
        wide = self.view == "settings"      # Settings comes back in its bigger window, from its first
        if wide:                            # shown frame (v1.2.37): sized while it is see-through, then
            try:                            # it fades in (_settings_box: shown, and not rolling)
                win.attributes("-alpha", 0.0)
                self._roll_geometry(shown)
                win.deiconify()
            except tk.TclError:
                return
            self.minimized = False
            self._widen_for_settings()
            wide = self._wide
            try:
                win.update_idletasks()
            except tk.TclError:
                return
        self.rolling = True

        def finish():
            try:
                if not wide:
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
            self.app.update_card_back(self)     # (an update popup waiting: beside this note)

        win.attributes("-alpha", 0.0)
        mode = self.app.clock.mode          # (B9: Off just comes back; Reduced fades in, no roll)
        animate = animate and mode != "off"
        if wide:                            # (at its size already: no unroll from the note's bar)
            if animate:
                self._fade_then(0.0, alpha, OPEN_FADE_MS, finish)
            else:
                finish()
            return
        if animate and mode == "reduced":
            self._roll_geometry(shown)
            win.deiconify()
            self.minimized = False
            self._fade_then(0.0, alpha, OPEN_FADE_MS, finish)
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

    def _unfold_when_back(self):
        """Unfold (a page is asked for), now or, while it is still coming back from minimized, once it is
        back (v1.2.26: the unfold was skipped then, and the page stayed out of sight in the folded note)."""
        if not self.pad.collapsed or self._closing:
            return
        if self.rolling:
            self._later("unfold", 40, self._unfold_when_back)
            return
        self.toggle_collapse()

    def _fade_then(self, start, end, ms, finish, ease=anim.ease_out):
        """Reduced minimize / restore: the window fades, then ``finish`` (once). A fade stopped on the way
        (a page change takes the window's opacity, a Reduced crossfade replaces it) never runs its done:
        ``finish`` then runs a moment after the fade's time anyway (v1.2.26: the note stayed "rolling"
        until the app restarted: no minimize, restore or fold, its moves not saved)."""
        ran = [False]

        def once():
            if not ran[0]:
                ran[0] = True
                job = self._jobs.pop("fade_end", None)      # (ended by its fade: the stand-by goes)
                if job is not None:
                    try:
                        self.win.after_cancel(job)
                    except tk.TclError:
                        pass
                finish()
        fade(self.win, "fade", start, end, ms, done=once, ease=ease)
        self._later("fade_end", ms + FADE_END_GRACE_MS, once)

    def destroy(self, later=False):
        """Close for good. ``later``: the window (faded out already) is hidden now and destroyed
        once nothing moves; taking a note's widgets down costs more than a frame (B4)."""
        self._hide_sticker()
        if self.update_card is not None:    # (its card listens to the updater: v1.2.26)
            self.update_card.close()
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
        winapi.forget_window(self.win)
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
        calm = self.rail_calm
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
                self._drop_job("saved_dot")     # (a flash due from an earlier save: not now)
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
        rc = Colors.of(win, rail_bg, solid=True)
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
        self.body.tag_configure("bullet", lmargin2=font_of(self.win, (fam, size)).measure(BULLET))
        box_font = (BOX_FONT, size + 1)
        self.body.tag_configure("todo", lmargin2=font_of(self.win, box_font).measure(TODO[0])     # (fonts kept:
                                + font_of(self.win, (fam, size)).measure(" "))              # a look each)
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
        self._drop_job("fold_tip")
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
        if self._cover is not None and self._clip is None:      # frozen, sized by a glide (Motion): its
            e = self.edge                                       # picture laid out for the window
            self._fit_cover(event.width - 2 * e, event.height - 2 * e)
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
