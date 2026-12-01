"""Ctrl+Z in a memo just made (Ctrl+N, a day's new memo, a period dragged in the calendar), before
anything is typed in it, takes it back: the memo shown before comes back (v1.2.18, the user's pick:
"조건대로"). Anything typed since, even erased again, is the text's own undo; a new note window is
not closed by it."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from texts import tr
from ui_common import PopupMenu

CTRL, SHIFT = 0x4, 0x1
VK = {"n": 78, "z": 90, "a": 65}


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

    def settle(self, t=0.2):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def write_before(self, text="the memo before"):
        self.nw.body.insert("1.0", text)
        self.nw.sync_from_widgets()
        self.nw.body.edit_reset()
        return self.nw.note

    def press(self, w, key, state=0):
        """A key through Tk's queue, as Windows sends it."""
        w.focus_force()
        if key == "BackSpace":
            w.event_generate("<KeyPress>", keysym=key, keycode=8, state=state, when="tail")
        else:
            w.event_generate("<KeyPress>", keysym=key.upper() if state & SHIFT else key, keycode=VK[key],
                             state=state, when="tail")
        self.settle(0.05)

    def ctrl_z(self, nw=None):
        self.press((nw or self.nw).body, "z", CTRL)
        self.settle()

    def ctrl_n(self):
        self.press(self.nw.body, "n", CTRL)
        self.settle()
        return self.nw.note


class NewMemoTest(Case):
    def test_ctrl_z_takes_back_a_new_memo(self):
        before = self.write_before()
        made = self.ctrl_n()
        self.assertIsNot(made, before)
        self.ctrl_z()
        self.assertIs(self.nw.note, before)
        self.assertNotIn(made.id, self.app.notes)
        self.assertEqual(self.nw.body.get("1.0", "end-1c"), "the memo before")

    def test_only_once(self):
        """The memo before is not touched by a second Ctrl+Z (its text undo starts afresh)."""
        before = self.write_before()
        self.ctrl_n()
        self.ctrl_z()
        count = len(self.app.notes)
        self.ctrl_z()
        self.assertIs(self.nw.note, before)
        self.assertEqual(len(self.app.notes), count)
        self.assertEqual(self.nw.body.get("1.0", "end-1c"), "the memo before")

    def test_typed_then_erased_is_the_texts_undo(self):
        self.write_before()
        made = self.ctrl_n()
        self.press(self.nw.body, "a")
        self.press(self.nw.body, "BackSpace")
        self.assertEqual(self.nw.body.get("1.0", "end-1c"), "")
        self.ctrl_z()
        self.assertIs(self.nw.note, made)               # (the memo stays: its letter comes back)
        self.assertEqual(self.nw.body.get("1.0", "end-1c"), "a")
        self.ctrl_z()
        self.ctrl_z()
        self.assertIs(self.nw.note, made)               # (typed in once: never taken back by keys)
        self.assertIn(made.id, self.app.notes)

    def test_a_memo_not_just_made_stays(self):
        """The blank memo the app starts with was not made by the user: Ctrl+Z leaves it."""
        start = self.nw.note
        self.ctrl_z()
        self.assertIs(self.nw.note, start)
        self.assertIn(start.id, self.app.notes)

    def test_a_new_window_is_not_closed(self):
        self.write_before()
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        self.ctrl_z(other)
        self.assertEqual(len(self.app.windows), 2)
        self.assertTrue(other.win.winfo_exists())

    def test_the_memo_before_shown_elsewhere_is_not_taken(self):
        """The memo before is up in another note now: this one shows the latest other memo instead,
        and the blank one goes."""
        self.write_before("third")
        third = self.nw.note
        before = self.ctrl_n()
        self.nw.body.insert("1.0", "the memo before")
        self.nw.sync_from_widgets()
        made = self.ctrl_n()
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        other.open_note(before)
        self.settle()
        self.ctrl_z()
        self.assertIs(other.note, before)
        self.assertIs(self.nw.note, third)
        self.assertNotIn(made.id, self.app.notes)

    def test_a_days_new_memo_reusing_the_blank_one_gets_its_day_back(self):
        note = self.nw.note
        day = note.date
        self.nw.new_memo(date="2026-12-24")
        self.settle()
        self.assertEqual(note.date, "2026-12-24")
        self.ctrl_z()
        self.assertIs(self.nw.note, note)
        self.assertEqual(note.date, day)


class PeriodTest(Case):
    def test_ctrl_z_takes_back_a_period(self):
        before = self.write_before()
        self.nw.make_calendar()
        self.settle()
        cal = self.nw.calendar
        month = [c[4] for c in cal._cells if c[4].month == cal.month[1]]
        made = cal.new_period(month[3], month[5])
        self.settle()
        self.assertTrue(self.nw.toast.place_info())
        self.ctrl_z()
        self.assertIs(self.nw.note, before)
        self.assertNotIn(made.id, self.app.notes)
        self.assertEqual([n for n in self.app.notes.values() if n.end_date], [])
        self.settle(0.3)
        self.assertFalse(self.nw.toast.place_info())     # (its Undo is done: the bar goes)

    def test_ctrl_z_after_the_calendar_closed(self):
        """v1.2.26: a period made, the calendar closed, then Ctrl+Z: the period goes, with no error (it
        redrew the closed calendar's canvas)."""
        errors = []
        self.app.root.report_callback_exception = lambda *e: errors.append(e[1])
        before = self.write_before()
        self.nw.make_calendar()
        self.settle()
        cal = self.nw.calendar
        month = [c[4] for c in cal._cells if c[4].month == cal.month[1]]
        made = cal.new_period(month[3], month[5])
        self.settle()
        self.nw.toggle_calendar()                       # (closed)
        self.settle(0.5)
        self.assertIsNone(self.nw.calendar)
        self.ctrl_z()
        self.assertEqual(errors, [])
        self.assertIs(self.nw.note, before)
        self.assertNotIn(made.id, self.app.notes)


class ToastTest(Case):
    def test_undo_after_a_bin_brings_the_memo_back_not_an_earlier_action(self):
        """v1.2.22 (found tidying the bottom bar's setters): Undo offered for something else (a period
        made, say), then a memo moved to the bin: Undo brings the memo back, the earlier one is not run."""
        from _support import Spy
        earlier = Spy()
        self.nw.show_undo_action("a period made", earlier)
        self.write_before("to the bin")
        binned = self.nw.note
        self.nw.trash_current()
        self.settle()
        self.assertTrue(binned.deleted)
        self.nw.undo_button.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle()
        self.assertEqual(earlier.call_count, 0)
        self.assertFalse(binned.deleted)
        self.assertEqual(self.nw.undo_button.tooltip.text, tr("undo"))


if __name__ == "__main__":
    unittest.main()
