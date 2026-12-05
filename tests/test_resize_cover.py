"""v1.2.29 (the check-up after v1.2.28: a group resize of 16 linked notes took 24 ms a frame, 9.6 in v1.2.10;
v1.2.11 made each window exactly the note at every frame): each frozen note's picture was a canvas placed
as big as its window, so every frame resized it too, and Tk drew all of it again (about 5 of those ms).
The picture's canvas now keeps its size while the window changes (bigger only in steps, never smaller);
its pieces are laid out for the size shown, as before."""
import unittest

from _support import pump
import test_interact
from test_interact import ev



class CoverCanvasTest(unittest.TestCase):
    _i = test_interact.InteractTest         # (through the module: a class imported by name runs its tests here too)
    setUp, tearDown, settle, frame = _i.setUp, _i.tearDown, _i.settle, _i.frame
    group_of_three = _i.group_of_three

    def start(self):
        a, b, c = self.group_of_three()
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y))
        frozen = [o for o in (a, b, c) if o._cover is not None]
        self.assertGreaterEqual(len(frozen), 2, "no note in line: the test does not test")
        return a, frozen, x, y

    def steps(self, a, x, y, ks, d):
        """The pointer at (x + d*k, y + d*k) for each k, a frame each; each frozen cover's size after it."""
        sizes = []
        for k in ks:
            a._resize_move(ev(x + d * k, y + d * k))
            self.frame()
            pump(self.app, timeout=0.01)
            sizes.append({o: (o._cover.winfo_width(), o._cover.winfo_height()) for o in self.frozen})
        return sizes

    def laid_for_shown(self, o):
        """The picture's pieces where the size shown puts them: × at the right, the grip at the bottom right."""
        e = o.edge
        W, H = o._clip[2] - 2 * e, o._clip[3] - 2 * e
        cv = o._cover
        close = cv.bbox("close")
        self.assertIsNotNone(close, o.pad.id)
        self.assertEqual(close[2], W, o.pad.id)                     # (bbox: the image's own right edge)
        rail = cv.find_withtag("rail")
        if rail:
            self.assertEqual(cv.coords(rail[0])[3], H, o.pad.id)    # the rail down the whole height

    def test_shrinking_never_resizes_the_picture(self):
        a, self.frozen, x, y = self.start()
        sizes = self.steps(a, x, y, range(1, 13), -10)
        for o in self.frozen:
            seen = {s[o] for s in sizes}
            self.assertEqual(len(seen), 1, (o.pad.id, seen))       # (each frame resized it: 12 sizes)
            self.laid_for_shown(o)
        a._drag_end(ev(x - 120, y - 120))
        self.settle()

    def test_growing_resizes_it_in_steps(self):
        a, self.frozen, x, y = self.start()
        sizes = self.steps(a, x, y, range(1, 16), 10)
        for o in self.frozen:
            changes = sum(1 for s0, s1 in zip(sizes, sizes[1:]) if s0[o] != s1[o])
            self.assertLessEqual(changes, 2, o.pad.id)              # (15 frames of 10 px: 14 changes before)
            w, h = sizes[-1][o]
            self.assertGreaterEqual(w, o._clip[2] - 2 * o.edge, o.pad.id)   # (never smaller than shown)
            self.assertGreaterEqual(h, o._clip[3] - 2 * o.edge, o.pad.id)
            self.laid_for_shown(o)
        a._drag_end(ev(x + 150, y + 150))
        self.settle()

    def test_the_widgets_come_back_at_the_size(self):
        a, self.frozen, x, y = self.start()
        self.steps(a, x, y, range(1, 6), -10)
        a._drag_end(ev(x - 50, y - 50))
        self.settle()
        for o in self.frozen:
            self.assertIsNone(o._cover)
            self.assertTrue(o.frame.winfo_ismapped(), o.pad.id)
            self.assertEqual(o.frame.winfo_width(), o.win.winfo_width() - 2 * o.edge, o.pad.id)

    def test_a_glide_lays_it_out_for_the_window(self):
        # (Motion's sized glides resize a frozen note's window with geometry(), no clip_to)
        nw = self.nw
        nw.freeze()
        self.assertIsNotNone(nw._cover)
        w0, h0 = nw.win.winfo_width(), nw.win.winfo_height()
        e = nw.edge
        for w, h in ((w0 - 40, h0 - 30), (w0 + 60, h0 + 50)):
            nw.win.geometry(f"{w}x{h}")
            pump(self.app, lambda: nw.win.winfo_width() == w, timeout=1)
            pump(self.app, timeout=0.05)
            cv = nw._cover
            self.assertEqual(cv.bbox("close")[2], w - 2 * e)
            self.assertGreaterEqual(cv.winfo_width(), w - 2 * e)
            self.assertGreaterEqual(cv.winfo_height(), h - 2 * e)
        nw.thaw()
        self.settle()

    def test_a_square_cornered_note_keeps_its_border(self):
        # (edge 1: Windows without DWM's rounding; the window's own colour shows a 1 px border round
        # the note: a picture bigger than the note must not hide it on the right and the bottom)
        a, b, c = self.group_of_three()
        for o in (a, b, c):
            o.edge = 1
        g = a.grip
        x, y = g.winfo_rootx() + 2, g.winfo_rooty() + 2
        a._resize_start(ev(x, y))
        self.frozen = [o for o in (a, b, c) if o._cover is not None]
        self.steps(a, x, y, range(1, 6), -8)
        for o in self.frozen:
            W, H = o._clip[2] - 2, o._clip[3] - 2
            cv = o._cover
            right, bottom = cv.find_withtag("edge_r"), cv.find_withtag("edge_b")
            self.assertTrue(right and bottom, o.pad.id)
            self.assertEqual(tuple(cv.coords(right[0]))[:3:2], (W, W + 1))
            self.assertEqual(tuple(cv.coords(bottom[0]))[1::2], (H, H + 1))
            self.assertEqual(str(cv.itemcget(right[0], "fill")).upper(), str(o.win.cget("bg")).upper())
        a._drag_end(ev(x - 40, y - 40))
        self.settle()


if __name__ == "__main__":
    unittest.main()
