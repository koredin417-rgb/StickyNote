"""The user (2026-12-07): "settings -> minimize -> open again -> settings window resized; while in settings
disable minimize". Settings shows in a window bigger than the note (_wide); minimizing ended that, so the
note came back at its own size with Settings in it.
1. On Settings the minimize button is off: dimmed, and a click does nothing.
2. Minimized another way (the taskbar button, Win+M: every shown note), Settings comes back at its own
   size, at no moment at the note's."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        self.app.prefs.auto_layout = False
        self.app.apply({self.nw.pad.id: (200, 150, 200 + px(240), 150 + px(200))})   # (smaller than Settings)
        self.settle()

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def open_settings(self):
        nw = self.nw
        nw.win.focus_force()
        nw.show_settings()
        self.settle(0.6)
        self.assertEqual(nw.view, "settings")
        self.assertTrue(nw._wide)
        return nw.win.winfo_width(), nw.win.winfo_height()

    def click(self, widget):
        x, y = widget.winfo_width() // 2, widget.winfo_height() // 2
        widget.event_generate("<Enter>", x=x, y=y, when="tail")
        widget.event_generate("<ButtonPress-1>", x=x, y=y, when="tail")
        widget.event_generate("<ButtonRelease-1>", x=x, y=y, when="tail")
        pump(self.app, timeout=0.1)


class MinimizeButtonTest(Case):
    def test_the_minimize_button_does_nothing_on_settings(self):
        nw = self.nw
        size = self.open_settings()
        self.assertFalse(nw.btn_min.enabled)
        self.click(nw.btn_min)
        self.settle(0.8)
        self.assertFalse(nw.minimized)
        self.assertEqual(nw.win.state(), "normal")
        self.assertEqual((nw.view, nw._wide), ("settings", True))
        self.assertEqual((nw.win.winfo_width(), nw.win.winfo_height()), size)

    def test_it_looks_off_and_takes_no_hover(self):
        nw = self.nw
        b = nw.btn_min
        ink, rest = b._fg, b.cget("bg")
        self.open_settings()
        self.assertNotEqual(b._ink(), ink)              # (dimmed)
        b.event_generate("<Enter>", x=5, y=5)
        self.assertEqual(b.cget("bg"), rest)            # (no hover shade: nothing to press)
        b.event_generate("<Leave>", x=5, y=5)

    def test_back_on_the_memo_it_minimizes_again(self):
        nw = self.nw
        self.open_settings()
        nw.show_home()
        self.settle(0.6)
        self.assertTrue(nw.btn_min.enabled)
        self.click(nw.btn_min)              # (the default style, "bar": it folds to its top bar first)
        pump(self.app, lambda: (nw.minimized or nw.pad.collapsed) and not nw.rolling, timeout=3)
        self.assertTrue(nw.minimized or nw.pad.collapsed)


class OtherMinimizeTest(Case):
    def test_settings_comes_back_at_its_own_size(self):
        """The taskbar button minimizes every shown note, the one on Settings too; restored, it is at
        Settings' size from its first shown frame to its last."""
        nw = self.nw
        size = self.open_settings()
        self.app.taskbar_click("min")
        pump(self.app, lambda: nw.minimized and not nw.rolling, timeout=3)
        self.settle(0.3)
        self.assertTrue(nw.minimized)
        seen = []
        nw.restore()
        end = __import__("time").perf_counter() + 2
        while __import__("time").perf_counter() < end:
            self.app.root.update()
            try:
                if nw.win.state() == "normal" and float(nw.win.attributes("-alpha")) > 0.02:
                    seen.append((nw.win.winfo_width(), nw.win.winfo_height()))
            except Exception:
                break
            if not nw.rolling and not self.app.clock.busy and seen:
                break
        self.settle(0.3)
        self.assertEqual(nw.view, "settings")
        self.assertTrue(nw._wide)
        self.assertEqual((nw.win.winfo_width(), nw.win.winfo_height()), size)
        self.assertTrue(seen)
        self.assertEqual(set(seen), {size}, "shown at another size on the way")

    def test_it_goes_at_its_own_size_too(self):
        """On the way out it fades at Settings' size; it is the note's size only once hidden."""
        nw = self.nw
        size = self.open_settings()
        seen = []
        self.app.taskbar_click("min")
        end = __import__("time").perf_counter() + 2
        while __import__("time").perf_counter() < end and not nw.minimized:
            self.app.root.update()
            try:
                if nw.win.state() == "normal" and float(nw.win.attributes("-alpha")) > 0.02:
                    seen.append((nw.win.winfo_width(), nw.win.winfo_height()))
            except Exception:
                break
        self.assertTrue(nw.minimized)
        self.assertTrue(seen)
        self.assertEqual(set(seen), {size}, "shown at another size on the way out")

    def test_back_to_the_memo_after_it_is_the_note_again(self):
        nw = self.nw
        self.open_settings()
        self.app.taskbar_click("min")
        pump(self.app, lambda: nw.minimized and not nw.rolling, timeout=3)
        nw.restore()
        pump(self.app, lambda: not nw.minimized and not nw.rolling, timeout=3)
        self.settle(0.3)
        nw.show_home()
        self.settle(0.6)
        self.assertFalse(nw._wide)
        p = nw.pad
        self.assertEqual((nw.win.winfo_width(), nw.win.winfo_height()), (p.width, p.height))
        self.assertTrue(nw.btn_min.enabled)


if __name__ == "__main__":
    unittest.main()
