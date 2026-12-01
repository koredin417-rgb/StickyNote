"""v1.2.26 (review): a note minimized as a sticker, on a monitor that is then unplugged: the sticker
stayed where it was, off every screen, and the note could not be reached (the taskbar button brings
back folded notes only). On a change of monitors the sticker comes onto a screen, as notes do; one
dragged off the screen by hand comes back in too."""
import tempfile
import unittest
from pathlib import Path

from _support import SCREEN, close_app, make_app, pump
from geom import Screen

RIGHT = Screen(monitor=(1920, 0, 3840, 1080), work=(1920, 0, 3840, 1040))


class StickerScreensTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.app.set_motion("off")
        self.app.prefs.minimize_style = "sticker"
        self.settle()

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def monitors(self, *screens):
        self.app._fake_screens = list(screens)
        self.app.check_screens(immediate=True)
        self.settle()

    def sticker_box(self):
        t = self.nw.sticker.top
        return t.winfo_x(), t.winfo_y(), t.winfo_x() + t.winfo_width(), t.winfo_y() + t.winfo_height()

    def test_a_sticker_on_an_unplugged_monitor_comes_onto_a_screen(self):
        self.monitors(SCREEN, RIGHT)
        nw = self.nw
        nw.win.geometry(f"+{2400}+{200}")
        nw.pad.x, nw.pad.y = 2400, 200
        self.settle()
        nw.minimize()
        self.settle()
        self.assertTrue(nw.minimized)
        self.assertIsNotNone(nw.sticker)
        self.assertGreaterEqual(self.sticker_box()[0], 1920)        # (on the right monitor)
        self.monitors(SCREEN)                                       # (unplugged)
        x0, y0, x1, y1 = self.sticker_box()
        work = SCREEN.work
        self.assertTrue(work[0] <= x0 and x1 <= work[2] and work[1] <= y0 and y1 <= work[3], (x0, y0, x1, y1))

    def test_a_sticker_dragged_off_the_screen_comes_back_in(self):
        nw = self.nw
        nw.minimize()
        self.settle()
        cv = nw.sticker.cv
        sx, sy = cv.winfo_rootx() + 5, cv.winfo_rooty() + 5
        cv.event_generate("<ButtonPress-1>", x=5, y=5, rootx=sx, rooty=sy, when="tail")
        pump(self.app, timeout=0.05)
        for i in range(1, 6):
            cv.event_generate("<B1-Motion>", x=5, y=5, rootx=sx + 800 * i, rooty=sy, state=0x100, when="tail")
            pump(self.app, timeout=0.03)
        cv.event_generate("<ButtonRelease-1>", x=5, y=5, rootx=sx + 4000, rooty=sy, state=0x100, when="tail")
        self.settle()
        self.assertTrue(nw.minimized)                               # (a drag, not a click)
        x0, y0, x1, y1 = self.sticker_box()
        self.assertLessEqual(x1, SCREEN.work[2])


if __name__ == "__main__":
    unittest.main()
