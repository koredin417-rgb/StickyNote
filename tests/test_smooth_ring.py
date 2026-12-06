"""v1.2.36 (the user: "whatever is cheaper and has no graphical glitch"): the line round notes moving or
resizing together was Tk's own curve (smooth=True polygons) in a window with a key colour made
see-through, so its round corners were steps of whole pixels. It is a picture now, drawn smooth
(soft edge pixels), in a window that is see-through pixel by pixel (a key colour cannot be: the soft
pixels would show a fringe of it). Moved, it is not drawn again; clicks pass through it."""
import ctypes
import tempfile
import unittest
from pathlib import Path

import winapi
from _support import close_app, make_app, pump

GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x00080000, 0x00000020


class SmoothRingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        pump(self.app, timeout=0.3)
        self.ring = self.app.ring
        self.boxes = [(200, 200, 420, 400), (428, 240, 648, 500)]     # (side by side, 8 px apart)
        self.ring.show(self.boxes, self.nw.win)
        pump(self.app, timeout=0.4)

    def tearDown(self):
        self.ring.hide()
        close_app(self.app)
        self.tmp.cleanup()

    def test_the_line_is_a_smooth_picture(self):
        pic = self.ring.picture                     # (what the window shows: RGBA)
        self.assertEqual(pic.mode, "RGBA")
        alpha = pic.getchannel("A")
        hist = alpha.histogram()
        soft = sum(hist[1:255])
        self.assertGreater(soft, 40, "no soft edge pixels: not anti-aliased")
        self.assertGreater(hist[255], 1000)         # (the line itself, solid)
        r, g, b = (int(self.ring.color[i:i + 2], 16) for i in (1, 3, 5))
        data = pic.tobytes()
        solid = [data[i:i + 3] for i in range(0, len(data), 4) if data[i + 3] == 255][:50]
        self.assertEqual(len(solid), 50)
        self.assertTrue(all(p == bytes((r, g, b)) for p in solid))      # (in the line's colour)

    def test_the_window_is_see_through_pixel_by_pixel_and_lets_clicks_through(self):
        hwnd = winapi.hwnd_of(self.ring.top)
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        self.assertTrue(ex & WS_EX_LAYERED)
        self.assertTrue(ex & WS_EX_TRANSPARENT)
        self.assertTrue(self.ring.layered, "the picture was not given to the window")
        self.assertEqual(self.ring.top.attributes("-transparentcolor"), "")   # (no key colour)

    def test_what_the_window_holds_is_the_whole_line_and_nothing_old(self):
        """Each resize frame writes only the bands where a line can be (the last line's cleared):
        after several, the window's picture is the new line exactly, premultiplied, no old one left."""
        ring = self.ring
        for k in range(1, 7):                       # (the first note grows 9 px a frame, the second moves)
            ring.move([(200, 200, 420 + 9 * k, 400 + 5 * k), (428 + 9 * k, 240, 648 + 9 * k, 500 + 5 * k)])
            pump(self.app, timeout=0.02)
        bmp, pic = ring._bmp, ring.picture          # (the line now, in straight colour)
        self.assertEqual((bmp.w, bmp.h), pic.size)
        data = pic.tobytes()
        want = bytearray(len(data))
        for i in range(0, len(data), 4):
            av = data[i + 3]
            if av:
                want[i:i + 4] = bytes(((data[i + 2] * av + 127) // 255, (data[i + 1] * av + 127) // 255,
                                       (data[i] * av + 127) // 255, av))      # (B, G, R premultiplied, A)
        got = bytes(bmp.bits)
        self.assertEqual(sum(1 for i in range(3, len(got), 4) if got[i]),
                         sum(1 for i in range(3, len(data), 4) if data[i]))
        self.assertTrue(got == bytes(want), "the window's picture is not the line now")

    def test_the_line_goes_round_both_as_one(self):
        """Between the two notes (8 px apart, each line 6 px out) there is no line: the outline of the
        two together, as before."""
        pic, f = self.ring.picture, self.ring._frame
        a = pic.getchannel("A")
        mid_x = (420 + 428) // 2 - f[0]
        for y in (300, 350, 390):
            self.assertEqual(a.getpixel((mid_x, y - f[1])), 0, y)
        px = self.app.px
        gap, lw = px(6), px(2)
        x_line = 200 - gap - lw // 2 - f[0]          # (the left note's left line: drawn)
        self.assertEqual(a.getpixel((x_line, 300 - f[1])), 255)


if __name__ == "__main__":
    unittest.main()
