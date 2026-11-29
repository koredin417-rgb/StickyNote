"""The memo text's selection shows under the written text only (v1.2.14, the user: Ctrl+A lit whole
lines to the note's edge, not the text): Tk paints a selected line break to the right margin, so the
selection's own colour is the page's and a tag of ours lights the selected characters, not the breaks."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class SelectHighlightTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        b = self.b = self.nw.body
        b.insert("1.0", "abc\n\nde")
        b.mark_set("insert", "1.1")
        b.focus_force()
        pump(self.app, timeout=0.3)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def ranges(self, tag):
        r = [str(i) for i in self.b.tag_ranges(tag)]
        return list(zip(r[::2], r[1::2]))

    def test_select_all_lights_only_the_text(self):
        b = self.b
        b.after(10, lambda: b.event_generate("<Control-a>", when="tail"))
        pump(self.app, timeout=0.3)
        self.assertEqual(self.ranges("sel"), [("1.0", "4.0")])             # (all of it is selected ...)
        self.assertEqual(self.ranges("selshow"), [("1.0", "1.3"), ("3.0", "3.2")])   # (... the words lit)
        c = self.nw.colors
        self.assertEqual(str(b.cget("selectbackground")).upper(), str(c.bg).upper())   # (Tk's own unseen)
        self.assertEqual(str(b.tag_cget("selshow", "background")).upper(), str(c.select).upper())

    def test_lit_follows_the_selection(self):
        b = self.b
        b.tag_add("sel", "1.1", "1.2")
        b.event_generate("<<Selection>>")
        pump(self.app, timeout=0.2)
        self.assertEqual(self.ranges("selshow"), [("1.1", "1.2")])
        b.tag_remove("sel", "1.0", "end")
        b.event_generate("<<Selection>>")
        pump(self.app, timeout=0.2)
        self.assertEqual(self.ranges("selshow"), [])

    def test_lit_once_a_frame_while_dragging(self):
        """(v1.2.14 review) lighting walks every selected line; a drag sends <<Selection>> at each move:
        on a long note that was thousands of calls a move. It runs once a frame at most."""
        b = self.b
        b.insert("end", chr(10) + chr(10).join(f"line {i}" for i in range(2000)))
        calls = []
        real = self.nw._light_selection
        self.nw._light_selection = lambda: (calls.append(1), real())
        b.tag_add("sel", "1.0", "end")
        for _ in range(20):
            b.event_generate("<<Selection>>")
        pump(self.app, timeout=0.2)
        self.assertLessEqual(len(calls), 2)
        self.assertTrue(self.ranges("selshow"))

    def test_lit_is_over_other_tags(self):
        b = self.b
        b.tag_add("sel", "1.0", "end")
        b.event_generate("<<Selection>>")
        pump(self.app, timeout=0.2)
        self.assertEqual(b.tag_names()[-1], "selshow")


if __name__ == "__main__":
    unittest.main()
