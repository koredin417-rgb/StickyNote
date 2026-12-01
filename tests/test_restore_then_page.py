"""v1.2.26 (review): a calendar day clicked while its note was minimized and folded: the note came
back (restore) and showed the day's list, but the unfold that goes with it was skipped while the note
was still coming back, so it came back folded, the list out of sight: the click seemed to do nothing.
It unfolds once it is back."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class RestoreThenPageTest(unittest.TestCase):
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

    def test_a_folded_minimized_note_opened_to_a_page_comes_back_unfolded(self):
        nw = self.nw
        nw.toggle_collapse()
        self.settle()
        self.assertTrue(nw.pad.collapsed)
        nw.minimize()
        self.settle()
        self.assertTrue(nw.minimized)
        nw.restore()                                # (as the calendar's day click does: _note() ...)
        nw.show_list()                              # (... then the day's list)
        self.settle(0.6)
        self.assertFalse(nw.minimized)
        self.assertFalse(nw.rolling)
        self.assertFalse(nw.pad.collapsed)
        self.assertEqual(nw.view, "list")
        self.assertTrue(nw.list_view.frame.winfo_ismapped())

    def test_a_closed_note_leaves_no_border_state(self):
        """v1.2.26 (review): each window's border colour and region state was kept by its handle for good;
        a new note given a closed one's handle skipped its own border (the colour "already set"), and
        showed Windows' default border. A closed note's entries go."""
        import winapi
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        hwnd = winapi.hwnd_of(other.win)
        self.assertIn(hwnd, winapi._BORDER_RGB)
        other.close()
        self.settle(0.6)
        self.assertNotIn(hwnd, winapi._BORDER_RGB)
        self.assertNotIn(hwnd, winapi._BORDER_OFF)


if __name__ == "__main__":
    unittest.main()
