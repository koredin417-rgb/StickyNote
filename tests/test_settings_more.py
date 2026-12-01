"""Settings more (v1.2.18): transparency on the memo colour page with "apply to all notes", the
calendar in its memo's colour, a period memo undone, the keys page (design:
docs/superpowers/specs/2026-12-01-settings-more-design.md)."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from ui_common import PopupMenu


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
        """A real click on ``slider``'s track at ``frac`` of it (through Tk's queue)."""
        x0, x1 = slider._span()
        x = round(x0 + frac * (x1 - x0))
        slider.event_generate("<Button-1>", x=x, y=slider.winfo_height() // 2, when="tail")
        self.settle(0.1)

    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle(0.1)


class TransparencyTest(Case):
    """The memo colour page has the transparency slider; "apply to all notes" (checked) sets every
    note, unchecked only this one; the Transparency page has the same and they move together."""

    def other(self):
        o = self.app.new_window(from_window=self.nw)
        self.settle()
        return o

    def test_colour_page_slider_sets_every_note_when_all(self):
        other = self.other()
        sv = self.page("set_color")
        self.assertTrue(self.app.prefs.transparency_all)
        self.assertTrue(sv.alpha_checks["set_color"].on)
        self.slide(sv.alphas["set_color"][0], 0.5)
        t = self.nw.pad.transparency
        self.assertGreater(t, 30)
        self.assertEqual(other.pad.transparency, t)
        self.assertEqual(self.app.prefs.transparency, t)

    def test_unchecked_sets_only_this_note(self):
        other = self.other()
        sv = self.page("set_color")
        self.click(sv.alpha_checks["set_color"])
        self.assertFalse(self.app.prefs.transparency_all)
        self.assertFalse(sv.alpha_checks["set_color"].on)
        self.slide(sv.alphas["set_color"][0], 0.5)
        self.assertGreater(self.nw.pad.transparency, 30)
        self.assertEqual(other.pad.transparency, 0)
        self.assertAlmostEqual(float(self.nw.win.attributes("-alpha")), self.nw.pad.alpha, places=2)
        self.assertAlmostEqual(float(other.win.attributes("-alpha")), 1.0, places=2)

    def test_checked_again_every_note_takes_this_ones(self):
        other = self.other()
        sv = self.page("set_color")
        self.click(sv.alpha_checks["set_color"])
        self.slide(sv.alphas["set_color"][0], 0.5)
        t = self.nw.pad.transparency
        self.click(sv.alpha_checks["set_color"])
        self.assertTrue(self.app.prefs.transparency_all)
        self.assertEqual(other.pad.transparency, t)
        self.assertEqual(self.app.prefs.transparency, t)

    def test_the_two_pages_move_together(self):
        sv = self.page("set_color")
        self.slide(sv.alphas["set_color"][0], 0.5)
        t = self.nw.pad.transparency
        self.nw.go_back()                               # (to the list, then its page: clicked for real below)
        self.settle()
        sv.open("set_transparency", animated=False)
        self.settle(0.1)
        self.assertEqual(sv.alpha.value, t)
        self.assertEqual(sv.alpha_box.var.get(), str(t))
        self.click(sv.alpha_checks["set_transparency"])
        self.assertFalse(sv.alpha_checks["set_color"].on)

    def test_another_notes_settings_follow_the_checkbox(self):
        other = self.other()
        sv = self.page("set_color")
        osv = self.page("set_color", other)
        self.click(sv.alpha_checks["set_color"])
        self.assertFalse(osv.alpha_checks["set_color"].on)

    def test_each_note_keeps_its_own_after_a_restart(self):
        other = self.other()
        sv = self.page("set_color")
        self.click(sv.alpha_checks["set_color"])
        self.slide(sv.alphas["set_color"][0], 0.5)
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
        sv = self.page("set_color")
        self.click(sv.alpha_checks["set_color"])
        self.slide(sv.alphas["set_color"][0], 0.5)
        o = self.other()
        self.assertEqual(o.pad.transparency, self.nw.pad.transparency)


if __name__ == "__main__":
    unittest.main()
