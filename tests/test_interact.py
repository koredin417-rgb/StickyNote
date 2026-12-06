"""Phase 4: drag and resize do one unit of work per display frame, through the window batch."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import winapi
from _support import Spy, close_app, make_app, patched, pump

ALT = 0x20000


def ev(x, y, state=0):
    return SimpleNamespace(x_root=int(x), y_root=int(y), x=0, y=0, widget=None, state=state)


class InteractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy(), timeout=2)
        pump(self.app, timeout=t)

    def group_of_three(self):
        a = self.nw
        b = self.app.new_window(a)
        self.settle()
        c = self.app.new_window(b)
        self.settle()
        self.assertGreaterEqual(len(self.app.group_windows(a.pad.id)), 3)
        return a, b, c

    def frame(self):
        """Run the event loop until the clock has done its next frame."""
        clock = self.app.clock
        pump(self.app, lambda: not clock._requests and not clock._moves, timeout=0.5)

    # ---- Task 1
    def test_one_apply_per_frame(self):
        nw = self.nw
        x, y = nw.pad.x + 60, nw.pad.y + 10
        nw._drag_start(ev(x, y))
        with patched(self.app, "snap", Spy(wraps=self.app.snap)) as spy:
            nw._drag_move(ev(x + 10, y))
            nw._drag_move(ev(x + 20, y))
            nw._drag_move(ev(x + 30, y + 5))
            self.assertEqual(spy.call_count, 0)        # nothing until the frame
            self.frame()
            self.assertEqual(spy.call_count, 1)
        self.assertEqual(nw._drag_pt, (x + 30, y + 5))
        nw._drag_end(ev(x + 30, y + 5))
        self.settle()

    def test_group_moves_in_one_batch(self):
        a, b, c = self.group_of_three()
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y))
        with patched(winapi, "defer_move", Spy(wraps=winapi.defer_move)) as spy:
            a._drag_move(ev(x + 15, y + 9))
            self.frame()
        hwnds = {winapi.hwnd_of(w.win) for w in self.app.group_windows(a.pad.id)}
        self.assertEqual(spy.call_count, 1)
        moved = {m[0] for m in spy.calls[0][0][0]}
        self.assertTrue(hwnds <= moved, (hwnds, moved))
        a._drag_end(ev(x + 15, y + 9))
        self.settle()

    def test_release_flushes_latest_pointer(self):
        nw = self.nw
        x0, y0 = nw.pad.x, nw.pad.y
        x, y = x0 + 60, y0 + 10
        nw._drag_start(ev(x, y, ALT))
        nw._drag_move(ev(x + 40, y + 30, ALT))
        nw._drag_move(ev(x + 80, y + 60, ALT))
        nw._drag_end(ev(x + 80, y + 60, ALT))          # let go before the frame
        self.settle()
        self.assertEqual((nw.pad.x, nw.pad.y), (x0 + 80, y0 + 60))

    def test_resize_one_plan_per_frame(self):
        nw = self.nw
        g = nw.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        w0 = nw.win.winfo_width()
        nw._resize_start(ev(x, y, ALT))
        with patched(self.app, "plan_resize", Spy(wraps=self.app.plan_resize)) as spy:
            nw._resize_move(ev(x + 10, y + 4, ALT))
            nw._resize_move(ev(x + 20, y + 8, ALT))
            nw._resize_move(ev(x + 30, y + 12, ALT))
            self.assertEqual(spy.call_count, 0)
            self.frame()
            self.assertEqual(spy.call_count, 1)
        pump(self.app, timeout=0.1)
        self.assertEqual(nw._clip[2], w0 + 30)              # (alone: its picture, laid out for that size,
        self.assertEqual(nw.pad.width, w0 + 30)             # its window exactly that: never bigger, never
        self.assertEqual(nw.win.winfo_width(), w0 + 30)     # screen-big, v1.2.11)
        nw._drag_end(ev(x + 30, y + 12, ALT))
        self.settle()
        self.assertEqual(nw.win.winfo_width(), w0 + 30)     # (let go: the window is that size again)
        self.assertIsNone(nw._cover)

    def test_live_plan_matches_per_event(self):
        a, b, c = self.group_of_three()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y, ALT))                  # a alone: the notes in line are pushed live
        for k in range(1, 6):
            a._resize_move(ev(x + 25 * k, y + 15 * k, ALT))
            if k % 2:
                self.frame()
        self.frame()
        final = a._now[a.pad.id]                        # the box the drag put it at
        plan = self.app.plan_resize({a.pad.id: tuple(final)}, a._resize_shapes)
        self.assertTrue(len(a._now) > 1, "nothing was pushed: the test does not test")
        for sid, box in a._now.items():
            if sid != a.pad.id:
                self.assertEqual(tuple(box), tuple(plan.boxes[sid]))
        a._drag_end(ev(x + 125, y + 75, ALT))
        self.settle()


class QuietGestureTest(InteractTest):
    """Task 2: while a gesture runs, notes skip the save and layout work their <Configure> does."""

    def test_one_apply_per_frame(self):            # (the parent's tests run once, in InteractTest)
        pass

    test_group_moves_in_one_batch = test_release_flushes_latest_pointer = test_one_apply_per_frame
    test_resize_one_plan_per_frame = test_live_plan_matches_per_event = test_one_apply_per_frame

    def test_frozen_note_lays_out_once(self):
        a, b, c = self.group_of_three()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        spies = {}
        a._resize_start(ev(x, y))
        for o in (b, c):
            spies[o] = Spy(wraps=o._arrange_chrome)
            o._arrange_chrome = spies[o]
        frozen = set()
        for k in range(1, 5):
            a._resize_move(ev(x - 12 * k, y - 8 * k))
            self.frame()
            frozen |= {o for o in (b, c) if o._cover is not None}
        self.assertTrue(frozen, "no note was frozen: the test does not test")
        for o in frozen:
            self.assertEqual(spies[o].call_count, 0)
        a._drag_end(ev(x - 48, y - 32))
        self.settle()
        for o in frozen:
            self.assertGreaterEqual(spies[o].call_count, 1)
            last = o.rail_shown()[-1]
            self.assertLessEqual(last.winfo_rooty() + last.winfo_height(), o.btn_more.winfo_rooty())

    def test_docked_calendar_follows_drag(self):
        a = self.nw
        a.toggle_calendar()
        self.settle()
        cal = a.calendar
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y, ALT))
        for k in range(1, 4):
            nx0 = a.pad.x
            c0 = tuple(cal.target_box)
            a._drag_move(ev(x - 20 * k, y + 10 * k, ALT))
            self.frame()
            pump(self.app, timeout=0.05)
            shift = a.pad.x - nx0
            self.assertNotEqual(shift, 0)
            self.assertEqual(cal.target_box[0] - c0[0], shift)
        a._drag_end(ev(x - 60, y + 30, ALT))
        self.settle()

    def test_group_freezes_at_press(self):
        a, b, c = self.group_of_three()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y))
        a0, b0, a1, b1 = a._resize_box
        for o in (b, c):
            l, t, r, bt = o.pad.x, o.pad.y, o.pad.x + o.pad.width, o.pad.y + o.pad.height
            in_line = min(r, a1) - max(l, a0) > 0 or min(bt, b1) - max(t, b0) > 0
            self.assertEqual(o._cover is not None, in_line, o.pad.id)
        a._drag_end(ev(x, y))
        self.settle()
        for o in (a, b, c):
            self.assertIsNone(o._cover)

    def test_solo_resize_makes_its_outline_window_at_press(self):
        nw = self.nw
        self.app._outlines = None
        g = nw.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        nw._resize_start(ev(x, y, ALT))
        self.assertIsNotNone(self.app._outlines)        # built now, not inside the first frame
        nw._drag_end(ev(x, y, ALT))
        self.settle()

    def test_ring_window_keeps_its_size_while_growing(self):
        ring = self.app.ring
        px = self.app.px
        boxes = [(100, 100, 420, 420), (430, 100, 750, 420)]
        ring.show(boxes, self.nw.win)
        pump(self.app, timeout=0.1)
        with patched(ring.top, "geometry", Spy(wraps=ring.top.geometry)) as spy:
            for k in range(1, 11):              # the first box grows 3 px a frame, as in a resize
                grown = [(100, 100, 420 + 3 * k, 420 + 2 * k), (430 + 3 * k, 100, 750 + 3 * k, 420 + 2 * k)]
                ring.move(grown)
                pump(self.app, timeout=0.01)
        self.assertLessEqual(spy.call_count, 1)
        x0, y0 = ring.top.winfo_rootx(), ring.top.winfo_rooty()
        x1, y1 = x0 + ring.top.winfo_width(), y0 + ring.top.winfo_height()
        gap, _r, lw = (px(v) for v in (6, 9, 2))
        self.assertLessEqual(x0, 100 - gap - lw)
        self.assertGreaterEqual(x1, 780 + gap + lw)
        self.assertGreaterEqual(y1, 440 + gap + lw)
        ring.hide()

    def test_ring_moves_without_redrawing_on_a_drag(self):
        ring = self.app.ring
        boxes = [(100, 100, 420, 420), (430, 100, 750, 420)]
        ring.show(boxes, self.nw.win)
        pump(self.app, timeout=0.1)
        with patched(ring, "_paint", Spy(wraps=ring._paint)) as spy:        # (drawn again: v1.2.36's picture)
            for k in range(1, 11):              # the same outline, moved 7 px a frame
                ring.move([(a + 7 * k, b + 3 * k, c + 7 * k, d + 3 * k) for a, b, c, d in boxes])
                pump(self.app, timeout=0.01)
        self.assertEqual(spy.call_count, 0)
        pump(self.app, lambda: not self.app.clock._moves, timeout=0.2)    # (it moves at the frame: B6)
        self.assertEqual(ring.top.winfo_rootx() - ring._frame[0], 0)
        ring.hide()

    def test_no_save_mid_gesture(self):
        a, b, c = self.group_of_three()
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y))
        with patched(self.app, "request_save", Spy(wraps=self.app.request_save)) as spy:
            for k in range(1, 4):
                a._drag_move(ev(x + 10 * k, y + 6 * k))
                self.frame()
                pump(self.app, timeout=0.03)
            self.assertEqual(spy.call_count, 0)
            a._drag_end(ev(x + 30, y + 18))
            self.settle()
            self.assertGreaterEqual(spy.call_count, 1)


class PerFrameTest(InteractTest):
    """Task 6: picture pan / zoom, the calendar's grip and its range drag, once per frame."""

    test_one_apply_per_frame = QuietGestureTest.test_one_apply_per_frame
    test_group_moves_in_one_batch = test_release_flushes_latest_pointer = test_one_apply_per_frame
    test_resize_one_plan_per_frame = test_live_plan_matches_per_event = test_one_apply_per_frame

    def test_picture_pan_renders_once_per_frame(self):
        from PIL import Image
        nw = self.nw
        nw.set_style("image")
        nw.add_image(Image.new("RGB", (1600, 1200), "#3366AA"))
        self.settle()
        v = nw.viewer
        v.zoom_at(40, 40, 3.0)
        self.frame()
        v._press(SimpleNamespace(x=60, y=60))
        with patched(v, "_draw_picture", Spy(wraps=v._draw_picture)) as spy:
            for k in range(1, 4):
                v._move(SimpleNamespace(x=60 - 10 * k, y=60 - 6 * k))
            self.assertEqual(spy.call_count, 0)
            self.frame()
            self.assertEqual(spy.call_count, 1)
            for k in range(3):
                v.zoom_at(50, 50, 1.2)
            self.frame()
            self.assertEqual(spy.call_count, 2)

    def open_big_calendar(self):
        self.nw.toggle_calendar()
        self.settle()
        cal = self.nw.calendar
        cal.click_view("big")
        self.settle(0.6)
        return cal

    def test_calendar_grip_draws_once_per_frame(self):
        cal = self.open_big_calendar()
        g = cal.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        cal._resize_start(ev(x, y))
        with patched(cal, "draw", Spy(wraps=cal.draw)) as spy:
            for k in range(1, 4):
                cal._resize_move(ev(x + 8 * k, y + 5 * k))
            self.assertEqual(spy.call_count, 0)
            self.frame()
            self.assertEqual(spy.call_count, 1)
        cal._resize_end(ev(x + 24, y + 15))
        self.settle()

    def test_range_card_only_on_change(self):
        import ui_calendar
        cal = self.open_big_calendar()
        cells = [c for c in cal._cells if c[4].month == cal.month[1]]
        a, b, c = cells[8], cells[9], cells[10]
        cal._chip_drag = {"note": None, "day": a[4], "moving": False}

        def at(cell, dx):
            x, y = cell[0] + dx, cell[1] + 10
            return SimpleNamespace(x=x, y=y, x_root=cal.grid.winfo_rootx() + x, y_root=cal.grid.winfo_rooty() + y)
        with patched(ui_calendar, "_rounded_card", Spy(wraps=ui_calendar._rounded_card)) as spy:
            cal._range_move(at(b, 5))
            cal._range_move(at(b, 25))                  # the same days: the card only moves
            self.assertEqual(spy.call_count, 1)
            cal._range_move(at(c, 5))
            self.assertEqual(spy.call_count, 2)
        cal._hide_count()
        cal.grid.delete("ghost")
        cal._chip_drag = None



class GroupResizeClipTest(unittest.TestCase):
    """Phase 8, B3: in a group resize the frozen notes' windows keep their size (each real resize
    costs Tk a layout and a repaint); a window region shows the size the drag gives them, and
    each window is exactly the note at every frame, with no region. Let go, each is exactly its pad's box again."""
    setUp, tearDown, settle, frame = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle, InteractTest.frame
    group_of_three = InteractTest.group_of_three

    def start(self):
        a, b, c = self.group_of_three()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y))
        frozen = [o for o in (b, c) if o._cover is not None]
        self.assertTrue(frozen, "no note in line: the test does not test")
        return a, (b, c), frozen, x, y

    def near_check(self, notes):
        """Each frozen window exactly the box it shows, on the screen, with no region (Windows 11
        draws a window's shadow under its whole window: a bigger one showed as a faint empty box,
        v1.2.11; a region also turned DWM's smooth corners off, v1.2.12)."""
        import ctypes
        from ctypes import wintypes
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        gdi32.CreateRectRgn.restype = ctypes.c_void_p
        for o in notes:
            if o._clip is None:
                continue
            hwnd = wintypes.HWND(winapi.hwnd_of(o.win))
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            x, y, w, h = o._clip
            self.assertEqual((r.left, r.top, r.right, r.bottom), (x, y, x + w, y + h), o.pad.id)
            rgn = gdi32.CreateRectRgn(0, 0, 0, 0)
            kind = user32.GetWindowRgn(hwnd, ctypes.c_void_p(rgn))
            gdi32.DeleteObject(ctypes.c_void_p(rgn))
            self.assertEqual(kind, 0, o.pad.id)

    def test_group_resize_shrink_cuts_windows_back(self):
        a, others, frozen, x, y = self.start()
        shown0 = {o: (o.pad.width, o.pad.height) for o in frozen}
        for k in range(1, 13):
            a._resize_move(ev(x - 10 * k, y - 10 * k))
            self.frame()
            pump(self.app, timeout=0.01)
            self.near_check([a] + frozen)
        for o in frozen:
            self.assertIsNotNone(o._clip)
            self.assertNotEqual(tuple(o._clip[2:]), shown0[o])     # (it shows a smaller size)
        a._drag_end(ev(x - 120, y - 120))
        self.settle()

    def test_group_resize_grow_keeps_windows_near(self):
        a, others, frozen, x, y = self.start()
        for k in range(1, 16):
            a._resize_move(ev(x + 10 * k, y + 10 * k))
            self.frame()
            pump(self.app, timeout=0.01)
            self.near_check([a] + frozen)
        for k in range(14, 4, -1):                  # (and back: cut back, no window left big)
            a._resize_move(ev(x + 10 * k, y + 10 * k))
            self.frame()
            pump(self.app, timeout=0.01)
            self.near_check([a] + frozen)
        a._drag_end(ev(x + 50, y + 50))
        self.settle()

    def test_resize_keeps_dwm_frame(self):
        # (v1.2.12) the window is the note at every frame: no region, so DWM's border, rounding and
        # shadow are never switched off and on (each region turned them off till it went)
        calls = []
        with patched(winapi, "_dwm_border", lambda hwnd, on: calls.append(on)):
            a, others, frozen, x, y = self.start()
            for k in range(1, 4):
                a._resize_move(ev(x - 4 * k, y + 4 * k))
                self.frame()
            a._drag_end(ev(x - 12, y + 12))
            self.settle()
        self.assertNotIn(False, calls)

    def test_one_paint_per_frame(self):
        # (v1.2.12) a group resize painted each note on its own, twice a frame (12 ms for three):
        # now every frozen note's window is sized together and painted in one pass
        a, others, frozen, x, y = self.start()
        paints = []
        real = winapi.paint_now
        with patched(winapi, "paint_now", lambda *wins: (paints.append(len(wins)), real(*wins))):
            for k in range(1, 6):
                n = len(paints)
                a._resize_move(ev(x + 6 * k, y + 6 * k))
                self.frame()
                self.assertEqual(len(paints) - n, 1, paints)      # one paint this frame ...
                self.assertEqual(paints[-1], 1 + len(frozen))     # ... of every frozen note at once
            a._drag_end(ev(x + 30, y + 30))
        self.settle()

    def test_thaw_shrinks_before_region_clears(self):     # (review: geometry() waits for idle; the region went at once)
        import ctypes
        from ctypes import wintypes
        a, others, frozen, x, y = self.start()
        for k in range(1, 6):
            a._resize_move(ev(x - 4 * k, y - 4 * k))
            self.frame()
        for o in frozen:
            clip = o._clip
            o.thaw()
            r = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(wintypes.HWND(winapi.hwnd_of(o.win)), ctypes.byref(r))
            self.assertEqual((r.left, r.top, r.right - r.left, r.bottom - r.top), tuple(clip), o.pad.id)
        a._drag_end(ev(x - 20, y - 20))
        self.settle()

    def test_picture_lost_mid_resize_ends_clean(self):
        # (v1.2.11, the user's screen: a frozen note's picture went mid-resize; the next step raised in
        # clip_to and left that note a big window behind a region, a faint empty box riding along)
        import ctypes
        from ctypes import wintypes
        from geom import pad_box
        a, others, frozen, x, y = self.start()
        for k in range(1, 3):
            a._resize_move(ev(x + 4 * k, y + 4 * k))
            self.frame()
        lost = frozen[0]
        self.assertIsNotNone(lost._clip)
        lost._cover.destroy()                       # (its picture gone, the note still frozen)
        errors = []
        with patched(self.app.root, "report_callback_exception", lambda *exc: errors.append(exc[1])):
            for k in range(3, 7):
                a._resize_move(ev(x + 4 * k, y + 4 * k))
                self.frame()
        self.assertEqual(errors, [])                # (each step raised TclError in clip_to before)
        a._drag_end(ev(x + 24, y + 24))
        self.settle()
        self.assertFalse(self.app.moving)
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        gdi32.CreateRectRgn.restype = ctypes.c_void_p
        for o in [a] + frozen:
            self.assertIsNone(o._cover, o.pad.id)
            self.assertIsNone(o._clip, o.pad.id)
            hwnd = wintypes.HWND(winapi.hwnd_of(o.win))
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            self.assertEqual((r.left, r.top, r.right, r.bottom), tuple(pad_box(o.pad)), o.pad.id)
            rgn = gdi32.CreateRectRgn(0, 0, 0, 0)
            kind = user32.GetWindowRgn(hwnd, ctypes.c_void_p(rgn))
            gdi32.DeleteObject(ctypes.c_void_p(rgn))
            self.assertEqual(kind, 0, o.pad.id)     # (no region left)

    def test_release_during_a_frames_paint_waits(self):
        # (v1.2.11, the user's error log: the frame's paint_now handles window events, the mouse's
        # among them; a release handled there thawed the notes in the middle of clip_to, which went on
        # with the destroyed picture (TclError) and left a big window behind a region)
        import ctypes
        from ctypes import wintypes
        from geom import pad_box
        a, others, frozen, x, y = self.start()
        a._resize_move(ev(x + 10, y + 10))
        self.frame()
        errors = []
        real_paint, sent = winapi.paint_now, []

        def paint_now(*wins):                           # (the release comes in as the frame paints)
            if not sent:
                sent.append(1)
                a.grip.event_generate("<ButtonRelease-1>", x=2, y=2, rootx=x + 60, rooty=y + 60, when="tail")
            real_paint(*wins)
        with patched(self.app.root, "report_callback_exception", lambda *exc: errors.append(exc[1])),                 patched(winapi, "paint_now", paint_now):
            a._resize_move(ev(x + 60, y + 60))          # (grows: its frame paints at once)
            self.frame()
            self.assertTrue(sent, "no paint in the frame: the test does not test")
            self.settle()
        self.assertEqual(errors, [])
        self.assertFalse(self.app.moving)
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        gdi32.CreateRectRgn.restype = ctypes.c_void_p
        for o in [a] + frozen:
            self.assertIsNone(o._cover, o.pad.id)
            hwnd = wintypes.HWND(winapi.hwnd_of(o.win))
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            self.assertEqual((r.left, r.top, r.right, r.bottom), tuple(pad_box(o.pad)), o.pad.id)
            rgn = gdi32.CreateRectRgn(0, 0, 0, 0)
            kind = user32.GetWindowRgn(hwnd, ctypes.c_void_p(rgn))
            gdi32.DeleteObject(ctypes.c_void_p(rgn))
            self.assertEqual(kind, 0, o.pad.id)

    def test_group_resize_release_exact(self):
        a, b, c = self.group_of_three()
        c.toggle_collapse(instant=True)             # a folded member keeps its folded height
        self.settle()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y))
        for k in range(1, 6):
            a._resize_move(ev(x - 4 * k, y - 4 * k))
            self.frame()
        a._drag_end(ev(x - 20, y - 20))
        self.app.root.update_idletasks()
        from geom import shown_h
        for o in (a, b, c):                         # the size at once (no frame at the window's big size)
            self.assertEqual((o.win.winfo_width(), o.win.winfo_height()), (o.pad.width, shown_h(o.pad)), o.pad.id)
        self.settle()
        for o in (a, b, c):
            p = o.pad
            self.assertEqual((o.win.winfo_rootx(), o.win.winfo_rooty(), o.win.winfo_width(), o.win.winfo_height()),
                             (p.x, p.y, p.width, shown_h(p)), p.id)
            self.assertIsNone(getattr(o, "_clip", None))
            self.assertIsNone(o._cover)
        self.assertTrue(c.pad.collapsed)



class OverlapTest(unittest.TestCase):
    """Phase 8, B5: chained phases overlap into one motion: a fold's neighbours close up while it
    rolls; minimize / restore are one curve; a group drop pushes as soon as it lands."""
    setUp, tearDown, settle, frame = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle, InteractTest.frame

    def fine_pump(self, until, timeout):
        import time
        end = time.perf_counter() + timeout
        while time.perf_counter() < end and not until():
            self.app.root.update()
            time.sleep(0.002)
        return time.perf_counter()

    def record_rolls(self, nw):
        rec, real = [], nw._roll_geometry

        def roll(h, dy=0):
            rec.append((h, dy, float(nw.win.attributes("-alpha"))))
            return real(h, dy)
        nw._roll_geometry = roll
        return rec

    def test_fold_moves_neighbours_during_roll(self):
        import time
        a = self.nw
        b = self.app.new_window(a)
        self.settle()
        self.assertGreaterEqual(b.pad.y, a.pad.y + a.pad.height - 2, "b is not under a: the test does not test")
        self.assertIn(b.pad.id, self.app.group_of(a.pad.id))
        t0 = time.perf_counter()
        a.toggle_collapse()
        self.assertTrue(a.rolling)
        self.assertTrue(self.app.motion.drives(b.pad.id))      # b starts closing up at once
        t1 = self.fine_pump(lambda: not a.rolling and not self.app.motion.busy(), 1.0)
        self.assertLess(t1 - t0, 0.35)
        self.settle()
        self.assertTrue(a.pad.collapsed)
        self.assertEqual(a.win.winfo_height(), a.collapsed_height())
        self.assertEqual(b.pad.y, a.pad.y + a.collapsed_height() + self.app._gap())

    def test_roll_cover_drop_shrinks_before_region_clears(self):   # (the same order as thaw: review #5)
        import ctypes
        from ctypes import wintypes
        a = self.nw
        bar = a.collapsed_height()
        a._roll_cover(a._shot())
        a._roll_geometry(bar)
        self.app.root.update_idletasks()
        a._drop_roll_cover(bar)
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(winapi.hwnd_of(a.win)), ctypes.byref(r))
        self.assertEqual(r.bottom - r.top, bar)
        a._drop_roll_cover(a.pad.height)
        a.win.geometry(f"{a.pad.width}x{a.pad.height}")
        self.settle()

    def test_fold_keeps_calendar_below_until_rolled(self):    # (review: it jumped up over the rolling note)
        a = self.nw
        a.toggle_calendar()
        self.settle()
        cal = a.calendar
        a.pad.calendar_side = "below"
        cal.place()
        self.settle()
        y0 = cal.top.winfo_rooty()
        self.assertGreaterEqual(y0, a.pad.y + a.pad.height)
        a.toggle_collapse()
        self.app.root.update_idletasks()
        self.assertEqual(cal.top.winfo_rooty(), y0)         # no jump at the start of the roll
        self.fine_pump(lambda: not a.rolling and not self.app.motion.busy(), 1.0)
        self.settle()
        self.assertLess(cal.top.winfo_rooty(), y0)          # under the folded bar once it has rolled

    def test_minimize_one_curve(self):
        import time
        nw, p = self.nw, self.nw.pad
        rec = self.record_rolls(nw)
        bar = min(p.height, nw.collapsed_height())
        t0 = time.perf_counter()
        nw.minimize()
        t1 = self.fine_pump(lambda: nw.minimized, 1.0)
        self.assertTrue(nw.minimized)
        self.assertTrue(any(h > bar + 1 and alpha < p.alpha - 0.01 for h, dy, alpha in rec), rec)
        self.assertGreater(t1 - t0, 0.2)
        self.assertLess(t1 - t0, 0.34)

    def test_restore_one_curve(self):
        nw, p = self.nw, self.nw.pad
        nw.minimize()
        self.fine_pump(lambda: nw.minimized, 1.0)
        rec = self.record_rolls(nw)
        bar = min(p.height, nw.collapsed_height())
        nw.restore()
        self.fine_pump(lambda: not nw.rolling, 1.0)
        self.settle()
        self.assertTrue(any(h > bar + 1 and alpha < p.alpha - 0.01 for h, dy, alpha in rec), rec)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), p.alpha, places=2)
        self.assertEqual(nw.win.winfo_height(), p.height)

    def test_group_drop_pushes_without_timer(self):
        import time
        a = self.nw
        b = self.app.new_window(a)
        self.settle()
        self.assertIn(b.pad.id, self.app.group_of(a.pad.id))
        pushed = []
        real = self.app.push_clear
        with patched(self.app, "push_clear", lambda ids: (pushed.append(time.perf_counter()), real(ids))):
            x, y = a.pad.x + 60, a.pad.y + 10
            a._drag_start(ev(x, y))
            for k in range(1, 5):                   # (up-left: it stays on the screen, nothing glides back)
                a._drag_move(ev(x - 10 * k, y - 10 * k))
                self.frame()
            a._drag_end(ev(x - 40, y - 40))
            t0 = time.perf_counter()
            self.fine_pump(lambda: pushed, 1.0)
        self.assertTrue(pushed)
        self.assertLess(pushed[0] - t0, 0.06)
        self.settle()



class BatchTest(unittest.TestCase):
    """Phase 8, B6: what moves with a dragged note (the group's ring, a docked calendar) moves in
    the frame's one window batch with it, not a frame later through <Configure> and geometry()."""
    setUp, tearDown, settle, frame = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle, InteractTest.frame

    def batches(self):
        calls = []
        real = winapi.defer_move

        def defer(moves):
            calls.append({m[0] for m in moves})
            return real(moves)
        return calls, patched(winapi, "defer_move", defer)

    def test_ring_moves_in_batch(self):
        a = self.nw
        b = self.app.new_window(a)
        self.settle()
        self.assertIn(b.pad.id, self.app.group_of(a.pad.id))
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y))
        calls, patch = self.batches()
        with patch:
            for k in range(1, 6):
                a._drag_move(ev(x - 9 * k, y - 7 * k))
                self.frame()
        ring = winapi.hwnd_of(self.app.ring.top)        # (read once it shows: its frame window is made then)
        notes = {winapi.hwnd_of(a.win), winapi.hwnd_of(b.win)}
        self.assertEqual(len(calls), 5)
        for moved in calls:
            self.assertTrue(notes | {ring} <= moved, moved)
        a._drag_end(ev(x - 45, y - 35))
        self.settle()

    def test_docked_calendar_moves_in_batch(self):
        a = self.nw
        a.toggle_calendar()
        self.settle()
        cal = a.calendar
        self.assertTrue(cal.docked)
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y, ALT))
        hw = {winapi.hwnd_of(a.win), winapi.hwnd_of(cal.top)}
        calls, patch = self.batches()
        with patch, patched(cal, "move_to", Spy(wraps=cal.move_to)) as spy:
            for k in range(1, 6):
                a._drag_move(ev(x - 12 * k, y + 6 * k, ALT))
                self.frame()
                pump(self.app, timeout=0.02)
            self.assertEqual(spy.call_count, 0)
        self.assertEqual(len(calls), 5)
        for moved in calls:
            self.assertTrue(hw <= moved, moved)
        off = (cal.target_box[0] - a.pad.x, cal.target_box[1] - a.pad.y)
        a._drag_end(ev(x - 60, y + 30, ALT))
        self.settle()
        self.assertEqual((cal.target_box[0] - a.pad.x, cal.target_box[1] - a.pad.y), off)
        self.assertEqual((cal.top.winfo_rootx(), cal.top.winfo_rooty()), tuple(cal.target_box[:2]))



class SnapEaseTest(unittest.TestCase):
    """Phase 8, B8: the magnet's pull eases in (a spring, 90 % in 180 ms, v1.2.11) instead of jumping in
    one frame; it finishes on its own frames when the pointer stops; a drop lands exactly on the snap."""
    setUp, tearDown, settle = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle

    def two_apart(self):
        a = self.nw
        b = self.app.new_window(a)
        self.settle()
        p = a.pad
        bx = p.x + p.width + 200
        self.app.apply({b.pad.id: (bx, p.y, bx + b.pad.width, p.y + b.pad.height)})
        self.settle()
        self.assertNotIn(b.pad.id, self.app.group_of(a.pad.id))
        return a, b, bx - self.app._gap() - p.width            # where the magnet puts a, beside b

    def drive(self, a):
        """Record each frame's queued x for a's window."""
        xs, clock = [], self.app.clock
        real = clock.move

        def move(win, x, y, w=None, h=None):
            if win is a.win:
                xs.append(x)
            return real(win, x, y, w, h)
        return xs, patched(clock, "move", move)

    def next_frame(self, xs):
        n = len(xs)
        pump(self.app, lambda: len(xs) > n, timeout=0.2)

    def engage(self, a, xs, sx):
        """Drag a toward b, 4 px a frame, to the first frame the magnet reaches across x."""
        from ui_common import SNAP_REACH
        x0, y, p0 = a.pad.x + 60, a.pad.y + 10, a.pad.x
        reach = self.app.px(SNAP_REACH)
        a._drag_start(ev(x0, y))
        for k in range(1, 80):
            a._drag_move(ev(x0 + 4 * k, y))
            self.next_frame(xs)
            if sx - (p0 + 4 * k) <= reach:
                return x0 + 4 * k, y, p0 + 4 * k             # pointer, and where it alone puts a
        self.fail("never snapped")

    def test_release_velocity(self):
        a = self.nw
        self.assertEqual(a._release_velocity([(0.00, 0, 0), (0.05, 50, 0)]), (1000.0, 0.0))
        self.assertEqual(a._release_velocity([(0.00, 0, 0), (0.02, 20, 0)]), (0.0, 0.0))

    def test_release_velocity_after_pause(self):    # (review: a still hand before the release is no throw)
        a = self.nw
        x, y = a.pad.x + 60, a.pad.y + 10
        a._drag_start(ev(x, y, ALT))
        for k in range(1, 6):
            a._drag_move(ev(x + 30 * k, y, ALT))
            pump(self.app, timeout=0.016)
        pump(self.app, timeout=0.2)                         # held still
        self.assertEqual(a._release_velocity(), (0.0, 0.0))
        a._drag_end(ev(x + 150, y, ALT))
        self.settle()

    def test_held_snap_holds_still(self):           # (review: the pointer's own motion fed the lag)
        a, b, sx = self.two_apart()
        xs, patch = self.drive(a)
        with patch:
            px_, py_, raw = self.engage(a, xs, sx)
            pump(self.app, lambda: xs[-1] == sx, timeout=0.3)
            self.assertEqual(xs[-1], sx)
            for k in range(1, 6):                       # the hand moves on, within the hold
                a._drag_move(ev(px_ + 2 * k, py_))
                self.next_frame(xs)
                self.assertEqual(xs[-1], sx, xs[-6:])
            a._drag_end(ev(px_ + 10, py_))
        self.settle()

    def test_thrown_drop_carries_docked_calendar(self):     # (review: the calendar started from rest)
        from geom import CAL
        a = self.nw
        a.toggle_calendar()
        self.settle()
        self.assertTrue(a.calendar.docked)
        self.app.settle_drop({a.pad.id}, places={a: (a.pad.x, 1040 - 150)}, anchor=a, velocity=(0.0, 1500.0))
        items = self.app.motion._items
        self.assertIn(CAL, items)
        self.assertEqual(items[a.pad.id].vel, (0.0, 1500.0))
        self.assertEqual(items[CAL].vel, (0.0, 1500.0))
        self.settle()

    def test_snap_eases_in(self):
        a, b, sx = self.two_apart()
        xs, patch = self.drive(a)
        with patch:
            px_, py_, raw = self.engage(a, xs, sx)
            self.assertNotEqual(raw, sx)
            self.assertTrue(xs[-2] < xs[-1] < sx, (xs[-3:], raw, sx))     # on its way, not there at once
            pump(self.app, lambda: xs[-1] == sx, timeout=0.5)     # (the spring: 90 % in 180 ms, then the rest)
            self.assertEqual(xs[-1], sx)
            a._drag_end(ev(px_, py_))
        self.settle()

    def test_snap_eases_with_still_pointer(self):
        import time
        a, b, sx = self.two_apart()
        xs, patch = self.drive(a)
        with patch:
            px_, py_, raw = self.engage(a, xs, sx)
            pump(self.app, lambda: xs[-1] == sx, timeout=0.3)      # no more pointer events
            self.assertEqual(xs[-1], sx)
            t = time.perf_counter()
            pump(self.app, lambda: not self.app.clock.busy, timeout=0.5)
            self.assertLess(time.perf_counter() - t, 0.3)
            a._drag_end(ev(px_, py_))
        self.settle()

    def test_line_up_starts_gently_and_never_passes(self):
        # (v1.2.11, the user's attach: dragged sideways beside a note whose top is 30 px higher, the
        # magnet lined its top up in one 65 ms lag, at full speed in its first frame: a bump. Now a
        # spring from the note's own speed (none, upward): small first steps, then bigger, then
        # smaller, and never past the line)
        a, b, sx = self.two_apart()
        p = b.pad
        self.app.apply({p.id: (p.x, a.pad.y - 20, p.x + p.width, a.pad.y - 20 + p.height)})
        self.settle()
        ty = a.pad.y - 20
        ys, real = [], self.app.clock.move

        def move(win, x, y, w=None, h=None):
            if win is a.win:
                ys.append(y)
            return real(win, x, y, w, h)
        with patched(self.app.clock, "move", move):
            px_, py_, _raw = self.engage(a, ys, sx)
            y0 = ys[-2]                                 # (where it showed before the line-up)
            pump(self.app, lambda: ys[-1] == ty, timeout=0.6)
            a._drag_end(ev(px_, py_))
        self.settle()
        i0 = len(ys) - 1 - ys[::-1].index(y0)           # the last frame at the start height
        path = ys[i0:]
        steps = [path[k] - path[k + 1] for k in range(len(path) - 1)]       # (upward: positive)
        self.assertEqual(path[-1], ty, path)
        self.assertTrue(all(y >= ty for y in path), path)                    # never past the line
        self.assertLessEqual(steps[0], 0.3 * (y0 - ty), (steps, path))       # a gentle start, not a jump
        self.assertTrue(all(st >= 0 for st in steps), steps)                 # one way only
        # (the old 65 ms lag moved 16 of 30 px in its first frame; frames come unevenly under load, so
        # the speeding up itself is not compared step by step)

    def test_magnet_reach(self):
        # (v1.2.11, the user: it drew notes in from too far) beside another from 14 px, its top lined
        # up from at most 32 px (not a quarter of a tall note's height, ~80 px)
        a = self.nw
        p = a.pad
        self.app.apply({p.id: (300, 200, 600, 530)})       # a tall note: 330 px
        self.settle()
        gap, px = self.app._gap(), self.app.px

        def at(dx, dy):
            x, y = 600 + gap + px(dx), 200 + px(dy)
            return self.app.snap((x, y, x + 300, y + 330), {"other"})
        self.assertEqual(at(20, 0)[0], 600 + gap + px(20))  # 20 px off its side: not drawn in
        sx, sy, sid = at(10, 0)
        self.assertEqual((sx, sid), (600 + gap, p.id))      # 10 px: drawn in
        self.assertEqual(at(0, 40)[1], 200 + px(40))        # beside it, 40 px lower: stays (was lined up)
        self.assertEqual(at(0, 25)[1], 200)                 # 25 px lower: lined up

    def test_drop_lands_on_snap(self):
        a, b, sx = self.two_apart()
        xs, patch = self.drive(a)
        with patch:
            px_, py_, raw = self.engage(a, xs, sx)
            a._drag_end(ev(px_, py_))                               # let go mid-ease
        self.settle()
        self.assertEqual((a.pad.x, a.win.winfo_rootx()), (sx, sx))


class PaintReleaseTest(unittest.TestCase):
    """v1.2.12: a release handled inside a frame's paint (winapi.paint_now handles window events, the
    mouse's among them) waits for that frame, for the calendar's gestures as for the note's."""
    setUp, tearDown, settle = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle

    def test_calendar_gesture_ends_wait_for_the_paint(self):
        a = self.nw
        a.toggle_calendar()
        self.settle()
        cal = a.calendar
        ran = []
        for name in ("_move_end", "_resize_end"):
            real = getattr(cal, name)
            with patched(cal, name, real):
                setattr(cal, name, lambda e=None, n=name, r=real: (ran.append(n), r(e))[1])
                winapi._PAINTING[0] += 1            # (as inside paint_now)
                try:
                    type(cal).__dict__[name](cal, None)
                finally:
                    winapi._PAINTING[0] -= 1
                self.assertEqual(ran, [], name)     # not now ...
                pump(self.app, lambda: ran, timeout=0.5)
                self.assertEqual(ran, [name])       # ... right after
                ran.clear()


class MenuMidGestureTest(unittest.TestCase):
    """v1.2.26 (review): a right-click (or Shift+F10, the Menu key) while the left button still drags or
    resizes a note opened its menu, which took the mouse: the left button's release went to the menu,
    the gesture never ended, and the whole app stayed "moving" (no saves on moves, no page changes, the
    rail never resting; a resized note kept showing its frozen picture). The gesture ends where it is
    first, then the menu opens."""
    setUp, tearDown, settle = InteractTest.setUp, InteractTest.tearDown, InteractTest.settle

    def tearDown(self):
        from ui_common import PopupMenu
        PopupMenu.close_current()
        InteractTest.tearDown(self)

    def test_right_click_while_dragging(self):
        nw, row = self.nw, self.nw.row
        x, y = row.winfo_rootx() + 40, row.winfo_rooty() + 5
        row.event_generate("<ButtonPress-1>", x=40, y=5, rootx=x, rooty=y, when="tail")
        pump(self.app, timeout=0.05)
        for i in range(1, 5):
            row.event_generate("<B1-Motion>", x=40 + 10 * i, y=5, rootx=x + 10 * i, rooty=y, state=0x100, when="tail")
            pump(self.app, timeout=0.03)
        self.assertTrue(self.app.moving)
        row.event_generate("<Button-3>", x=80, y=5, rootx=x + 40, rooty=y, state=0x100, when="tail")
        pump(self.app, timeout=0.1)
        row.event_generate("<ButtonRelease-1>", x=80, y=5, rootx=x + 40, rooty=y, state=0x100, when="tail")
        self.settle()
        self.assertFalse(self.app.moving)
        self.assertIsNone(nw._drag)
        self.assertEqual(nw.pad.x, nw.win.winfo_x())        # (where it was dragged to, kept)

    def test_menu_key_while_resizing(self):
        nw, g = self.nw, self.nw.grip
        gx, gy = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        g.event_generate("<ButtonPress-1>", x=2, y=2, rootx=gx, rooty=gy, when="tail")
        pump(self.app, timeout=0.05)
        for i in range(1, 4):
            g.event_generate("<B1-Motion>", x=2 + 8 * i, y=2 + 8 * i, rootx=gx + 8 * i, rooty=gy + 8 * i,
                             state=0x100, when="tail")
            pump(self.app, timeout=0.03)
        self.assertTrue(self.app.moving)
        nw.win.event_generate("<Shift-F10>", when="tail")
        pump(self.app, timeout=0.1)
        g.event_generate("<ButtonRelease-1>", x=26, y=26, rootx=gx + 24, rooty=gy + 24, state=0x100, when="tail")
        self.settle()
        self.assertFalse(self.app.moving)
        self.assertIsNone(nw._resize)
        self.assertIsNone(getattr(nw, "_cover", None))      # (no frozen picture left over it)


if __name__ == "__main__":
    unittest.main()
