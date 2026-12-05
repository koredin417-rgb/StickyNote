"""v1.2.27 (the second look's benchmarks: a memo's first click to its list took 69 ms, later ones ~20):
the list is made ahead once the app is quiet, as Settings is, so its first opening finds its rows and
their colours made (the cold part: card colours worked out, rows and their text built for the first
time)."""
import tempfile
import unittest
from pathlib import Path

import list_cards
import ui_note
from _support import Spy, close_app, make_app, patched, pump
from store import Note


class ListAheadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        with patched(ui_note, "LIST_AHEAD_MS", 200):
            self.app = make_app(Path(self.tmp.name))
            pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        for i, color in enumerate(("#FFE38A", "#CFE6FF", "#FFD6E7", "#D7F5D0")):
            self.app.add_note(Note(header=f"메모 {i}", body="본문 " * 10, color=color))
        list_cards._CARD_COLORS.clear()             # (cold: as in a new session)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_the_list_is_made_ahead_while_quiet(self):
        lv = self.nw.list_view
        self.assertEqual(lv.live_cards(), 0)
        pump(self.app, lambda: lv.live_cards() > 0, timeout=5)
        self.assertGreater(lv.live_cards(), 0)          # (made, unseen)
        self.assertEqual(self.nw.view, "home")
        made = Spy(wraps=list_cards._card_colors)
        with patched(list_cards, "_card_colors", made):
            self.nw.show_list()
            pump(self.app, timeout=0.6)
        self.assertEqual(self.nw.view, "list")
        self.assertEqual(made.call_count, 0)            # (every card's colours ready from the ahead pass)
        self.assertGreater(lv.live_cards(), 0)

    def test_the_list_made_ahead_is_laid_out_and_shown_once_out_of_sight(self):
        # (the first click's slide spent ~30 ms laying the list out and Windows making its widgets' windows
        # as they first showed, 6 ms later: done ahead, unseen)
        lv = self.nw.list_view
        mapped = []
        lv.frame.bind("<Map>", lambda e: mapped.append(e.widget), add="+")
        pump(self.app, lambda: lv.live_cards() > 0, timeout=5)
        pump(self.app, timeout=0.2)
        card = next(iter(lv.cards.values()))[0]
        self.assertGreater(card.winfo_width(), 1)               # (laid out at the page's width)
        self.assertIn(lv.frame, mapped)                         # (shown once: its windows made)
        self.assertFalse(lv.frame.winfo_ismapped())             # (and gone again)
        self.assertEqual(self.nw.view, "home")

    def test_resting_on_the_list_button_makes_it_now(self):
        close_app(self.app)
        with patched(ui_note, "LIST_AHEAD_MS", 60_000):         # (not made ahead: the rest on it makes it)
            self.app = make_app(Path(self.tmp.name))
            pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.app.add_note(Note(header="메모", body="본문"))
        pump(self.app, timeout=0.3)
        lv = self.nw.list_view
        self.assertEqual(lv.live_cards(), 0)
        self.nw.btn_list.event_generate("<Enter>", x=4, y=4, when="tail")
        pump(self.app, lambda: lv.live_cards() > 0, timeout=1.5)
        self.assertGreater(lv.live_cards(), 0)
        self.assertEqual(self.nw.view, "home")

    def test_not_while_the_user_is_on_another_page_but_later(self):
        self.nw.show_settings()
        pump(self.app, timeout=1.5)
        self.assertEqual(self.nw.list_view.live_cards(), 0)     # (not under Settings)
        self.nw.show_home()
        pump(self.app, lambda: self.nw.list_view.live_cards() > 0, timeout=8)
        self.assertGreater(self.nw.list_view.live_cards(), 0)   # (back on the memo: made then)


if __name__ == "__main__":
    unittest.main()
