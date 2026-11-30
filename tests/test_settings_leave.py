"""Leaving Settings on a small note (its window grown for Settings) drills back to the memo (v1.2.16):
it was a cut (transition_bench: "settings -> memo", 0 frames, solid and see-through). The window is the
note's size again at once, Settings' picture where the note is, and the memo comes up from it."""
import tempfile
import unittest
from pathlib import Path

from PIL import ImageChops, ImageStat

from _support import close_app, make_app, pump


class SettingsLeaveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        self.nw.win.geometry(f"{px(260)}x{px(300)}+200+150")
        self.nw.body.insert("1.0", chr(10).join(f"line {i}" for i in range(20)))
        self.settle(0.6)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def leave(self, see):
        nw = self.nw
        if see:
            nw.set_transparency(40)
            self.settle()
        nw.show_settings()
        self.settle(0.8)
        self.assertTrue(nw._wide)
        lasts = []
        win = nw.win
        real = win.attributes

        def attributes(*a):                 # (see-through: the note's own alpha shows each frame)
            c = nw._page_cover
            if len(a) >= 2 and a[0] == "-alpha" and c is not None and hasattr(c, "_t"):
                lasts.append((c._last.copy(), c._t))
            return real(*a)
        win.attributes = attributes
        try:
            nw.show_home()
            cover = nw._page_cover
            self.assertIsNotNone(cover)                         # (a transition, not a cut)
            if not see:
                real_c = cover.attributes

                def cattr(*a):
                    if len(a) >= 2 and a[0] == "-alpha" and hasattr(cover, "_t"):
                        lasts.append((cover._last.copy(), cover._t))
                    return real_c(*a)
                cover.attributes = cattr
            self.assertFalse(nw._wide)                          # (the note's size again at once)
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            win.attributes = real
        self.assertGreaterEqual(len(lasts), 6)
        before, after = cover._before, cover._after
        self.assertIsNotNone(after)
        far = lambda a, b: ImageStat.Stat(ImageChops.difference(a, b).convert("L")).mean[0]
        self.assertGreater(far(before, after), 5)                           # (from Settings' picture ...)
        self.assertGreater(far(lasts[0][0], after), far(lasts[-1][0], after) + 3)   # (... moving ...)
        self.assertLess(far(lasts[-1][0], after), 3)                        # (... to the memo)
        self.assertTrue(nw.home.winfo_ismapped())
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)

    def test_solid(self):
        self.leave(False)

    def test_see_through(self):
        self.leave(True)

    def test_off_is_a_cut(self):
        self.app.set_motion("off")
        nw = self.nw
        nw.show_settings()
        self.settle(0.5)
        nw.show_home()
        self.assertIsNone(getattr(nw, "_page_cover", None))
        self.assertFalse(nw._wide)


if __name__ == "__main__":
    unittest.main()
