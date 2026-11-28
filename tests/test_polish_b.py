"""Polish, phase B (v1.2.6, from the app review): round chips, bin cards like the list's, the big
calendar, smooth period lines, a way back to this month, menus from the keyboard, focus rings, and
the menu and Settings trims with a Settings gear on the rail."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from _support import close_app, make_app, pump
from texts import tr
from ui_common import FlatButton, PopupMenu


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

    def key(self, widget, seq):
        widget.event_generate(seq, when="tail")
        self.settle(0.2)


class ChipTest(Case):
    """Item 11: a text button is a smooth rounded chip (a picture behind its words), its corners on
    what is around it; the chosen choice keeps its edge ring."""

    def test_flat_button_is_a_rounded_picture(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        b = nw.settings_view.motion_buttons[self.app.clock.mode]
        self.assertTrue(str(b.cget("image")).startswith("pyimage"))
        self.assertEqual(str(b.master.cget("bg")), str(super(FlatButton, b).cget("bg")))    # (corners blend)
        self.assertEqual(b.cget("highlightthickness"), 1)                                 # (chosen: its ring)


class BinCardTest(Case):
    """Item 12: a bin card is drawn as the list's: the title first, a quiet footer with the days
    left, restore and delete as icons under the mouse."""

    def test_bin_card_like_a_list_card(self):
        app, nw = self.app, self.nw
        note = app.blank_note()
        note.body = "장보기\n우유"
        app.trash_note(note.id)
        nw.show_bin()
        self.settle()
        bv = nw.bin_view
        restore, delete = bv.buttons[note.id]
        card = restore.master.master
        self.assertTrue(hasattr(card, "lifts"))
        self.assertFalse(card.lifts.icons_shown)                    # at rest: no icons
        self.assertEqual(bv.notices[note.id].cget("text"), bv.time_left(note))
        bv.delete_forever(note)                                       # first click: it asks again
        self.assertEqual(bv.notices[note.id].cget("text"), tr("confirm_delete"))
        self.assertIn(note.id, app.notes)


class CalendarTest(Case):
    def open_big(self):
        nw = self.nw
        self.app.set_motion("off")
        nw.toggle_calendar()
        self.settle(0.5)
        cal = nw.calendar
        cal.click_view("big")
        self.settle(0.5)
        return cal

    def test_a_last_row_of_next_month_gives_its_room(self):
        """Item 13: a week row all of next month is dropped in the big view; the grid as tall."""
        cal = self.open_big()
        cal._page_to((2026, 11))            # (its sixth row is all December)
        self.settle(0.3)
        rows = sorted({c[1] for c in cal._cells})
        self.assertEqual(len(rows), 5)
        self.assertEqual(int(cal.grid.cget("height")), cal.head_h + 6 * cal.cell_h)

    def test_period_lines_are_smooth_pictures(self):
        """Item 16: the small view's period line is a picture (Tk's round caps were rough)."""
        app, nw = self.app, self.nw
        t = date.today()
        n = app.blank_note(date=(t - timedelta(days=2)).isoformat())
        n.body, n.end_date = "여행", t.isoformat()
        nw.toggle_calendar()
        self.settle(0.5)
        g = nw.calendar.grid
        items = g.find_withtag("period")
        self.assertTrue(items)
        self.assertTrue(all(g.type(i) == "image" for i in items))

    def test_month_number_goes_back_to_this_month(self):
        """Item 22: a click (not a drag) on the month's number, another month showing: this month."""
        nw = self.nw
        nw.toggle_calendar()
        self.settle(0.5)
        cal = nw.calendar
        t = date.today()
        cal._page_to((t.year + t.month // 12, t.month % 12 + 1))
        self.settle(0.3)
        self.assertTrue(cal._away())
        cv = cal.head_cv
        x0, y0, x1, y1 = cv.bbox(cv.find_withtag("monthnum")[0])
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        rx, ry = cv.winfo_rootx() + x, cv.winfo_rooty() + y
        cv.event_generate("<ButtonPress-1>", x=x, y=y, rootx=rx, rooty=ry, when="tail")
        cv.event_generate("<ButtonRelease-1>", x=x, y=y, rootx=rx, rooty=ry, when="tail")
        self.settle(0.4)
        self.assertFalse(cal._away())


class KeyboardTest(Case):
    def test_shift_f10_in_the_text_opens_its_menu(self):
        """Item 14: Shift+F10 (or the Menu key) in the memo text: the text's menu, at the caret."""
        nw = self.nw
        nw.body.focus_force()
        self.settle(0.1)
        self.key(nw.body, "<Shift-F10>")
        menu = PopupMenu.current
        self.assertIsNotNone(menu)
        self.assertIn(tr("menu_cut"), menu.labels())

    def test_menu_key_elsewhere_opens_the_note_menu(self):
        nw = self.nw
        nw.btn_settings.focus_force()
        self.settle(0.1)
        self.key(nw.btn_settings, "<App>")
        menu = PopupMenu.current
        self.assertIsNotNone(menu)
        self.assertIn(tr("menu_tidy"), menu.labels())

    def test_buttons_take_the_keys_with_a_ring(self):
        """Item 23: Tab reaches a button; it shows a ring while it has the keys; Enter presses it."""
        nw = self.nw
        b = nw.btn_settings
        self.assertEqual(str(b.cget("takefocus")), "1")
        b.focus_force()
        self.settle(0.1)
        self.assertTrue(b.find_withtag("focusring"))
        self.key(b, "<Return>")
        self.assertEqual(nw.view, "settings")
        nw.show_home()                          # (back on the memo, the text takes the keys)
        nw.body.focus_force()
        self.settle(0.2)
        self.assertFalse(b.find_withtag("focusring"))


class HexTest(Case):
    """A colour by its hex code on the colour pages (the user: "#FFF1DE" or "FFF1DE", both)."""

    def test_both_forms_read(self):
        from ui_common import parse_hex
        self.assertEqual(parse_hex("#FFF1DE"), "#FFF1DE")
        self.assertEqual(parse_hex("fff1de"), "#FFF1DE")
        self.assertEqual(parse_hex(" #ff f1de "), "#FFF1DE")
        for bad in ("", "#FFF", "FFF1D", "#GGGGGG", "FFF1DE0"):
            self.assertIsNone(parse_hex(bad), bad)

    def type_into(self, entry, text):
        entry.focus_force()
        self.settle(0.1)
        for ch in text:
            entry.event_generate("<KeyPress>", keysym="numbersign" if ch == "#" else ch, when="tail")
        entry.event_generate("<KeyPress>", keysym="Return", when="tail")
        self.settle(0.3)

    def test_typed_code_sets_the_memo_colour(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        sv = nw.settings_view
        sv.open("set_color", animated=False)
        self.settle(0.3)
        row, dot, well, var, entry, hint, bad = sv.hex_rows["memo"]
        self.type_into(entry, "fff1de")
        self.assertEqual(nw.note.color.upper(), "#FFF1DE")
        self.assertIn("#FFF1DE", self.app.prefs.custom_colors)      # (kept among the personal colours)
        self.assertEqual(var.get(), "")
        self.type_into(entry, "zz12")
        self.assertEqual(bad.cget("text"), tr("hex_bad"))
        self.assertEqual(nw.note.color.upper(), "#FFF1DE")         # (unchanged)


class RailWhileMovingTest(Case):
    """The rail coming back while notes are dragged: no slide (its picture stayed behind, the user)."""

    def test_no_slide_while_moving(self):
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        rc.hide()
        self.settle(1.0)
        self.assertTrue(rc.hidden)
        app.moving = True
        try:
            rc.show()
            self.assertIsNone(rc._cover)
            self.assertFalse(rc.hidden)
        finally:
            app.moving = False


class TrimTest(Case):
    """The user's trim (v1.2.6): Settings on the rail at every size, the menus without repeats."""

    def test_gear_opens_settings(self):
        nw = self.nw
        b = nw.btn_settings
        b.event_generate("<Enter>", when="tail")
        b.event_generate("<ButtonPress-1>", x=4, y=4, when="tail")
        b.event_generate("<ButtonRelease-1>", x=4, y=4, when="tail")
        self.settle(0.4)
        self.assertEqual(nw.view, "settings")

    def test_folded_note_menu_still_has_settings(self):
        nw = self.nw
        nw.toggle_collapse(instant=True)
        self.settle()
        labels = nw._note_menu(nw.win.winfo_rootx() + 20, nw.win.winfo_rooty() + 10).labels()
        self.assertIn(tr("menu_settings"), labels)
        self.assertIn(tr("menu_calendar"), labels)          # (no rail: the view buttons are here)


if __name__ == "__main__":
    unittest.main()
