"""v1.2.26 (review): a note rolling (folding, minimizing) while a plan glides it (the note above it
folded too, and the column closes up): the roll put the window at its pad's x, y every frame, and the
glide writes the pad only when it lands, so the note jumped back to where it was, frame after frame,
and again as the roll ended. The roll takes its spot from the glide."""
import tempfile
import time
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from geom import pad_box


class RollGlideTest(unittest.TestCase):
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
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def rolls_while_gliding(self, start_roll):
        nw = self.nw
        win = nw.win
        y0 = win.winfo_y()
        start_roll()
        x0, _y, x1, y1 = pad_box(nw.pad)
        self.app.motion.run({nw.pad.id: (x0, y0 + 150, x1, y1 + 150)})   # (its column closes up: down 150)
        ys = []
        end = time.perf_counter() + 0.8
        while time.perf_counter() < end:
            pump(self.app, timeout=0.008)
            ys.append(win.winfo_y())
        self.settle()
        back = [(a, b) for a, b in zip(ys, ys[1:]) if b < a - 2]           # (a step back up, toward y0)
        self.assertEqual(back, [], ys)
        return y0

    def test_a_fold_rolls_where_the_glide_takes_it(self):
        y0 = self.rolls_while_gliding(self.nw.toggle_collapse)
        self.assertTrue(self.nw.pad.collapsed)
        self.assertEqual(self.nw.win.winfo_y(), y0 + 150)
        self.assertEqual(self.nw.pad.y, y0 + 150)

    def test_an_unfold_rolls_where_the_glide_takes_it(self):
        nw = self.nw
        nw.toggle_collapse()
        self.settle()
        self.assertTrue(nw.pad.collapsed)
        y0 = self.rolls_while_gliding(nw.toggle_collapse)
        self.assertFalse(nw.pad.collapsed)
        self.assertEqual(nw.win.winfo_y(), y0 + 150)
        self.assertEqual(nw.win.winfo_height(), nw.pad.height)      # (unrolled whole)


if __name__ == "__main__":
    unittest.main()
