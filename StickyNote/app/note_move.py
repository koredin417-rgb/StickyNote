"""A note moved and resized, alone or with the notes it pulls along, part of NoteWindow
(split from ui_note.py, v1.2.22)."""
from __future__ import annotations

import time
import tkinter as tk
import math

from PIL import ImageDraw, ImageTk

import geom
import perf
import winapi
from store import TIDY_ORDERS
from texts import tr
from ui_picture import *  # noqa: F401,F403  (the parts before this one)

COVER_SLACK = 96        # px at 100 %: room a frozen note's picture keeps to grow into (v1.2.29: a canvas
                        # resized with its window every frame was drawn whole again, ~5 ms a frame for a group)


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


class MoveMixin:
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

    def _end_gesture(self) -> None:
        """A drag or resize still going (the left button held) ends where it is: a menu opening now takes
        the mouse, and the button's release would never reach the gesture (v1.2.26: the app stayed
        "moving" for good, a resized note kept its frozen picture)."""
        if getattr(self, "_drag", None) is not None or getattr(self, "_resize", None) is not None:
            self._drag_end()

    def _note_menu(self, x, y, rail=False) -> PopupMenu:
        """The note's one menu (right-click on the top row, and ⋯ with ``rail``: plus the format
        buttons a short note has no room for). v1.2.6 (the user's trim): only what no button on
        screen does; a view button shows here only while the note is too short for it."""
        self._end_gesture()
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
        self._end_gesture()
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
        """The 10 colours, then the personal ones (Settings), each once, upper case."""
        return list(dict.fromkeys(c.upper() for c in [p for _n, p in PALETTE] + list(self.app.prefs.custom_colors)))

    def color_menu(self):
        """The colour dot (phase 11): the palette under it; a click sets the memo's colour."""
        d = self.btn_color
        menu = PopupMenu(self.app, self.frame).swatches(self._swatch_colors(), self.note.color, self.set_color)
        menu.alpha(self.pad.transparency, self.app.prefs.transparency_all, self.set_transparency,   # (v1.2.19:
                   lambda on: self.app.set_transparency_all(on, self), paper=self.colors.bg)       # under them)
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
        for w in [self] + [o for o, _dx, _dy in self._group]:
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
        group = self._group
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
        if off is not None:                 # (its box goes along: dock_box, the place its calendar is put
            _bx, _by, ww, wh = self._wide_box   # beside at the release, was where the drag began)
            self._wide_box = (x + off[0], y + off[1], ww, wh)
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
        elif (dropped and wide_off is not None and set(dropped) == {self}
                and self._wide_back_in()):  # Settings' bigger window: back in at its size (v1.2.30)
            wide_off = None                 # (it is settled: no _settle_wide, which would put it there at once)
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
        if e:                               # (square corners: the window's colour is a 1 px border round the
            edge_bg = self.win.cget("bg")   # note; the picture, bigger than the note, draws it right and below)
            bars.append((cover.create_rectangle(0, 0, 0, 0, width=0, fill=edge_bg, tags=("edge_r",)),
                         lambda W, H: (W, 0, W + e, H + e)))
            bars.append((cover.create_rectangle(0, 0, 0, 0, width=0, fill=edge_bg, tags=("edge_b",)),
                         lambda W, H: (0, H, W + e, H + e)))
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
        lay(fw, fh)
        cover.lay = lay
        cover.room = (fw, fh)
        self._cover, self._cover_photos = cover, photos
        cover.place(x=e, y=e, width=fw, height=fh)  # (its own size, not the window's: _fit_cover)
        self.frame.pack_forget()

    def _fit_cover(self, W, H):
        """The frozen picture laid out for the size shown inside the note (W x H, the edge off). Its
        canvas keeps its size while the window changes and grows only in steps (COVER_SLACK): a canvas
        resized each frame is drawn again whole; one that keeps its size draws only what moved, and the
        window cuts off the rest."""
        cover = self._cover
        try:
            cw, ch = cover.room
            if W > cw or H > ch:
                slack = self.app.px(COVER_SLACK)
                cover.room = cw, ch = max(cw, W + slack), max(ch, H + slack)
                cover.place_configure(width=cw, height=ch)
            cover.lay(W, H)
        except tk.TclError:
            pass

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
        if self._clip is None or tuple(self._clip[2:]) != (w, h):
            e = self.edge
            self._fit_cover(w - 2 * e, h - 2 * e)   # (first: the one paint below shows them where they go)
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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
