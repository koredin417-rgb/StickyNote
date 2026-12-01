"""The calendar's view change, mini <-> big: its box grows or shrinks and the new view fades in
(split from ui_calendar.py, v1.2.24)."""
from __future__ import annotations

import time
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk
import calgeom
import geom
from geom import CAL
import winapi
from texts import tr
from ui_views import *  # noqa: F401,F403  (the parts before this one)
from shots import capture


MORPH_FADE_MS = anim.FAST       # phase 10: the old view's picture fades off the new view this fast
CAL_MORPH_MS = anim.LONG        # ... after growing or shrinking to the new view's box over this
MORPH_IN = (0.1, 0.7)            # the new view fades in over this part of the zoom (the old one out)
DWM_RADIUS = 8                   # Windows 11's corner radius for a window (px at 100 %): the card's corners


class _Morph:
    """Phase 10: the calendar zooms as one card (the user's pick, option C of four): the card's box
    glides from the old size to the new, out from the edge it shares with the note, and the calendar
    scales with it, the old view crossfading into the new one, both drawn to the card's size. Its
    corners are rounded as the calendar's own (DWM's), on every frame (the user: square corners would
    pop out mid-way). The new view's picture is taken once it is drawn. Its window never changes size: it spans
    the screen's work area, shows only the card (a window region, moved each frame: a colour-keyed
    window did not show on the user's screen at all), is click-through, and the card is drawn inside
    it. A window resized every frame showed black until Tk painted it again (the user: black boxes
    while the calendar grew and shrank). It is painted, on the card's paper, before it shows."""

    def __init__(self, cal, img, alpha):
        self.radius = cal.app.px(DWM_RADIUS) if getattr(cal, "edge", 1) == 0 else 0
        w0, h0 = img.size
        self.bg = img.getpixel((w0 // 2, h0 - 3))           # the card's paper (the bottom margin)
        img = self.paper_corners(img)
        self.cal, self.img, self.alpha, self.frames = cal, img, alpha, 0
        self.new = None                     # the new view's picture, once it is drawn (click_view)
        self.k = 0.0
        self.half = img.resize((max(1, img.width // 2), max(1, img.height // 2)), Image.BOX)
        edge = img.getpixel((0, h0 // 2))
        self.edge = edge if edge != self.bg else None       # its 1 px border, when it has one
        t = cal.top
        w, h = img.size
        x0, y0 = t.winfo_rootx(), t.winfo_rooty()
        ax0, ay0, ax1, ay1 = cal.app.area_of((x0, y0, x0 + w, y0 + h))
        ax0, ay0 = min(ax0, x0), min(ay0, y0)
        ax1, ay1 = max(ax1, x0 + w), max(ay1, y0 + h)
        self.area = (ax0, ay0, ax1, ay1)
        paper = "#%02x%02x%02x" % tuple(self.bg[:3])
        top = self.top = tk.Toplevel(t)
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg=paper)
        self.cv = tk.Canvas(top, bd=0, highlightthickness=0, bg=paper, width=ax1 - ax0, height=ay1 - ay0)
        self.cv.pack(fill="both", expand=True)
        self.photo = ImageTk.PhotoImage(img, master=top)
        self.item = self.cv.create_image(x0 - ax0, y0 - ay0, anchor="nw", image=self.photo)
        self.size, self.at = (w, h), (x0, y0)
        top.geometry(f"{ax1 - ax0}x{ay1 - ay0}+{ax0}+{ay0}")
        top.attributes("-alpha", 0.0)                       # (painted unseen, then shown)
        top.attributes("-topmost", bool(t.attributes("-topmost")))
        top.deiconify()
        top.update_idletasks()
        winapi.clip_rect(top, x0 - ax0, y0 - ay0, x0 - ax0 + w, y0 - ay0 + h, self.radius)
        top.lift(t)
        winapi.paint_now(top)
        top.attributes("-alpha", min(alpha, 0.999))        # (click-through: below 1.0, layered by Tk
        winapi.set_click_through(top, True)                 # first: winapi.set_click_through)

    def paper_corners(self, img):
        """``img`` (a picture of the calendar) with its four corners outside DWM's rounding in the
        card's paper: on the screen they come out black, and scaled up as the card grew they were
        bigger than the card's rounding (the user: black at the corners while it expanded)."""
        if not self.radius:
            return img                      # (a little past the rounding, every half-black pixel paper: one
        return fill_corners(img.copy(), self.radius + 2, self.bg, threshold=8)   # showed as a dotted ring)

    @staticmethod
    def _scaled(src, half, w, h):
        """``src`` drawn to w x h (from its half-size copy once that is big enough: quicker)."""
        if (w, h) == src.size:
            return src
        if half is not None and w <= half.width and h <= half.height:
            src = half
        return src.resize((w, h), Image.BILINEAR)

    def frame(self, w, h, k):
        """The card at w x h, ``k`` (0..1) of the way: both views scaled to it, the old one
        crossfading into the new one."""
        lo, hi = MORPH_IN
        a = 0.0 if self.new is None else min(1.0, max(0.0, (k - lo) / (hi - lo)))
        old = None if a >= 1.0 else self._scaled(self.img, self.half, w, h)
        new = None if a <= 0.0 else self._scaled(self.new, None, w, h)
        im = old if new is None else new if old is None else Image.blend(old, new, a)
        if self.edge is not None and w > 2 and h > 2:
            ImageDraw.Draw(im).rectangle((0, 0, w - 1, h - 1), outline=self.edge)
        return im

    def place(self, x, y, w, h, k=None):
        x1, y1 = round(x + w), round(y + h)     # edges rounded, not place and size apart: the edge that
        x, y = round(x), round(y)               # stays (by the note) wobbled by a pixel (the user: jitter)
        w, h = max(1, x1 - x), max(1, y1 - y)
        k = self.k if k is None else k
        if (w, h) != self.size or k != self.k:
            if (w, h) != self.size:
                self.photo._PhotoImage__photo.configure(width=w, height=h)
            self.size, self.k = (w, h), k
            self.photo.paste(self.frame(w, h, k))
        cx, cy = x - self.area[0], y - self.area[1]
        self.cv.coords(self.item, cx, cy)
        winapi.clip_rect(self.top, cx, cy, cx + w, cy + h, self.radius)
        self.at = (x, y)


class CalendarMorphMixin:
    def _head_double(self, _event=None):
        """A double-click on the head (not on a day: that makes a memo) switches small <-> big."""
        self.toggle_expand()
        return "break"

    def _show_size_button(self):
        """The expand button shows what a click does next: big from small, small from big."""
        b = getattr(self, "btn_size", None)
        if b is not None:
            big = getattr(self, "expanded", False)
            b.set_glyph(GLYPH["shrink"] if big else GLYPH["expand"])
            b.tooltip.text = tr("menu_cal_small" if big else "menu_cal_big")

    def toggle_expand(self):
        """The big month view with each day's memo titles, and back to the small one."""
        self.click_view("mini" if self.expanded else "big")

    def click_view(self, view: str) -> None:
        """The user's own click on a view (phase 10: one morph). A picture of the view as it is, in a
        click-through window over the calendar, follows the calendar's box while it glides to the
        new view's size (scaled each frame, the live calendar hidden under it), then fades away over
        the live new view. Reduced: the box jumps under that fade. Off, or nothing to picture: the
        switch at once."""
        self._end_morph()
        top = self.top
        try:
            a0 = _alpha(top)
            shown = self.target_box is not None and top.winfo_ismapped() and a0 > 0.05
        except tk.TclError:
            shown = False
        snap = None
        if shown and not getattr(self, "_closing", False) and self.app.clock.mode != "off":
            try:
                snap = winapi.snapshot(top, drawn=True)     # (its own drawing: ~1 ms, PrintWindow ~10)
            except Exception:               # (no picture: the plain switch)
                snap = None
        if not snap:
            self._click_view_now(view)
            return
        w, h, raw = snap
        img = Image.frombuffer("RGB", (w, h), raw, "raw", "BGRX", 0, 1).copy()
        try:
            m = self._morph = _Morph(self, img, a0)
        except tk.TclError:
            self._morph = None
            self._click_view_now(view)
            return
        self._dipping = True                # (hovering meanwhile does not take the see-through over)
        stop_animation(top, "alpha")
        top.attributes("-alpha", 0.0)       # the live calendar, under the picture, out of sight
        self._click_view_now(view)
        b0 = (*m.at, w, h)                  # (where the small one was: the live one has moved already)
        goal = self.target_box
        if goal is None:
            self._end_morph()
            return
        clock = anim.clock_of(top)

        def new_view():                     # the live calendar in its new view, once it has that size
            if m.new is None:
                g = self.target_box or goal
                try:
                    if (top.winfo_width(), top.winfo_height()) == (g[2] - g[0], g[3] - g[1]):
                        winapi.paint_now(top)   # (laid out first: else the old head's buttons were in it)
                        img = capture(top)
                        if img is not None:
                            m.new = m.paper_corners(img)
                except tk.TclError:
                    pass
        try:                                # its new size taken now, so the new view's picture is ready
            top.update_idletasks()          # before the first frame (taken mid-way, its paint and capture
        except tk.TclError:                 # were a hitch: the user saw jitter in the middle)
            pass
        new_view()
        began = time.perf_counter()

        def step(k):
            new_view()
            g = self.target_box or goal         # (re-planned meanwhile: where it goes now)
            b1 = (g[0], g[1], g[2] - g[0], g[3] - g[1])
            u = min(1.0, (time.perf_counter() - began) * 1000 / CAL_MORPH_MS)   # (the fade: by time, not
            m.place(*(a + (b - a) * k for a, b in zip(b0, b1)), k=u)            # the eased box, quick at first)

        def settled():                      # the live calendar is where the picture went: show it
            if self._morph is not m:
                return
            if self.app.motion.drives(CAL):
                clock.request(settled)
            else:
                self._finish_morph(m)
        if self.app.clock.mode == "reduced":    # the box jumps under the fade: the old view not stretched
            clock.request(settled)
            return
        animate(m.top, "morph", CAL_MORPH_MS, step, settled, kind="move")

    def _finish_morph(self, m):
        """The box is where it goes: the live new view shows again, and the picture fades off it."""
        self._dipping = False
        if getattr(m, "at", None) is not None and self.app.clock.mode != "reduced":
            m.place(*m.at, *m.size, k=1.0)          # (the new view whole on the card before it goes; Reduced:
                                                    # the card never grew, so the old view fades where it was,
                                                    # never the new one squashed into its size, v1.2.26)
        self.apply_alpha(animated=False)

        def step(k):
            m.top.attributes("-alpha", m.alpha * (1 - k))
        animate(m.top, "alpha", MORPH_FADE_MS, step, lambda: self._end_morph(m), kind="fade")

    def _end_morph(self, m=None, restore=True):
        """The picture goes now (the morph ended, a new click, the calendar closing)."""
        cur = getattr(self, "_morph", None)
        if cur is None or (m is not None and m is not cur):
            return
        self._morph = None
        try:
            cur.top.destroy()
        except tk.TclError:
            pass
        if getattr(self, "_dipping", False):
            self._dipping = False
            if restore and not getattr(self, "_closing", False):
                self.apply_alpha(animated=False)

    def _click_view_now(self, view: str) -> None:
        """The switch itself: the choice is held (calendar_hold) until the stretch rule agrees with it."""
        self.hide_peek()
        app, pad = self.app, self.nw.pad
        pad.calendar_hold, pad.calendar_auto_big = view, False
        if self.target_box is None:
            self.set_view(view)
            return
        before = tuple(self.target_box)
        if self.docked:
            note = tuple(self.nw.dock_box())
            if view == "big" and pad.calendar_side in calgeom.SIDES:
                # a view switch must not hop sides (plan_dock's keep needs the whole big box on the
                # screen, so near an edge it moved below or across): big on its own side, then no
                # bigger than the room there (below), or mini when not even its least fits
                side, v, cal_box = pad.calendar_side, "big", self._box_for(pad.calendar_side, note, "big")
                self._plan_flags = (False, "big")       # (what plan_dock sets for a forced view)
            else:
                side, v, cal_box, _clear = self.plan_dock(side=pad.calendar_side, view=view, keep=True)
            if view == "big" and side is None:             # no side has room for big: it stays mini, docked
                pad.calendar_hold = None                    # (a view click never undocks it: G7 is for a mini
                side, v, cal_box, _clear = self.plan_dock(side=pad.calendar_side, view="mini", keep=True)  # that fits nowhere)
            lift = None
            if view == "big" and side is not None:         # big goes no further than the room on its side
                a = app.area_of(note)                       # (the note's own screen: the big box's centre may be on
                # near a screen edge (any side, a corner): the pair slides in just far enough that the big
                # view fits, its side kept (the user: expanding in a corner, or by the left edge, was
                # blocked); back to mini, it slides back where it was. In Settings its bigger window slides
                # (the pad stays where it is: Back puts the note there)
                u = geom.union([note, cal_box])
                if u[2] - u[0] <= a[2] - a[0] and u[3] - u[1] <= a[3] - a[1]:
                    dx = max(a[0] - u[0], min(0, a[2] - u[2]))
                    dy = max(a[1] - u[1], min(0, a[3] - u[3]))
                    if dx or dy:
                        if self.nw._wide:
                            self.nw._shift_wide(dx, dy)
                        else:
                            lift = (note[0], note[1])
                        note = (note[0] + dx, note[1] + dy, note[2] + dx, note[3] + dy)
                        cal_box = (cal_box[0] + dx, cal_box[1] + dy, cal_box[2] + dx, cal_box[3] + dy)
                rw = (cal_box[2] - a[0]) if side == "left" else (a[2] - cal_box[0])
                rh = (cal_box[3] - a[1]) if side == "above" else (a[3] - cal_box[1])
                lw, lh = self._least_for("big")
                if lw > rw or lh > rh:                      # not even its least fits: it stays mini
                    pad.calendar_hold = None
                    side, v, cal_box, _clear = self.plan_dock(side=pad.calendar_side, view="mini", keep=True)
                elif cal_box[2] - cal_box[0] > rw or cal_box[3] - cal_box[1] > rh:
                    cal_box = calgeom.spot_box(note, side, min(cal_box[2] - cal_box[0], rw),
                                               min(cal_box[3] - cal_box[1], rh), app._gap())
            if view == "mini" and v == "mini" and not self.nw._wide:     # back where it slid in from, if it
                was = getattr(self, "_lifted", None)                    # was not moved since
                self._lifted = None
                if was is not None and was[0] == pad.id and was[3:] == (pad.x, pad.y):
                    w_, h_ = note[2] - note[0], note[3] - note[1]
                    note = (was[1], was[2], was[1] + w_, was[2] + h_)
                    side, v, cal_box, _clear = self.plan_dock(side=pad.calendar_side, note_box=note, view="mini",
                                                              keep=True)
            if lift is not None and v == "big":
                self._lifted = (pad.id, lift[0], lift[1], note[0], note[1])
            self._grow_docked(note, side, v, cal_box, "app", "resized")
        else:
            b = self.target_box
            self.fit_size = None
            self.top.geometry("")
            self.set_view(view)
            w, h = self._size()
            x, y = b[0], b[1]
            left, top_, right, bottom = app.area_of((x, y, x + w, y + h))
            if view == "big":
                lw, lh = self._least_for("big")
                if lw > right - left or lh > bottom - top_:     # not even its least fits: it stays mini
                    pad.calendar_hold = None
                    self.set_view("mini")
                    w, h = self._size()
                else:
                    w, h = min(w, right - left), min(h, bottom - top_)
            x, y = min(max(x, left), max(left, right - w)), min(max(y, top_), max(top_, bottom - h))
            app.grow({CAL: (x, y, x + w, y + h)}, "app", "resized", by_calendar=True)
            pad.calendar_pos = [x, y]
        self._gave_room(before)
        app.request_save()
        app.arrange_soon()                  # auto layout: its column takes its new width


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
