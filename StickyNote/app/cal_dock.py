"""The calendar's size and place: beside its note (docked: which side, which view) or on its own,
and the lock (split from ui_calendar.py, v1.2.24)."""
from __future__ import annotations

import tkinter as tk
import calgeom
import geom
from geom import CAL
import winapi
from ui_views import *  # noqa: F401,F403  (the parts before this one)


_dock_side = calgeom.dock_side


class CalendarDockMixin:
    # -- size and position
    def _sizes(self):
        px = self.app.px
        if self.expanded:                           # the size the corner grip was dragged to, if any
            cw, ch = self.nw.pad.calendar_big_cell or BIG_CELL
            cw = min(max(cw, BIG_CELL_MIN[0]), BIG_CELL_MAX[0])
            ch = min(max(ch, BIG_CELL_MIN[1]), BIG_CELL_MAX[1])
            self.cell_w, self.cell_h, self.head_h = px(cw), px(ch), px(22)
        else:
            cw, ch = self.nw.pad.calendar_small_cell or SMALL_CELL
            cw = min(max(cw, SMALL_CELL_MIN[0]), SMALL_CELL_MAX[0])
            ch = min(max(ch, SMALL_CELL_MIN[1]), SMALL_CELL_MAX[1])
            self.cell_w, self.cell_h, self.head_h = px(cw), px(ch), px(20)
            head = getattr(self, "head", None)
            if head is not None:                    # the days fill the top bar's width: no empty sides
                head.update_idletasks()
                self.cell_w = max(self.cell_w, -(-(head.winfo_reqwidth() - 2 * px(4)) // 7))

    def box(self):
        """Where it is on the screen: (x0, y0, x1, y1)."""
        self.top.update_idletasks()
        x, y = getattr(self, "_xy", None) or (self.top.winfo_rootx(), self.top.winfo_rooty())
        w, h = self._size()
        return x, y, x + w, y + h

    def _size(self):
        """(width, height) on the screen: fit_size where it is given, else what it asks for."""
        self.top.update_idletasks()
        fw, fh = self.fit_size or (None, None)
        return fw or self.top.winfo_reqwidth(), fh or self.top.winfo_reqheight()

    def _fit_cells(self, rows):
        """Day cells that fill fit_size: its width over the 7 days, its height over this
        month's weeks (5 or 6: no empty strip under a short month), within the view's
        smallest and biggest cells."""
        fw, fh = self.fit_size
        px = self.app.px
        lo, hi = (BIG_CELL_MIN, BIG_CELL_MAX) if self.expanded else (SMALL_CELL_MIN, SMALL_CELL_MAX)
        self.top.update_idletasks()
        other_w = self.top.winfo_reqwidth() - self.grid.winfo_reqwidth()
        other_h = self.top.winfo_reqheight() - self.grid.winfo_reqheight() - self._detail_h()
        if fw:
            self.cell_w = min(max((fw - other_w) // 7, px(lo[0])), px(hi[0]))
        if fh:
            self.cell_h = min(max((fh - other_h - self.head_h) // rows, px(lo[1])), px(hi[1]))

    def _detail_h(self):
        return self.detail.winfo_reqheight() + self.app.px(6) if self.detail.winfo_ismapped() else 0

    def _chrome(self, flush=True):
        """(width, height) of all but the day cells (the top bar, the weekday row, margins).
        ``flush``: run the idle tasks first, so a change just made is measured."""
        if flush:
            self.top.update_idletasks()
        return (self.top.winfo_reqwidth() - self.cell_w * 7,
                self.top.winfo_reqheight() - self.cell_h * getattr(self, "_rows", 6) - self._detail_h())

    def least_size(self, flush=True):
        """Its smallest size in this view (the smallest day cells, six week rows): auto layout
        gives it as many whole tiles as that needs. ``flush=False``: measured as Tk last laid it
        out, running no idle tasks (move_to, inside Motion's frame loop)."""
        lo, px = BIG_CELL_MIN if self.expanded else SMALL_CELL_MIN, self.app.px
        other_w, other_h = self._chrome(flush)
        return other_w + 7 * px(lo[0]), other_h + 6 * px(lo[1])

    def most_size(self, flush=True):
        """Its biggest size in this view (the biggest day cells, six week rows): the grip stops there."""
        hi, px = BIG_CELL_MAX if self.expanded else SMALL_CELL_MAX, self.app.px
        other_w, other_h = self._chrome(flush)
        return other_w + 7 * px(hi[0]), other_h + 6 * px(hi[1])

    def place(self):
        """Docked: sit on the saved side of the note again (it moved), at the size it has. Undocked:
        where pad.calendar_pos says. It chooses nothing and never goes to another note; nothing
        before the calendar has a plan (target_box)."""
        b = self.target_box
        if b is None or getattr(self, "_closing", False):
            return
        pad = self.nw.pad
        w, h = b[2] - b[0], b[3] - b[1]
        if self.docked:
            note = tuple(self.nw.dock_box())        # (Settings' bigger window: beside it, not under it)
            x, y = calgeom.spot_box(note, pad.calendar_side or _dock_side(note, b), w, h, self.app._gap())[:2]
        else:                                   # (docked: no clamp, the pair slides in as one: settle_drop)
            x, y = pad.calendar_pos or b[:2]
            left, top_, right, bottom = self.app.area_of((int(x), int(y), int(x) + w, int(y) + h))
            x = min(max(int(x), left), max(left, right - w))
            y = min(max(int(y), top_), max(top_, bottom - h))
        x, y = int(x), int(y)
        if (x, y, x + w, y + h) != tuple(b) or (x, y) != getattr(self, "_xy", None):
            self.move_to((x, y, x + w, y + h))
        src = self.app.ring_source              # moving with a group: the line goes around it here
        if src is not None and src._group:
            self.app.ring.move(src._live_ring_boxes())

    def ride(self, x: int, y: int) -> None:
        """Docked, its note dragged: be at (x, y), the same size, in the frame's one window batch
        with the note (B6). It keeps its side and its offset; place() then finds it there."""
        b = self.target_box
        if b is None or getattr(self, "_closing", False):
            return
        x, y = int(x), int(y)
        anim.clock_of(self.top).move(self.top, x, y)
        self._xy = (x, y)
        self.target_box = (x, y, x + b[2] - b[0], y + b[3] - b[1])
        self.app.space_changed()

    def move_to(self, box) -> None:
        """Be exactly ``box`` (a plan's box: the end of a glide, or where one was stopped): its
        geometry, fit_size its size, target_box and least as place() keeps them. It does not
        choose a side or go to another note, and draws nothing: whoever changed its size or
        view drew it already (and set least then). It runs no idle tasks: Motion calls
        it inside its frame loop."""
        if getattr(self, "_closing", False):
            return
        x0, y0, x1, y1 = (int(v) for v in box)
        w, h = x1 - x0, y1 - y0
        top = self.top
        clock = anim.clock_of(top)
        if clock.active(top, "box") and not self.app.motion.drives(CAL):
            clock.stop(top, "box")              # still sliding out: it is put here instead
            self.apply_alpha(animated=False)    # (a glide Motion drives goes on: Motion lands it)
        self.fit_size = (w, h)
        top.geometry(f"{w}x{h}+{x0}+{y0}")
        self._xy = (x0, y0)
        self.target_box = (x0, y0, x1, y1)
        self.least = self.least_size(flush=False)
        pad = self.nw.pad
        note = _pad_box(pad)
        if self.docked:
            self._dock_offset = (x0 - note[0], y0 - note[1])
            self.side = "left" if _dock_side(note, self.target_box) == "left" else "right"
        else:
            self.side = "left" if x0 < pad.x else "right"
        self._place_grip()
        self.app.space_changed()

    def follow_note(self):
        """Its note's destination changed (it glides, or stopped gliding): docked, target_box
        is where it will be beside the note (kept from place())."""
        if self.docked and self._dock_offset is not None and self.target_box is not None:
            nx, ny = _pad_box(self.nw.pad)[:2]
            (ox, oy), b = self._dock_offset, self.target_box
            self.target_box = (nx + ox, ny + oy, nx + ox + b[2] - b[0], ny + oy + b[3] - b[1])
        self.app.space_changed()

    # -- docking: the side, the view and the box, as one plan
    def _least_for(self, view):
        """Its least size in ``view`` ("mini" or "big"), whichever it shows now."""
        big, px = view == "big", self.app.px
        lo = BIG_CELL_MIN if big else SMALL_CELL_MIN
        other_w, other_h = self._chrome()
        other_h += px(22 if big else 20) - self.head_h          # (the weekday row's height is the view's)
        return other_w + 7 * px(lo[0]), other_h + 6 * px(lo[1])

    def _rule(self, side, note, fw, fh, view0):
        """(view, auto_big, hold): the view it shows stays. Only the user's click (click_view) changes
        it: the mini is locked at its size and the big one capped, so a taller or shorter note no
        longer turns it big or mini (that flipped the calendar at every release of a note resize)."""
        return view0, False, None

    def _box_for(self, side, note, view):
        """The calendar's box on ``side`` of ``note`` in ``view``: matched to the note along the
        shared edge, at least its least size, the other side just wide (or tall) enough that
        its days are no more than 1.75 times longer than wide."""
        px = self.app.px
        lw, lh = self._least_for(view)
        lo, hi = (BIG_CELL_MIN, BIG_CELL_MAX) if view == "big" else (SMALL_CELL_MIN, SMALL_CELL_MAX)
        mw, mh = calgeom.match_size(side, note[2] - note[0], note[3] - note[1], lw, lh)
        chrome_w, chrome_h = lw - 7 * px(lo[0]), lh - 6 * px(lo[1])
        if side in ("right", "left"):
            cw, _ = calgeom.cap_ratio(px(lo[0]), (mh - chrome_h) / 6, "w")
            w, h = chrome_w + 7 * min(max(cw, px(lo[0])), px(hi[0])), mh
        else:
            _, ch = calgeom.cap_ratio((mw - chrome_w) / 7, px(lo[1]), "h")
            w, h = mw, chrome_h + 6 * min(max(ch, px(lo[1])), px(hi[1]))
        # never past its view's most size: beside a taller (wider) note it stays top (left) aligned
        w, h = min(w, chrome_w + 7 * px(hi[0])), min(h, chrome_h + 6 * px(hi[1]))
        return calgeom.spot_box(note, side, w, h, self.app._gap())

    def plan_dock(self, side: str | None = None, note_box=None, *, view: str | None = None, keep: bool = False):
        """(side, view, cal_box, clear): where the docked calendar goes against ``note_box`` (the
        owner's destination), in which view, and whether that box is free. ``side``: tried
        first (the saved one). ``keep``: stay on it whenever it fits a screen (a resize or view
        switch must not hop sides). ``view``: forced (the user's own click). No side fits any
        screen (G7): (None, "mini", a free spot for the mini, False). Saves calendar_side."""
        app, pad, gap = self.app, self.nw.pad, self.app._gap()
        note = tuple(note_box) if note_box is not None else tuple(self.nw.dock_box())
        areas = app.usable()
        obstacles = [s.box for s in app.space({pad.id, CAL})]
        view0 = "big" if self.expanded else "mini"
        cur = self._least_for(view0)
        fits, sizes = {}, {}
        for s in calgeom.SIDES:
            mw, mh = calgeom.match_size(s, note[2] - note[0], note[3] - note[1], *cur)
            v, auto_big, hold = (view, False, view) if view else self._rule(s, note, mw or cur[0], mh or cur[1], view0)
            b = self._box_for(s, note, v)
            fits[s], sizes[s] = (v, auto_big, hold, b), (b[2] - b[0], b[3] - b[1])
        center = geom.center(self.target_box) if self.target_box is not None else None
        given = side if side in calgeom.SIDES else None
        home = pad.calendar_home if pad.calendar_home in calgeom.SIDES else None
        chosen, clear = None, False
        if (home and home != given and geom.fits_one(fits[home][3], areas)    # (v1.2.21: it left its own side
                and geom.is_free(fits[home][3], areas, obstacles, gap)):       # for lack of room: back now)
            chosen, clear = home, True
        elif given and geom.fits_one(fits[given][3], areas) and (
                keep or geom.is_free(fits[given][3], areas, obstacles, gap)):
            chosen, clear = given, geom.is_free(fits[given][3], areas, obstacles, gap)
        else:
            chosen, clear = calgeom.choose_side(note, center, sizes, areas, obstacles, gap)
            if given and not clear and geom.fits_one(fits[given][3], areas):
                chosen = given
        if chosen is None:                                  # G7: undock at the nearest free spot
            lw, lh = self._least_for("mini")
            origin = calgeom.spot_box(note, "right", lw, lh, gap)[:2]
            b, _how = app.find_spot(lw, lh, origin, exclude=(CAL, pad.id) if note_box is not None else (CAL,),
                                    avoid=(note,) if note_box is not None else ())
            return None, "mini", b, False
        v, auto_big, hold, b = fits[chosen]
        pad.calendar_side = chosen
        if home is None:                    # (its first side is its own; the user's lock sets it later)
            pad.calendar_home = chosen
        self._plan_flags = (auto_big, hold)
        return chosen, v, b, clear

    def set_view(self, view: str) -> None:
        """Both ``expanded`` flags, then what toggle_expand redraws, then least (Global Constraints)."""
        big = view == "big"
        pad = self.nw.pad
        if big == self.expanded:
            pad.calendar_expanded = big
            return
        self.expanded = pad.calendar_expanded = big
        self._show_size_button()
        self._sizes()
        self.detail_text.configure(wraplength=self.cell_w * 7)
        self._show_state()
        self.draw()
        self.least = self.least_size()

    def take_plan(self, side, view) -> None:
        """Adopt the view (and its auto-big flag and hold) of a plan_dock result."""
        if side is None:
            return
        pad = self.nw.pad
        pad.calendar_auto_big, pad.calendar_hold = getattr(self, "_plan_flags",
                                                           (pad.calendar_auto_big, pad.calendar_hold))
        self.set_view(view)

    def undock_to(self, cal_box) -> None:
        """G7: it undocks (mini view) at ``cal_box``; the caller moves it there."""
        pad = self.nw.pad
        self.docked = pad.calendar_docked = False
        self.set_view("mini")
        self._dock_offset = None
        self._show_state()
        self.app.space_changed()
        pad.calendar_pos = list(cal_box[:2])

    def _undocked_box(self):
        """Opening undocked: at calendar_pos (else calendar_big_pos, else beside its note), at its own size."""
        pad, app = self.nw.pad, self.app
        self.fit_size = None
        self.top.geometry("")
        w, h = self._size()
        pos = pad.calendar_pos or pad.calendar_big_pos
        if pos is None:
            note, gap, areas = geom.pad_box(pad), app._gap(), app.usable()
            boxes = [calgeom.spot_box(note, s, w, h, gap) for s in calgeom.SIDES]
            box = next((b for b in boxes if geom.fits_one(b, areas)), boxes[0])
            pos = box[:2]
        x, y = int(pos[0]), int(pos[1])
        left, top_, right, bottom = app.area_of((x, y, x + w, y + h))
        x, y = min(max(x, left), max(left, right - w)), min(max(y, top_), max(top_, bottom - h))
        if pad.calendar_pos is None:
            pad.calendar_pos = [x, y]
        return x, y, x + w, y + h

    def open(self, how: str = "user") -> None:
        """Opening (built withdrawn; this plans it and shows it). ``how``: "user" (pushes, offers
        Undo), "start" (docked: one grow; undocked: move_to), "language" (move_to, no push)."""
        app, pad = self.app, self.nw.pad
        label = "calendar_opened" if how == "user" else None
        box = None
        if self.docked:
            side, view, cal_box, _clear = self.plan_dock(side=pad.calendar_side)
            if side is not None:
                self.take_plan(side, view)
                note = geom.pad_box(pad)
                if how == "language" or self.nw._wide:     # (in Settings: beside its window, nothing pushed)
                    self.move_to(cal_box)
                else:
                    app.grow({pad.id: geom.union([note, cal_box])}, "app", label, by_calendar=True,
                             parts={pad.id: (note, cal_box)})
                self.reveal()
                return
            self.undock_to(cal_box)
            box = cal_box
        if box is None:
            box = self._undocked_box()
        if how == "user":
            app.grow({CAL: box}, "app", label, by_calendar=True)
        else:
            self.move_to(box)
        self.reveal()

    def reveal(self) -> None:
        """Show it where its plan put it (target_box), sliding out and fading in."""
        b = self.target_box
        if b is None or getattr(self, "_closing", False):
            return
        top = self.top
        self.fit_size = (b[2] - b[0], b[3] - b[1])
        self.draw()
        self.move_to(b)
        top.update_idletasks()
        self.least = self.least_size()
        top.attributes("-alpha", 0.0)       # it slides out from beside its note, fading in
        top.deiconify()
        top.update_idletasks()
        if not self._rounded:
            self._rounded = True
            if self.edge == 0 and not winapi.round_corners(top):
                self.edge = 1
                self.frame.pack_configure(padx=1, pady=1)
                self.head_cv.configure(height=self._head_h())
        if self.edge == 0:
            winapi.set_border_color(top, self.colors.frame)
        winapi.set_owner(top, self.nw.win)
        top.attributes("-topmost", self.nw.pad.pinned)
        top.lift()
        self._place_grip()
        self._slide(opening=True)

    def _show_state(self):
        self._place_grip()

    def _place_grip(self):
        """The size grip (big view only: the mini is locked at its size): bottom right, or bottom
        left when it is docked on the note's left (that side moves as it grows, so the grip stays
        under the mouse)."""
        grip = getattr(self, "grip", None)
        if grip is None:
            return
        if not self.expanded:
            grip.place_forget()
            return
        on_left = self.docked and getattr(self, "side", "right") == "left"
        inset = 0 if self.edge else self.app.px(3)         # in from a corner DWM rounds
        if on_left:
            grip.place(relx=0, rely=1, anchor="sw", x=inset, y=-inset)
        else:
            grip.place(relx=1, rely=1, anchor="se", x=-inset, y=-inset)
        if on_left != getattr(self, "_grip_left", None):
            self._grip_left = on_left
            grip.configure(cursor="size_ne_sw" if on_left else "size_nw_se")
            self._draw_grip()
        tk.Misc.tkraise(grip)

    # -- one plan for the docked pair (a match, a view switch, a resize)
    def _grow_docked(self, note, side, view, cal_box, mode, label) -> None:
        """The docked pair becomes ``note`` and ``cal_box`` (from plan_dock) in one grow. ``side``
        None (G7): the calendar undocks to ``cal_box`` in that same grow."""
        app, pad = self.app, self.nw.pad
        if self.nw._wide and side is not None:  # Settings' bigger window: the calendar moves, beside it;
            self.take_plan(side, view)          # nothing is pushed and the pad keeps its size (the user's call)
            app.motion.run({CAL: tuple(cal_box)})
            return
        parts = {pad.id: (note, cal_box)}
        if side is None:
            app.grow({pad.id: note, CAL: cal_box}, mode, label, by_calendar=True, parts=parts)
            self.undock_to(cal_box)
            return
        self.take_plan(side, view)
        app.grow({pad.id: geom.union([note, cal_box])}, mode, label, by_calendar=True, parts=parts)

    def refit(self, note, mode="app", label="resized") -> None:
        """Docked: its note is (going to be) ``note``: match it, pick the view, one grow."""
        if not self.docked or self.target_box is None or getattr(self, "_closing", False):
            return
        side, view, cal_box, _clear = self.plan_dock(side=self.nw.pad.calendar_side, note_box=note, keep=True)
        self._grow_docked(tuple(note), side, view, cal_box, mode, label)

    def settle_view(self) -> None:
        """After its note was resized: match it again and pick the view by the stretch rule. In auto
        layout the grid plan decides: it applies ``grid_view`` (set by App's adapter; unset, for
        instance right after set_language rebuilt the calendar: the view stays) and runs no grow."""
        if self.app.prefs.auto_layout:
            view = getattr(self, "grid_view", None)
            if view in ("mini", "big"):
                self.set_view(view)
            return
        if self.docked and self.target_box is not None:
            old, was_big = tuple(self.target_box), self.expanded
            self.refit(geom.pad_box(self.nw.pad))
            if was_big and not self.expanded:       # P4: back to mini gives its room back
                self._gave_room(old)

    def _gave_room(self, old) -> None:
        """P4: it got smaller than ``old`` (its box before): the notes it moved go back."""
        new = self.target_box
        if new is not None and old is not None and (new[2] - new[0] < old[2] - old[0]
                                                    or new[3] - new[1] < old[3] - old[1]):
            self.app.give_back(toward=tuple(new))

    def toggle_lock(self):
        """Lock on: the calendar (small or big) sits beside its note and moves with it.
        Off: it stays where it is and can be dragged by its top row."""
        app, pad = self.app, self.nw.pad
        if self.target_box is None:
            return
        if not self.docked:
            owner, toward = self._dock_owner()
            if owner is not self.nw:            # it sits beside another note now: that note takes it
                self.rehome(owner)              # (and its calendar icon: App.calendar_buttons)
                pad = owner.pad
            if toward is not None:              # on the side it is on now, not the one saved before
                pad.calendar_side = pad.calendar_home = toward      # (its own side from now on, v1.2.21)
            side, view, cal_box, _clear = self.plan_dock(side=pad.calendar_side)
            if side is None:                    # G7: nothing fits, so it stays where it is
                return
            self.take_plan(side, view)
            note = geom.pad_box(pad)
            app.grow({pad.id: geom.union([note, cal_box])}, "app", "calendar_opened", by_calendar=True,
                     parts={pad.id: (note, cal_box)})
            self.docked = pad.calendar_docked = True
            self._dock_offset = (cal_box[0] - note[0], cal_box[1] - note[1])
            self.side = "left" if side == "left" else "right"
        else:
            self.docked = pad.calendar_docked = False
            self._dock_offset = None
            pad.calendar_pos = list(self.target_box[:2])
        self._show_state()
        app.space_changed()
        app.request_save()
        app.arrange_soon()                  # auto layout: a docked calendar takes tiles, a free one not

    def _dock_owner(self):
        """(note, side): locking it again, the shown note it sits beside (left or right of it,
        rows shared, within the magnet's reach) takes it, the nearest one, its own note first
        on a tie; ``side`` is where the calendar is from that note. None beside: its own note,
        on its saved side (side None)."""
        app = self.app
        cb = tuple(self.target_box)
        reach = app.px(SNAP_REACH) + app._gap()
        best = None
        for w in app.windows.values():
            if w._closing or getattr(w, "minimized", False) or w.win.state() != "normal":
                continue
            nb = geom.pad_box(w.pad)
            rows = min(cb[3], nb[3]) - max(cb[1], nb[1])
            if rows <= 0:
                continue
            dx = max(0, nb[0] - cb[2], cb[0] - nb[2])
            if dx > reach:
                continue
            key = (dx, w is not self.nw, -rows)
            if best is None or key < best[0]:
                side = "left" if cb[0] + cb[2] < nb[0] + nb[2] else "right"
                best = (key, w, side)
        return (best[1], best[2]) if best else (self.nw, None)


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
