"""v1.2.28 (the diagnosis after v1.2.27: a note with the keys woke the app ~36 times a second for the
caret's breath, forever; the user: "breathing cursor should go no cursor at all when idle"): the caret
breathes while you type, and a while after the last key or click (CARET_IDLE_S) it is gone, ours and
Tk's alike, and nothing runs for it. A key, a click in the text or the note coming back brings it."""
import tempfile
import unittest
from pathlib import Path

import caret as caret_mod
from _support import Spy, close_app, make_app, patched, pump

IDLE = 0.6


class IdleCaretTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = patched(caret_mod, "CARET_IDLE_S", IDLE)
        p.__enter__()
        self.addCleanup(p.__exit__, None, None, None)
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        pump(self.app, timeout=0.3)
        self.nw.body.focus_force()
        pump(self.app, timeout=0.1)
        self.caret = self.nw.caret

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def type(self, text="abc"):
        for ch in text:
            self.nw.body.event_generate("<KeyPress>", keysym=ch, when="tail")
        pump(self.app, timeout=0.15)

    def unseen(self):
        b, c = self.nw.body, self.caret
        return (not c.frame.winfo_ismapped() and str(b.cget("insertbackground")).upper() == str(c.bg).upper()
                and int(b.cget("insertofftime")) == 0)

    def test_shows_while_typing(self):
        self.type()
        self.assertTrue(self.caret.frame.winfo_ismapped())

    def test_gone_a_while_after_the_last_key(self):
        self.type()
        pump(self.app, timeout=IDLE + 0.8)
        self.assertTrue(self.unseen())                          # (ours gone, Tk's in the page's colour, steady)
        self.assertIsNone(self.caret._breath_job)

    def test_nothing_runs_once_it_is_gone(self):
        self.type()
        pump(self.app, timeout=IDLE + 0.8)
        clock = self.app.clock
        pump(self.app, timeout=2.5)                             # (the save, then the "saved" dot's fade)
        pump(self.app, lambda: not clock.busy, timeout=5)
        ticks = Spy(wraps=clock._tick)
        with patched(clock, "_tick", ticks):
            pump(self.app, timeout=1.5)
        self.assertEqual(ticks.call_count, 0)                   # (no breath on the frame clock)
        self.assertFalse(clock.fine_timer_held)                 # (Windows' 1 ms timer let go)

    def test_a_key_brings_it_back_breathing(self):
        self.type()
        pump(self.app, timeout=IDLE + 0.8)
        self.assertTrue(self.unseen())
        self.type("d")
        self.assertTrue(self.caret.frame.winfo_ismapped())
        self.assertIsNotNone(self.caret._breath_job)            # (breathing again)

    def seen(self):
        b, c = self.nw.body, self.caret             # (ours, or Tk's own in the caret's colour)
        return c.frame.winfo_ismapped() or str(b.cget("insertbackground")).upper() == str(c.color).upper()

    def click(self):
        b = self.nw.body
        b.event_generate("<ButtonPress-1>", x=10, y=10, when="tail")
        b.event_generate("<ButtonRelease-1>", x=10, y=10, when="tail")
        pump(self.app, timeout=0.15)

    def test_a_click_brings_it_back(self):
        self.type()
        pump(self.app, timeout=IDLE + 0.8)
        self.assertTrue(self.unseen())
        self.click()
        self.assertTrue(self.caret.frame.winfo_ismapped())     # (ours, at the clicked spot)

    def test_gone_a_while_after_a_click_too(self):
        self.click()
        self.assertTrue(self.seen())
        pump(self.app, timeout=IDLE + 0.8)
        self.assertTrue(self.unseen())

    def test_the_note_coming_back_brings_it(self):
        self.type()
        pump(self.app, timeout=IDLE + 0.8)
        self.nw.win.focus_force()
        pump(self.app, timeout=0.1)
        self.nw.body.focus_force()
        pump(self.app, timeout=0.2)
        self.assertTrue(self.caret.frame.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
