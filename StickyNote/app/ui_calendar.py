"""The month calendar beside a note (small and big view, period memos)."""
from __future__ import annotations

from copy import deepcopy as _deepcopy
import tkinter as tk
import tkinter.font as tkfont
from datetime import date

from PIL import ImageTk

import calgeom
import geom
from geom import CAL
import holidays
import texts
import winapi
from motion import CLICK_THROUGH_ALPHA
from texts import tr
from ui_views import *  # noqa: F401,F403  (the parts before this one)
from cal_draw import *  # noqa: F401,F403  (CalendarPopup's parts, v1.2.24)
from cal_dock import *  # noqa: F401,F403  (CalendarPopup's parts, v1.2.24)
from cal_morph import *  # noqa: F401,F403  (CalendarPopup's parts, v1.2.24)
from cal_days import *  # noqa: F401,F403  (CalendarPopup's parts, v1.2.24)


# --------------------------------------------------------------------------- calendar popup


class HolidayCard:
    """The pop-up under a clicked red day: its holiday's name and what it is. Clicks pass
    through it (winapi.set_click_through, after -alpha is below 1.0: Tk layers it), and it takes
    no space (S1)."""

    def __init__(self, cal):
        self.cal, self.top, self._through = cal, None, False
        self._under = None                      # the calendar's box when it was shown (v1.2.26: it goes when
                                                # that changes: the calendar dragged, riding, resized, its view)

    def _build(self):
        cal = self.cal
        top = self.top = tk.Toplevel(cal.top)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-alpha", CLICK_THROUGH_ALPHA)       # before click-through: Tk owns the layering
        self.frame = tk.Frame(top, bd=0)
        self.frame.pack(fill="both", expand=True, padx=1, pady=1)
        self.name = tk.Label(self.frame, font=(UI_BOLD, 9, "bold"), anchor="w", justify="left")
        self.name.pack(fill="x", padx=cal.app.px(10), pady=(cal.app.px(6), 0))
        self.text = tk.Label(self.frame, font=(UI_FONT, 9), anchor="w", justify="left")
        self.text.pack(fill="x", padx=cal.app.px(10), pady=(0, cal.app.px(6)))
        cal.top.bind("<Configure>", self._calendar_changed, add="+")

    def _box(self):
        t = self.cal.top
        return t.winfo_x(), t.winfo_y(), t.winfo_width(), t.winfo_height()

    def _calendar_changed(self, event):
        if self._under is None or event.widget is not self.cal.top:
            return                              # (a child's Configure reaches the toplevel's binding too)
        try:
            if self._box() != self._under:
                self.hide()
        except tk.TclError:
            pass

    def show(self, iso):
        cal, px = self.cal, self.cal.app.px
        days = holidays.on(date.fromisoformat(iso))
        if not days:
            self.hide()
            return
        if self.top is None:
            self._build()
        c = cal.colors
        top = self.top
        top.configure(bg=c.border)
        self.frame.configure(bg=c.bg)
        self.name.configure(bg=c.bg, fg=c.sunday, text=f"{_date_label(iso)}  {' · '.join(map(texts.holiday_name, days))}")
        self.text.configure(bg=c.bg, fg=c.fg, text="\n".join(map(texts.holiday_detail, days)), wraplength=cal.cell_w * 7)
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        cell = next(((x0, y0, x1, y1) for x0, y0, x1, y1, d in cal._cells if d.isoformat() == iso), None)
        g = cal.grid
        x = g.winfo_rootx() + (cell[0] if cell else 0)
        y = g.winfo_rooty() + (cell[3] if cell else g.winfo_height()) + px(4)
        left, top_, right, bottom = cal.app.area_of((x, y, x + w, y + h))
        x = min(max(x, left), max(left, right - w))
        y = min(max(y, top_), max(top_, bottom - h))
        top.geometry(f"+{x}+{y}")
        top.attributes("-topmost", bool(cal.top.attributes("-topmost")))   # (above other apps only with it)
        appearing = not top.winfo_viewable()
        if appearing:
            top.attributes("-alpha", 0.0)
        top.deiconify()
        top.update_idletasks()
        if not self._through:                   # after its first map (it has a frame window then)
            winapi.set_click_through(top, True)
            self._through = bool(winapi.hwnd_of(top))
        top.lift()
        if appearing:                           # fades in like the other pop-ups (anim.FAST)
            fade(top, "alpha", 0.0, CLICK_THROUGH_ALPHA, anim.FAST)
        self._under = self._box()

    def hide(self):
        self._under = None
        if self.top is not None:
            try:
                self.top.withdraw()
            except tk.TclError:
                pass


class CalendarPopup(CalendarDrawMixin, CalendarDockMixin, CalendarMorphMixin, CalendarDaysMixin):
    """A month view docked beside its note. Click a day to list its memos,
    double-click to start a memo on that day."""

    def __init__(self, nw: NoteWindow):
        self.nw, self.app = nw, nw.app
        px = self.app.px
        today = date.today()
        self.month = (today.year, today.month)
        self.selected: str | None = None
        self._hover: date | None = None
        self._cells: list = []
        self._click_job = None
        self._after_double = False
        pad = nw.pad
        self.docked, self.expanded = pad.calendar_docked, pad.calendar_expanded
        self._chips: list = []          # (x0, y0, x1, y1, note) memo titles in the big view
        self._move = None
        self.fit_size = None                # (width or None, height or None) its day cells fill (_fit_cells)
        # what App.space() reads (it measures no window): place() keeps both up to date
        self.least: tuple[int, int] | None = None   # least_size() for the view it shows
        self.target_box = None              # (x0, y0, x1, y1) where it is, or is going; None: not placed yet
        self._dock_offset = None            # docked: target_box's corner less its note's destination
        self._sizes()

        top = self.top = tk.Toplevel(nw.app.root)      # not the note's child: it may go to another note
        top.withdraw()
        top.overrideredirect(True)
        top.protocol("WM_DELETE_WINDOW", lambda: self.nw.close_calendar())     # Alt+F4 on the calendar
        # No top.transient(): after showing it hides the window again, and it does not
        # set a real owner for borderless windows anyway. winapi.set_owner does.
        self.edge = 0 if winapi.can_round() else 1     # as the note's: DWM corners, else a 1 px border
        self._rounded = False
        self.frame = tk.Frame(top, bd=0)
        self.frame.pack(fill="both", expand=True, padx=self.edge, pady=self.edge)
        self._tiles: dict = {}          # rounded day tiles (smooth, drawn with Pillow)
        self._menu_font = tkfont.Font(top, family=UI_FONT, size=9)     # PopupMenu's: for cutting titles

        # the head (the C look): the month's number, big, with the year beside it; then
        # this month (only while another one shows), ‹ ›, ⋯ and ×. Dragging it moves an undocked
        # calendar; a docked one takes its note (and the notes snapped to it) along
        head = self.head = tk.Frame(self.frame, bd=0)
        head.pack(fill="x")
        self._num_font = tkfont.Font(top, family=UI_BOLD, size=-px(CAL_NUM_PX), weight="bold")
        self._year_font = tkfont.Font(top, family=UI_FONT, size=-px(CAL_YEAR_PX))
        # as wide as the widest month number and year: paging never changes the calendar's width (#17A)
        num_w = max(self._num_font.measure(texts.month_head(2000, m)[0]) for m in range(1, 13))
        year_w = max(self._year_font.measure(texts.month_head(y, 1)[1]) for y in range(2000, 2100))
        self._head_w = px(6) + num_w + px(6) + year_w + px(6)
        self.head_cv = tk.Canvas(head, width=self._head_w, height=self._head_h(), bd=0, highlightthickness=0)
        self.head_cv.pack(side="left", padx=(px(4), 0))

        def top_button(glyph, command, tip):        # the same icons and height as before; six of them take
            return IconButton(head, self.app, glyph, command, tip, height=TOP_BUTTON_H,   # the width five did
                              width=CAL_HEAD_BUTTON_W)
        self.btn_close = top_button(GLYPH["close"], lambda: self.nw.close_calendar(), tr("tip_close_calendar"))
        self.btn_close.configure(width=px(CAL_HEAD_BUTTON_W + 4))     # (item 20: to the window's edge)
        self.btn_close.center_w = px(CAL_HEAD_BUTTON_W)              # (its icon spaced as its neighbours')
        self.btn_close.pack(side="right")
        self.btn_more = top_button(GLYPH["more"], self._more_menu, tr("tip_more"))
        self.btn_more.pack(side="right")
        # small <-> big in one click (picked 2026-11-27, with the head's double-click): its icon and tip
        # say what it does next (_show_size_button)
        self.btn_size = IconButton(head, self.app, GLYPH["expand"], self.toggle_expand, tr("menu_cal_big"),
                                   height=TOP_BUTTON_H, width=CAL_HEAD_BUTTON_W,     # (its icon fills the box's
                                   box=round(ICON_BOX * OPTICAL_SCALE[GLYPH["close"]]))  # corners, like x)
        self.btn_size.pack(side="right")
        self._show_size_button()
        self.btn_next = top_button(GLYPH["next"], self.next_month, tr("tip_next_month"))
        self.btn_next.pack(side="right")
        self.btn_prev = top_button(GLYPH["prev"], self.prev_month, tr("tip_prev_month"))
        self.btn_prev.pack(side="right")
        # always in its place (the head's width never changes): seen only while another month shows
        self.btn_today = top_button(TODAY_GLYPH, self._today_click, tr("tip_today_month"))
        self.btn_today.pack(side="right")
        for w in (head, self.head_cv):
            w.configure(cursor="fleur")
            w.bind("<Double-Button-1>", self._head_double)  # (a day's double-click still makes a memo)
            w.bind("<ButtonPress-1>", self._move_start)
            w.bind("<B1-Motion>", self._move_to)
            w.bind("<ButtonRelease-1>", self._move_end)
        cv = self.head_cv                   # (item 22: a click on the month's number, away: this month)
        cv.tag_bind("monthnum", "<ButtonPress-1>", lambda e: setattr(self, "_num_press", (e.x_root, e.y_root)), add="+")
        cv.tag_bind("monthnum", "<ButtonRelease-1>", self._num_release, add="+")
        cv.tag_bind("monthnum", "<Enter>", lambda e: cv.configure(cursor="hand2" if self._away() else "fleur"))
        cv.tag_bind("monthnum", "<Leave>", lambda e: cv.configure(cursor="fleur"))
        self._show_state()

        self.grid = tk.Canvas(self.frame, width=self.cell_w * 7, height=self.head_h + self.cell_h * 6,
                              bd=0, highlightthickness=0, cursor="hand2")
        self.grid.pack(padx=px(4), pady=(px(2), px(4)))
        self.grid.bind("<ButtonRelease-1>", self._click)
        self.grid.bind("<Double-Button-1>", self._double)
        self.grid.bind("<ButtonPress-1>", self._press)          # big view: a memo title can be dragged
        self.grid.bind("<B1-Motion>", self._chip_move)          # onto another day
        self._chip_drag = None
        self._drag_cancelled = False        # Esc stopped a drag: its release does nothing (v1.2.18)
        self.grid.bind("<Motion>", self._motion)
        self.grid.bind("<Leave>", lambda e: (self._set_hover(None), self.hide_peek()))
        self.grid.bind("<MouseWheel>", self._peek_wheel)
        self.grid.bind("<Button-3>", self._context_menu)        # a day's memos: open, to the bin
        self._picked = None                 # the memo title clicked last (outlined): Delete bins it
        for w in (top, self.grid):
            w.bind("<Delete>", self._delete_key)
            w.bind("<Escape>", self.cancel_drag)
        self.preview: MemoPreview | None = None     # a day's memo, shown while resting on the day
        self._peek = None                   # (day, its memos, which one) for the preview
        self._peek_key = None
        self._peek_job = None
        self._pointer = None                # a test's pointer for the preview (else the real one)
        self._peek_dropped = None           # the day whose preview has dropped in
        self._peek_spot = None              # (x, y, w, h) where the preview sits
        # what a red day is, shown under the month after clicking it
        self.detail = tk.Frame(self.frame, bd=0)
        self.detail_name = tk.Label(self.detail, font=(UI_BOLD, 9, "bold"), anchor="w", justify="left")
        self.detail_name.pack(fill="x")
        self.detail_text = tk.Label(self.detail, font=(UI_FONT, 9), anchor="w", justify="left",
                                    wraplength=self.cell_w * 7)
        self.detail_text.pack(fill="x")             # (never packed: the HolidayCard shows it)
        self.holiday_card = HolidayCard(self)
        # the big view's bottom-right corner: drag to make its days bigger or smaller
        g = px(12)
        self.grip = tk.Canvas(self.frame, width=g, height=g, bd=0, highlightthickness=0, cursor="size_nw_se")
        self.grip.bind("<ButtonPress-1>", self._resize_start)
        self.grip.bind("<B1-Motion>", self._resize_move)
        self.grip.bind("<ButtonRelease-1>", self._resize_end)
        Tooltip(self.grip, tr("tip_cal_resize"))
        self.grip.bind("<Enter>", lambda e: self.hide_peek(), add="+")
        self._resize = None
        self._rows = 6
        self._show_state()

        self.recolor(self.app.calendar_colors(self.nw))    # the main theme color (Settings), or its memo's
        self._sizes()                       # now that the top bar exists: the days fill its width
        self.detail_text.configure(wraplength=self.cell_w * 7)
        self.draw()
        # as see-through as its note, but solid while the mouse is on it, so the desktop
        # behind does not show through the day numbers and memo titles
        self._pointed = self._closing = False
        top.bind("<Enter>", lambda e: self._point(True), add="+")
        top.bind("<Leave>", lambda e: self.top.after(60, self._check_pointer), add="+")
        top.attributes("-alpha", 0.0)       # built withdrawn: reveal() shows it where its plan put it
        top.update_idletasks()
        self.least = self.least_size()
        self.target_box = None
        self._built = True

    # -- see-through
    def _target_alpha(self):
        """Solid under the mouse; else as see-through as its note, but never past CAL_MIN_ALPHA."""
        return 1.0 if self._pointed else max(self.nw.pad.alpha, CAL_MIN_ALPHA)

    def apply_alpha(self, animated=True):
        """See-through like the note, solid under the mouse; the change fades (HOVER_FADE_MS)."""
        if self._closing or getattr(self, "_dipping", False) or self.app.motion.fading(CAL):
            return                          # (a dip / a Reduced cross-fade puts the opacity back itself)
        try:
            if animated:
                fade(self.top, "alpha", _alpha(self.top), self._target_alpha(), HOVER_FADE_MS)
            else:
                stop_animation(self.top, "alpha")
                self.top.attributes("-alpha", self._target_alpha())
        except tk.TclError:
            pass

    def _slide(self, opening, done=None):
        """Opening: slide CAL_SLIDE px out from the note's side (along that side: across for
        left/right, up or down for above/below), fading in. Closing: back towards the note,
        fading out, quicker. Its place and its fade are tweens: a reversal turns from where it is."""
        top, clock = self.top, anim.clock_of(self.top)
        x, y = self._xy
        w, h = top.winfo_width(), top.winfo_height()
        rest = (x, y, x + w, y + h)
        try:
            side = _dock_side(_pad_box(self.nw.pad), rest)
        except Exception:
            side = None
        if side not in ("left", "right", "above", "below"):
            side = getattr(self, "side", "right")
        d = self.app.px(CAL_SLIDE)
        dx, dy = {"right": (-d, 0), "left": (d, 0), "below": (0, -d), "above": (0, d)}[side]
        tucked = (x + dx, y + dy, x + dx + w, y + dy + h)
        if opening:
            clock.glide(top, rest, CAL_SHOW_MS, frm=tucked, done=done)
            fade(top, "alpha", _alpha(top), self._target_alpha(), CAL_SHOW_MS)
        else:
            ms = anim.exit_ms(CAL_SHOW_MS)         # (C4: both ease in, so it visibly tucks back, then fades)
            clock.glide(top, tucked, ms, ease=anim.ease_in, done=done)
            fade(top, "alpha", _alpha(top), 0.0, ms, ease=anim.ease_in)

    def _point(self, on):
        if self._closing:
            return
        if on != self._pointed:
            self._pointed = on
            self.apply_alpha()

    def _check_pointer(self):
        """After a Leave: still on the calendar (moved onto a child widget)? Else see-through again."""
        try:
            x, y = self.top.winfo_pointerxy()
            t = self.top
            inside = (t.winfo_rootx() <= x < t.winfo_rootx() + t.winfo_width()
                      and t.winfo_rooty() <= y < t.winfo_rooty() + t.winfo_height())
        except tk.TclError:
            return
        self._point(inside)

    CARRIED = ("calendar_docked", "calendar_expanded", "calendar_pos", "calendar_big_pos",
               "calendar_big_cell", "calendar_small_cell", "calendar_side", "calendar_home", "calendar_auto_big",
               "calendar_hold", "calendar_tile_block", "calendar_setups")    # its settings go with it to a new note

    def _note(self):
        """Its note, shown: a calendar left on its own (the note minimized) brings it back first."""
        nw = self.nw
        if getattr(nw, "minimized", False):
            nw.restore()
        return nw

    def rehome(self, nw):
        """The calendar belongs to ``nw`` from now on: the one calendar icon is on that note,
        days clicked open there and new memos start there; its size and view go along."""
        old = self.nw
        if nw is old:
            return
        for name in self.CARRIED:                   # copies: the two pads never share a list or dict
            setattr(nw.pad, name, _deepcopy(getattr(old.pad, name)))
        old.calendar, old.pad.calendar = None, False
        nw.calendar, nw.pad.calendar = self, True
        self.nw = nw
        self.app.space_changed()
        if self.target_box is not None and self.docked:     # it stays on the side it is on, facing its new note
            self.side = "left" if _dock_side(_pad_box(nw.pad), self.target_box) == "left" else "right"
        winapi.set_owner(self.top, nw.win)
        self.top.attributes("-topmost", nw.pad.pinned)
        self.recolor(self.app.calendar_colors(nw))     # (in its memo's colour: the new note's, v1.2.20)
        self.apply_alpha(animated=False)
        self.app.calendar_buttons()
        self.app.request_save()

    # -- resizing (its corner grip), docked or not, big or small
    def _resize_start(self, event):
        """The grip only shows the new size while it is dragged; the one plan runs at the release."""
        if self.target_box is None or not self.expanded:      # (the mini has no grip: locked at its size)
            return
        self._resize = (event.x_root, event.y_root)
        self._resize_from = tuple(self.target_box)
        self._most = self.most_size()
        self._grip_size = None
        self._resize_job = None

    def _grip_side(self) -> str:
        if self.docked:
            return self.nw.pad.calendar_side or getattr(self, "side", "right")
        return "left" if getattr(self, "_grip_left", False) else "right"

    def _room(self, b, side) -> tuple[int, int]:
        """The most width and height a calendar whose box is ``b`` may have on ``side`` of its note: up to
        the edge of its screen's usable area, on the side it grows towards (left and above grow the other way)."""
        a = self.app.area_of(b)
        return (b[2] - a[0] if side == "left" else a[2] - b[0]), (b[3] - a[1] if side == "above" else a[3] - b[1])

    def _resize_move(self, event):
        if not self._resize:
            return
        x0, y0 = self._resize
        b = self._resize_from
        left = getattr(self, "_grip_left", False)
        dx = (x0 - event.x_root) if left else (event.x_root - x0)
        lw, lh = self.least or (0, 0)
        mw, mh = self._room(b, self._grip_side())      # it stops growing at the screen's edge (the cursor may go on)
        mw, mh = min(mw, self._most[0]), min(mh, self._most[1])     # and at its most size
        w, h = max(min(b[2] - b[0] + dx, mw), lw), max(min(b[3] - b[1] + event.y_root - y0, mh), lh)
        self._grip_size = (w, h)
        self._grip_box = (b[2] - w if left else b[0], b[1], w, h)
        self.app.clock.request(self._draw_live)     # the size and the redraw: once a display frame

    def _draw_live(self):
        """A frame of the grip's drag: drawn for the new size first, then the window made that size and
        painted at once, as its grow and shrink do (motion._resize_calendar). Sized a frame before its
        paint, the part just uncovered showed black (the user, v1.2.24: black boxes while it grew)."""
        self._resize_job = None
        box, self._grip_box = getattr(self, "_grip_box", None), None
        if box is None or not self.top.winfo_exists():
            return
        x, y, w, h = box
        self.fit_size = (w, h)
        self.draw()
        try:
            self.top.geometry(f"{w}x{h}+{x}+{y}")
            self.top.update_idletasks()
        except tk.TclError:
            return
        winapi.paint_now(self.top)

    def _resize_end(self, _event=None):
        if winapi.painting():               # (let go while a frame paints: after it, not in the middle, v1.2.12)
            self.top.after(0, lambda: self._resize_end(_event))
            return
        if not self._resize:
            return
        self._resize = None
        if self.app.clock.take(self._draw_live):    # (let go before the frame: its size first)
            self._draw_live()
        size, self._grip_size = self._grip_size, None
        b0 = self._resize_from
        if size is not None and size != (b0[2] - b0[0], b0[3] - b0[1]):
            self._commit_size(*size)
            self._gave_room(b0)
        if not self.app.motion.drives(CAL) and self.target_box is not None:    # (nothing moved it: back as it was)
            tb = self.target_box
            self.fit_size = (tb[2] - tb[0], tb[3] - tb[1])
            self.draw()
            self.move_to(tb)
        self.app.request_save()

    def _commit_size(self, w, h):
        """The grip was let go at ``w`` x ``h``: the shared side takes the note along (unless the
        two sides were unequal: then the calendar alone, until they match), the view follows the
        stretch rule, and it is all one grow (drag mode: it stops at the screen's edge)."""
        app, pad, gap, px = self.app, self.nw.pad, self.app._gap(), self.app.px
        b0 = self._resize_from
        view0 = "big" if self.expanded else "mini"
        if not self.docked:
            fake = (b0[0] - gap, b0[1], b0[0] - gap, b0[1])     # (a note whose right side is at b0's left edge)
            view, auto_big, hold = self._rule("right", fake, w, h, view0)
            pad.calendar_auto_big, pad.calendar_hold = auto_big, hold
            if view != view0:
                lw, lh = self._least_for(view)
                w, h = max(w, lw), max(h, lh)
            self.set_view(view)
            app.grow({CAL: (b0[0], b0[1], b0[0] + w, b0[1] + h)}, "drag", "resized", by_calendar=True)
            return
        note = geom.pad_box(pad)
        side = pad.calendar_side or _dock_side(note, b0)
        if side in ("right", "left"):
            old, now, was = note[3] - note[1], h, b0[3] - b0[1]
        else:
            old, now, was = note[2] - note[0], w, b0[2] - b0[0]
        if was == old or (was > old and now < old) or (was < old and now > old):     # level, or they meet
            if side in ("right", "left"):
                note = (note[0], note[1], note[2], note[1] + max(now, px(MIN_H)))
            else:
                note = (note[0], note[1], note[0] + max(now, px(MIN_W)), note[3])
        view, auto_big, hold = self._rule(side, note, w, h, view0)
        if view != view0:
            lw, lh = self._least_for(view)
            w, h = max(w, lw), max(h, lh)
        cal_box = calgeom.spot_box(note, side, w, h, gap)
        pad.calendar_side = side
        self._plan_flags = (auto_big, hold)
        self._grow_docked(note, side, view, cal_box, "drag", "resized")

    def _draw_grip(self):
        g, c = self.grip, getattr(self, "colors", None)
        if c is None:
            return
        g.configure(bg=c.bg)
        g.delete("all")
        size = int(g.cget("width"))
        dot = max(2, size // 6)
        step = dot + 1
        left = getattr(self, "_grip_left", False)
        for row in range(3):                 # the same corner dots as the note's (mirrored on the left)
            for col in range(3 - row):
                x, y = size - (col + 1) * step, size - (row + 1) * step
                if left:
                    x = size - dot - x
                g.create_rectangle(x, y, x + dot, y + dot, fill=c.border, outline="")

    def _move_start(self, event):
        if self.docked:                     # docked: dragging the calendar drags its note
            self._move = "note"
            self.nw._drag_start(event)
        else:
            self._move = (event.x_root - self.top.winfo_rootx(), event.y_root - self.top.winfo_rooty())
            app = self.app
            b = self.target_box or (self.top.winfo_rootx(), self.top.winfo_rooty(), 0, 0)
            ids = app.drag_group(CAL, bool(event.state & 0x20000)) - {CAL}   # the notes linked to it move along
            self._move_group = [(w, w.pad.x - b[0], w.pad.y - b[1]) for w in app.group_windows(CAL, ids)]
            self._move_places = {}
            self._snap_id = self._snap_hold = None
            app.moving = True
            app.motion.cancel({CAL} | {w.pad.id for w, _dx, _dy in self._move_group})

    def _move_to(self, event):
        if self._move == "note":
            self.nw._drag_move(event)
        elif self._move:                    # noted, and applied once at the next frame (as a note's
            self._move_pointer = (event.x_root, event.y_root, event.state)       # drag: v1.2.32)
            self.app.clock.request(self._apply_move)

    def _apply_move(self):
        if self._move and self._move != "note" and getattr(self, "_move_pointer", None) is not None:
            px_, py_, state = self._move_pointer
            dx, dy = self._move
            x, y = px_ - dx, py_ - dy
            if self.target_box is not None:
                app, group = self.app, self._move_group
                b = self.target_box
                self._snap_id = None
                if not state & 0x20000:             # Alt held: move freely
                    parts = [(x, y, x + b[2] - b[0], y + b[3] - b[1])] + \
                        [(x + ox, y + oy, x + ox + w.pad.width, y + oy + geom.shown_h(w.pad)) for w, ox, oy in group]
                    shape = geom.union(parts)
                    sx, sy, sid = app.snap(shape, {CAL} | {w.pad.id for w, _ox, _oy in group}, parts=parts)
                    x, y, self._snap_id = app.hold_snap(self, (x, y), (x + sx - shape[0], y + sy - shape[1]), sid)
                self._moved_to = [x, y]
                # its note moving along runs place() (<Configure>), which puts an undocked
                # calendar at calendar_pos: that is here now, not where the drag began
                self.nw.pad.calendar_pos = [x, y]
                self.move_to((x, y, x + b[2] - b[0], y + b[3] - b[1]))     # (target_box follows: space())
                self._move_places = {}
                for w, ox, oy in group:
                    if w.win.winfo_exists():
                        w.win.geometry(f"+{x + ox}+{y + oy}")
                        self._move_places[w] = (x + ox, y + oy)
            else:
                self._moved_to = [x, y]
                self.top.geometry("+%d+%d" % (x, y))

    def _move_end(self, _event=None):
        if winapi.painting():               # (let go while a frame paints: after it, not in the middle, v1.2.12)
            self.top.after(0, lambda: self._move_end(_event))
            return
        if self._move == "note":
            self._move = None
            self.nw._drag_end()
        elif self._move:
            clock = self.app.clock
            if clock.take(self._apply_move):        # let go before the next frame: the last place now
                self._apply_move()
            clock.flush_moves()
            self._move, self._move_pointer = None, None
            app = self.app
            app.moving = False
            places = {w: xy for w, xy in getattr(self, "_move_places", {}).items() if w.win.winfo_exists()}
            ids = {CAL} | {w.pad.id for w in places}
            snapped, self._snap_id = getattr(self, "_snap_id", None), None
            self._move_places, self._move_group = {}, []
            if app.prefs.auto_layout:               # #3B: it snaps to the nearest block of the grid
                if self.target_box is not None and getattr(self, "_moved_to", None):
                    self.nw.pad.calendar_pos = list(self._moved_to)
                app.arrange()
            elif self.target_box is not None and getattr(self, "_moved_to", None):
                app.settle_drop(ids, places=places)     # back in, clear of the rest (M1, M3)
            where = list(self.target_box[:2]) if self.target_box is not None else (
                getattr(self, "_moved_to", None) or [self.top.winfo_rootx(), self.top.winfo_rooty()])
            self._moved_to = None
            self.nw.pad.calendar_pos = where        # one saved spot for both views (R29)
            if snapped is not None:                     # M2: a snapped drop links to what it snapped to
                app.space_changed()
                app.link_drop(sorted(ids), snapped)
            app.settle_links()
            app.request_save()

    # -- months
    def next_month(self):
        self.hide_peek()
        self.holiday_card.hide()
        self._picked = None
        y, m = self.month
        self._page_to((y + 1, 1) if m == 12 else (y, m + 1))

    def prev_month(self):
        self.hide_peek()
        self.holiday_card.hide()
        self._picked = None
        y, m = self.month
        self._page_to((y - 1, 12) if m == 1 else (y, m - 1))

    def _away(self) -> bool:
        today = date.today()
        return self.month != (today.year, today.month)

    def _num_release(self, event):
        """The month's number clicked (not dragged): back to this month."""
        x, y = getattr(self, "_num_press", (None, None))
        self._num_press = (None, None)
        if x is None or abs(event.x_root - x) > 3 or abs(event.y_root - y) > 3:
            return
        if self._away():
            self.this_month()

    def _today_click(self):
        """The this-month icon: it does nothing while this month shows (it can't be seen then)."""
        today = date.today()
        if self.month != (today.year, today.month):
            self.this_month()

    def _more_menu(self, x=None, y=None) -> PopupMenu:
        """The head's ⋯: detach from / attach to the note. (v1.2.6, the user's trim: "this month" and
        big / small view are the head's own buttons, not here as well.)"""
        if x is None:
            b = self.btn_more
            x, y = b.winfo_rootx(), b.winfo_rooty() + b.winfo_height()
        menu = PopupMenu(self.app, self.top)
        menu.add(tr("menu_cal_detach" if self.docked else "menu_cal_attach"), self.toggle_lock,
                 icon=GLYPH["unlock" if self.docked else "lock"])
        menu.popup(x, y)
        return menu

    def _count_card(self, event, a, b):
        """While dragging across days: a small theme card by the mouse, "11/10 ~ 11/13 · 4 days"."""
        c, px = self.colors, self.app.px
        top = getattr(self, "_count_top", None)
        if top is not None and getattr(self, "_count_key", None) == (a, b) and top.winfo_ismapped():
            top.geometry(f"+{event.x_root + px(16)}+{event.y_root + px(18)}")      # (built: it moves)
            return
        self._count_key = (a, b)
        if top is None:
            top = self._count_top = tk.Toplevel(self.top)
            top.withdraw()
            top.overrideredirect(True)
            top.configure(bg=TIP_KEY)
            try:
                top.attributes("-transparentcolor", TIP_KEY)
            except tk.TclError:
                pass
            self._count_cv = tk.Canvas(top, bg=TIP_KEY, bd=0, highlightthickness=0)
            self._count_cv.pack()
        cv = self._count_cv
        cv.delete("all")
        pad, pady = px(10), px(6)
        span = f"{_date_label(a.isoformat())} ~ {_date_label(b.isoformat())} · "
        t1 = cv.create_text(pad, pady, anchor="nw", text=span, fill=c.fg, font=(UI_FONT, 9))
        cv.create_text(cv.bbox(t1)[2], pady, anchor="nw", text=tr("period_days", n=(b - a).days + 1),
                       fill=self._deep(), font=(UI_BOLD, 9, "bold"))
        x1, y1 = cv.bbox("all")[2:]
        w, h = x1 + pad, y1 + pady
        self._count_photo = ImageTk.PhotoImage(_rounded_card(w, h, px(7), c.bg, c.border), master=top)
        cv.configure(width=w, height=h)
        cv.tag_lower(cv.create_image(0, 0, anchor="nw", image=self._count_photo))
        top.geometry(f"+{event.x_root + px(16)}+{event.y_root + px(18)}")
        if not top.winfo_ismapped():
            top.deiconify()
            top.attributes("-topmost", True)
        top.lift()

    def _hide_count(self):
        self._count_key = None
        top = getattr(self, "_count_top", None)
        if top is not None:
            top.withdraw()

    def recolor(self, c):
        self.colors = c
        self.top.configure(bg=c.frame)              # (seen only as the 1 px border: edge 1)
        if self.edge == 0:                          # (DWM's edge, as the note's: one colour, active or not)
            winapi.set_border_color(self.top, c.frame)
        for w in (self.frame, self.grid, self.detail, self.detail_name, self.detail_text, self.head,
                  self.head_cv):
            w.configure(bg=c.bg)                    # the C look: the head is the page, like the note's date row
        self._draw_grip()
        self.detail_name.configure(fg=c.sunday)
        self.detail_text.configure(fg=c.fg)
        for b in (self.btn_prev, self.btn_next, self.btn_today, self.btn_size, self.btn_more, self.btn_close):
            b.recolor(c)
        self._draw_head(animated=False)
        self.draw()

    def destroy(self, animated=False):
        """Close it; ``animated``: it slides back towards its note, fading out, first."""
        self._end_morph(restore=False)      # (a morph's picture goes with it; no snap into view)
        self.app.motion.window_gone(CAL)    # a glide in progress stops (it takes up no space now)
        self.hide_peek()
        self._hide_count()
        self.holiday_card.hide()
        if self._click_job:
            self.grid.after_cancel(self._click_job)
            self._click_job = None
        try:
            anim.clock_of(self.grid).stop(self.grid)    # (a month sliding: its end would tidy a gone grid)
        except tk.TclError:
            pass
        if not animated or self._closing:
            anim.clock_of(self.top).stop(self.top)
            if self.top.winfo_exists():
                self.top.destroy()
            self.app.space_changed()
            return
        self._closing = True
        self.app.space_changed()            # closing: it takes up no space from here on
        try:
            self._xy = (self.top.winfo_x(), self.top.winfo_y())
        except tk.TclError:
            return
        self._slide(opening=False, done=lambda: self.top.winfo_exists() and self.top.destroy())


CalendarPopup._morph = None             # (phase 10: the morph's picture while one runs)

# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
