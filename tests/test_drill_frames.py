"""A drill's frames cost less (v1.2.17). Each frame of v1.2.16 scaled the old page and the new one
(a resize and a whole page-sized copy each), blended them twice, and copied and blended the whole
note for its rail and top bar: ~5 ms a frame, 5-7 MB at its peak (transition_bench). Now the old
page is left out once it has faded (from 90 ms of 330), a page fades to the page's colour by a
table (not a blend with a page of it), and the whole note is one picture kept for the drill, only
the parts of its rail and top bar that change blended in it. The frames look the same."""
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

from _support import close_app, make_app, patched, pump
import anim
import ui_note
from ui_common import DRILL_FROM, DRILL_GROW, DRILL_IN_AT_MS, DRILL_MS, DRILL_OUT_MS


def reference(forward, moves, ms, total, old, after, blank):
    """v1.2.16's drill frame, for the look."""
    w, h = old.size

    def scaled(img, s):
        if abs(s - 1.0) < 1e-3:
            return img
        sw, sh = max(1, round(w * s)), max(1, round(h * s))
        out = blank.copy()
        out.paste(img.resize((sw, sh), Image.BILINEAR), ((w - sw) // 2, (h - sh) // 2))
        return out
    out = anim.ease_out(min(1.0, ms / DRILL_OUT_MS))
    g = (1 + DRILL_GROW * out if forward else 1 - (1 - DRILL_FROM) * out) if moves else 1.0
    img = Image.blend(scaled(old, g), blank, out)
    t = 0.0
    if after is not None and ms >= DRILL_IN_AT_MS:
        t = anim.ease_out((ms - DRILL_IN_AT_MS) / (total - DRILL_IN_AT_MS))
        z = (DRILL_FROM + (1 - DRILL_FROM) * t if forward else 1 + DRILL_GROW * (1 - t)) if moves else 1.0
        img = Image.blend(img, scaled(after, z), t)
    return img, t


def pages(w=450, h=480):
    """Two pages as a page looks: rows of text and a few cards on the page's colour."""
    def page(bg, ink, seed):
        img = Image.new("RGB", (w, h), bg)
        d = ImageDraw.Draw(img)
        for i in range(14):
            y = 12 + i * 33
            if (i + seed) % 4 == 0:
                d.rectangle((10, y - 4, w - 10, y + 26), fill=tuple(max(0, c - 18) for c in bg))
            d.text((20, y), f"Row {i + seed}: some words of a setting", fill=ink)
        return img
    return (page((240, 228, 180), (40, 40, 40), 0), page((236, 232, 214), (20, 60, 120), 5),
            Image.new("RGB", (w, h), (250, 244, 214)))


def far(a, b):
    return ImageStat.Stat(ImageChops.difference(a, b).convert("L")).mean[0]


class FrameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def frames(self, fn, forward, moves=True, after=True):
        old, new, blank = pages()
        out = []
        for i in range(25):
            ms = min(DRILL_MS, i * 14 + 16)
            out.append(fn(forward, moves, ms, DRILL_MS, old, new if after else None, blank))
        return out

    def ours(self, forward, moves, ms, total, old, after, blank):
        return self.nw._page_frame("drill", forward, moves, ms, total, old, after, blank)

    def test_frames_look_the_same(self):
        for forward in (True, False):
            for moves in (True, False):
                for after in (True, False):
                    a = self.frames(reference, forward, moves, after)
                    b = self.frames(self.ours, forward, moves, after)
                    for (ra, ta), (rb, tb) in zip(a, b):
                        self.assertEqual(rb.size, ra.size)
                        self.assertAlmostEqual(ta, tb, places=6)
                        self.assertLessEqual(far(ra, rb), 1.0, (forward, moves, after, ta))   # (a level: rounded, not cut)

    def test_frames_cost_less(self):
        def time_of(fn):
            best = None
            for _ in range(3):
                t0 = time.perf_counter()
                self.frames(fn, True)
                self.frames(fn, False)
                spent = time.perf_counter() - t0
                best = spent if best is None else min(best, spent)
            return best
        before, now = time_of(reference), time_of(self.ours)
        self.assertLess(now, before * 0.65, (round(before * 1000), round(now * 1000)))

    def test_no_whole_note_picture_made_a_frame(self):
        """A drill over the whole note (Settings' list to a page) makes no whole-note-sized picture a
        frame: its rail and top bar are one picture kept for the drill."""
        nw = self.nw
        nw.show_settings()
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=0.6)
        sv = nw.settings_view
        size = (nw.win.winfo_width(), nw.win.winfo_height())
        made = []
        real_new, real_blend, real_copy = Image.new, Image.blend, Image.Image.copy

        def new(mode, sz, *a, **k):
            img = real_new(mode, sz, *a, **k)
            made.append(img.size)
            return img

        def blend(a, b, t):
            img = real_blend(a, b, t)
            made.append(img.size)
            return img

        def copy(self_):
            img = real_copy(self_)
            made.append(img.size)
            return img
        frames = []
        sv.open("set_font")
        cover = nw._page_cover
        self.assertIsNotNone(cover)
        pump(self.app, lambda: cover._after is not None, timeout=0.6)
        with patched(ui_note.Image, "new", new), patched(ui_note.Image, "blend", blend), \
                patched(Image.Image, "copy", copy):
            start = len(made)
            end = time.perf_counter() + 1.5
            while nw._page_cover is cover and time.perf_counter() < end:
                self.app.root.dooneevent(0)
                if getattr(cover, "_t", 0) > 0:
                    frames.append(cover._t)
        self.assertGreater(len(set(frames)), 3)                 # (frames were drawn meanwhile)
        whole = sum(1 for s in made[start:] if s == size)
        self.assertLessEqual(whole, 1, made[start:])


if __name__ == "__main__":
    unittest.main()
