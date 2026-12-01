"""v1.2.21 (the user: a note made big put its calendar below, and it stayed below once the note was small
again): the calendar keeps its own side (where it was put); another side only while that one has no
room, and back as soon as it has."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class HomeSideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()
        self.nw.make_calendar()
        self.settle(0.8)
        self.cal = self.nw.calendar

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def resize(self, w, h=500, x=200, y=100):
        """The note resized to ``w`` x ``h`` (what the resize grip's release does: refit)."""
        self.cal.refit((x, y, x + w, y + h))
        self.settle(0.6)
        return self.nw.pad.calendar_side

    def test_back_to_its_side_when_the_note_is_small_again(self):
        self.assertEqual(self.resize(400), "right")
        self.assertEqual(self.resize(1500), "below")        # (no room on the right, nor the left)
        self.assertEqual(self.resize(900), "right")         # room again: its own side
        self.assertTrue(self.cal.docked)
        x0, y0, _x1, _y1 = self.cal.box()
        self.assertEqual((x0, y0), (200 + 900 + self.app._gap(), 100))

    def test_a_side_put_by_the_user_is_its_own(self):
        """Locked beside the note's left side, the left is its side to come back to."""
        self.resize(400, x=700)
        self.cal.toggle_lock()                          # unlocked
        self.settle()
        x0, y0, x1, y1 = self.cal.box()
        gap = self.app._gap()
        self.cal.move_to((700 - gap - (x1 - x0), 100, 700 - gap, 100 + (y1 - y0)))
        self.settle()
        self.cal.toggle_lock()                          # locked again, on the left
        self.settle()
        self.assertEqual(self.nw.pad.calendar_side, "left")
        self.assertEqual(self.resize(1700, x=100), "below")    # (no room left or right)
        self.assertEqual(self.resize(400, x=700), "left")

    def test_kept_after_a_restart(self):
        self.resize(400)
        self.resize(1500)
        pid = self.nw.pad.id
        close_app(self.app)
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.settle(0.8)
        self.nw = self.app.windows[pid]
        self.cal = self.nw.calendar
        self.assertEqual(self.nw.pad.calendar_home, "right")
        self.assertEqual(self.resize(400), "right")


if __name__ == "__main__":
    unittest.main()
