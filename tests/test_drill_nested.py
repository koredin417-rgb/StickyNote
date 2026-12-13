"""A page change begun while another is still putting its window up leaves no window behind (2026-12-13,
the user: Settings and Esc pressed again and again fast; the preview's log: a second drill started
inside the first one's set-up, both windows went up, the note kept only the first's and closed it, the
second stayed on the screen, a still picture of the note over it)."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

import note_drill
from _support import close_app, make_app, patched, pump


class NestedDrillTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        nw = self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        nw.win.geometry(f"{px(320)}x{px(420)}")
        pump(self.app, timeout=0.5)
        nw.show_settings()
        pump(self.app, timeout=1.5)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def _covers(self):
        return [w for w in self.nw.win.winfo_children()
                if isinstance(w, tk.Toplevel) and w.winfo_exists() and w.winfo_ismapped()
                and w.overrideredirect()]

    def test_a_drill_begun_during_another_ones_setup_leaves_nothing(self):
        nw = self.nw
        before = nw._page_area_picture()
        self.assertIsNotNone(before)
        real = note_drill.winapi.paint_now
        fired = []

        def paint_now(w):                   # (as on the user's screen: events handled in the set-up)
            if not fired:
                fired.append(1)
                nw._drill(nw._page_area_picture(), True)
            return real(w)
        with patched(note_drill.winapi, "paint_now", paint_now):
            nw._drill(before, False)
        self.assertTrue(fired)
        pump(self.app, lambda: not self._covers() and getattr(nw, "_page_cover", None) is None, timeout=2.0)
        self.assertEqual([str(w) for w in self._covers()], [], "a page change's window stayed up")


if __name__ == "__main__":
    unittest.main()
