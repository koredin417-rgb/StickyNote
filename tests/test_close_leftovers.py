"""v1.2.28 (the diagnosis after v1.2.27): a note closed while the app runs on left timers behind on its
destroyed window: the rail's queued check, its text pictures' warm-up, a new note's lift after its slide.
Each then failed in the background ("invalid command name ..."). Closing leaves nothing that runs later."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class CloseLeftoversTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name), rail=True)
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.first = next(iter(self.app.windows.values()))
        self.first.win.geometry(f"{self.app.px(300)}x{self.app.px(380)}+200+150")
        pump(self.app, timeout=1.0)
        self.errors = []
        self.app.root.tk.createcommand("bgerror", lambda *a: self.errors.append(" ".join(map(str, a))))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def _closed_after(self, seconds, then=None):
        nw = self.app.new_window(from_window=self.first)
        pump(self.app, timeout=seconds)
        if then is not None:
            then(nw)
        nw.close()
        pump(self.app, timeout=2.5)
        return [e for e in self.errors if "invalid command name" in e]

    def test_closed_as_it_comes_out(self):
        self.assertEqual(self._closed_after(0.05), [])      # (its lift after the slide; the rail's check)

    def test_closed_a_while_after(self):
        self.assertEqual(self._closed_after(0.4), [])       # (the rail's text pictures, warmed when quiet)

    def test_closed_right_after_typing(self):
        def typed(nw):
            nw.body.focus_force()
            for ch in "hello":
                nw.body.event_generate("<KeyPress>", keysym=ch, when="tail")
            pump(self.app, timeout=0.05)
        self.assertEqual(self._closed_after(0.8, typed), [])


if __name__ == "__main__":
    unittest.main()
