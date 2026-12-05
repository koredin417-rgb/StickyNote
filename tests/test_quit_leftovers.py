"""v1.2.28 (the diagnosis after v1.2.27: the suite's log held ~1800 "invalid command name" lines): the app
quit with timers still waiting (a note's rail check, its caret's next breath, ...) and the wake channel's
accepted connection still open; each fired later, into a window that was gone. Quitting leaves nothing
that runs later."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class QuitLeftoversTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name), rail=True)
        pump(self.app, lambda: len(self.app.windows) == 1)
        first = next(iter(self.app.windows.values()))
        nw = self.app.new_window(from_window=first)
        pump(self.app, timeout=0.6)
        nw.body.focus_force()
        for ch in "hello":
            nw.body.event_generate("<KeyPress>", keysym=ch, when="tail")
        pump(self.app, timeout=0.1)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_no_timer_is_left_waiting(self):
        t = self.app.root.tk
        self.app.quit()
        self.assertEqual(t.splitlist(t.call("after", "info")), ())

    def test_the_wake_channel_is_closed(self):
        if self.app.waker is None:
            self.skipTest("no wake channel")
        self.app.waker.ping("noop")                     # (its accepted connection in use)
        pump(self.app, timeout=0.2)
        t = self.app.root.tk
        self.assertTrue([c for c in t.call("file", "channels") if str(c).startswith("sock")])
        self.app.quit()
        self.assertEqual([c for c in t.call("file", "channels") if str(c).startswith("sock")], [])


if __name__ == "__main__":
    unittest.main()
