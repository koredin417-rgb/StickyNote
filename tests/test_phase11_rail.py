"""Phase 11, the calm rail (2026-11-28). The rail shows while the note has the focus or the pointer,
and fades into the page RAIL_REST_MS after it has neither; its room stays (no re-wrap). "레일
숨기기" in Settings: on for new users, off for people updating."""
import json
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path

from _support import close_app, make_app, patched, pump
from ui_common import RAIL_REST_MS, PopupMenu


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name), rail=True)
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()
        self.rail = self.nw.rail_calm
        self.focus, self.hover = False, True       # (the pointer decides: on the note to start)
        self.rail._focused = lambda: self.focus             # (a hidden desktop has no real pointer)
        self.rail._hovered = lambda: self.hover
        self.rail.check()                                   # (it may have rested already in setup, with the
        pump(self.app, lambda: not self.rail.hidden, timeout=3)     # focus elsewhere: every test starts shown)
        self.settle()

    def tearDown(self):
        PopupMenu.close_current()
        close_app(self.app)
        self.tmp.cleanup()

    def settle(self, t=0.2):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def leave(self):
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail.hidden, timeout=RAIL_REST_MS / 1000 + 3)   # (slower under load)
        self.settle()


class PrefTest(unittest.TestCase):
    def test_new_users_get_it(self):
        tmp = tempfile.TemporaryDirectory()
        app = make_app(Path(tmp.name), rail=True)
        try:
            self.assertTrue(app.prefs.rail_hide)
        finally:
            close_app(app)
            tmp.cleanup()

    def test_people_updating_do_not(self):
        tmp = tempfile.TemporaryDirectory()
        folder = Path(tmp.name)
        (folder / "notes.json").write_text(json.dumps({"version": 3, "notes": [], "pads": [], "prefs": {}}),
                                           encoding="utf-8")
        app = make_app(folder, rail=True)
        try:
            self.assertFalse(app.prefs.rail_hide)
        finally:
            close_app(app)
            tmp.cleanup()


class CalmTest(Case):
    def test_rests_and_gives_its_room_to_the_memo(self):
        nw = self.nw
        width = nw.main.winfo_width()
        self.leave()
        self.assertTrue(self.rail.hidden)
        self.assertFalse(nw.rail.winfo_ismapped())              # out of the layout (the user's call)
        self.assertGreater(nw.main.winfo_width(), width)        # the memo has its room
        pump(self.app, lambda: self.rail._cover is None, timeout=1)
        self.assertIsNone(self.rail._cover)                     # the picture over the swap is gone

    def test_not_at_once(self):
        self.focus = self.hover = False
        self.rail.check()
        self.assertFalse(self.rail.hidden)                      # (a pass of the mouse: no flicker)
        self.assertIsNotNone(self.rail._job)                    # it rests only once RAIL_REST_MS has passed

    def test_the_pointer_brings_it_back(self):
        self.leave()
        self.hover = True
        self.rail.check()
        pump(self.app, lambda: not self.rail.hidden and self.rail._cover is None, timeout=3)   # (v1.2.13: just
        self.settle(0.3)                                        # after a rest it waits a moment, then slides)
        self.assertFalse(self.rail.hidden)
        self.assertTrue(self.nw.rail.winfo_ismapped())
        self.leave()
        self.focus = True                                       # the focus alone keeps it resting (the
        self.rail.check()                                       # user: the pointer decides, 2026-11-28)
        self.settle(0.3)
        self.assertTrue(self.rail.hidden)

    def test_stays_on_pages_and_with_a_menu(self):
        nw = self.nw
        nw.show_list()
        self.settle()
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, timeout=RAIL_REST_MS / 1000 + 0.3)
        self.assertFalse(self.rail.hidden)
        nw.show_home()
        self.settle()
        nw._more_menu()
        self.rail.check()
        pump(self.app, timeout=RAIL_REST_MS / 1000 + 0.3)
        self.assertFalse(self.rail.hidden)

    def test_setting_off_keeps_it(self):
        self.app.set_rail_hide(False)
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, timeout=RAIL_REST_MS / 1000 + 0.3)
        self.assertFalse(self.rail.hidden)

    def test_setting_off_shows_a_hidden_rail(self):
        self.leave()
        self.app.set_rail_hide(False)
        self.settle(0.3)
        self.assertFalse(self.rail.hidden)

    def test_no_pulse_while_hidden(self):
        from ui_common import animating
        nw = self.nw
        nw.body.insert("1.0", "굵게")
        self.leave()
        nw.body.tag_add("sel", "1.0", "1.2")
        nw.toggle_format("b")
        self.assertFalse(animating(nw.btn_bold, "pulse"))
        self.assertTrue(nw.body.tag_ranges("confirm"))

    def test_in_settings(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        sv = nw.settings_view
        self.assertIn("set_rail_hide", sv.list_rows)
        self.assertTrue(sv.rail_switch.on)
        sv.rail_switch.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.settle(0.1)
        self.assertFalse(self.app.prefs.rail_hide)


class ReviewTest(Case):
    """The phase 11 review (2026-11-28)."""

    def test_rests_once_a_notice_goes(self):
        nw = self.nw
        nw.show_notice("잠깐")
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, timeout=RAIL_REST_MS / 1000 + 0.2)
        self.assertFalse(self.rail.hidden)                  # (the notice holds it)
        nw.hide_undo()
        pump(self.app, lambda: self.rail.hidden, timeout=RAIL_REST_MS / 1000 * 2 + 4)
        self.assertTrue(self.rail.hidden)                    # and it rests once the notice has gone

    def test_closing_never_brings_it_back(self):
        nw = self.nw
        self.leave()
        nw._closing = True
        self.hover = True
        self.rail.check()
        pump(self.app, timeout=0.1)
        self.assertTrue(self.rail.hidden)
        nw._closing = False

    def test_own_calendar_counts_as_the_note(self):
        nw = self.nw
        nw.toggle_calendar()
        self.settle(0.5)
        self.assertTrue(self.rail._mine(nw.calendar.top))
        self.assertFalse(self.rail._mine(self.app.root))

    def test_many_notes_rest_apart(self):
        self.focus = self.hover = False
        self.app._rail_swapped = __import__("time").monotonic()     # (another note swapped just now)
        self.rail._rested()                                         # (this one's rest ends this tick)
        self.assertFalse(self.rail.hidden)                          # not in the same tick: a little later
        pump(self.app, lambda: self.rail.hidden, timeout=4)
        self.assertTrue(self.rail.hidden)

    def test_custom_colours_once(self):
        self.app.prefs.custom_colors = ["#123456", "#123456", "#abcdef"]
        colors = self.nw._swatch_colors()
        self.assertEqual(colors.count("#123456"), 1)
        self.assertIn("#ABCDEF", colors)


class FreshTest(unittest.TestCase):
    def test_old_backups_only_is_not_a_new_user(self):
        tmp = tempfile.TemporaryDirectory()
        folder = Path(tmp.name)
        (folder / "backups").mkdir()
        (folder / "backups" / "notes-2026-11-01.json").write_text("{}", encoding="utf-8")
        app = make_app(folder, rail=True)
        try:
            self.assertFalse(app.prefs.rail_hide)
        finally:
            close_app(app)
            tmp.cleanup()


class Review2Test(Case):
    """The second phase 11 review (the swap version, 2026-11-28)."""

    def test_buttons_wait_a_moment_after_coming_back(self):
        nw = self.nw
        self.leave()
        self.hover = True
        self.rail.check()
        pump(self.app, lambda: not self.rail.hidden, timeout=1)
        before = len(self.app.windows)
        nw.btn_window._command()                 # a click that was meant for the text (right as it came)
        self.settle(0.05)
        self.assertEqual(len(self.app.windows), before)
        pump(self.app, lambda: self.rail.armed(), timeout=3)
        self.assertTrue(self.rail.armed())

    def _watch_slide(self, transparency, back=False):
        """The rail rests (``back``: then comes back) on a note ``transparency`` % see-through: the
        note's alpha at every moment its slide shows, and where the slide's picture is drawn."""
        import time
        from ui_common import _alpha
        nw = self.nw
        nw.pad.transparency = transparency
        nw.apply_look()
        self.settle()
        if back:
            self.leave()
            self.settle(0.5)
        self.focus, self.hover = False, back
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is not None, timeout=5)
        cover = self.rail._cover
        if cover is None:
            self.skipTest("no picture here (no shot of the note)")
        seen, where = [], cover.winfo_toplevel()
        end = time.perf_counter() + 3
        while self.rail._cover is not None and time.perf_counter() < end:
            seen.append(_alpha(nw.win))
            self.app.root.update()
            time.sleep(0.004)
        self.settle()
        return seen, where

    def test_see_through_note_slides_in_its_own_window(self):
        """v1.2.13 (the user: the slide showed a 10 % note 0 % see-through, a highlight; a window of its
        own at the note's alpha, the note hidden under it, showed both at the hand-off, the text twice):
        the slide is drawn in the note's own window; the note keeps its own alpha the whole time, going
        and coming back, slightly and clearly see-through."""
        for transparency in (10, 40):
            for back in (False, True):
                seen, where = self._watch_slide(transparency, back)
                self.assertIs(where, self.nw.win, (transparency, back))         # (no window of its own)
                self.assertTrue(seen, (transparency, back))
                for na in seen:
                    self.assertLessEqual(abs(na - self.nw.pad.alpha), 2.5 / 255, (transparency, back))   # (its nudge)
                self.assertEqual(self.rail.hidden, not back)
                if not back:
                    self.hover = True
                    self.rail.check()
                    pump(self.app, lambda: not self.rail.hidden, timeout=5)
                    self.settle(0.6)

    def test_see_through_slide_frames_reach_the_screen(self):
        """v1.2.13 (the user's recording: on a see-through note one frame of the slide showed, then its
        end): Windows composes a layered window anew only when its alpha is set, so after each frame
        the note's alpha is set again (a hair apart), and exactly its own once the slide is over."""
        from _support import Spy, patched
        nw = self.nw
        nw.pad.transparency = 20
        nw.apply_look()
        self.settle()
        sets = []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) == 2 and a[0] == "-alpha" and self.rail._cover is not None:
                sets.append(a[1])
            return real(*a)
        with patched(nw.win, "attributes", attributes):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: self.rail._cover is not None, timeout=5)
            if self.rail._cover is None:
                self.skipTest("no picture here (no shot of the note)")
            pump(self.app, lambda: self.rail._cover is None, timeout=5)
        self.assertGreaterEqual(len(sets), 5, sets)                     # set again frame after frame
        as_bytes = {round(float(v) * 255) for v in sets}               # (Windows keeps a byte: a set must
        self.assertGreater(len(as_bytes), 1, sets)                     # change it, or nothing is composed)
        self.assertTrue(all(abs(v - nw.pad.alpha) <= 2.5 / 255 for v in sets), sets)
        self.assertAlmostEqual(float(real("-alpha")), nw.pad.alpha, places=3)   # exactly its own after

    def test_back_right_after_resting_slides_a_moment_later(self):
        """v1.2.13 (the user's recording at 18 s, the rail log: 'back' 0.02-0.23 s after a rest swapped at
        once): the pointer back just after the rest slide ended, the rail waits out RAIL_FRESH_S, then
        slides back; it never pops in."""
        import rail_calm
        nw = self.nw
        nw.pad.transparency = 15
        nw.apply_look()
        self.settle()
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is not None, timeout=5)
        if self.rail._cover is None:
            self.skipTest("no picture here (no shot of the note)")
        pump(self.app, lambda: self.rail._cover is None, timeout=5)  # (the rest slide over, laid out just now)
        self.assertTrue(self.rail.hidden)
        self.hover = True
        self.rail.check()                                       # (back at once after it)
        self.assertTrue(self.rail.hidden)                       # not popped in ...
        pump(self.app, lambda: self.rail._cover is not None, timeout=rail_calm.RAIL_FRESH_S + 1)
        self.assertIsNotNone(self.rail._cover)                  # ... it slides, a moment later
        pump(self.app, lambda: self.rail._cover is None, timeout=5)
        self.assertFalse(self.rail.hidden)

    def test_a_slide_ending_paints_and_composes_the_note_anew(self):
        """v1.2.13 (the user: the date twice): with the slide's canvas gone, Windows kept old pixels of
        a see-through note, and the next slide's picture had them. Ending a slide marks the whole note
        to be painted, sets its alpha again (a hair off, then its own) once laid out, and counts as a
        fresh layout (the next picture waits for that paint)."""
        import time
        import winapi
        from _support import Spy, patched
        nw = self.nw
        nw.pad.transparency = 20
        nw.apply_look()
        self.settle()
        painted, sets = Spy(), []
        real = nw.win.attributes

        def attributes(*a):
            if len(a) == 2 and a[0] == "-alpha" and self.rail._cover is None:
                sets.append(round(float(a[1]), 4))
            return real(*a)
        with patched(winapi, "paint_now", painted), patched(nw.win, "attributes", attributes):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: self.rail._cover is not None, timeout=5)
            if self.rail._cover is None:
                self.skipTest("no picture here (no shot of the note)")
            pump(self.app, lambda: self.rail._cover is None, timeout=5)
            ended = time.monotonic()
            pump(self.app, timeout=0.2)
        self.assertTrue(any(c[0] and c[0][0] is nw.win for c in painted.calls))   # (painted at once: its own end)
        a = round(nw.pad.alpha, 4)
        import rail_calm
        own = round(nw.pad.alpha * 255)
        self.assertIn(own - rail_calm.RAIL_NUDGE, [round(v * 255) for v in sets])     # (another byte: shown anew)
        self.assertEqual(sets[-1], a)
        self.assertLessEqual(abs(self.rail.laid_at - ended), 0.1)

    def test_each_slide_frame_is_handed_to_windows(self):
        """v1.2.13 (the user's recording at 12-14 s: a solid note's slide reached the screen every ~70 ms,
        once with parts of an old frame): after each frame Tk draws, GdiFlush hands it over."""
        import winapi
        from _support import Spy, patched
        flushed = Spy()
        steps = []
        with patched(winapi, "flush_drawing", flushed):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: self.rail._cover is not None, timeout=5)
            cover = self.rail._cover
            if cover is None:
                self.skipTest("no picture here (no shot of the note)")
            pump(self.app, lambda: self.rail._cover is None, timeout=5)
            steps = cover.frames if isinstance(getattr(cover, "frames", None), int) else 0
        self.assertGreaterEqual(len(flushed.calls), 5)
        self.assertGreaterEqual(len(flushed.calls), steps - 2, (len(flushed.calls), steps))

    def test_the_first_frame_is_made_once(self):
        """v1.2.26 (review): the slide drew its first frame itself, then the clock drew it again at once
        (two full-note pictures, two pastes and two paints before the slide moved): only the clock's."""
        import rail_calm
        from _support import patched
        seen = []
        real = rail_calm.animate

        def animate(cv, key, *a, **k):
            if key == "slide":
                seen.append(self.rail._cover.frames if self.rail._cover is not None else None)
            return real(cv, key, *a, **k)
        with patched(rail_calm, "animate", animate):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: seen, timeout=5)
        if not seen:
            self.skipTest("no picture here (no shot of the note)")
        self.assertEqual(seen[0], 0)                    # (no frame drawn before the clock's first)
        pump(self.app, lambda: self.rail._cover is None, timeout=5)

    def test_each_frame_nudges_the_alpha_under_and_back(self):
        """Each frame of a slide has Windows show a see-through note anew by setting its alpha a whole
        byte off and back. Two bytes UNDER: v1.2.14 tried a byte over, and on the user's screen the rail's
        going never showed (their recordings: the rail there, then all but gone, frame to frame)."""
        import rail_calm
        nw = self.nw
        nw.set_transparency(40)
        pump(self.app, timeout=0.2)
        own = round(nw.pad.alpha * 255)
        seen = []
        for _ in range(6):
            self.rail._recompose()
            seen.append(round(float(nw.win.attributes("-alpha")) * 255))
        self.assertEqual(set(seen), {own, own - rail_calm.RAIL_NUDGE}, seen)
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])), seen)   # (a new value every frame)

    def test_a_slide_end_always_shows_at_once(self):
        """v1.2.14 (the user: "as if the note refreshes" as the slide back ends): Windows shows a see-through
        note anew only when its alpha changes. The end set its own alpha; when the last frame had left it
        there (every other frame does), nothing changed and an old frame stayed up till the late repaint,
        40 ms on. The end now always changes it (bytes under, then its own), whatever the last frame."""
        import rail_calm
        nw, rc = self.nw, self.rail
        nw.set_transparency(40)
        pump(self.app, timeout=0.2)
        own = round(nw.pad.alpha * 255)
        for parity in (False, True):
            self.focus = self.hover = False
            rc.check()
            pump(self.app, lambda: rc._cover is not None or rc.hidden, timeout=5)
            cover = rc._cover
            if cover is None:
                self.skipTest("no picture here (no shot of the note)")
            sets, inside = [], [False]
            real_attr, real_end = nw.win.attributes, rc._end_cover

            def attributes(*a):
                if len(a) >= 2 and a[0] == "-alpha" and inside[0]:
                    sets.append(round(float(a[1]) * 255))
                return real_attr(*a)

            def end(*a, **k):
                rc._nudge = parity                  # (the last frame left it over, or at its own)
                inside[0] = True
                try:
                    return real_end(*a, **k)
                finally:
                    inside[0] = False
            nw.win.attributes, rc._end_cover = attributes, end
            try:
                pump(self.app, lambda: rc._cover is None, timeout=5)
            finally:
                nw.win.attributes, rc._end_cover = real_attr, real_end
            self.assertGreaterEqual(len(sets), 2, (parity, sets))
            self.assertEqual(sets[-2:], [own - rail_calm.RAIL_NUDGE, own], (parity, sets))
            self.hover = True
            rc.check()
            pump(self.app, lambda: not rc.hidden and rc._cover is None, timeout=5)
            self.settle(0.4)

    def test_frames_reach_the_screen_while_the_mouse_moves(self):
        """v1.2.14 (the user: coming back mid-fade, the slide stopped and the rail was just there, then a
        blink): each frame reached the screen in an idle callback, and a moving mouse (events all the time)
        kept idle callbacks waiting till it rested. Each frame is drawn and handed over in its own tick."""
        import time as _t
        import winapi
        from _support import Spy, patched
        nw, rc = self.nw, self.rail
        self.focus = self.hover = False
        rc.check()
        pump(self.app, lambda: rc._cover is not None or rc.hidden, timeout=5)
        cover = rc._cover
        if cover is None:
            self.skipTest("no picture here (no shot of the note)")
        flushed = Spy()
        with patched(winapi, "flush_drawing", flushed):
            frames0 = cover.frames
            end = _t.perf_counter() + 0.25
            i = 0
            while _t.perf_counter() < end and rc._cover is cover:      # (the mouse moving all along)
                i += 1
                nw.win.event_generate("<Motion>", x=10 + i % 50, y=40, when="tail")
                self.app.root.dooneevent(4 | 16 | 2)            # (window and timer events, no idle: as Tk
                                                                # does while events keep coming)
            frames = cover.frames - frames0
        self.assertGreaterEqual(frames, 5)
        self.assertGreaterEqual(len(flushed.calls), frames - 1, (len(flushed.calls), frames))

    def test_the_pointer_back_turns_it_while_the_mouse_moves(self):
        """v1.2.14: the pointer's coming back was looked at in an idle callback too: with the mouse moving
        over the note, the rail went on going till the mouse rested."""
        import time as _t
        nw, rc = self.nw, self.rail
        self.focus = self.hover = False
        rc.check()
        pump(self.app, lambda: rc._cover is not None or rc.hidden, timeout=5)
        cover = rc._cover
        if cover is None:
            self.skipTest("no picture here (no shot of the note)")
        pump(self.app, timeout=0.08)
        self.hover = True
        nw.win.event_generate("<Enter>", x=20, y=40, when="tail")
        end = _t.perf_counter() + 0.2
        i = 0
        while _t.perf_counter() < end:                  # (the mouse moving all along: no idle)
            i += 1
            nw.win.event_generate("<Motion>", x=20 + i % 50, y=40, when="tail")
            self.app.root.dooneevent(4 | 16 | 2)
        self.assertFalse(rc.hidden)                     # (turned back while the mouse still moved)

    def test_the_pointer_back_while_a_rest_starts_never_runs_two_slides(self):
        """v1.2.14 (the user's screenshot: two rails side by side; then the app died, RecursionError): putting
        up a rest's picture handles waiting window events; the pointer back ran a whole slide back in there,
        and then the rest's slide ran over it, with a picture of the rail still in: two slides, two rails.
        Nested again and again, the stack ran out. A swap is never started inside another."""
        nw, rc = self.nw, self.rail
        alive, most = [], [0]
        real = rc._cover_window

        def cover_window(shot):
            top = real(shot)
            if top is not None:
                alive.append(top)
                most[0] = max(most[0], sum(1 for t in alive if t.winfo_exists()))
                if len(alive) == 1:             # (the rest's: the pointer back, as paint_now handles it)
                    self.hover = True
                    rc.check()
                    most[0] = max(most[0], sum(1 for t in alive if t.winfo_exists()))
            return top
        rc._cover_window = cover_window
        self.focus = self.hover = False
        rc.check()
        pump(self.app, lambda: rc._cover is not None or rc.hidden, timeout=5)
        if not alive:
            self.skipTest("no picture here (no shot of the note)")
        pump(self.app, lambda: rc._cover is None and not rc.hidden, timeout=3)
        pump(self.app, timeout=0.3)
        self.assertEqual(most[0], 1)                    # (never two slides at once)
        self.assertFalse(rc.hidden)
        self.assertTrue(nw.rail.winfo_ismapped())

    def test_the_late_repaint_paints_for_real(self):
        """v1.2.13 (the user's screenshot: the date twice, over the rail come back, on a see-through note):
        a mark to repaint left the old pixels; once laid out the note is painted at once (its child
        windows too), handed over, and composed anew."""
        import winapi
        from _support import Spy, patched
        nw = self.nw
        nw.pad.transparency = 20
        nw.apply_look()
        self.app.set_motion("off")                  # (the swap at once: its late repaint follows)
        self.settle()
        painted, flushed = Spy(), Spy()
        with patched(winapi, "paint_now", painted), patched(winapi, "flush_drawing", flushed):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: self.rail.hidden, timeout=5)
            pump(self.app, timeout=0.2)
        self.assertTrue(any(c[0] and c[0][0] is nw.win for c in painted.calls), painted.calls)
        self.assertTrue(flushed.calls)

    def test_the_slide_ends_on_the_new_line_breaks(self):
        """v1.2.13 (the user's recording at 12-14 s: long text snapped to its new line breaks as the slide
        ended): a picture of the text at the next swap's width is made ahead (a cloaked copy), and the
        slide blends into it; its last frame is the live note, going and coming back."""
        from PIL import ImageChops, ImageStat, ImageTk
        from shots import capture
        nw = self.nw
        nw.body.insert("1.0", "sdsd` " + "word " * 30 + chr(10) + "A second line with more words that wrap across.")
        nw.pad.transparency = 0
        nw.apply_look()
        self.settle()
        pasted = []
        real = ImageTk.PhotoImage.paste

        def paste(photo, im, *a, **k):
            pasted.append(im.copy())
            return real(photo, im, *a, **k)
        for hover in (False, True):
            pump(self.app, lambda: getattr(self.rail, "_wrap_pics", None) is not None
                 and self.rail._wrap_pics[0] == self.rail._wrap_target()[0], timeout=3)
            pasted.clear()
            with patched(ImageTk.PhotoImage, "paste", paste):
                self.focus, self.hover = False, hover
                self.rail.check()
                pump(self.app, lambda: self.rail._cover is not None, timeout=5)
                if self.rail._cover is None:
                    self.skipTest("no picture here (no shot of the note)")
                pump(self.app, lambda: self.rail._cover is None, timeout=5)
            self.settle(0.4)
            live = capture(nw.win)
            last = pasted[-1]
            self.assertEqual(last.size, live.size)
            diff = ImageStat.Stat(ImageChops.difference(last.convert("L"), live.convert("L"))).mean[0]
            self.assertLess(diff, 0.5, (hover, diff))

    def test_warming_never_holds_the_app_long(self):
        """v1.2.16 (traced: the picture of the text at the other width, made ahead, laid out 19 copies of
        the text in one go, 94-122 ms in which a click waited): one copy at a time, each in a quiet
        moment of its own, and the result is the same pictures.
        v1.2.18: the best of 3 warm-ups. A piece is ~5 ms alone, but on 4 hidden desktops at once any
        piece, at random, took up to 32 ms of the clock (measured: the machine's, not the rail's); all 19
        copies in one piece again would fail every one of the 3."""
        import time as _t
        nw = self.nw
        nw.body.insert("1.0", chr(10).join("line %d: " % i + "word " * 12 for i in range(40)))
        self.settle()
        clock = self.app.clock              # (each of its own pieces timed: other idle work, and a busy
        real_quiet = clock.quiet            # machine between them, are not the rail's; v1.2.17)

        def warm():
            pieces = []
            self.rail._wrap_pics = None

            def timed(fn):
                def run():
                    a = _t.perf_counter()
                    try:
                        return fn()
                    finally:
                        pieces.append(_t.perf_counter() - a)
                return run

            def quiet(fn):
                return real_quiet(timed(fn) if "_warm_wrap" in getattr(fn, "__qualname__", "") else fn)
            clock.quiet = quiet
            try:
                t0 = _t.perf_counter()
                self.rail._warm_wrap()
                pieces.append(_t.perf_counter() - t0)
                end = _t.perf_counter() + 4
                while _t.perf_counter() < end and getattr(self.rail, "_wrap_pics", None) is None:
                    self.app.root.dooneevent(2)
            finally:
                clock.quiet = real_quiet
            self.assertIsNotNone(self.rail._wrap_pics)
            self.assertGreater(len(pieces), 5)              # (in pieces)
            return pieces

        runs = []
        for _ in range(3):
            runs.append(warm())
            if max(runs[-1]) * 1000 < 30:
                break
        best = min(runs, key=max)
        self.assertLess(max(best) * 1000, 30, [[round(x * 1000, 1) for x in r] for r in runs])
        key, pics = self.rail._wrap_pics
        self.assertGreaterEqual(len(pics), 2)               # (where the text changes, and the last width: v1.2.34)

    def test_warming_stays_inside_the_note(self):
        """v1.2.26 (the user's recording, 8-10 s: a long faint band under the note, twice, ~0.25 s): the
        unseen copy of the text was one window of all 19 copies stacked, the note's width by 19 of its
        heights, reaching far below it (1/255 of the note's colour showed there, and it took the clicks).
        The copy stays inside the note's own box, under it, and the pictures are as before."""
        nw = self.nw
        nw.body.insert("1.0", chr(10).join("line %d: " % i + "word " * 12 for i in range(40)))
        self.settle()
        self.rail._wrap_pics = None
        win = nw.win
        box = (win.winfo_rootx(), win.winfo_rooty(),
               win.winfo_rootx() + win.winfo_width(), win.winfo_rooty() + win.winfo_height())
        seen = []
        self.rail._warm_wrap()
        end = time.perf_counter() + 4
        while time.perf_counter() < end and getattr(self.rail, "_wrap_pics", None) is None:
            top = getattr(self.rail, "_wrap_top", None)
            if top is not None:
                try:
                    if top.winfo_ismapped():
                        x, y = top.winfo_rootx(), top.winfo_rooty()
                        seen.append((x, y, x + top.winfo_width(), y + top.winfo_height()))
                except tk.TclError:
                    pass
            self.app.root.dooneevent(2)
        self.assertIsNotNone(self.rail._wrap_pics)
        self.assertTrue(seen)
        for r in seen:
            self.assertTrue(box[0] <= r[0] and box[1] <= r[1] and r[2] <= box[2] and r[3] <= box[3], (r, box))
        key, pics = self.rail._wrap_pics
        h = nw.body.winfo_height()
        self.assertGreaterEqual(len(pics), 2)               # (where the text changes, and the last width: v1.2.34)
        for width, pic in pics:                             # (each the text at its width, the body's height)
            self.assertEqual(pic.size, (width, h))
        self.assertEqual(pics[-1][0], self.rail._wrap_target()[1])

    def kept_pictures(self, text):
        nw = self.nw
        nw.body.delete("1.0", "end")
        nw.body.insert("1.0", text)
        self.settle()
        self.rail._wrap_pics = None
        self.rail._warm_wrap()
        end = time.perf_counter() + 6
        while time.perf_counter() < end and getattr(self.rail, "_wrap_pics", None) is None:
            self.app.root.dooneevent(2)
        self.assertIsNotNone(self.rail._wrap_pics)
        return self.rail._wrap_pics[1]

    def test_only_the_widths_where_the_text_changes_are_kept(self):
        """v1.2.34 (the whole-program analysis, part B): the text's picture at 19 widths was kept for the
        next slide, 7 MB a note, though a short memo looks the same at all of them; the slide uses only
        those where a word moves to another line. Only those are kept (and the last width's)."""
        from PIL import Image, ImageChops
        pics = self.kept_pictures("장보기: 우유, 달걀, 빵")
        self.assertLessEqual(len(pics), 2, [w for w, _p in pics])      # (the first width and the last)
        self.assertEqual(pics[-1][0], self.rail._wrap_target()[1])
        pics = self.kept_pictures(chr(10).join("line %d: " % i + "word " * 12 for i in range(40)))
        self.assertGreaterEqual(len(pics), 2)
        self.assertLess(len(pics), 19)
        W, H = max(p.width for _w, p in pics), pics[0][1].height
        bg = tuple(c // 257 for c in self.nw.win.winfo_rgb(self.nw.body.cget("bg")))
        frames = []
        for _w, p in pics:
            f = Image.new("RGB", (W, H), bg)
            f.paste(p, (0, 0))
            frames.append(f)
        for a, b in zip(frames[:-2], frames[1:-1]):         # (each kept one differs from the one before; the
            self.assertIsNotNone(ImageChops.difference(a, b).getbbox())     # last may be the same, its width the end)

    def test_a_wrong_text_picture_is_never_blended(self):
        """v1.2.13 (the user's screenshot: a second rail beside the first): a picture made ahead that is
        not of the text (here: the whole note, its rail at the left) is turned down."""
        from shots import capture
        nw = self.nw
        nw.body.insert("1.0", "sdsd` " + "word " * 30)
        self.settle()
        shot = capture(nw.win)
        if shot is None:
            self.skipTest("no picture here")
        wx, wy = nw.win.winfo_rootx(), nw.win.winfo_rooty()
        bx, by = nw.body.winfo_rootx() - wx, nw.body.winfo_rooty() - wy
        body = shot.crop((bx, by, shot.width, shot.height))
        self.assertTrue(self.rail._wrap_pic_matches(body, shot, bx, by))       # (the text itself: taken)
        self.assertFalse(self.rail._wrap_pic_matches(shot, shot, bx, by))      # (the whole note: turned down)

    def test_a_hopping_word_fades_across(self):
        """v1.2.13 (the user's pick: live re-flow, words fading across): between two hops the text is exactly
        one picture; at a hop it is the two blended, half and half where the word stops fitting."""
        from PIL import Image
        import rail_calm
        a, b = Image.new("RGB", (8, 8), (0, 0, 0)), Image.new("RGB", (8, 8), (200, 200, 200))
        half = self.app.px(rail_calm.RAIL_HOP_PX) / 2
        reflow = (100, [(100, a), (120, b)], 140)               # (the word hops at width 120)
        at = lambda w: self.rail._reflowed(reflow, (w - 100) / 40).getpixel((0, 0))[0]
        self.assertEqual(at(100), 0)                            # its old lines
        self.assertEqual(at(139.9), 200)                        # its new ones
        self.assertAlmostEqual(at(120), 100, delta=2)           # half and half at the hop
        self.assertEqual(at(120 - half - 1), 0)                 # (before the fade: exactly the old)
        self.assertEqual(at(120 + half + 1), 200)               # (after it: exactly the new)
        self.assertTrue(0 < at(120 - half / 2) < 100 < at(120 + half / 2) < 200)   # fading across

    def test_solid_note_slides(self):
        seen, where = self._watch_slide(0)
        self.assertIs(where, self.nw.win)
        self.assertTrue(all(abs(na - 1.0) < 0.01 for na in seen))

    def test_see_through_swap_paints_the_whole_note(self):
        """v1.2.10, the user: de-railing a see-through note left the day twice in its date row (Windows
        kept the row's old pixels as it moved by the rail's width; Tk redrew only what it changed).
        (v1.2.13: a see-through note slides now; the swap at once is Animations off's, and typing's.)"""
        import winapi
        from _support import Spy, patched
        nw = self.nw
        nw.pad.transparency = 30
        nw.apply_look()
        self.app.set_motion("off")
        self.settle()
        painted = Spy()
        with patched(winapi, "invalidate", painted):
            self.focus = self.hover = False
            self.rail.check()
            pump(self.app, lambda: self.rail.hidden, timeout=5)
            self.assertTrue(any(c[0] and c[0][0] is nw.win for c in painted.calls), painted.calls)
            painted.calls.clear()
            self.hover = True
            self.rail.check()                       # (back: painted whole again)
            pump(self.app, lambda: not self.rail.hidden, timeout=5)
            self.assertTrue(any(c[0] and c[0][0] is nw.win for c in painted.calls), painted.calls)

    def test_a_resize_started_mid_slide_ends(self):
        """v1.2.10, the user: a resize grabbed while the rail slid froze the app. Its press ended the
        slide, whose repaint handled the queued release there, inside the press: the resize ended
        before it had started, and the app thought it still ran (moving: a busy loop)."""
        from types import SimpleNamespace
        nw = self.nw
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is not None or self.rail.hidden, timeout=5)
        g = nw.grip
        x, y = g.winfo_rootx() + 4, g.winfo_rooty() + 4
        nw.grip.event_generate("<ButtonRelease-1>", x=4, y=4, rootx=x + 20, rooty=y + 10, when="tail")
        nw._resize_start(SimpleNamespace(x_root=x, y_root=y, state=0))      # (the release already queued)
        pump(self.app, timeout=0.5)
        self.assertFalse(self.app.moving)
        self.assertIsNone(nw._cover)                    # (not left as its picture)
        ticks = []
        orig = self.app.shots._warm
        self.app.shots._warm = lambda: (ticks.append(1), orig())
        pump(self.app, timeout=0.5)
        self.assertLess(len(ticks), 5)                  # (no busy loop)

    def test_a_resize_grabbed_on_the_sliding_picture_follows_and_ends(self):
        """v1.2.10, the user: grabbing the corner while the rail slid, the note stuck mid frame. The press
        landed on the slide's picture, which went at once, and the drag's moves and release (Windows
        sends them to the window pressed) went nowhere. The picture now carries them to the grip."""
        nw = self.nw
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is not None or self.rail.hidden, timeout=5)
        cover = self.rail._cover
        if cover is None:
            self.skipTest("no picture here (no shot of the note)")
        w0 = nw.pad.width
        g = nw.grip
        gx, gy = g.winfo_rootx() + 4, g.winfo_rooty() + 4
        cv = cover.cv
        cx, cy = gx - cover.winfo_rootx(), gy - cover.winfo_rooty()
        cv.event_generate("<ButtonPress-1>", x=cx, y=cy, rootx=gx, rooty=gy, when="now")
        self.assertTrue(self.app.moving)                # (the resize began, from the picture's press)
        for i in range(1, 6):                           # (far out of the note: the picture carries it)
            cv.event_generate("<B1-Motion>", x=cx + 30 * i, y=cy + 10 * i, rootx=gx + 30 * i, rooty=gy + 10 * i,
                              state=0x100, when="now")
            pump(self.app, timeout=0.03)
        cv.event_generate("<ButtonRelease-1>", x=cx + 150, y=cy + 50, rootx=gx + 150, rooty=gy + 50,
                          state=0x100, when="now")
        pump(self.app, timeout=0.6)
        self.assertFalse(self.app.moving)
        self.assertIsNone(nw._cover)
        self.assertFalse(cover.winfo_exists())
        self.assertGreater(nw.pad.width, w0 + 100)

    def resting_cover(self):
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is not None or self.rail.hidden, timeout=5)
        cover = self.rail._cover
        if cover is None:
            self.skipTest("no picture here (no shot of the note)")
        pump(self.app, timeout=0.1)                     # (mid-fade)
        later = []
        real = self.rail._cover_window
        self.rail._cover_window = lambda shot: (later.append(1), real(shot))[1]
        return cover, later

    def test_a_click_mid_rest_keeps_the_rail(self):
        """v1.2.14 (the user: a blink coming back as the rail faded, "it cuts the fade and forces the rail
        back"): a click on the note while the rail went ended the slide with the rail out of the layout,
        then slid it back in 0.3 s later: gone, then back. The rest is given up: the rail stays."""
        nw = self.nw
        cover, later = self.resting_cover()
        self.focus = self.hover = True                  # (the pointer back, the click takes the keys)
        b = nw.body
        bx, by = b.winfo_rootx() + 20, b.winfo_rooty() + 10
        cv = cover.cv
        cx, cy = bx - cover.winfo_rootx(), by - cover.winfo_rooty()
        cv.event_generate("<ButtonPress-1>", x=cx, y=cy, rootx=bx, rooty=by, when="now")
        cv.event_generate("<ButtonRelease-1>", x=cx, y=cy, rootx=bx, rooty=by, state=0x100, when="now")
        pump(self.app, timeout=0.8)
        self.assertFalse(self.rail.hidden)
        self.assertTrue(nw.rail.winfo_ismapped())
        self.assertEqual(later, [])                     # (no slide back in: it never went)
        self.assertIsNone(self.rail._cover)

    def test_a_key_mid_rest_keeps_the_rail(self):
        nw = self.nw
        cover, later = self.resting_cover()
        self.focus = True                               # (keys: the note is in use)
        nw.body.focus_force()
        nw.body.event_generate("<KeyPress>", keysym="a", when="tail")
        pump(self.app, timeout=0.8)
        self.assertFalse(self.rail.hidden)
        self.assertTrue(nw.rail.winfo_ismapped())
        self.assertEqual(later, [])
        self.assertIsNone(self.rail._cover)

    def test_pointer_back_mid_rest_after_a_layout_keeps_the_rail(self):
        """v1.2.14: a layout pass while the rail went (a resize, the text changing) laid the note out as
        resting already, under the picture; the pointer back, the slide ran back and ended with the rail
        missing from the note it showed coming back."""
        nw = self.nw
        cover, later = self.resting_cover()
        nw._sized(nw.win.winfo_width(), nw.win.winfo_height())     # (a layout pass mid-slide)
        self.hover = True
        self.rail.check()
        pump(self.app, lambda: self.rail._cover is None, timeout=2)
        pump(self.app, timeout=0.3)
        self.assertFalse(self.rail.hidden)
        self.assertTrue(nw.rail.winfo_ismapped())
        self.assertEqual(later, [])

    def test_back_right_after_resting_takes_no_stale_picture(self):
        """v1.2.10, the user's recording: the pointer back just after the rail went, it slid in with a
        second rail beside it (its picture was of the note not painted again yet). Within RAIL_FRESH_S
        of the last swap it takes no picture: v1.2.10 swapped at once (it popped in, the user, v1.2.13);
        now it waits till then, and slides with a picture taken after."""
        import time as _t
        import rail_calm
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail.hidden and self.rail._cover is None, timeout=5)
        laid = self.rail.laid_at = _t.monotonic()       # (laid out just now)
        shots = []
        real = self.rail._shot
        self.rail._shot = lambda: (shots.append(_t.monotonic()), real())[1]
        self.hover = True
        self.rail.show()
        self.assertIsNone(self.rail._cover)
        self.assertTrue(self.rail.hidden)                       # (not popped in)
        pump(self.app, lambda: not self.rail.hidden and self.rail._cover is None, timeout=3)
        self.assertFalse(self.rail.hidden)
        self.assertTrue(shots and all(t - laid >= rail_calm.RAIL_FRESH_S - 0.01 for t in shots), (shots, laid))

    def test_pictures_wait_while_moving_without_spinning(self):
        app, ticks = self.app, []
        orig = app.shots._warm
        app.shots._warm = lambda: (ticks.append(1), orig())
        app.moving = True
        try:
            app.shots._stale.add(self.nw.pad.id)
            app.shots._warm()
            pump(app, timeout=0.7)
            self.assertLess(len(ticks), 5, len(ticks))  # (it was hundreds: the clock's idle at once)
        finally:
            app.moving = False

    def test_a_swap_mid_fade_keeps_its_picture(self):
        self.focus = self.hover = False
        self.rail.check()
        pump(self.app, lambda: self.rail.hidden, timeout=5)
        first = self.rail._cover
        if first is None:
            self.skipTest("no picture here (no shot of the note)")
        self.rail.show()
        self.assertIs(self.rail._cover, first)

    def test_a_page_brings_the_rail_back_first(self):
        nw = self.nw
        self.leave()
        nw.show_list()
        self.settle()
        self.assertFalse(self.rail.hidden)
        self.assertTrue(nw.rail.winfo_ismapped())

class GripNotInTheMovingTextTest(unittest.TestCase):
    """The user: the grip showed while the rail faded. The text that slides has no grip in it."""

    def test_grip_spot_is_the_page(self):
        from PIL import Image
        from rail_calm import CalmRail
        before = Image.new("RGB", (120, 90), "#202020")
        grip = (100, 70, 112, 82)
        img = CalmRail._moving_text(before, (30, 20, 118, 88), grip, "#FFEEAA")
        self.assertEqual(img.size, (88, 68))
        self.assertEqual(img.getpixel((75, 55)), (0xFF, 0xEE, 0xAA))     # the grip's spot
        self.assertEqual(img.getpixel((10, 10)), (0x20, 0x20, 0x20))     # the text as it was
        self.assertEqual(CalmRail._moving_text(before, (30, 20, 118, 88), None, "#FFEEAA").getpixel((75, 55)),
                         (0x20, 0x20, 0x20))



if __name__ == "__main__":
    unittest.main()
