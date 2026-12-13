"""Settings' list <-> a setting's page: drill-in (v1.2.14, the user's pick C among five previews). The
list grows a little and fades into the page's colour, then the page grows in from 94 % and comes
up; back is the same the other way. One picture a frame in a click-through window over the page
area; the new page's picture is taken from the note itself once it is laid out under it; a
see-through note is hidden under it, so nothing shows twice. No picture in time: the live page."""
import tempfile
import unittest
from pathlib import Path

from PIL import ImageChops

from _support import close_app, make_app, pump


class DrillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def open_settings(self):
        self.nw.show_settings()
        self.settle(0.6)
        return self.nw.settings_view

    def test_page_drills_in(self):
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        self.assertIsNotNone(cover)
        self.assertEqual(getattr(cover, "_kind", None), "drill")
        pump(self.app, lambda: self.app.clock.active(cover, "drill"), timeout=0.5)
        self.assertTrue(self.app.clock.active(cover, "drill"))
        pump(self.app, lambda: cover._after is not None, timeout=0.6)
        self.assertIsNotNone(cover._after)                  # (the new page's picture, taken in time ...)
        self.assertIsNotNone(ImageChops.difference(cover._after, cover._before).getbbox())   # (... of it)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNone(nw._page_cover)
        self.assertFalse(cover.winfo_exists())
        self.assertEqual(sv.opened, "set_font")

    def test_back_drills_out(self):
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font", animated=False)
        self.settle(0.3)
        sv.close()
        cover = nw._page_cover
        self.assertEqual(getattr(cover, "_kind", None), "drill")
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNone(sv.opened)
        self.assertFalse(cover.winfo_exists())

    def see_through(self, t=40):
        self.nw.set_transparency(t)
        self.settle()
        return self.open_settings()

    def test_see_through_drill_is_inside_the_note(self):
        """(v1.2.14, the user's recordings: on a see-through note a second window over it blanked at its
        hand-overs, the note hidden under it.) On a see-through note the drill is drawn in the note's own
        window (as the rail): the note never hides; each frame shows by its alpha nudged under and back."""
        sv, nw = self.see_through(), self.nw
        own = round(nw.pad.alpha * 255)
        sets = []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                sets.append(round(float(a[1]) * 255))
            return real(*a)
        nw.win.attributes = attributes
        try:
            sv.open("set_font")
            cover = nw._page_cover
            self.assertIs(cover.winfo_toplevel(), nw.win)       # (in the note's own window)
            pump(self.app, lambda: cover._after is not None, timeout=0.6)
            self.assertIsNotNone(cover._after)                  # (the new page's picture, taken unseen)
            self.assertIsNotNone(ImageChops.difference(cover._after, cover._before).getbbox())
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            nw.win.attributes = real
        self.assertGreaterEqual(len(sets), 8)                   # (a frame: shown anew)
        self.assertGreaterEqual(min(sets), own - 2)             # (never hidden, never dimmer than 2 bytes)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)
        self.assertFalse(cover.winfo_exists())
        self.assertEqual(sv.opened, "set_font")

    def test_see_through_new_page_read_from_its_own_drawing(self):
        """(v1.2.14, the user's screenshot: the colour page's widgets over the old list, grown in) a see-
        through note's composed copy updates only as its alpha changes: PrintWindow, taken with the
        drill's canvas lowered, held the old list. The new page is read from the window's own drawing."""
        import winapi
        from _support import patched
        sv, nw = self.see_through(), self.nw
        during = []
        real = winapi.snapshot

        def snapshot(*a, **kw):
            if nw._page_cover is not None:                  # (the drill's own, not the one before it)
                during.append(kw.get("drawn", False))
            return real(*a, **kw)
        with patched(winapi, "snapshot", snapshot):
            sv.open("set_color")
            cover = nw._page_cover
            pump(self.app, lambda: cover._after is not None, timeout=0.6)
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNotNone(cover._after)
        self.assertTrue(during)
        self.assertTrue(all(during))

    def test_see_through_new_page_taken_without_a_windows_repaint(self):
        """(v1.2.14, the user: the page flashed, then the list once more, then the drill; their screenshot
        showed the page half painted over the list) a Windows repaint (paint_now) reached the screen as
        it finished, with the drill's canvas lowered for the new page's picture. The page is drawn by Tk
        alone for it (shown only as the alpha changes), the canvas back up and redrawn at once."""
        import winapi
        from _support import patched
        sv, nw = self.see_through(), self.nw
        during = []
        real = winapi.paint_now

        def paint_now(*a, **kw):
            during.append(nw._page_cover is not None)
            return real(*a, **kw)
        with patched(winapi, "paint_now", paint_now):
            sv.open("set_color")
            cover = nw._page_cover
            pump(self.app, lambda: cover._after is not None, timeout=0.6)
            after = cover._after
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNotNone(after)
        self.assertNotIn(True, during)
        from shots import capture
        b = cover._box
        live = capture(nw.win, drawn=True).convert("RGB").crop((b[0], b[1], b[0] + after.width, b[1] + after.height))
        self.assertIsNone(ImageChops.difference(after, live).getbbox())     # (the page as it shows after)

    def test_top_bar_changes_with_the_page_not_before(self):
        """(v1.2.14, the user's screen, grabbed: the list at full strength under the new page's title for
        the drill's first frames, "it shows the settings page, then the page") the top bar's title goes
        over with the page, in step: while the page is under a third in, the bar is still the list's
        more than the page's."""
        from PIL import ImageStat
        sv, nw = self.see_through(), self.nw
        tops = []
        real = nw.win.attributes

        def attributes(*a):
            c = nw._page_cover
            if len(a) >= 2 and a[0] == "-alpha" and c is not None and getattr(c, "_last_full", None) is not None:
                tops.append((getattr(c, "_t", 0.0) if c._after is not None else None,
                             c._last_full.crop((0, 0, c._last_full.width, c._box[1])).copy()))
            return real(*a)
        nw.win.attributes = attributes
        try:
            sv.open("set_color")
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            nw.win.attributes = real
        old_top, new_top = tops[0][1], tops[-1][1]
        self.assertIsNotNone(ImageChops.difference(old_top, new_top).getbbox())   # (the title changed)

        def far(x, y):
            return sum(ImageStat.Stat(ImageChops.difference(x, y)).mean)
        early = [top for t, top in tops if t is not None and t < 0.3]
        self.assertTrue(early)
        for top in early:
            self.assertLess(far(top, old_top), far(top, new_top))

    def test_list_picture_read_from_its_own_drawing(self):
        """(v1.2.14, timed on the user's desktop: the picture at the click took 12-21 ms by PrintWindow,
        ~1 ms copied from the note's own drawing; the same picture, logged on their screen)"""
        import winapi
        from _support import patched
        sv, nw = self.see_through(), self.nw
        calls = []
        real = winapi.snapshot

        def snapshot(*a, **kw):
            calls.append((nw._page_cover is None, kw.get("drawn", False)))
            return real(*a, **kw)
        with patched(winapi, "snapshot", snapshot):
            sv.open("set_color")
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        before = [drawn for no_cover, drawn in calls if no_cover]
        self.assertTrue(before)
        self.assertTrue(all(before))

    def test_pages_made_ahead_while_the_list_shows(self):
        """(v1.2.14, timed on the user's desktop: a page made at its first opening, 23 ms of the 95 before
        the drill's first frame) the list showing and the app quiet, its pages are made, one at a time,
        unseen."""
        sv = self.open_settings()
        pump(self.app, lambda: "set_color" in dict(sv.pages), timeout=4.0)
        self.assertIn("set_color", dict(sv.pages))
        self.assertFalse(dict(sv.pages)["set_color"].winfo_ismapped())
        self.assertIsNone(sv.opened)
        pump(self.app, lambda: all(k in dict(sv.pages) for k in sv.list.rows if sv.has_page(k)), timeout=3.0)
        self.assertEqual([k for k in sv.list.rows if sv.has_page(k) and k not in dict(sv.pages)], [])   # (all soon)

    def test_the_page_comes_in_once_the_old_one_has_gone(self):
        """(2026-12-13, the user's recording: the old page's rows and buttons trailed behind the new one;
        hand-over, the user tried it in the preview and shipped it) the new page never shows over the old:
        the first frame drawn has none of it, it comes in after (from 0 till then, v1.2.14)."""
        from ui_common import DRILL_IN_AT_MS, DRILL_OUT_MS
        self.assertGreaterEqual(DRILL_IN_AT_MS, DRILL_OUT_MS)
        for see in (True, False):
            sv = self.see_through() if see else self.open_settings()
            nw = self.nw
            ts = []
            real = nw.win.attributes if see else None

            def note(*a):
                c = nw._page_cover
                if c is not None and c._after is not None and getattr(c, "_t", None) is not None:
                    ts.append(c._t)
            if see:
                def attributes(*a):
                    if len(a) >= 2 and a[0] == "-alpha":
                        note()
                    return real(*a)
                nw.win.attributes = attributes
            try:
                sv.open("set_color")
                cover = nw._page_cover
                if not see:
                    real_c = cover.attributes

                    def cattr(*a):
                        if len(a) >= 2 and a[0] == "-alpha":
                            note()
                        return real_c(*a)
                    cover.attributes = cattr
                pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
            finally:
                if see:
                    nw.win.attributes = real
            self.assertTrue(ts, see)
            self.assertEqual(ts[0], 0.0, see)
            self.assertGreater(max(ts), 0.0, see)
            sv.close(animated=False)
            self.settle(0.2)
            if see:
                nw.set_transparency(0)
                self.settle()

    def test_same_page_again_comes_in_from_the_first_frame(self):
        """(v1.2.14, the user: other pages in and out quickly were fine, the same page again showed the
        list first; on their screen its first frames had no picture of the page) the page just left is
        only mapped again, its widgets mapped midway through the picture's drawing: they are drawn too,
        and the page's picture is there from the drill's first frame."""
        sv, nw = self.see_through(), self.nw
        for _ in range(2):
            sv.open("set_color")
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
            self.settle(0.05)
            sv.close()
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
            self.settle(0.05)
        frames = []
        real = nw.win.attributes

        def attributes(*a):
            c = nw._page_cover
            if len(a) >= 2 and a[0] == "-alpha" and c is not None and hasattr(c, "_t"):
                frames.append(c._after is not None)
            return real(*a)
        nw.win.attributes = attributes
        try:
            sv.open("set_color")
            pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        finally:
            nw.win.attributes = real
        self.assertTrue(frames)
        self.assertTrue(frames[0])                          # (the first drawn frame has the page's picture)

    def test_see_through_back_mid_drill_never_shows_the_live_note(self):
        """(v1.2.14, the user: going in and out quickly, the list showed once more before the page) a
        drill started while one runs ended it first: the note as it is (the new page already under it)
        was composed for a frame, then the new drill's picture came up. The new drill takes the running
        one's canvas over: every frame composed up to the very end has a drill picture over the note."""
        sv, nw = self.see_through(), self.nw
        seen = []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                c = nw._page_cover
                seen.append(c is not None and bool(c.winfo_exists()) and bool(c.winfo_ismapped()))
            return real(*a)
        nw.win.attributes = attributes
        try:
            sv.open("set_color")
            first = nw._page_cover
            pump(self.app, lambda: self.app.clock.active(first, "drill"), timeout=0.5)
            pump(self.app, timeout=0.08)
            sv.close()                                      # (back, mid-drill)
            self.assertIsNotNone(nw._page_cover)
            pump(self.app, lambda: self.app.clock.active(nw._page_cover, "drill"), timeout=0.5)
            pump(self.app, timeout=0.08)
            sv.open("set_snap")                             # (and in again, mid-drill)
            pump(self.app, lambda: nw._page_cover is None, timeout=2.0)
        finally:
            nw.win.attributes = real
        self.assertGreaterEqual(len(seen), 10)
        self.assertNotIn(False, seen[:-2])                  # (the live note only at the very end)
        self.assertEqual(sv.opened, "set_snap")
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)
        self.assertEqual([w for w in nw.win.winfo_children() if getattr(w, "_kind", None) == "drill"], [])

    def test_back_mid_drill_old_window_goes_after_the_new_shows(self):
        """(Solid note) the running drill's window goes only once the new one is up over the note."""
        sv, nw = self.open_settings(), self.nw
        sv.open("set_color")
        first = nw._page_cover
        pump(self.app, lambda: self.app.clock.active(first, "drill"), timeout=0.5)
        pump(self.app, timeout=0.08)
        at_destroy = []
        first.bind("<Destroy>", lambda e: e.widget is first and at_destroy.append(
            nw._page_cover is not None and nw._page_cover is not first and bool(nw._page_cover.winfo_ismapped())))
        sv.close()
        pump(self.app, lambda: nw._page_cover is None, timeout=2.0)
        self.assertEqual(at_destroy, [True])
        self.assertIsNone(sv.opened)

    def test_row_clicked_during_back_opens_once_back_is_over(self):
        """(v1.2.14, the user: in, out and straight in again showed the list, then the page) a row clicked
        while going back opens its page once back is over: that drill starts from the list as it is."""
        sv, nw = self.see_through(), self.nw
        sv.open("set_color", animated=False)
        self.settle(0.3)
        sv.close()
        cover = nw._page_cover
        pump(self.app, lambda: self.app.clock.active(cover, "drill"), timeout=0.5)
        at_open = []
        real_open = sv.open
        sv.open = lambda key, **kw: (at_open.append(nw._page_cover is None), real_open(key, **kw))
        lst = sv.list
        x0, y0, x1, y1 = lst.cv.bbox(lst.rows["set_font"].bg)
        x = lst.cv.winfo_rootx() + (x0 + x1) // 2
        y = lst.cv.winfo_rooty() + int((y0 + y1) // 2 - lst.cv.canvasy(0))
        for kind in ("ButtonPress-1", "ButtonRelease-1"):
            cover.event_generate(f"<{kind}>", x=x - cover.winfo_rootx(), y=y - cover.winfo_rooty(),
                                 rootx=x, rooty=y, when="tail")
        pump(self.app, timeout=0.02)
        self.assertIsNone(sv.opened)                        # (not yet: back goes on)
        pump(self.app, lambda: sv.opened == "set_font", timeout=1.5)
        self.assertEqual(sv.opened, "set_font")
        self.assertEqual(at_open, [True])                   # (opened with no drill running)

    def test_see_through_back_drills_out_inside(self):
        sv, nw = self.see_through(), self.nw
        sv.open("set_font", animated=False)
        self.settle(0.3)
        sv.close()
        cover = nw._page_cover
        self.assertIs(cover.winfo_toplevel(), nw.win)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        self.assertIsNone(sv.opened)

    def test_see_through_press_during_it_reaches_the_page(self):
        """(v1.2.14, the user's interlock: a press mid-drill ended it at once, the list shown, then the
        next drill: "the same again") the press is held while the drill runs, done as it ends."""
        sv, nw = self.see_through(), self.nw
        sv.open("set_font")
        pump(self.app, lambda: self.app.clock.active(nw._page_cover, "drill"), timeout=0.5)
        cover = nw._page_cover
        target = sv.font_picker.label
        got = []
        target.bind("<ButtonPress-1>", lambda e: got.append(1), add="+")
        x, y = target.winfo_rootx() + 5, target.winfo_rooty() + 5
        cover.event_generate("<ButtonPress-1>", x=x - cover.winfo_rootx(), y=y - cover.winfo_rooty(),
                             rootx=x, rooty=y, when="tail")
        pump(self.app, timeout=0.02)
        self.assertIs(nw._page_cover, cover)                # (the drill goes on ...)
        self.assertEqual(got, [])
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        pump(self.app, timeout=0.05)
        self.assertFalse(cover.winfo_exists())
        self.assertEqual(got, [1])                          # (... the press done as it ends)

    def test_cut_short_brings_the_note_back(self):
        nw = self.nw
        nw.set_transparency(40)
        self.settle()
        sv = self.open_settings()
        sv.open("set_font")
        pump(self.app, timeout=0.05)
        nw._end_page_change()                               # (a drag, a close, a fold mid-drill)
        self.assertIsNone(nw._page_cover)
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), nw.pad.alpha, places=3)

    def test_frames_reach_the_screen_while_the_mouse_moves(self):
        """(The rail's lesson, v1.2.14: frames handed over in an idle callback stood still while the mouse
        moved.) Each frame sets the window's alpha anew, mouse moving or not."""
        import time as _t
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        sets = []
        real = cover.attributes

        def attributes(*a):
            if len(a) >= 2 and a[0] == "-alpha":
                sets.append(a[1])
            return real(*a)
        cover.attributes = attributes
        end = _t.perf_counter() + 0.3
        i = 0
        while _t.perf_counter() < end and nw._page_cover is cover:
            i += 1
            nw.win.event_generate("<Motion>", x=10 + i % 50, y=60, when="tail")
            self.app.root.dooneevent(4 | 16 | 2)            # (window and timer events, no idle)
        self.assertGreaterEqual(len(sets), 8)
        self.assertGreater(len(set(round(v * 255) for v in sets)), 1)    # (a new byte, frame to frame)

    def test_its_window_shows_its_picture(self):
        """(v1.2.14, the user's recording: on a see-through note the note vanished for the drill and the
        page just appeared.) A click-through layered window's picture never reached the screen (and
        photographs black): the drill's window is not click-through."""
        from PIL import ImageStat
        from shots import capture
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        pump(self.app, timeout=0.05)
        shot = capture(cover)
        self.assertIsNotNone(shot)
        self.assertGreater(sum(ImageStat.Stat(shot.convert("RGB")).mean) / 3, 30)    # (its picture, not black)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)

    def test_a_press_during_it_is_held_and_reaches_the_page(self):
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        pump(self.app, lambda: self.app.clock.active(nw._page_cover, "drill"), timeout=0.5)
        cover = nw._page_cover
        target = sv.font_picker.label
        got = []
        target.bind("<ButtonPress-1>", lambda e: got.append(1), add="+")
        x, y = target.winfo_rootx() + 5, target.winfo_rooty() + 5
        cv = cover.winfo_children()[0]
        cv.event_generate("<ButtonPress-1>", x=x - cover.winfo_rootx(), y=y - cover.winfo_rooty(),
                          rootx=x, rooty=y, when="tail")
        pump(self.app, timeout=0.02)
        self.assertIs(nw._page_cover, cover)
        self.assertEqual(got, [])
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)
        pump(self.app, timeout=0.05)
        self.assertFalse(cover.winfo_exists())
        self.assertEqual(got, [1])

    def test_it_covers_the_whole_note(self):
        """(v1.2.14, the user's recording: the rail and top bar vanished for the drill, the note hidden
        under a page-sized picture) its window is the note's size, the rail and top bar in its picture."""
        sv, nw = self.open_settings(), self.nw
        sv.open("set_font")
        cover = nw._page_cover
        pump(self.app, timeout=0.05)
        self.assertEqual((cover.winfo_width(), cover.winfo_height()), (nw.win.winfo_width(), nw.win.winfo_height()))
        self.assertIsNotNone(cover._chrome)
        pump(self.app, lambda: nw._page_cover is None, timeout=1.5)

    def test_motion_off_no_cover(self):
        self.app.set_motion("off")
        sv = self.open_settings()
        sv.open("set_font")
        self.assertIsNone(getattr(self.nw, "_page_cover", None))
        self.assertEqual(sv.opened, "set_font")


if __name__ == "__main__":
    unittest.main()
