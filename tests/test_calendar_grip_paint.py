"""v1.2.24 (the user: dragging the calendar's grip away from its corner to make it bigger showed black boxes in
the frames between): a frame of the drag draws the calendar for its new size, then makes the window that size
and paints it at once, as its grow and shrink do (motion._resize_calendar). A window made bigger first and
painted a frame later shows the part just uncovered black."""
import tempfile
import unittest
from pathlib import Path

from _support import Spy, close_app, make_app, patched, pump
import winapi


class GripPaintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()
        self.nw.make_calendar()
        self.settle(0.8)
        self.cal = self.nw.calendar
        self.cal.click_view("big")
        self.settle(1.0)
        self.assertTrue(self.cal.expanded)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def test_each_frame_of_the_grip_drag_paints_its_new_size_at_once(self):
        cal, top, g = self.cal, self.cal.top, self.cal.grip
        sizes, painted = [], []
        real_paint = winapi.paint_now

        def paint(win, *more):
            r = real_paint(win, *more)
            if win is top:
                painted.append((top.winfo_width(), top.winfo_height()))
            return r
        moves = Spy()
        real_move = self.app.clock.move

        def move(win, *a, **k):
            if win is top and len(a) >= 4 and a[2] is not None:
                moves(win, *a)              # (a size through the clock: painted a frame later)
            return real_move(win, *a, **k)
        w0, h0 = top.winfo_width(), top.winfo_height()
        gx, gy = g.winfo_width() // 2, g.winfo_height() // 2
        with patched(winapi, "paint_now", paint), patched(self.app.clock, "move", move):
            g.event_generate("<ButtonPress-1>", x=gx, y=gy, when="tail")
            pump(self.app, timeout=0.05)
            for step in range(1, 7):        # (away from the corner: bigger)
                g.event_generate("<B1-Motion>", x=gx + 12 * step, y=gy + 10 * step, state=0x100, when="tail")
                pump(self.app, timeout=0.05)
                sizes.append((top.winfo_width(), top.winfo_height()))
            g.event_generate("<ButtonRelease-1>", x=gx + 72, y=gy + 60, state=0x100, when="tail")
            self.settle()
        self.assertGreater(sizes[-1][0], w0)                # (it grew)
        self.assertGreater(sizes[-1][1], h0)
        self.assertEqual(moves.call_count, 0)               # (never a size a frame before its paint)
        grown = sorted(set(s for s in sizes if s != (w0, h0)))
        for s in grown:                                     # (every size shown was painted as it came)
            self.assertIn(s, painted)


if __name__ == "__main__":
    unittest.main()
