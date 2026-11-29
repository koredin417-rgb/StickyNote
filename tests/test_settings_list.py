"""Settings ready at once (2026-11-30, spec 2026-11-30-settings-ready-design.md): the Settings list
drawn on one canvas, the same look, made ahead while the app is idle."""
import tempfile
import time
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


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

    def test_list_scrolls_as_one_window(self):
        """Scrolling a canvas redraws all its items (4-7 ms a frame, measured; the widget list's frame
        moved as one window, ~1 ms): the list is drawn on a canvas of its own height, in the scroll
        area's frame, which scrolling moves as one window (only the strip coming in is drawn)."""
        sv = self.open_at(260, 260)
        self.assertEqual(sv.list.cv.winfo_parent(), str(sv.list_area.inner))
        self.assertEqual(sv.list.cv.winfo_height(), sv.list.height)

    def test_rows_do_not_overlap(self):
        for w, h in ((260, 260), (600, 700)):
            sv = self.open_at(w, h)
            lst, cv = sv.list, sv.list.cv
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
        lst, cv = sv.list, sv.list.cv
        self.assertFalse([r for r in lst.rows.values() if lst.text(r.name) != r.full])   # (all fit at 320)
        narrow = self.app.px(220)                       # (narrower than Settings opens: names cut)
        lst.layout(narrow)
        cut = [r for r in lst.rows.values() if lst.text(r.name) != r.full]
        self.assertTrue(cut, "no name cut at 220 px in English")
        r = cut[0]
        self.assertTrue(lst.text(r.name).endswith("…"))
        x, y = _center(cv, r.name)

        def hover():                                    # (laid out narrow again and the pointer at once,
            lst.layout(narrow)                          # in the same step: the canvas's own size lays it
            cv.event_generate("<Motion>", x=x, y=y)     # out at its real width whenever it is handled)
        cv.after(10, hover)
        pump(self.app, timeout=0.15)
        self.assertEqual(lst.tip_text, r.full)

    def test_hover_tints_row(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list.cv
        r = lst.rows["set_font"]
        k = sv._card_colors()
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.rest.upper())
        self.send(cv, "<Motion>", *_center(cv, r.bg))
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.lit.upper())

    def test_hover_ends_when_pointer_leaves(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list.cv
        r = lst.rows["set_font"]
        k = sv._card_colors()
        self.send(cv, "<Motion>", *_center(cv, r.bg))
        self.send(cv, "<Leave>", 0, 0)                  # (onto a control in a row, or out of the note)
        self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.rest.upper())

    def test_click_opens_page(self):
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list.cv
        x, y = _center(cv, lst.rows["set_font"].bg)
        self.send(cv, "<ButtonPress-1>", x, y)
        self.send(cv, "<ButtonRelease-1>", x, y)
        pump(self.app, timeout=0.5)
        self.assertEqual(sv.opened, "set_font")

    def test_a_release_opens_only_the_row_pressed(self):
        """(v1.2.14 review) a press on one row and a release on another opened the other."""
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list.cv
        self.send(cv, "<ButtonPress-1>", *_center(cv, lst.rows["set_color"].bg))
        self.send(cv, "<ButtonRelease-1>", *_center(cv, lst.rows["set_font"].bg))
        pump(self.app, timeout=0.3)
        self.assertIsNone(sv.opened)

    def test_quick_control_stacks_when_narrow(self):
        sv = self.open_at(600, 700)
        lst = sv.list
        self.assertFalse(any(r.stacked for r in lst.rows.values()))
        lst.layout(self.app.px(200))
        stacked = [r for r in lst.rows.values() if r.stacked]
        self.assertTrue(stacked)
        cv = sv.list.cv
        for r in stacked:
            self.assertGreaterEqual(r.control.winfo_reqheight() and cv.coords(r.window)[1], cv.bbox(r.name)[3])
            self.assertLessEqual(cv.coords(r.window)[1] + r.control.winfo_reqheight(), r.bottom)
        lst.layout(sv.list.cv.winfo_width())
        self.assertFalse(any(r.stacked for r in lst.rows.values()))

    def test_settings_list_dark_note_colors(self):
        from ui_common import TEXT_CONTRAST, contrast, luminance
        nw = self.nw()
        nw.set_color("#2E2E2E")
        pump(self.app, timeout=0.5)
        sv = self.open_at(260, 260)
        lst, cv = sv.list, sv.list.cv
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


class MadeAheadTest(unittest.TestCase):
    """Task 3: a note's Settings is made while the app is idle, so its first opening only shows it;
    a view with only its list (a dozen widgets) is kept; one with pages opened is freed a while after."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_settings_made_ahead_when_idle(self):
        import ui_note
        self.assertGreaterEqual(ui_note.SETTINGS_AHEAD_MS, 1500)     # (not in a first second's work)
        pump(self.app, lambda: self.nw._settings_view is not None, timeout=ui_note.SETTINGS_AHEAD_MS / 1000 + 4)
        self.assertIsNotNone(self.nw._settings_view)

    def test_list_only_view_is_kept(self):
        import ui_note
        from _support import patched
        nw = self.nw
        with patched(ui_note, "SETTINGS_KEEP_MS", 200):
            nw.show_settings()
            pump(self.app, timeout=0.6)
            sv = nw._settings_view
            nw.go_back()
            pump(self.app, timeout=0.8)
        self.assertIs(nw._settings_view, sv)


if __name__ == "__main__":
    unittest.main()
