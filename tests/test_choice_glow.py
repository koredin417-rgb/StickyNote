"""2026-12-07 (the user, on Settings' choice rows such as Animations: 전체 / 줄임 / 끔): "when hovering a
bit slowed glow animation, and when clicked the selected button gets highlighted and fades in and what
was selected before fades out". A chip under the mouse glows in slowly and out a little slower; a new
choice's raised chip fades in while the one before fades back into the track, both at once. With
Animations off it changes at once."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        self.app.set_motion("full")
        self.app.set_bin_days(7)
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()
        self.nw.show_settings()
        self.settle()
        self.sv = self.nw.settings_view

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def colors(self):
        c = self.nw.colors
        return self.sv._choice_colors(c, self.sv._well(c, self.sv._card_colors()))     # (track, chip, edge)

    def watch(self, *chips, seconds=0.6):
        """Each chip's fill each time Tk's loop comes round, for ``seconds``."""
        seen = [[] for _ in chips]
        pump(self.app, lambda: [s.append(str(b.cget("bg")).upper()) for s, b in zip(seen, chips)] and False,
             timeout=seconds)
        return seen

    def between(self, seen, a, b):
        return [x for x in dict.fromkeys(seen) if x not in (a.upper(), b.upper())]


class GlowTest(Case):
    def test_a_chip_glows_in_slowly_under_the_mouse_and_out(self):
        chip = self.sv.bin_buttons[30]
        track, _c, _e = self.colors()
        hover = chip._hover
        self.assertEqual(str(chip.cget("bg")).upper(), track.upper())
        chip.event_generate("<Enter>", x=3, y=3, when="tail")
        (seen,) = self.watch(chip)
        self.assertGreaterEqual(len(self.between(seen, track, hover)), 4, seen)   # (a glow, not a jump)
        self.assertEqual(seen[-1], hover.upper())
        chip.event_generate("<Leave>", x=-5, y=-5, when="tail")
        (seen,) = self.watch(chip)
        self.assertGreaterEqual(len(self.between(seen, hover, track)), 4, seen)
        self.assertEqual(seen[-1], track.upper())

    def test_it_is_slower_than_a_plain_hover(self):
        """'a bit slowed': in over about a fifth of a second, never at the next frame."""
        chip = self.sv.bin_buttons[30]
        chip.event_generate("<Enter>", x=3, y=3, when="tail")
        pump(self.app, timeout=0.08)
        self.assertNotEqual(str(chip.cget("bg")).upper(), chip._hover.upper())     # (still on its way)


class PickTest(Case):
    def test_the_new_choice_fades_in_as_the_old_fades_out(self):
        new, old = self.sv.bin_buttons[30], self.sv.bin_buttons[7]
        track, chip, edge = self.colors()
        self.assertEqual(str(old.cget("bg")).upper(), chip.upper())
        new.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        seen_new, seen_old = self.watch(new, old)
        self.assertEqual(self.app.prefs.bin_days, 30)
        self.assertGreaterEqual(len(self.between(seen_old, chip, track)), 4, seen_old)      # (out, over frames)
        self.assertEqual(seen_old[-1], track.upper())
        self.assertEqual(seen_new[-1], chip.upper())
        self.assertEqual(str(new.cget("highlightbackground")).upper(), edge.upper())       # (its edge, in)
        self.assertEqual(str(old.cget("highlightbackground")).upper(), track.upper())      # (the old one's, gone)
        # (the new one: fading toward the raised chip from where it was, the hover glow, over frames too)
        self.assertGreaterEqual(len(self.between(seen_new, new._hover, chip)), 3, seen_new)

    def test_both_move_at_once(self):
        new, old = self.sv.bin_buttons[1], self.sv.bin_buttons[7]
        track, chip, _e = self.colors()
        new.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        seen_new, seen_old = self.watch(new, old, seconds=0.12)
        self.assertTrue(self.between(seen_new, track, chip) or seen_new[-1] != track.upper(), seen_new)
        self.assertTrue(self.between(seen_old, chip, track), seen_old)               # (the old one already going)

    def test_with_animations_off_it_changes_at_once(self):
        self.app.set_motion("off")
        self.settle()
        new, old = self.sv.bin_buttons[30], self.sv.bin_buttons[7]
        track, chip, _e = self.colors()
        new.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        seen_new, seen_old = self.watch(new, old, seconds=0.3)
        self.assertFalse(self.between(seen_old, chip, track), seen_old)
        self.assertEqual(seen_old[-1], track.upper())
        self.assertEqual(seen_new[-1], chip.upper())

    def test_a_sync_with_nothing_new_does_not_restart_it(self):
        new, old = self.sv.bin_buttons[30], self.sv.bin_buttons[7]
        track, chip, _e = self.colors()
        new.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        pump(self.app, timeout=0.08)
        mid = str(old.cget("bg")).upper()
        self.sv.sync()
        self.assertEqual(str(old.cget("bg")).upper(), mid)          # (no jump back to either end)
        self.settle()
        self.assertEqual(str(old.cget("bg")).upper(), track.upper())


if __name__ == "__main__":
    unittest.main()
