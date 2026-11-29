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


def _center(cv, item):
    """An item's middle in the canvas window's own coordinates (as an event's x, y)."""
    x0, y0, x1, y1 = cv.bbox(item)
    return int((x0 + x1) / 2 - cv.canvasx(0)), int((y0 + y1) / 2 - cv.canvasy(0))


class SettingsListTest(unittest.TestCase):
    """The list on one canvas: the same rows, look and behaviour as the widget list it replaces."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def nw(self):
        return next(iter(self.app.windows.values()))

    def open_at(self, w, h):
        nw = self.nw()
        px = self.app.px
        nw.win.geometry(f"{px(w)}x{px(h)}")
        pump(self.app, timeout=0.5)
        nw.show_settings()
        pump(self.app, timeout=1.0)
        return nw.settings_view

    def send(self, cv, seq, x, y, **kw):
        cv.after(10, lambda: cv.event_generate(seq, x=x, y=y, when="tail", **kw))
        pump(self.app, timeout=0.15)

    def test_rows_do_not_overlap(self):
        for w, h in ((260, 260), (600, 700)):
            sv = self.open_at(w, h)
            lst, cv = sv.list, sv.list_area.canvas
            rows = sorted(lst.rows.values(), key=lambda r: r.top)
            self.assertEqual(len(rows), 20)
            for a, b in zip(rows, rows[1:]):
                self.assertGreaterEqual(b.top, a.bottom, (w, a.key, b.key))
            for r in rows:
                self.assertLessEqual(cv.bbox(r.bg)[2], cv.winfo_width(), (w, r.key))
            self.nw().show_home()
            pump(self.app, timeout=0.5)

    def test_name_cut_and_tip(self):
        self.app.set_language("en")
        pump(self.app, timeout=1.0)
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list_area.canvas
        self.assertFalse([r for r in lst.rows.values() if lst.text(r.name) != r.full])   # (all fit at 320)
        lst.layout(self.app.px(220))                    # (narrower than Settings opens: names cut)
        cut = [r for r in lst.rows.values() if lst.text(r.name) != r.full]
        self.assertTrue(cut, "no name cut at 220 px in English")
        r = cut[0]
        self.assertTrue(lst.text(r.name).endswith("…"))
        cv.yview_moveto(max(0.0, (r.top - 10) / max(1, lst.height)))
        pump(self.app, timeout=0.2)
        x, y = _center(cv, r.name)
        self.send(cv, "<Motion>", x, y)
        self.assertEqual(lst.tip_text, r.full)

    def test_hover_tints_row(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list_area.canvas
        r = lst.rows["set_font"]
        k = sv._card_colors()
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.rest.upper())
        self.send(cv, "<Motion>", *_center(cv, r.bg))
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.lit.upper())

    def test_hover_ends_when_pointer_leaves(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list_area.canvas
        r = lst.rows["set_font"]
        k = sv._card_colors()
        self.send(cv, "<Motion>", *_center(cv, r.bg))
        self.send(cv, "<Leave>", 0, 0)                  # (onto a control in a row, or out of the note)
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.rest.upper())

    def test_click_opens_page(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list_area.canvas
        x, y = _center(cv, lst.rows["set_font"].bg)
        self.send(cv, "<ButtonPress-1>", x, y)
        self.send(cv, "<ButtonRelease-1>", x, y)
        pump(self.app, timeout=0.5)
        self.assertEqual(sv.opened, "set_font")

    def test_quick_control_stacks_when_narrow(self):
        sv = self.open_at(600, 700)
        lst = sv.list
        self.assertFalse(any(r.stacked for r in lst.rows.values()))
        lst.layout(self.app.px(200))
        stacked = [r for r in lst.rows.values() if r.stacked]
        self.assertTrue(stacked)
        cv = sv.list_area.canvas
        for r in stacked:
            self.assertGreaterEqual(r.control.winfo_reqheight() and cv.coords(r.window)[1], cv.bbox(r.name)[3])
            self.assertLessEqual(cv.coords(r.window)[1] + r.control.winfo_reqheight(), r.bottom)
        lst.layout(sv.list_area.canvas.winfo_width())
        self.assertFalse(any(r.stacked for r in lst.rows.values()))

    def test_settings_list_dark_note_colors(self):
        from ui_common import TEXT_CONTRAST, contrast, luminance
        nw = self.nw()
        nw.set_color("#2E2E2E")
        pump(self.app, timeout=0.5)
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list_area.canvas
        r = lst.rows["set_font"]
        bg = cv.itemcget(r.bg, "fill")
        self.assertLess(luminance(cv, bg), 0.18)
        self.assertGreaterEqual(contrast(cv, cv.itemcget(r.name, "fill"), bg), TEXT_CONTRAST)
        lit = sv._card_colors().lit
        self.assertGreaterEqual(contrast(cv, cv.itemcget(r.value, "fill"), lit), TEXT_CONTRAST - 0.01)

    def test_settings_list_follows_language(self):
        from texts import tr
        sv = self.open_at(600, 700)
        ko = sv.list.text(sv.list.rows["set_font"].name)
        self.nw().show_home()
        self.app.set_language("en")
        pump(self.app, timeout=1.0)
        sv = self.open_at(600, 700)
        en = sv.list.text(sv.list.rows["set_font"].name)
        self.assertNotEqual(ko, en)
        self.assertEqual(en, tr("set_font").split(" (")[0])


if __name__ == "__main__":
    unittest.main()
