"""Polish, phase A (2026-11-28, from the app review): what looked unfinished, made complete."""
import tempfile
import unittest
from datetime import date
from pathlib import Path

import texts
from _support import close_app, make_app, pump
from texts import tr
from ui_common import DONE, MIN_H, MIN_W, TODO, PopupMenu


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()

    def tearDown(self):
        PopupMenu.close_current()
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)


class BarTest(Case):
    def test_bottom_bar_is_a_rounded_card(self):
        nw = self.nw
        nw.show_undo_action("잠깐", lambda: None)
        self.settle()
        self.assertTrue(nw.toast.winfo_ismapped())
        cards = nw.toast.find_withtag("card")
        self.assertEqual(len(cards), 1)                                 # the smooth card picture
        self.assertEqual(str(nw.toast.cget("bg")).upper(), str(nw.colors.bg).upper())   # (corners blend)
        self.assertEqual(int(nw.toast.cget("width")), nw.toast_box.winfo_reqwidth() + 2 * self.app.px(3))
        self.assertEqual(str(nw.toast_text.cget("text")), "잠깐")


class FoldTest(Case):
    def test_first_fold_keeps_the_title(self):
        nw = self.nw
        nw.set_style("header")
        nw.header_var.set("아이디어")
        nw.sync_from_widgets()
        self.app.prefs.tips_seen = []
        nw.toggle_collapse(instant=True)
        self.settle()
        texts_shown = [nw.row.itemcget(i, "text") for i in nw.row.find_withtag("text")]
        self.assertTrue(any("아이디어" in t for t in texts_shown), texts_shown)
        hints = nw.row.find_withtag("hint")
        if hints:                           # (where it fits: quieter, after the title)
            self.assertEqual(nw.row.itemcget(hints[0], "fill"), nw.colors.muted_text)

    def test_folded_text_has_no_todo_boxes(self):
        nw = self.nw
        nw.body.insert("1.0", f"{TODO}장보기\n{DONE}회의록")
        nw.sync_from_widgets()
        self.assertEqual(nw._fold_lines(), ["장보기", "회의록"])


class HintTest(Case):
    def test_title_and_search_hints(self):
        nw = self.nw
        nw.set_style("header")
        self.settle()
        hint = nw.header_hint.label
        self.assertTrue(hint.winfo_ismapped())
        self.assertEqual(hint.cget("text"), tr("hint_title"))
        nw.header_var.set("제목 있음")
        self.settle(0.1)
        self.assertFalse(hint.winfo_ismapped())
        nw.show_list()
        self.settle()
        lv = nw.list_view
        lv.search_entry.focus_force()
        self.settle(0.1)
        self.assertFalse(lv.search_hint.label.winfo_ismapped())    # the caret in it: no hint behind it
        lv.frame.focus_force()
        self.settle(0.1)
        self.assertTrue(lv.search_hint.label.winfo_ismapped())     # empty and idle: the hint
        lv.search.set("x")
        self.settle(0.1)
        self.assertFalse(lv.search_hint.label.winfo_ismapped())


class WordingTest(Case):
    def test_english_top_bar(self):
        self.assertEqual(texts.date_row(date(2026, 11, 28), lang="en"), ("28", "Nov · Saturday"))

    def test_inline_picture_action_named_apart(self):
        self.assertNotEqual(tr("add_picture_bar"), tr("tip_picture"))
        self.assertFalse(tr("add_picture_bar").startswith("+"))


class BarButtonsTest(Case):
    def test_minimize_keeps_its_place_on_pages(self):
        nw = self.nw
        self.settle()
        home_x = nw.btn_min.winfo_rootx()
        nw.show_list()
        self.settle()
        self.assertTrue(nw.btn_close.winfo_ismapped())                 # (× closes the page there)
        self.assertEqual(nw.btn_min.winfo_rootx(), home_x)             # not moved into ×'s spot
        nw.go_back()
        self.settle()
        self.assertTrue(nw.btn_close.winfo_ismapped())

    def test_grip_off_the_list_page_unless_near(self):
        nw = self.nw
        nw.show_list()
        self.settle()
        if not nw._grip_near():
            self.assertFalse(nw.grip.winfo_ismapped())
        nw.go_back()
        self.settle()
        self.assertTrue(nw.grip.winfo_ismapped())


class TodoBoxTest(Case):
    def test_boxes_drawn_before_the_text(self):
        nw, b = self.nw, self.nw.body
        b.insert("1.0", f"{TODO}장보기\n{DONE}회의록\n보통")
        nw._refresh_bullets()
        self.settle()
        shown = [lbl for lbl in nw._box_pool if lbl.winfo_ismapped()]
        self.assertEqual(len(shown), 2)
        pad = int(b.cget("padx"))
        for row, lbl in ((1, shown[0]), (2, shown[1])):
            text_x = b.bbox(f"{row}.2")[0]
            self.assertLess(lbl.winfo_x() + lbl.winfo_width(), text_x + 1, row)     # clear of the words
            self.assertGreaterEqual(lbl.winfo_x() + pad, b.bbox(f"{row}.0")[0] - 1, row)
        self.assertEqual(str(b.tag_cget("todo_box", "foreground")).upper(), str(nw.colors.bg).upper())

    def test_a_click_on_a_drawn_box_ticks_it(self):
        nw, b = self.nw, self.nw.body
        b.insert("1.0", f"{TODO}장보기")
        nw._refresh_bullets()
        b.focus_force()
        self.settle()
        box = next(lbl for lbl in nw._box_pool if lbl.winfo_ismapped())
        box.event_generate("<ButtonPress-1>", x=2, y=2)
        box.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.settle()
        self.assertEqual(b.get("1.0", "1.2"), DONE)


class MoreMenuTest(Case):
    def test_small_note_formats_are_one_icon_row(self):
        nw = self.nw
        nw.set_size(self.app.px(MIN_W), self.app.px(MIN_H))
        self.settle()
        nw.body.focus_force()
        self.settle()
        menu = nw._more_menu()
        self.settle(0.1)
        hidden_fmt = [b for b in nw.rail_hidden() if b in nw.format_buttons]
        self.assertEqual(len(menu.icon_cells), len(hidden_fmt))
        for b in hidden_fmt:
            self.assertNotIn(b.tooltip.text.split("\n")[0], menu.labels())


class MiniInTileTest(unittest.TestCase):
    """Auto layout: the docked mini calendar has its own size in its note-sized block (the user: a
    small month in one corner of a big window), against its note's edge; the big view fills it."""

    def test_mini_takes_its_size_against_the_note(self):
        from tiles import _mini_in_block
        least = (232, 242)
        left = _mini_in_block((269, 54, 797, 542), "mini", least, note=(801, 54, 1329, 542))
        self.assertEqual(left, (565, 54, 797, 296))                 # left of the note: on its edge, top
        right = _mini_in_block((1333, 54, 1861, 542), "mini", least, note=(801, 54, 1329, 542))
        self.assertEqual(right, (1333, 54, 1565, 296))
        above = _mini_in_block((801, 0, 1329, 400), "mini", least, note=(801, 404, 1329, 900))
        self.assertEqual(above, (801, 158, 1033, 400))
        self.assertEqual(_mini_in_block((0, 0, 900, 500), "big", least), (0, 0, 900, 500))
        self.assertEqual(_mini_in_block((0, 0, 200, 200), "mini", least), (0, 0, 200, 200))   # never past it


if __name__ == "__main__":
    unittest.main()
