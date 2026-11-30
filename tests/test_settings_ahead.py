"""A Settings page made ahead takes only its own colours (v1.2.16): making one recoloured and synced
every page made before it (76 of its 100 ms, traced; one page after another, the list showing: the
app held for 100 ms at each). Its colours are those a whole recolour gives."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


def look(widget):
    """Every colour option of ``widget`` and all under it."""
    out, todo = {}, [widget]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        for opt in ("bg", "fg", "highlightbackground", "highlightcolor", "image", "activebackground"):
            try:
                v = str(w.cget(opt))
            except Exception:
                continue
            out[(str(w), opt)] = bool(v) if opt == "image" else v    # (a picture there: made anew each time)
    return out


class SettingsAheadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.nw.set_color("#CFE6FF")
        self.nw.show_settings()
        pump(self.app, timeout=0.6)
        self.sv = self.nw.settings_view

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def made(self):
        return dict(self.sv.pages)

    def test_making_a_page_leaves_the_others(self):
        sv = self.sv
        sv.pages["set_color"]
        calls = []
        real = sv.page_syncs["set_color"]
        sv.page_syncs["set_color"] = lambda: (calls.append(1), real())
        sv.pages["set_font"]
        self.assertEqual(calls, [])

    def test_a_page_made_alone_looks_as_a_whole_recolour_leaves_it(self):
        sv = self.sv
        for key in ("set_color", "set_font", "set_snap", "set_date_format", "set_update"):
            page = sv.pages[key]
            alone = look(page)
            sv.recolor(self.nw.colors)
            self.assertEqual(alone, look(page), key)


def shape(widget):
    """Every widget under ``widget``, by kind, in order."""
    out, todo = [], [widget]
    while todo:
        w = todo.pop(0)
        out.append(w.winfo_class())
        todo.extend(w.winfo_children())
    return out


HEAVY = ("set_keys", "set_color", "set_minimize", "set_font")


class PiecesTest(unittest.TestCase):
    """(v1.2.17) A page made ahead is made a little at a time, the app quiet: the keys page was ~65 ms
    in one go, colour ~45, minimize ~40 (a press meanwhile waited that long). Asked for half made (its
    row clicked), the rest is made at once: never made twice, never shown half made."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.sv = self.nw.settings_view
        self.sv._make_next = lambda: None           # (made here, by the test)
        self.nw.show_settings()
        pump(self.app, timeout=0.6)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def whole(self, key):
        """``key``'s page made at once in another note's Settings: its widgets by kind."""
        other = self.app.new_window(from_window=self.nw)
        pump(self.app, timeout=0.3)
        return shape(other.settings_view.pages[key])

    def test_heavy_pages_made_in_pieces_as_if_at_once(self):
        sv = self.sv
        for key in HEAVY:
            pieces = 1
            while not sv.make_some(key, 0):         # (0 ms: a step a time)
                pieces += 1
                self.assertNotIn(key, [k for k in sv.list.rows if sv.page_made(k)])
            self.assertGreaterEqual(pieces, 4, key)
            self.assertTrue(sv.page_made(key))
            page = sv.pages[key]
            alone = look(page)
            sv.recolor(self.nw.colors)
            self.assertEqual(alone, look(page), key)    # (its colours as a whole recolour leaves them)
            self.assertEqual(shape(page), self.whole(key), key)

    def test_asked_for_half_made_the_rest_is_made_at_once(self):
        sv = self.sv
        for key in HEAVY:
            sv.make_some(key, 0)
            sv.make_some(key, 0)
            self.assertFalse(sv.page_made(key))
            page = sv.pages[key]                    # (its row clicked: the page, all of it)
            self.assertTrue(sv.page_made(key))
            self.assertIs(sv.pages[key], page)
            self.assertEqual(shape(page), self.whole(key), key)
            self.assertTrue(sv.make_some(key, 0))   # (made: nothing more)

    def test_making_ahead_goes_a_piece_a_quiet_moment(self):
        """The view's own making ahead: every page made, in more pieces than pages."""
        sv = self.sv
        del sv._make_next                           # (the view's own again)
        calls, real = [], sv.make_some

        def some(key, ms):
            calls.append(key)
            return real(key, ms)
        sv.make_some = some
        sv.make_ahead()
        todo = [k for k in sv.list.rows if sv.has_page(k)]
        pump(self.app, lambda: all(sv.page_made(k) for k in todo), timeout=8)
        self.assertEqual([k for k in todo if not sv.page_made(k)], [])
        self.assertGreater(len(calls), len(todo))
        self.assertGreater(calls.count("set_keys"), 1)     # (~40 ms warm: never in one piece)


if __name__ == "__main__":
    unittest.main()
