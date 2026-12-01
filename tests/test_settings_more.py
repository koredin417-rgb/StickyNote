"""Settings more (v1.2.18): transparency on the memo colour page with "apply to all notes", the
calendar in its memo's colour, a period memo undone, the keys page (design:
docs/superpowers/specs/2026-12-01-settings-more-design.md)."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from texts import tr
from ui_common import CheckBox, PopupMenu, Slider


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

    def page(self, key, nw=None):
        nw = nw or self.nw
        nw.show_settings()
        self.settle()
        sv = nw.settings_view
        sv.open(key, animated=False)
        self.settle(0.1)
        return sv

    def slide(self, slider, frac):
        """A real click on ``slider``'s track at ``frac`` of it (through Tk's queue), pressed and let go
        (a press alone keeps the pointer: the next click elsewhere would go to the slider)."""
        x0, x1 = slider._span()
        x = round(x0 + frac * (x1 - x0))
        slider.event_generate("<Button-1>", x=x, y=slider.winfo_height() // 2, when="tail")
        slider.event_generate("<ButtonRelease-1>", x=x, y=slider.winfo_height() // 2, state=0x100, when="tail")
        self.settle(0.1)

    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle(0.1)


class TransparencyTest(Case):
    """v1.2.19 (the user: under the memo colour palette, with a check box; the Settings colour page's
    card rolled back): the colour dot's palette has the transparency slider and "Apply to all notes"
    under the colours. Checked, it sets every note; unchecked, only this one. The menu stays open
    while it is used."""

    def other(self):
        o = self.app.new_window(from_window=self.nw)
        self.settle()
        return o

    def palette(self, nw=None):
        menu = (nw or self.nw).color_menu()
        self.settle(0.1)
        return menu

    def test_the_palette_has_the_slider_and_check_under_the_colours(self):
        self.nw.set_transparency(20)
        menu = self.palette()
        self.assertEqual(menu.alpha_slider.value, 20)
        self.assertIn("20", menu.alpha_value.cget("text"))
        self.assertTrue(menu.alpha_check.on)
        self.assertEqual(menu.alpha_check.words.cget("text"), tr("alpha_all"))
        last_swatch = max(cv.winfo_rooty() + cv.winfo_height() for _c, cv in menu.swatch_cells)
        self.assertGreaterEqual(menu.alpha_slider.winfo_rooty(), last_swatch)       # (under the colours)
        self.assertGreater(menu.alpha_check.winfo_rooty(), menu.alpha_slider.winfo_rooty())
        inside = menu.top.winfo_rootx() + menu.top.winfo_width()
        self.assertLessEqual(menu.alpha_check.winfo_rootx() + menu.alpha_check.winfo_reqwidth(), inside)

    def test_look_c_ticks_and_a_smooth_pill(self):
        """The user's pick (v1.2.19, look C): five dots under the track (0 25 50 75 90), those up to the
        value filled; the number in a pill drawn as a smooth picture, following the knob."""
        self.nw.set_transparency(30)
        menu = self.palette()
        self.assertEqual(menu.alpha_slider.ticks, (0, 25, 50, 75, 90))
        self.assertEqual(menu.alpha_slider.ticks_on(), [0, 25])
        pill = str(menu.alpha_value.cget("image"))
        self.assertTrue(pill)                               # (a picture: no square Tk box)
        self.slide(menu.alpha_slider, 0.9)
        self.assertEqual(menu.alpha_slider.ticks_on(), [0, 25, 50, 75])
        self.assertNotEqual(str(menu.alpha_value.cget("image")), pill)
        self.assertIn(str(self.nw.pad.transparency), menu.alpha_value.cget("text"))

    def test_sliding_sets_every_note_when_checked_and_the_menu_stays(self):
        other = self.other()
        menu = self.palette()
        self.slide(menu.alpha_slider, 0.5)
        t = self.nw.pad.transparency
        self.assertGreater(t, 30)
        self.assertEqual(other.pad.transparency, t)
        self.assertEqual(self.app.prefs.transparency, t)
        self.assertIn(str(t), menu.alpha_value.cget("text"))
        self.assertIsNotNone(menu.top)                      # (still open: slide again, or pick a colour)
        self.assertIs(PopupMenu.current, menu)

    def test_unchecked_sets_only_this_note(self):
        other = self.other()
        menu = self.palette()
        self.click(menu.alpha_check)
        self.assertFalse(self.app.prefs.transparency_all)
        self.assertFalse(menu.alpha_check.on)
        self.assertIsNotNone(menu.top)
        self.slide(menu.alpha_slider, 0.5)
        self.assertGreater(self.nw.pad.transparency, 30)
        self.assertEqual(other.pad.transparency, 0)
        self.assertAlmostEqual(float(self.nw.win.attributes("-alpha")), self.nw.pad.alpha, places=2)
        self.assertAlmostEqual(float(other.win.attributes("-alpha")), 1.0, places=2)

    def test_checked_again_every_note_takes_this_ones(self):
        other = self.other()
        menu = self.palette()
        self.click(menu.alpha_check)
        self.slide(menu.alpha_slider, 0.5)
        t = self.nw.pad.transparency
        self.click(menu.alpha_check)
        self.assertTrue(self.app.prefs.transparency_all)
        self.assertTrue(menu.alpha_check.on)
        self.assertEqual(other.pad.transparency, t)
        self.assertEqual(self.app.prefs.transparency, t)

    def test_another_notes_palette_shows_its_own(self):
        other = self.other()
        menu = self.palette()
        self.click(menu.alpha_check)
        self.slide(menu.alpha_slider, 0.5)
        menu.close()
        self.settle(0.1)
        menu = self.palette(other)
        self.assertEqual(menu.alpha_slider.value, 0)
        self.assertFalse(menu.alpha_check.on)

    def test_each_note_keeps_its_own_after_a_restart(self):
        other = self.other()
        menu = self.palette()
        self.click(menu.alpha_check)
        self.slide(menu.alpha_slider, 0.5)
        menu.close()
        mine, theirs = self.nw.pad.id, other.pad.id
        t = self.nw.pad.transparency
        close_app(self.app)
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 2)
        self.settle()
        self.assertFalse(self.app.prefs.transparency_all)
        self.assertEqual(self.app.windows[mine].pad.transparency, t)
        self.assertEqual(self.app.windows[theirs].pad.transparency, 0)

    def test_a_new_note_takes_the_one_it_came_from(self):
        menu = self.palette()
        self.click(menu.alpha_check)
        self.slide(menu.alpha_slider, 0.5)
        menu.close()
        o = self.other()
        self.assertEqual(o.pad.transparency, self.nw.pad.transparency)

    def test_a_colour_still_closes_the_menu(self):
        menu = self.palette()
        self.slide(menu.alpha_slider, 0.3)
        color, cv = menu.swatch_cells[3]
        cv.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle(0.1)
        self.assertIsNone(menu.top)
        self.assertEqual(self.nw.note.color.upper(), color)

    def test_settings_rolled_back(self):
        """The colour page has no transparency card; the Transparency page no check box, and its slider
        sets every note (as before v1.2.18)."""
        other = self.other()
        sv = self.page("set_color")
        self.assertNotIn("set_color", getattr(sv, "alphas", {}))
        page = sv.pages["set_color"]
        self.assertFalse([w for w in _all(page) if isinstance(w, Slider)])
        self.nw.go_back()
        self.settle()
        sv.open("set_transparency", animated=False)
        self.settle(0.1)
        page = sv.pages["set_transparency"]
        self.assertFalse([w for w in _all(page) if isinstance(w, CheckBox)])
        self.app.set_transparency_all(False, self.nw)
        self.slide(sv.alpha, 0.5)
        self.assertGreater(other.pad.transparency, 30)
        self.assertEqual(other.pad.transparency, self.nw.pad.transparency)


def _all(w):
    out = [w]
    for c in w.winfo_children():
        out += _all(c)
    return out


class CalendarColourTest(Case):
    """"Calendar in its memo's colour" (Settings > main theme colour): off, the calendar is in the
    main theme colour (as before); on, in its own note's colours, and a new memo colour repaints it."""

    def setUp(self):
        super().setUp()
        self.app.set_theme_color("#CFE6FF")
        self.nw.set_color("#FFD6E7")
        self.nw.make_calendar()
        self.settle()
        self.cal = self.nw.calendar

    def switch_on_page(self):
        sv = self.page("set_theme_color")
        return sv, sv.calendar_switch

    def test_off_the_calendar_is_in_the_theme_colour(self):
        self.assertFalse(self.app.prefs.calendar_memo_color)
        self.assertEqual(self.cal.colors.bg, self.app.theme_colors().bg)

    def test_switched_on_it_takes_its_memo_colour(self):
        sv, switch = self.switch_on_page()
        self.assertFalse(switch.on)
        self.click(switch)
        self.assertTrue(self.app.prefs.calendar_memo_color)
        self.assertTrue(switch.on)
        self.assertEqual(self.cal.colors.bg, self.nw.colors.bg)
        self.assertNotEqual(self.cal.colors.bg, self.app.theme_colors().bg)
        self.assertEqual(self.cal.grid.cget("bg"), self.nw.colors.bg)

    def test_a_new_memo_colour_repaints_it(self):
        sv, switch = self.switch_on_page()
        self.click(switch)
        self.nw.set_color("#D7F5D0")
        self.settle(0.1)
        self.assertEqual(self.cal.colors.bg, self.nw.colors.bg)

    def test_switched_off_back_to_the_theme_colour(self):
        sv, switch = self.switch_on_page()
        self.click(switch)
        self.click(switch)
        self.assertFalse(self.app.prefs.calendar_memo_color)
        self.assertEqual(self.cal.colors.bg, self.app.theme_colors().bg)

    def test_locked_beside_another_note_it_takes_that_notes_colour(self):
        """v1.2.20 (the user: unlocked, then locked beside a note of another colour, it kept the old
        note's): the note it goes to repaints it."""
        self.app.set_calendar_memo_color(True)
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        other.set_color("#D7F5D0")
        w, h = other.pad.width, other.pad.height
        self.app.motion.run({other.pad.id: (1300, 100, 1300 + w, 100 + h)})
        pump(self.app, lambda: not self.app.motion.busy(), timeout=3)
        self.settle()
        self.cal.toggle_lock()                          # unlocked: it stays where it is
        self.settle()
        self.assertFalse(self.cal.docked)
        x0, y0, x1, y1 = self.cal.box()
        gap = self.app.px(4)
        self.cal.move_to((1300 - gap - (x1 - x0), 100, 1300 - gap, 100 + (y1 - y0)))   # beside the green note
        self.settle()
        self.cal.toggle_lock()                          # locked again: the green note takes it
        self.settle()
        self.assertIs(self.cal.nw, other)
        self.assertEqual(self.cal.colors.bg, other.colors.bg)
        self.assertNotEqual(self.cal.colors.bg, self.nw.colors.bg)
        self.assertEqual(self.cal.grid.cget("bg"), other.colors.bg)

    def test_only_true_is_on_in_the_file(self):
        from store import Prefs
        self.assertFalse(Prefs.from_dict({"calendar_memo_color": "yes"}).calendar_memo_color)
        self.assertTrue(Prefs.from_dict({"calendar_memo_color": True}).calendar_memo_color)



class PeriodUndoTest(Case):
    """A period memo made by dragging across days can be undone from the bottom bar (as moving a
    memo can); Esc while dragging makes nothing."""

    def setUp(self):
        super().setUp()
        self.nw.body.insert("1.0", "the memo before")
        self.nw.sync_from_widgets()
        self.before = self.nw.note
        self.nw.make_calendar()
        self.settle()
        self.cal = self.nw.calendar
        self.settle()

    def centre(self, day):
        x0, y0, x1, y1, _d = next(c for c in self.cal._cells if c[4] == day)
        return (x0 + x1) // 2, (y0 + y1) // 2

    def days(self):
        month = [c[4] for c in self.cal._cells if c[4].month == self.cal.month[1]]
        return month[3], month[5]

    def drag(self, a, b, esc=False):
        g = self.cal.grid
        (ax, ay), (bx, by) = self.centre(a), self.centre(b)
        g.focus_force()
        g.event_generate("<ButtonPress-1>", x=ax, y=ay, when="tail")
        self.settle(0.05)
        for f in (0.3, 0.7, 1.0):
            g.event_generate("<B1-Motion>", x=round(ax + f * (bx - ax)), y=round(ay + f * (by - ay)),
                             state=0x100, when="tail")
            self.settle(0.03)
        if esc:                             # (to the calendar, or to the note that kept the keys)
            (g if esc == "calendar" else self.nw.body).event_generate("<KeyPress-Escape>", when="tail")
            self.settle(0.05)
        g.event_generate("<ButtonRelease-1>", x=bx, y=by, when="tail")
        self.settle(0.2)

    def periods(self):
        return [n for n in self.app.notes.values() if n.end_date and not n.deleted]

    def undo(self):
        self.assertTrue(self.nw.toast.place_info(), "Undo offered")     # (the bar shows; its button
                                                                        # is packed in it always)
        self.nw.undo_button.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle(0.2)

    def test_dragging_across_days_offers_undo(self):
        a, b = self.days()
        self.drag(a, b)
        made = self.periods()
        self.assertEqual(len(made), 1)
        self.assertIs(self.nw.note, made[0])
        self.assertTrue(self.nw.toast.place_info())
        self.assertIn(f"{b.month}/{b.day}", self.nw.toast_text.cget("text"))

    def test_undo_takes_it_away_and_shows_the_memo_before(self):
        a, b = self.days()
        self.drag(a, b)
        made = self.periods()[0]
        self.undo()
        self.assertEqual(self.periods(), [])
        self.assertNotIn(made.id, self.app.notes)
        self.assertIs(self.nw.note, self.before)

    def test_undo_after_typing_keeps_the_words_in_the_bin(self):
        a, b = self.days()
        self.drag(a, b)
        made = self.periods()[0]
        self.nw.body.insert("1.0", "typed in the period")
        self.nw.sync_from_widgets()
        self.undo()
        self.assertIn(made.id, self.app.notes)
        self.assertTrue(made.deleted)
        self.assertIs(self.nw.note, self.before)

    def test_esc_while_dragging_makes_nothing(self):
        a, b = self.days()
        count = len(self.app.notes)
        self.drag(a, b, esc="calendar")
        self.assertEqual(self.periods(), [])
        self.assertEqual(len(self.app.notes), count)
        self.assertEqual(self.cal.grid.find_withtag("ghost"), ())
        self.assertIs(self.nw.note, self.before)

    def test_esc_in_the_note_while_dragging_makes_nothing(self):
        a, b = self.days()
        self.drag(a, b, esc="note")
        self.assertEqual(self.periods(), [])
        self.assertEqual(self.cal.grid.find_withtag("ghost"), ())
        self.assertEqual(self.nw.view, "home")


if __name__ == "__main__":
    unittest.main()
