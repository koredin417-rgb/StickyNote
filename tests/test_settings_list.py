"""Settings ready at once (2026-11-30, spec 2026-11-30-settings-ready-design.md): the Settings list
drawn on one canvas, the same look, made ahead while the app is idle."""
import tempfile
import time
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from ui_common import ScrollArea


class ItemsAreaTest(unittest.TestCase):
    """ScrollArea's items mode: its owner draws on the canvas itself and says how tall it is."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_bounce_returns_items(self):
        import tkinter as tk
        top = tk.Toplevel(self.app.root)
        top.geometry("200x200+40+40")
        area = ScrollArea(top, self.app, items=True)
        area.canvas.pack(fill="both", expand=True)
        self.assertIsNone(area.inner)
        rect = area.canvas.create_rectangle(10, 10, 100, 600, tags=("content",))
        area.set_height(800)
        area.canvas.bind("<MouseWheel>", area.wheel)
        pump(self.app, timeout=0.3)
        area.canvas.yview_moveto(1.0)
        pump(self.app, timeout=0.2)
        self.assertEqual(area.canvas.cget("scrollregion").split()[3], "800")
        before = area.canvas.coords(rect)
        moved = []

        def wheel():
            area.canvas.event_generate("<MouseWheel>", delta=-120, x=50, y=50, when="tail")
            area.canvas.after(30, lambda: moved.append(area.canvas.coords(rect) != before))
        top.after(10, wheel)
        pump(self.app, timeout=1.0)
        self.assertEqual(moved, [True])                 # (it gave a little past the end ...)
        self.assertEqual(area.canvas.coords(rect), before)   # (... and came back exactly)
        top.destroy()


if __name__ == "__main__":
    unittest.main()
