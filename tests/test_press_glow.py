"""A Settings row answers the press itself (2026-12-13, the user's pick C among press covers): from the
mouse going down the row deepens and its arrow nudges toward the page it opens, so the time a click
waits for the page (the drill's start, 20-65 ms measured) is covered by the press it is part of."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


def _center(cv, item):
    x0, y0, x1, y1 = cv.bbox(item)
    return int((x0 + x1) / 2 - cv.canvasx(0)), int((y0 + y1) / 2 - cv.canvasy(0))


class PressGlowTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        nw = self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        nw.win.geometry(f"{px(300)}x{px(320)}")
        pump(self.app, timeout=0.5)
        nw.show_settings()
        pump(self.app, timeout=1.0)
        self.sv = nw.settings_view
        self.lst, self.cv = self.sv.list, self.sv.list.cv

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def send(self, seq, x, y, wait=0.15):
        self.cv.after(10, lambda: self.cv.event_generate(seq, x=x, y=y, when="tail"))
        pump(self.app, timeout=wait)

    def fill(self, r):
        return self.cv.itemcget(r.bg, "fill").upper()

    def chev_x(self, r):
        return self.cv.coords(r.chev)[0]

    def test_a_press_deepens_the_row_and_nudges_its_arrow(self):
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        self.send("<Motion>", x, y)
        lit, x0 = self.fill(r), self.chev_x(r)
        self.send("<ButtonPress-1>", x, y, wait=0.3)
        self.assertNotEqual(self.fill(r), lit, "the row did not answer the press")
        self.assertEqual(self.fill(r), self.sv._card_colors().pressed.upper())
        self.assertAlmostEqual(self.chev_x(r) - x0, self.app.px(3), delta=0.6)
        self.assertIsNone(self.sv.opened)               # (the page opens on the release, as before)

    def test_the_press_moves_in_frames(self):
        """A glow, not a switch: some frame shows it part way."""
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        self.send("<Motion>", x, y)
        seen = []
        self.cv.after(10, lambda: self.cv.event_generate("<ButtonPress-1>", x=x, y=y, when="tail"))
        for _ in range(30):
            pump(self.app, timeout=0.01)
            seen.append(self.chev_x(r))
        nudge = self.app.px(3)
        x0 = seen[0]
        self.assertTrue(any(0.3 < (v - x0) / nudge < 0.95 for v in seen), seen)

    def test_moving_off_the_row_lets_it_go(self):
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        self.send("<Motion>", x, y)
        rest_x = self.chev_x(r)
        self.send("<ButtonPress-1>", x, y, wait=0.3)
        self.send("<ButtonRelease-1>", *_center(self.cv, self.lst.rows["set_color"].bg), wait=0.4)
        self.assertIsNone(self.sv.opened)
        self.assertAlmostEqual(self.chev_x(r), rest_x, delta=0.6)
        self.assertNotEqual(self.fill(r), self.sv._card_colors().pressed.upper())

    def test_the_row_is_at_rest_when_the_list_comes_back(self):
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        rest_x = self.chev_x(r)
        self.send("<Motion>", x, y)
        self.send("<ButtonPress-1>", x, y, wait=0.3)
        self.send("<ButtonRelease-1>", x, y, wait=0.6)
        self.assertEqual(self.sv.opened, "set_font")
        self.sv.close(animated=False)
        pump(self.app, timeout=0.3)
        self.assertAlmostEqual(self.chev_x(r), rest_x, delta=0.6)
        self.assertNotEqual(self.fill(r), self.sv._card_colors().pressed.upper())

    def test_dragging_off_lets_go_and_back_presses_again(self):
        """Held, the pointer moved off the row: it lets go (a release there opens nothing); back on: pressed."""
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        self.send("<Motion>", x, y)
        rest_x = self.chev_x(r)
        self.send("<ButtonPress-1>", x, y, wait=0.3)
        other = _center(self.cv, self.lst.rows["set_color"].bg)
        self.cv.after(10, lambda: self.cv.event_generate("<Motion>", x=other[0], y=other[1], state=0x100,
                                                         when="tail"))
        pump(self.app, timeout=0.4)
        self.assertAlmostEqual(self.chev_x(r), rest_x, delta=0.6)
        self.assertEqual(self.fill(r), self.sv._card_colors().rest.upper())
        self.cv.after(10, lambda: self.cv.event_generate("<Motion>", x=x, y=y, state=0x100, when="tail"))
        pump(self.app, timeout=0.4)
        self.assertEqual(self.fill(r), self.sv._card_colors().pressed.upper())
        self.send("<ButtonRelease-1>", x, y, wait=0.6)
        self.assertEqual(self.sv.opened, "set_font")

    def test_animations_off_presses_at_once(self):
        self.app.clock.mode = "off"
        r = self.lst.rows["set_font"]
        x, y = _center(self.cv, r.bg)
        x0 = self.chev_x(r)
        self.send("<ButtonPress-1>", x, y, wait=0.05)
        self.assertAlmostEqual(self.chev_x(r) - x0, self.app.px(3), delta=0.6)


if __name__ == "__main__":
    unittest.main()
