"""v1.2.26 (review): a docked calendar that changes sides jumps there unseen and fades in (no glide
across its note). When it was still gliding from an earlier plan, the new plan's start was set but the
old glide went on: the calendar turned from where it was, straight across the note, in view."""
import tempfile
import time
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from geom import CAL
from ui_common import _alpha


class SideJumpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.nw.make_calendar()
        self.settle(0.6)
        self.cal = self.nw.calendar

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def test_a_side_change_mid_glide_never_crosses_the_note(self):
        self.side_change(grow=0)

    def test_a_side_change_with_a_new_size_mid_glide_never_crosses_the_note(self):
        self.side_change(grow=60)

    def side_change(self, grow):
        cal, nw = self.cal, self.nw
        self.assertTrue(cal.docked)
        t = cal.top
        x, y, w, h = t.winfo_x(), t.winfo_y(), t.winfo_width(), t.winfo_height()
        n = (nw.win.winfo_x(), nw.win.winfo_y(), nw.win.winfo_x() + nw.win.winfo_width(),
             nw.win.winfo_y() + nw.win.winfo_height())
        right = x >= n[2] - 2
        self.app.motion.run({CAL: (x, y + 160, x + w, y + 160 + h)})     # (gliding down its side)
        pump(self.app, timeout=0.06)
        self.assertTrue(self.app.motion.busy())
        w2, h2 = w + grow, h + grow
        other_x = n[0] - w2 if right else n[2]                        # (the other side of the note)
        self.app.motion.run({CAL: (other_x, y, other_x + w2, y + h2)})
        seen = []
        end = time.perf_counter() + 0.8
        while time.perf_counter() < end:
            pump(self.app, timeout=0.008)
            cx = t.winfo_x()
            if _alpha(t) > 0.05 and cx < n[2] - 1 and n[0] + 1 < cx + t.winfo_width():
                seen.append((cx, round(_alpha(t), 2)))
        self.settle()
        self.assertEqual(seen, [])                                    # (never over its note, in view)
        self.assertEqual(t.winfo_x(), other_x)


if __name__ == "__main__":
    unittest.main()
