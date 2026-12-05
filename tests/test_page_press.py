"""v1.2.27 (the user, after the page-change look: "1 and 2"): a rail button shows pressed the moment it is
pressed (it showed nothing until the release, the click's ~100 ms), and a page button starts making its page
then, so the release only shows it; dragged off before the release, nothing happens (as before)."""
import tempfile
import unittest
from pathlib import Path

import ui_note
from _support import close_app, make_app, patched, pump
from store import Note


class PagePressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        with patched(ui_note, "LIST_AHEAD_MS", 60_000):     # (not made ahead: the press makes it)
            self.app = make_app(Path(self.tmp.name))
            pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        for i in range(4):
            self.app.add_note(Note(header=f"메모 {i}", body="본문 " * 10))
        pump(self.app, timeout=0.3)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def _send(self, widget, seq, x=4, y=4):
        widget.event_generate(seq, x=x, y=y, when="tail")
        pump(self.app, timeout=0.15)

    def test_a_rail_button_looks_pressed_while_held(self):
        b = self.nw.btn_list
        rest, hover = str(b.cget("bg")).upper(), str(b._hover).upper()     # (the rail's own shade)
        self._send(b, "<ButtonPress-1>")
        pressed = b.cget("bg").upper()
        self.assertNotIn(pressed, (rest, hover))                            # (pressed: a step past its hover
        ink = sum(b.winfo_rgb(b._fg))                                        # toward its ink)
        self.assertLess(abs(sum(b.winfo_rgb(pressed)) - ink), abs(sum(b.winfo_rgb(hover)) - ink))
        self._send(b, "<ButtonRelease-1>", x=-50, y=-50)                     # (let go off it: nothing)
        self.assertEqual(b.cget("bg").upper(), rest)
        self.assertEqual(self.nw.view, "home")

    def test_the_press_makes_the_list_and_the_release_shows_it(self):
        lv = self.nw.list_view
        self.assertEqual(lv.live_cards(), 0)
        self._send(self.nw.btn_list, "<ButtonPress-1>")
        self.assertEqual(self.nw.view, "home")                  # (not yet: on the release)
        self.assertGreater(lv.live_cards(), 0)                  # (made at the press)
        card = next(iter(lv.cards.values()))[0]
        self.assertGreater(card.winfo_width(), 1)               # (and laid out, out of sight)
        self._send(self.nw.btn_list, "<ButtonRelease-1>")
        pump(self.app, lambda: self.nw.view == "list", timeout=1)
        self.assertEqual(self.nw.view, "list")

    def test_resting_on_the_bin_link_makes_the_bin_page(self):
        self.nw.show_list()
        pump(self.app, lambda: self.nw.view == "list", timeout=1)
        pump(self.app, timeout=0.5)
        self.assertIsNone(self.nw._bin_view)
        self.nw.list_view.bin_glyph.event_generate("<Enter>", x=2, y=2, when="tail")
        pump(self.app, lambda: self.nw._bin_view is not None, timeout=1)
        pump(self.app, timeout=0.1)
        bv = self.nw._bin_view
        self.assertIsNotNone(bv)                                # (made on the rest)
        self.assertTrue(all(w.winfo_width() > 1 for w in bv.frame.winfo_children() if w.winfo_manager()))
        self.assertFalse(bv.frame.winfo_ismapped())             # (laid out, out of sight)
        self.assertEqual(self.nw.view, "list")

    def test_dragged_off_the_page_is_not_changed(self):
        self._send(self.nw.btn_list, "<ButtonPress-1>")
        self._send(self.nw.btn_list, "<ButtonRelease-1>", x=-50, y=-50)
        pump(self.app, timeout=0.3)
        self.assertEqual(self.nw.view, "home")


if __name__ == "__main__":
    unittest.main()
