"""A page change's first picture shows the switches as they are (2026-12-13, the user's recording: at the
start of a Settings drill the list's switches were flat lime blocks). The picture is copied from the
window's drawing; on the user's screen that copy held other pixels where the switches (windows of their
own) are, the colour page's just before. Each switch's own picture goes in its place, whatever the copy
holds there."""
import tempfile
import unittest
from pathlib import Path

from PIL import ImageDraw

import note_drill
import shots
from _support import close_app, make_app, patched, pump
from ui_widgets import Switch

LIME = (0xE7, 0xFE, 0x94)


def _switches(widget):
    out = []
    for w in widget.winfo_children():
        if isinstance(w, Switch):
            out.append(w)
        out.extend(_switches(w))
    return out


class DrillSwitchesTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        nw = self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        nw.win.geometry(f"{px(320)}x{px(560)}")
        pump(self.app, timeout=0.5)
        nw.show_settings()
        pump(self.app, timeout=1.5)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_switches_are_themselves_in_the_first_picture(self):
        nw, win = self.nw, self.nw.win
        shown = [s for s in _switches(nw.views) if s.winfo_viewable()]
        self.assertGreaterEqual(len(shown), 2)
        real = shots.capture

        def stale(w, drawn=True):           # (the user's screen: other pixels where the switches are)
            img = real(w, drawn=drawn)
            d = ImageDraw.Draw(img)
            for s in shown:
                x, y = s.winfo_rootx() - win.winfo_rootx(), s.winfo_rooty() - win.winfo_rooty()
                d.rectangle((x, y, x + s.winfo_width() - 1, y + s.winfo_height() - 1), fill=LIME)
            return img
        with patched(shots, "capture", stale):
            got = nw._page_area_picture()
        self.assertIsNotNone(got)
        img, box = got
        for s in shown:
            x = s.winfo_rootx() - win.winfo_rootx() - box[0]
            y = s.winfo_rooty() - win.winfo_rooty() - box[1]
            w, h = s.winfo_width(), s.winfo_height()
            region = img.crop((x, y, x + w, y + h))
            lime = sum(1 for p in region.getdata() if p == LIME)
            self.assertLess(lime, w * h * 0.05, f"switch at {x},{y} is a lime block")
            truth = real(win).crop((x + box[0], y + box[1], x + box[0] + w, y + box[1] + h)).convert("RGB")
            diff = sum(1 for a, b in zip(region.getdata(), truth.getdata()) if max(abs(i - j) for i, j in zip(a, b)) > 24)
            self.assertLess(diff, w * h * 0.05, f"switch at {x},{y} differs from how it shows")

    def _back_to_the_list(self, see=0):
        """Into a page and back: the slide's picture of the list coming in (taken under its cover)."""
        nw, win, sv = self.nw, self.nw.win, self.nw.settings_view
        if see:
            nw.set_transparency(see)
            pump(self.app, timeout=0.5)
        sv.open("set_font", animated=False)
        pump(self.app, timeout=0.6)
        shown = []
        real = note_drill.capture

        def stale(w, drawn=True):           # (the user's screen, going back: no knobs in the window's copy)
            img = real(w, drawn=drawn)
            if img is None:
                return img
            d = ImageDraw.Draw(img)
            for s in _switches(nw.views):
                if s.winfo_viewable():
                    x, y = s.winfo_rootx() - win.winfo_rootx(), s.winfo_rooty() - win.winfo_rooty()
                    d.rectangle((x, y, x + s.winfo_width() - 1, y + s.winfo_height() - 1), fill=LIME)
                    shown.append(s)
            return img
        got = {}
        with patched(note_drill, "capture", stale):
            sv.close()
            def after():
                cover = getattr(nw, "_page_cover", None)
                pic = getattr(cover, "_after", None)
                if pic is not None:
                    got["pic"], got["box"] = pic, cover._box if hasattr(cover, "_box") else None
                return pic is not None
            pump(self.app, after, timeout=1.0)
        self.assertIn("pic", got, "no picture of the list was taken")
        return got["pic"], shown

    def _assert_no_lime(self, pic, shown):
        self.assertTrue(shown)
        win = self.nw.win
        v = self.nw.views
        bx, by = v.winfo_rootx() - win.winfo_rootx(), v.winfo_rooty() - win.winfo_rooty()
        for s in set(shown):
            x, y = s.winfo_rootx() - win.winfo_rootx() - bx, s.winfo_rooty() - win.winfo_rooty() - by
            region = pic.crop((x, y, x + s.winfo_width(), y + s.winfo_height()))
            lime = sum(1 for p in region.getdata() if p == LIME)
            self.assertLess(lime, s.winfo_width() * s.winfo_height() * 0.05, f"switch at {x},{y} is a lime block")

    def test_switches_are_themselves_in_the_list_coming_back(self):
        """(the user's second recording, the preview) going back, the list's picture had flat blocks."""
        self._assert_no_lime(*self._back_to_the_list())

    def test_switches_are_themselves_coming_back_on_a_see_through_note(self):
        self._assert_no_lime(*self._back_to_the_list(see=15))

    def test_the_list_coming_back_is_drawn_whole_before_its_picture(self):
        """(the user's drill dump, 2026-12-13) the list's picture was copied before its small windows
        (switches, the chip rows, - 2 +) had drawn: empty spots. Each window showing in the note draws
        (Tk is told it shows) before the copy is taken. Here a window not drawn since the page change
        began comes out lime in the copy, as on the user's screen."""
        nw, win, sv = self.nw, self.nw.win, self.nw.settings_view
        sv.open("set_font", animated=False)
        pump(self.app, timeout=0.6)
        drawn, armed = set(), [False]
        win.bind_all("<Expose>", lambda e: armed[0] and drawn.add(str(e.widget)), add="+")
        real = note_drill.capture
        hit = []

        def unpainted(w, drawn_=True):
            img = real(w, drawn=drawn_)
            if img is None:
                return img
            d = ImageDraw.Draw(img)
            todo = [nw.views]
            while todo:
                c = todo.pop()
                for k in c.winfo_children():
                    if not k.winfo_ismapped():
                        continue
                    todo.append(k)
                    if k.winfo_class() in ("Label", "Button") and str(k) not in drawn:
                        x, y = k.winfo_rootx() - win.winfo_rootx(), k.winfo_rooty() - win.winfo_rooty()
                        d.rectangle((x, y, x + k.winfo_width() - 1, y + k.winfo_height() - 1), fill=LIME)
                        hit.append(str(k))
            return img
        got = {}
        with patched(note_drill, "capture", lambda w, drawn=True: unpainted(w, drawn)):
            armed[0] = True
            sv.close()

            def after():
                pic = getattr(getattr(nw, "_page_cover", None), "_after", None)
                if pic is not None:
                    got["pic"] = pic
                return pic is not None
            pump(self.app, after, timeout=1.0)
        self.assertIn("pic", got, "no picture of the list was taken")
        pic = got["pic"]
        lime = sum(1 for p in pic.getdata() if p == LIME)
        self.assertEqual(lime, 0, f"{lime} px of undrawn windows in the list's picture ({len(set(hit))} windows)")


if __name__ == "__main__":
    unittest.main()
