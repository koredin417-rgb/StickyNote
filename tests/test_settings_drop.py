"""v1.2.29 (the user: "its when in Settings page that calender gets detached by itself and acts weird"):
a note in Settings (its bigger window) with its docked calendar, dragged past the screen's edge or
corner and let go. Its calendar jumped back to where the window had been when the drag started
(dock_box still gave that box), then, as the drop glided the note back in, it was docked again
against the note still off the screen: no side fitted, so it came undocked and glided on alone
(at the top left it ended on the note). It stays docked, beside the window, all the way in."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from geom import pad_box as _pad_box
from ui_common import MIN_H, MIN_W, PopupMenu


class SettingsDropTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()

    def tearDown(self):
        PopupMenu.close_current()
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def box(self):
        w = self.nw.win
        x, y = w.winfo_rootx(), w.winfo_rooty()
        return x, y, x + w.winfo_width(), y + w.winfo_height()

    def cal_box(self):
        t = self.nw.calendar.top
        x, y = t.winfo_rootx(), t.winfo_rooty()
        return x, y, x + t.winfo_width(), y + t.winfo_height()

    @staticmethod
    def apart(a, b):
        return min(a[2], b[2]) <= max(a[0], b[0]) or min(a[3], b[3]) <= max(a[1], b[1])

    @staticmethod
    def apart_by(a, b):
        """How far apart two boxes are (0 touching or over each other)."""
        return max(0, max(a[0], b[0]) - min(a[2], b[2]), max(a[1], b[1]) - min(a[3], b[3]))

    def in_settings_with_calendar(self):
        nw, px = self.nw, self.app.px
        nw.set_size(px(MIN_W), px(MIN_H))
        self.settle()
        area = self.app.area_of(_pad_box(nw.pad))
        nw.win.geometry(f"+{(area[0] + area[2]) // 2 - px(300)}+{(area[1] + area[3]) // 2 - px(200)}")
        self.settle()
        nw.toggle_calendar()
        self.settle(0.6)
        nw.show_settings()
        self.settle(0.8)
        self.assertTrue(nw._wide)
        b = self.box()
        self.wide_size = (b[2] - b[0], b[3] - b[1])
        cal = nw.calendar
        self.assertTrue(cal.docked)
        self.assertTrue(self.apart(self.box(), self.cal_box()), (self.box(), self.cal_box()))
        return nw, cal, area

    def drop_past(self, dx, dy):
        """Drag the top bar by (dx, dy) in real pointer events, let go; every pass of the loop after,
        whether the calendar is docked and clear of the window, until it is all still and wide again."""
        nw, cal = self.nw, self.nw.calendar
        row = nw.row
        x, y = row.winfo_rootx() + 30, row.winfo_rooty() + 5
        row.event_generate("<ButtonPress-1>", x=30, y=5, rootx=x, rooty=y)
        self.settle(0.05)
        n = 20
        for i in range(1, n + 1):
            row.event_generate("<B1-Motion>", x=30, y=5, rootx=x + dx * i // n, rooty=y + dy * i // n,
                               state=0x100, when="tail")
            pump(self.app, timeout=0.02)
        row.event_generate("<ButtonRelease-1>", x=30, y=5, rootx=x + dx, rooty=y + dy, state=0x100, when="tail")
        seen = []

        def look():
            seen.append((cal.docked, self.box(), self.cal_box(), nw._wide))
            return False
        pump(self.app, look, timeout=2.5)
        pump(self.app, lambda: nw._wide and not self.app.motion.busy(), timeout=3)
        self.settle(0.3)
        return seen

    def check(self, seen, area):
        nw, cal = self.nw, self.nw.calendar
        undocked = [s for s in seen if not s[0]]
        self.assertFalse(undocked, f"undocked after the drop: {undocked[:2]}")
        small = [s for s in seen if not s[3] or (s[1][2] - s[1][0], s[1][3] - s[1][1]) != self.wide_size]
        self.assertFalse(small, f"not at Settings' size: {small[:2]}")    # (the user: it went back to the
                                                                        # note's size for a few frames)
        over = [s for s in seen if not self.apart(s[1], s[2])]
        self.assertFalse(over, f"the calendar on the window: {over[:2]}")
        far = [s for s in seen if self.apart_by(s[1], s[2]) > self.app.px(80)]
        self.assertFalse(far, f"the calendar away from the window: {far[:2]}")  # (it jumped back to where the
                                                                        # drag began, at the release)
        self.assertTrue(cal.docked)
        self.assertTrue(nw._wide)
        w, c = self.box(), self.cal_box()
        self.assertTrue(self.apart(w, c), (w, c))
        for b in (w, c):                                    # all of it back on the screen
            self.assertGreaterEqual(b[0], area[0], b)
            self.assertGreaterEqual(b[1], area[1], b)
            self.assertLessEqual(b[2], area[2], b)
            self.assertLessEqual(b[3], area[3], b)
        gap = self.app._gap()
        side = nw.pad.calendar_side                         # beside the window on its side, the gap apart
        self.assertIn(side, ("right", "left", "top", "bottom"))
        d = {"right": c[0] - w[2], "left": w[0] - c[2], "bottom": c[1] - w[3], "top": w[1] - c[3]}[side]
        self.assertLessEqual(abs(d - gap), 2, (side, w, c, gap))

    def test_past_the_right_edge(self):
        nw, cal, area = self.in_settings_with_calendar()
        seen = self.drop_past(area[2] - self.box()[0] + self.app.px(150), 0)
        self.check(seen, area)

    def test_past_the_bottom_right_corner(self):
        nw, cal, area = self.in_settings_with_calendar()
        b = self.box()
        seen = self.drop_past(area[2] - b[0] + self.app.px(120), area[3] - b[1] + self.app.px(120))
        self.check(seen, area)

    def test_past_the_top_left_corner(self):
        nw, cal, area = self.in_settings_with_calendar()
        b = self.box()
        seen = self.drop_past(area[0] - b[2] - self.app.px(60), area[1] - b[1] - self.app.px(120))
        self.check(seen, area)

    def test_inside_the_screen_stays_as_it_was(self):
        nw, cal, area = self.in_settings_with_calendar()
        side = nw.pad.calendar_side
        seen = self.drop_past(self.app.px(40), self.app.px(30))
        self.check(seen, area)
        self.assertEqual(nw.pad.calendar_side, side)


if __name__ == "__main__":
    unittest.main()
