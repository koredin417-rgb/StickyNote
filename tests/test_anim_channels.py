import tempfile
import time
import unittest
from pathlib import Path

from _support import close_app, make_app, pump


class ChannelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        pump(self.app, timeout=0.5)
        self.nw = next(iter(self.app.windows.values()))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def test_fast_paging_never_jumps(self):
        self.nw.toggle_calendar()
        pump(self.app, timeout=0.5)
        cal = self.nw.calendar
        g = cal.grid

        def fifteens():                                # each month on the canvas has one "15"
            return sorted(g.coords(i)[0] for i in g.find_all()
                          if g.type(i) == "text" and g.itemcget(i, "text") == "15")
        rest = fifteens()[0]
        cal.next_month()
        pump(self.app, timeout=0.06)
        incoming = fifteens()[-1]                      # the month sliding in, part way
        self.assertGreater(incoming - rest, 5)
        cal.next_month()                               # second click mid-slide
        self.assertTrue(any(abs(x - incoming) < 3 for x in fifteens()),
                        "the month sliding in jumped when the next click came")
        pump(self.app, timeout=0.8)
        self.assertEqual(g.find_withtag("paging"), ())
        self.assertEqual(len(fifteens()), 1)
        landed = fifteens()
        cal.draw()                                     # a fresh page of the same month: at rest
        self.assertEqual(fifteens(), landed)
        y, m = cal.month
        self.assertEqual(m, ((time.localtime().tm_mon + 1) % 12) + 1)

    def test_settings_reverse_mid_slide(self):
        self.nw.toggle_settings()
        pump(self.app, timeout=0.3)
        sv = self.nw.settings_view
        key = next(iter(sv.list_rows))
        sv.open(key)
        pump(self.app, timeout=0.08)
        first = getattr(self.nw, "_page_cover", None)  # (v1.2.5: the old page's picture slides, not the page)
        sv.close()
        pump(self.app, timeout=0.02)
        if first is not None:                           # the first picture went at once: none left behind
            self.assertFalse(first.winfo_exists())
        self.assertFalse(sv.detail_area.canvas.winfo_ismapped())
        pump(self.app, timeout=0.4)
        self.assertEqual(sv.opened, None)
        self.assertIsNone(getattr(self.nw, "_page_cover", None))
        self.assertTrue(sv.list_area.canvas.winfo_ismapped())

    def test_calendar_open_close_fast_ends_closed(self):
        self.nw.toggle_calendar()
        pump(self.app, timeout=0.05)
        self.nw.toggle_calendar()
        pump(self.app, timeout=0.5)
        self.assertIsNone(self.nw.calendar)


if __name__ == "__main__":
    unittest.main()
