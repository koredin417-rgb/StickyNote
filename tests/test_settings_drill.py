"""Settings' list <-> a setting's page: drill-in (v1.2.14, the user's pick C among five previews). The
list grows a little and fades into the page's colour, then the page grows in from 94 % and comes
up; back is the same the other way. One picture a frame in a click-through window over the page
area; the new page's picture is taken from the note itself once it is laid out under it; a
see-through note is hidden under it, so nothing shows twice. No picture in time: the live page."""
import tempfile
import unittest
from pathlib import Path

from PIL import ImageChops

from _support import close_app, make_app, pump


class DrillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def open_settings(self):
        self.nw.show_settings()
        self.settle(0.6)
        return self.nw.settings_view

    def test_page_drills_in(self):
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        self.assertIsNotNone(cover)
        self.assertEqual(getattr(cover, "_kind", None), "drill")
        pump(self.app, lambda: self.app.clock.active(cover, "drill"), timeout=0.5)
        self.assertTrue(self.app.clock.active(cover, "drill"))
        pump(self.app, lambda: cover._after is not None, timeout=0.6)
        self.assertIsNotNone(cover._after)                  # (the new page's picture, taken in time ...)
        self.assertIsNotNone(ImageChops.difference(cover._after, cover._before).getbbox())   # (... of it)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNone(nw._page_cover)
        self.assertFalse(cover.winfo_exists())
        self.assertEqual(sv.opened, "set_font")

    def test_back_drills_out(self):
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font", animated=False)
        self.settle(0.3)
        sv.close()
        cover = nw._page_cover
        self.assertEqual(getattr(cover, "_kind", None), "drill")
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNone(sv.opened)
        self.assertFalse(cover.winfo_exists())

    def test_see_through_note_hidden_under_it(self):
        nw = self.nw
        nw.set_transparency(40)
        self.settle()
        sv = self.open_settings()
        sv.open("set_font")
        cover = nw._page_cover
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), 0.0, places=3)   # (the note: hidden under)
        self.assertAlmostEqual(float(cover.attributes("-alpha")), nw.pad.alpha, places=2)   # (at its level)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)  # (back, exactly)

    def test_cut_short_brings_the_note_back(self):
        nw = self.nw
        nw.set_transparency(40)
        self.settle()
        sv = self.open_settings()
        sv.open("set_font")
        pump(self.app, timeout=0.05)
        nw._end_page_change()                               # (a drag, a close, a fold mid-drill)
        self.assertIsNone(nw._page_cover)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)

    def test_frames_reach_the_screen_while_the_mouse_moves(self):
        """(The rail's lesson, v1.2.14: frames handed over in an idle callback stood still while the mouse
        moved.) Each frame sets the window's alpha anew, mouse moving or not."""
        import time as _t
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        sets = []
        real = cover.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                sets.append(a[1])
            return real(*a)
        cover.attributes = attributes
        end = _t.perf_counter() + 0.3
        i = 0
        while _t.perf_counter() < end and nw._page_cover is cover:
            i += 1
            nw.win.event_generate("<Motion>", x=10 + i % 50, y=60, when="tail")
            self.app.root.dooneevent(4 | 16 | 2)            # (window and timer events, no idle)
        self.assertGreaterEqual(len(sets), 8)
        self.assertGreater(len(set(round(v * 255) for v in sets)), 1)    # (a new byte, frame to frame)

    def test_motion_off_no_cover(self):
        self.app.set_motion("off")
        sv = self.open_settings()
        sv.open("set_font")
        self.assertIsNone(getattr(self.nw, "_page_cover", None))
        self.assertEqual(sv.opened, "set_font")


if __name__ == "__main__":
    unittest.main()
