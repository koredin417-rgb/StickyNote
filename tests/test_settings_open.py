"""Opening Settings on a small note (its window grows for it) drills into it, as Settings' own pages
do (v1.2.16). Before: on a solid note a card faded out after an idle pass (the first frame 193 ms
after the click, transition_bench); on a see-through one the note was hidden under a card window at
1/255 and Settings cut in (0 frames): a hand-over between two windows, the kind that blanked."""
import tempfile
import unittest
from pathlib import Path

from PIL import ImageChops, ImageStat

from _support import close_app, make_app, pump


class SettingsOpenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        self.nw.win.geometry(f"{px(260)}x{px(300)}+200+150")
        self.nw.body.insert("1.0", chr(10).join(f"line {i}" for i in range(20)))
        self.settle(0.6)
        if self._testMethodName.endswith("_see_through"):   # (see-through as it shows: Settings made so)
            self.nw.set_transparency(40)
            self.settle()
        self.nw._ready_settings()                   # (made ahead, as 2.5 s after a note shows)
        self.settle(0.3)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def open(self, see):
        nw = self.nw
        if see:
            nw.set_transparency(40)
            self.settle()
        own = round(nw.pad.alpha * 255)
        frames, alphas = [], []
        win = nw.win
        real = win.attributes

        def note(c):
            if c is not None and hasattr(c, "_t") and c._last is not None:
                frames.append(c._last.copy())

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                alphas.append(round(float(a[1]) * 255))
                note(nw._page_cover)
            return real(*a)
        win.attributes = attributes
        try:
            nw.show_settings()
            cover = nw._page_cover
            self.assertIsNotNone(cover)                         # (a drill into Settings)
            self.cover_top = cover.winfo_toplevel()
            if not see:
                real_c = cover.attributes

                def cattr(*a):
                    if len(a) >= 2 and a[0] == "-alpha":
                        note(cover)
                    return real_c(*a)
                cover.attributes = cattr
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            win.attributes = real
        self.assertTrue(nw._wide)
        self.assertGreaterEqual(len(frames), 6)
        after = cover._after
        self.assertIsNotNone(after)
        far = lambda a, b: ImageStat.Stat(ImageChops.difference(a, b).convert("L")).mean[0]
        self.assertGreater(far(frames[0], after), far(frames[-1], after) + 3)
        self.assertLess(far(frames[-1], after), 3)
        self.assertEqual(nw.view, "settings")
        return own, alphas, cover

    def test_solid(self):
        self.open(False)

    def test_see_through_never_hides_the_note(self):
        own, alphas, cover = self.open(True)
        self.assertGreaterEqual(min(alphas), own - 2)           # (never 1/255 under a card)
        self.assertIs(self.cover_top, self.nw.win)              # (drawn in the note: no second window)
        self.assertAlmostEqual(float(self.nw.win.attributes("-alpha")), self.nw.pad.alpha, places=3)

    def laid_out_at(self, see):
        """The widths Settings' list was laid out for while it opened in the grown window."""
        import settings_list
        from _support import patched
        self.assertEqual(self.nw.pad.alpha < 0.999, see)
        widths = []
        real = settings_list.SettingsList.layout

        def layout(sl, width=None):         # (laid out anew: one asked again as it is returns at once)
            was = sl._laid
            out = real(sl, width)
            if sl._laid != was:
                widths.append(sl._laid[0])
            return out
        with patched(settings_list.SettingsList, "layout", layout):
            self.nw.show_settings()
            pump(self.app, lambda: self.nw._page_cover is None, timeout=1.5)
        final = self.nw.settings_view.list.cv.winfo_width()
        return widths, final

    def test_laid_out_once_at_its_size(self):
        """(v1.2.17) Tk hands a window's new size to its frames only as it handles the window's own
        <Configure>, later: Settings put in meanwhile was laid out and drawn at the old width, then the
        rail's, then its own (260, 222, 282 px: ~70 ms of every opening). Its frames take the grown size
        first, under the card; Settings is laid out once, at its own width."""
        widths, final = self.laid_out_at(False)
        self.assertTrue(widths)
        self.assertEqual(set(widths), {final}, widths)

    def test_laid_out_once_at_its_size_see_through(self):
        widths, final = self.laid_out_at(True)
        self.assertTrue(widths)
        self.assertEqual(set(widths), {final}, widths)

    def test_first_frame_without_an_idle_pass(self):
        import time
        nw = self.nw
        t0 = time.perf_counter()
        nw.show_settings()
        cover = nw._page_cover
        seen = []
        real = cover.attributes

        def cattr(*a):
            if len(a) >= 2 and a[0] == "-alpha" and hasattr(cover, "_t"):
                seen.append(time.perf_counter() - t0)
            return real(*a)
        cover.attributes = cattr
        end = time.perf_counter() + 0.5
        i = 0
        while time.perf_counter() < end and nw._page_cover is cover:
            i += 1                                              # (the mouse moving: no idle pass)
            nw.win.event_generate("<Motion>", x=10 + i % 40, y=80, when="tail")
            self.app.root.dooneevent(4 | 16 | 2)
        self.assertTrue(seen)                                   # (before: none in 0.5 s, the mouse moving)
        self.assertLess(seen[0], 0.25)                          # (Settings laid out at its size first: ~0.12 s)


if __name__ == "__main__":
    unittest.main()
