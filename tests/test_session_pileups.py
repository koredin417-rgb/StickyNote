"""v1.2.32 (the whole-program analysis of 2026-12-06, part C): things that piled up over a session or
ran more often than the screen shows.
1. Settings' scrollbars added a <Motion> handler to the note each time Settings was built again (it is
   freed a minute after leaving): every pointer move over the note ran them all, old ones included.
2. The update card's <Configure> handler stayed on its note after it closed, and its on-top check ran on.
3. An undocked calendar dragged moved (and its linked notes) at every mouse event, not once a frame.
4. The resize outlines were cleared and drawn again every frame, the boxes unchanged.
5. A calendar memo's title was fitted to its chip one character at a time."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from ui_common import PopupMenu


class Case(unittest.TestCase):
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

    @staticmethod
    def handlers(widget, seq):
        """How many handlers ``seq`` runs on ``widget`` (one script line each)."""
        return len([ln for ln in widget.bind(seq).splitlines() if ln.strip()])


class SettingsScrollTest(Case):
    def test_settings_built_again_adds_no_pointer_handlers(self):
        nw = self.nw
        counts = []
        for _ in range(3):
            nw.show_settings()
            self.settle(0.5)
            nw.settings_view.open("set_update", animated=False)   # (a page with its own scroll)
            self.settle(0.3)
            counts.append(self.handlers(nw.win, "<Motion>"))
            nw.go_back()
            self.settle(0.3)
            nw.show_home()
            self.settle(0.3)
            nw._free_settings()                                     # (a minute later: it is freed)
            self.settle(0.3)
        self.assertEqual(counts[0], counts[-1], counts)


class UpdateCardCloseTest(Case):
    def test_closed_card_leaves_nothing_on_its_note(self):
        nw = self.nw
        before = self.handlers(nw.win, "<Configure>")
        nw.show_update_card("9.9.9")
        self.settle()
        card = nw.update_card
        self.assertGreater(self.handlers(nw.win, "<Configure>"), before)
        job = card._on_top_job
        card.close()
        self.settle(0.4)
        self.assertEqual(self.handlers(nw.win, "<Configure>"), before)
        self.assertNotIn(job, self.app.root.tk.splitlist(self.app.root.tk.call("after", "info")))


class CalendarDragTest(Case):
    def test_an_undocked_calendar_moves_once_a_frame(self):
        nw = self.nw
        nw.toggle_calendar()
        self.settle(0.6)
        cal = nw.calendar
        b = tuple(cal.target_box)
        box = (b[0] + 300, b[1] + 40, b[2] + 300, b[3] + 40)
        cal.undock_to(box)
        cal.move_to(box)
        self.settle(0.4)
        self.assertFalse(cal.docked)
        snaps = []
        real_snap = self.app.snap
        self.app.snap = lambda *a, **k: (snaps.append(1), real_snap(*a, **k))[1]
        head = cal.head_cv
        x, y = head.winfo_rootx() + 40, head.winfo_rooty() + 5
        head.event_generate("<ButtonPress-1>", x=40, y=5, rootx=x, rooty=y)
        self.settle(0.05)
        for alt in (0, 0x20000):                                # (snapping, then Alt: moving freely)
            snaps.clear()
            places = []
            real_move = cal.move_to
            cal.move_to = lambda b, real_move=real_move: (places.append(b), real_move(b))[1]
            for i in range(1, 9):                               # a fast mouse: 8 moves in one frame, each
                head.event_generate("<B1-Motion>", x=40, y=5, rootx=x + 6 * i, rooty=y + 3 * i,
                                    state=0x100 | alt)          # handled as it comes (queued at the tail,
                                                                # Tk would merge them into one)
            self.app.root.update()
            pump(self.app, timeout=0.05)
            del cal.move_to
            self.assertLessEqual(len(snaps), 1 if not alt else 0, len(snaps))      # (each event: 8)
            self.assertLessEqual(len(places), 1, places)                          # (each event: 8)
        head.event_generate("<ButtonRelease-1>", x=40, y=5, rootx=x + 48, rooty=y + 24, state=0x20100)
        self.settle(0.4)
        self.assertEqual((cal.top.winfo_rootx() - box[0], cal.top.winfo_rooty() - box[1]), (48, 24))


class OutlinesTest(Case):
    def test_unchanged_boxes_are_not_drawn_again(self):
        from motion import Outlines
        o = Outlines(self.app)
        drawn = []
        real = o.cv.delete
        o.cv.delete = lambda *a: (drawn.append(a), real(*a))[1]
        boxes = [(100, 100, 300, 260)]
        o.show(boxes)
        self.settle(0.1)
        o.show(list(boxes))
        o.show(list(boxes))
        self.assertEqual(len(drawn), 1)
        o.show([(100, 100, 320, 270)])
        self.assertEqual(len(drawn), 2)
        o.hide()
        o.top.destroy()


class TitleFitTest(unittest.TestCase):
    """(no app: the fitting alone, with a fake font 7 px a character)"""

    def old_fit(self, text, width, measure):
        if measure(text) <= width:
            return text
        while text and measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def old_split(self, text, width, measure):
        text = " ".join(str(text).split())
        cut = len(text)
        while cut > 1 and measure(text[:cut]) > width:
            cut -= 1
        space = text.rfind(" ", 0, cut + 1)
        if 0 < space and cut < len(text):
            cut = space
        return text[:cut].rstrip(), text[cut:].lstrip()

    def test_long_titles_take_few_measures_and_fit_the_same(self):
        from cal_draw import CalendarDrawMixin as CalendarDraw
        calls = []

        def measure(s):
            calls.append(s)
            return 7 * len(s) + sum(3 for ch in s if ord(ch) > 0x3000)
        long = "장보기 목록과 다음 주 회의 준비 " * 6
        for text in ("", "a", "short", "exactly ten", long, "x" * 100, "word " * 30):
            for width in (0, 5, 14, 40, 80, 200, 2000):
                for new, old in ((CalendarDraw._fit, self.old_fit), (CalendarDraw._split_line, self.old_split)):
                    want = old(text, width, measure)
                    calls.clear()                           # (only the new one's measures counted)
                    self.assertEqual(new(text, width, measure), want, (new.__name__, text[:12], width))
                    self.assertLessEqual(len(calls), 12, (new.__name__, text[:12], width, len(calls)))


if __name__ == "__main__":
    unittest.main()
