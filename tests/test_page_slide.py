"""The memo, list and bin pages change by the drill's own pipeline (v1.2.16): the old page slides
PAGE_SHIFT px away and fades over the new one, one picture a frame, handed to the screen in its own
tick; on a see-through note drawn inside the note's window. Measured before (transition_bench): on
a 15 % note the change showed no frame at all (a click-through window over it, whose picture never
reaches the user's screen), and on a solid one the first frame came 150-170 ms after the click (an
idle start, behind the rail's 120 ms warm-up)."""
import tempfile
import time
import unittest
from pathlib import Path

from PIL import ImageChops

from _support import close_app, make_app, pump


class PageSlideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.nw.body.insert("1.0", "\n".join(f"line {i}" for i in range(30)))
        self.settle(0.5)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def see_through(self):
        self.nw.set_transparency(40)
        self.settle()

    def test_see_through_change_is_drawn_inside_the_note(self):
        self.see_through()
        nw = self.nw
        own = round(nw.pad.alpha * 255)
        sets = []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                sets.append(round(float(a[1]) * 255))
            return real(*a)
        nw.win.attributes = attributes
        try:
            nw.show_list()
            cover = nw._page_cover
            self.assertIsNotNone(cover)
            self.assertIs(cover.winfo_toplevel(), nw.win)       # (in the note, no window over it)
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            nw.win.attributes = real
        self.assertGreaterEqual(len(sets), 6)                   # (frames shown, each by its alpha)
        self.assertGreaterEqual(min(sets), own - 2)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)
        self.assertTrue(nw.list_view.frame.winfo_ismapped())

    def test_first_frame_soon_and_with_the_new_page(self):
        nw = self.nw
        nw.show_list()                      # (the process's first change paid Python's and Tk's first-use
        self.settle()                       # costs: ~75 ms alone, 80-110 on 4 busy desktops, on v1.2.16
        nw.show_home()                      # and v1.2.17 alike; before v1.2.16 every change waited for an
        self.settle()                       # idle pass, 0.15-0.17 s: what this guards)
        frames = []
        t0 = time.perf_counter()
        nw.show_list()
        cover = nw._page_cover
        real = cover.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha" and hasattr(cover, "_t"):
                frames.append((time.perf_counter() - t0, cover._after is not None))
            return real(*a)
        cover.attributes = attributes
        end = time.perf_counter() + 0.6
        i = 0
        while time.perf_counter() < end and nw._page_cover is cover:
            i += 1                                              # (the mouse moving: no idle pass)
            nw.win.event_generate("<Motion>", x=10 + i % 40, y=80, when="tail")
            self.app.root.dooneevent(4 | 16 | 2)
        self.assertTrue(frames)
        self.assertLess(frames[0][0], 0.08)                     # (was 0.15-0.17 s, idle-started)
        self.assertTrue(frames[0][1])                           # (the new page's picture in it)

    def test_slides_forward_and_back(self):
        nw, px = self.nw, self.app.px
        nw.show_list()
        self.assertEqual(nw._page_move, px(12))                 # forward: away to the left
        self.settle()
        nw.show_home()
        self.assertEqual(nw._page_move, -px(12))                # back: away to the right
        self.settle()
        self.assertTrue(nw.home.winfo_ismapped())

    def test_frames_move_the_old_page_and_fade_it(self):
        nw = self.nw
        nw.show_list()
        cover = nw._page_cover
        lasts = []
        real = cover.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha" and hasattr(cover, "_t"):
                lasts.append(cover._last.copy())
            return real(*a)
        cover.attributes = attributes
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        old, new = cover._before, cover._after
        self.assertIsNotNone(new)
        first_far = sum(ImageChops.difference(lasts[0], old).convert("L").getdata())
        last_far = sum(ImageChops.difference(lasts[-1], new).convert("L").getdata())
        self.assertGreater(first_far, 0)                        # (moving from the first frame)
        self.assertLess(last_far, first_far)                    # (ends on the new page)

    def test_press_during_it_is_held(self):
        nw = self.nw
        nw.show_list()
        cover = nw._page_cover
        pump(self.app, lambda: self.app.clock.active(cover, "drill"), timeout=0.5)
        got = []
        target = nw.list_view.frame
        self.app.root.bind_all("<ButtonPress-1>", lambda e: got.append(e.widget), add="+")
        x, y = target.winfo_rootx() + 20, target.winfo_rooty() + 20
        w = cover if cover.winfo_class() == "Canvas" else cover.winfo_children()[0]
        w.event_generate("<ButtonPress-1>", x=x - w.winfo_rootx(), y=y - w.winfo_rooty(), rootx=x, rooty=y)
        self.assertIs(nw._page_cover, cover)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        pump(self.app, timeout=0.05)
        self.assertEqual(len(got), 1)                           # (once, as the change ended ...)
        self.assertIsNot(got[0], cover)                         # (... to the page under it)
        self.assertIs(got[0].winfo_toplevel(), nw.win)

    def test_back_mid_change_never_shows_the_live_note(self):
        self.see_through()
        nw = self.nw
        seen = []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                c = nw._page_cover
                seen.append(c is not None and bool(c.winfo_exists()) and bool(c.winfo_ismapped()))
            return real(*a)
        nw.win.attributes = attributes
        try:
            nw.show_list()
            pump(self.app, timeout=0.07)
            nw.show_home()
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            nw.win.attributes = real
        self.assertNotIn(False, seen[:-2])
        self.assertTrue(nw.home.winfo_ismapped())

    def test_reduced_fades_without_moving(self):
        self.app.set_motion("reduced")
        self.nw.show_bin()
        self.assertIsNotNone(self.nw._page_cover)
        self.assertEqual(self.nw._page_move, 0)
        self.settle()
        self.assertIsNone(self.nw._page_cover)

    def test_off_switches_at_once(self):
        self.app.set_motion("off")
        self.nw.show_bin()
        self.assertIsNone(getattr(self.nw, "_page_cover", None))
        self.nw.win.update_idletasks()
        self.assertTrue(self.nw.bin_view.frame.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
