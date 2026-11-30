import tkinter as tk
import unittest

import _support  # noqa: F401  (DPI setup, app path)
import winapi


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.top = tk.Toplevel(self.root)
        self.top.geometry("200x120+50+50")
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_snapshot_returns_buffer_of_right_size(self):
        w, h, data = winapi.snapshot(self.top)
        self.assertNotIsInstance(data, bytes)               # no extra copy
        self.assertEqual(len(memoryview(data).cast("B")), w * h * 4)

    def test_snapshot_does_not_leak_gdi(self):
        before = winapi.gui_handles()[0]                    # a leak is a handle or more a call: 200+;
        for _ in range(200):                                # Windows' own first-use setup in a new process
            winapi.snapshot(self.top)                # is up to ~25, then flat (measured, v1.2.14)
        self.assertLess(winapi.gui_handles()[0] - before, 30)

    def test_snapshot_withdrawn_returns_none_without_leak(self):
        self.top.withdraw()
        self.root.update()
        before = winapi.gui_handles()[0]
        r = None
        for _ in range(20):
            r = winapi.snapshot(self.top)
        self.assertLessEqual(winapi.gui_handles()[0] - before, 2)
        self.assertTrue(r is None or r[0] > 0)              # PrintWindow may still draw a withdrawn window

    def test_drawn_reads_the_windows_own_drawing(self):
        """(v1.2.14, the user's screen: a see-through note photographed by PrintWindow right after a page
        change held the old page's pixels, Windows' composed copy not yet updated.) ``drawn``: the
        window's own drawing, copied from its DC, at its size, with what was drawn in it."""
        self.top.overrideredirect(True)                     # (as a note: no frame round it)
        self.top.configure(bg="#3366CC")
        f = tk.Frame(self.top, bg="#CC3333", width=60, height=40)
        f.place(x=20, y=30)
        self.top.attributes("-alpha", 0.6)
        self.root.update()
        w, h, data = winapi.snapshot(self.top, drawn=True)
        self.assertEqual((w, h), (self.top.winfo_width(), self.top.winfo_height()))
        from PIL import Image
        img = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)
        self.assertEqual(img.getpixel((5, 5)), (0x33, 0x66, 0xCC))
        self.assertEqual(img.getpixel((40, 50)), (0xCC, 0x33, 0x33))

    def test_drawn_does_not_leak_gdi(self):
        before = winapi.gui_handles()[0]                    # a leak is a handle or more a call: 200+;
        for _ in range(200):                                # Windows' own first-use setup in a new process
            winapi.snapshot(self.top, drawn=True)                # is up to ~25, then flat (measured, v1.2.14)
        self.assertLess(winapi.gui_handles()[0] - before, 30)

    def test_pictures_are_the_windows_own_drawing_by_default(self):
        """(v1.2.16, measured on the user's screen: the same picture as PrintWindow, solid or see-through,
        half covered or not, in ~1 ms against 10-16) shots.capture copies the window's own drawing."""
        import shots
        from _support import Spy, patched
        with patched(winapi, "snapshot", Spy(wraps=winapi.snapshot)) as spy:
            shots.capture(self.top)
        self.assertEqual([kw.get("drawn") for _a, kw in spy.calls], [True])


if __name__ == "__main__":
    unittest.main()
