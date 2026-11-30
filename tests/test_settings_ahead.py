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


if __name__ == "__main__":
    unittest.main()
