"""2026-12-07, the user's pick C1 (the transparency under the memo colour palette was "very boring"):
a thin track tinted like glass, this note's paper solid at 0 % fading into a checkerboard at 90 %; a
hollow white knob; the number as quiet text, no pill, no tick dots; "Apply to all notes" an on/off
switch, as in Settings. And every on/off switch slides from one side to the other ("a smoother
animation to on/off"), its colours going over with it; one clicked again mid-way turns back from where
it is; with Animations off it jumps."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from texts import tr
from ui_common import PopupMenu, Switch, ToggleRow, glass_track_image, ring_knob_image, switch_photo


def rgb_at(photo, x, y):
    """A pixel of a picture shown in Tk, as Tk holds it."""
    return tuple(int(v) for v in photo._PhotoImage__photo.get(x, y))


def near(a, b, tol=6):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        self.app.set_motion("full")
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

    def palette(self):
        menu = self.nw.color_menu()
        self.settle(0.1)
        return menu

    def click(self, w, x=2, y=2):
        w.event_generate("<ButtonRelease-1>", x=x, y=y, when="tail")

    def watch(self, switch, seconds=0.5):
        """The knob's place (0 left .. 1 right) each time Tk's loop comes round, for ``seconds``."""
        seen = []
        pump(self.app, lambda: seen.append(switch.u) and False, timeout=seconds)
        return seen


class GlassSliderTest(Case):
    def test_the_track_is_this_notes_paper_fading_into_glass(self):
        menu = self.palette()
        s, c = menu.alpha_slider, self.nw.colors
        photo, (x0, x1) = s.track_photo, s._span()
        h = photo.height()
        left = rgb_at(photo, x0, h // 2)
        self.assertTrue(near(left, hex_rgb(c.bg)), (left, c.bg))        # (0 %: the paper itself)
        right = {rgb_at(photo, x, h // 2) for x in range(x1 - 6, x1)}
        self.assertGreaterEqual(len(right), 2, "no checkerboard at 90 %")   # (90 %: mostly glass)
        self.assertFalse(any(near(p, hex_rgb(c.bg), 3) for p in right))

    def test_the_glass_is_this_notes_colour_not_the_menus(self):
        """The palette is in the app's theme colours; its glass is the note's own paper (a blue note: blue)."""
        self.nw.set_color("#BFDBFE")
        self.settle(0.1)
        menu = self.palette()
        s, paper = menu.alpha_slider, self.nw.colors.bg
        self.assertNotEqual(menu.colors.bg.upper(), paper.upper())          # (the menu: not this note's colour)
        photo, (x0, _x1) = s.track_photo, s._span()
        self.assertTrue(near(rgb_at(photo, x0, photo.height() // 2), hex_rgb(paper)), paper)

    def test_the_glass_reads_on_a_dark_note_too(self):
        """(On a charcoal note both squares were a shade over the note: the checkerboard all but went.)"""
        from ui_color import contrast
        for color in ("#2E2E2E", "#FFF4A3"):          # (Settings' page is in the note's own colours)
            self.nw.set_color(color)
            self.nw.show_settings()
            self.settle()
            sv = self.nw.settings_view
            sv.open("set_transparency", animated=False)
            self.settle(0.2)
            _w, _h, _paper, light, dark, *_ = sv.alpha.track_look
            self.assertGreater(contrast(sv.alpha, light, dark), 1.35, (color, light, dark))
            self.nw.go_back()
            self.nw.go_back()
            self.settle()

    def test_the_knob_is_a_smooth_hollow_white_ring(self):
        menu = self.palette()
        s = menu.alpha_slider
        img = ring_knob_image(self.app, *s.knob_look)
        a = img.getchannel("A").histogram()
        self.assertGreater(sum(a[1:255]), 20, "no soft edge: not anti-aliased")
        mid = img.width // 2
        self.assertEqual(img.getpixel((mid, mid))[:3], (255, 255, 255))
        self.assertIs(s.knob_photo, __import__("ui_common").ring_knob_photo(self.app, *s.knob_look))

    def test_the_glass_picture_is_the_one_shown(self):
        menu = self.palette()
        s = menu.alpha_slider
        img = glass_track_image(self.app, *s.track_look)
        self.assertEqual(img.mode, "RGBA")
        self.assertEqual((img.width, img.height), (s.track_photo.width(), s.track_photo.height()))

    def test_the_number_is_quiet_text_and_no_dots(self):
        self.nw.set_transparency(30)
        menu = self.palette()
        shown = menu.alpha_value
        self.assertEqual(shown.cget("text"), "30%")
        self.assertEqual(str(shown.cget("image")), "")                     # (no pill)
        self.assertNotEqual(shown.cget("fg").upper(), self.nw.colors.fg.upper())     # (quieter than the words)
        self.assertFalse(hasattr(menu.alpha_slider, "ticks"))

    def test_a_drag_moves_the_knob_not_the_glass(self):
        menu = self.palette()
        s = menu.alpha_slider
        track, x_before = s.track_photo, s.coords(s.knob_item)[0]
        x0, x1 = s._span()
        x = round(x0 + 0.7 * (x1 - x0))
        s.event_generate("<Button-1>", x=x, y=s.winfo_height() // 2, when="tail")
        s.event_generate("<ButtonRelease-1>", x=x, y=s.winfo_height() // 2, state=0x100, when="tail")
        self.settle(0.1)
        self.assertEqual(s.value, round(0.7 * 90))
        self.assertAlmostEqual(s.coords(s.knob_item)[0], x, delta=1)
        self.assertGreater(s.coords(s.knob_item)[0], x_before)
        self.assertIs(s.track_photo, track)


class SwitchSlideTest(Case):
    def test_apply_to_all_is_a_switch(self):
        menu = self.palette()
        row = menu.alpha_check
        self.assertIsInstance(row, ToggleRow)
        self.assertIsInstance(row.switch, Switch)
        self.assertEqual(row.words.cget("text"), tr("alpha_all"))
        self.assertTrue(row.on)

    def test_the_palette_switch_slides_off(self):
        menu = self.palette()
        sw = menu.alpha_check.switch
        self.assertEqual(sw.u, 1.0)
        self.click(menu.alpha_check)
        seen = self.watch(sw)
        self.assertFalse(menu.alpha_check.on)                              # (the state: at once)
        between = [u for u in seen if 0.02 < u < 0.98]
        self.assertGreaterEqual(len(between), 3, seen)                    # (the knob: over several frames)
        self.assertEqual(seen, sorted(seen, reverse=True))                 # (one way, no jump back)
        self.assertEqual(sw.u, 0.0)

    def test_a_settings_switch_slides_on(self):
        self.nw.show_settings()
        self.settle()
        sw = self.nw.settings_view.group_switch
        was = sw.on
        self.click(sw)
        seen = self.watch(sw)
        self.assertNotEqual(sw.on, was)
        self.assertGreaterEqual(len([u for u in seen if 0.02 < u < 0.98]), 3, seen)
        self.assertEqual(sw.u, 1.0 if sw.on else 0.0)

    def test_the_knob_stands_out_from_its_track_all_the_way(self):
        """(The first try faded both colours at once: half way the knob melted into the track.)"""
        from ui_color import contrast
        menu = self.palette()
        sw = menu.alpha_check.switch
        looks = []
        for _ in range(2):                                                   # (off, then on again)
            self.click(menu.alpha_check)
            pump(self.app, lambda: looks.append((sw.u, sw.shown)) and False, timeout=0.4)
        mid = [(u, t, k) for u, (t, k, _r) in looks if 0.02 < u < 0.98]
        self.assertGreaterEqual(len(mid), 4)
        worst = min(contrast(sw, t, k) for _u, t, k in mid)
        self.assertGreater(worst, 2.0, [(round(u, 2), t, k) for u, t, k in mid])

    def test_clicked_again_mid_way_it_turns_back_from_where_it_is(self):
        menu = self.palette()
        sw = menu.alpha_check.switch
        self.click(menu.alpha_check)
        pump(self.app, lambda: 0.3 < sw.u < 0.8, timeout=1)
        turned_at = sw.u
        self.assertTrue(0.05 < turned_at < 0.95, turned_at)
        self.click(menu.alpha_check)
        seen = [turned_at] + self.watch(sw)
        steps = [abs(b - a) for a, b in zip(seen, seen[1:])]
        self.assertLess(max(steps), 0.4, seen)                             # (no snap to either end)
        self.assertTrue(menu.alpha_check.on)
        self.assertEqual(sw.u, 1.0)

    def test_the_end_picture_is_the_still_one(self):
        menu = self.palette()
        sw = menu.alpha_check.switch
        self.click(menu.alpha_check)
        self.settle()
        ink, pale = sw.looks[False]
        self.assertEqual(str(sw.cget("image")), str(switch_photo(self.app, 0.0, pale, ink, outline=ink)))

    def test_with_animations_off_it_jumps(self):
        self.app.set_motion("off")
        menu = self.palette()
        sw = menu.alpha_check.switch
        self.click(menu.alpha_check)
        seen = self.watch(sw, 0.3)
        self.assertFalse([u for u in seen if 0.02 < u < 0.98], seen)
        self.assertEqual(sw.u, 0.0)


class SwitchKeepsItsLookTest(Case):
    """2026-12-13 (a review of v1.2.37): a switch at rest lost its picture when the shared picture cache
    trimmed old switch pictures (a blank gap until Settings synced); and an off switch at rest could take
    the on knob's colour (white on a dark card) when that stood out more."""

    def test_a_resting_switch_keeps_its_picture_through_a_cache_trim(self):
        import gc
        menu = self.palette()
        sw = menu.alpha_check.switch
        name = str(sw.cget("image"))
        for i in range(700):                        # (enough new switch pictures to trim the oldest)
            switch_photo(self.app, 0.5, "#%06X" % (i * 97), "#FFFFFF")
        gc.collect()
        pump(self.app, timeout=0.05)
        self.assertIn(name, self.app.root.tk.call("image", "names"), "its picture was deleted")

    def test_an_off_switch_at_rest_has_the_off_knob(self):
        sw = Switch(self.app.root, self.app, lambda on: None)      # (not shown: set at once)
        sw.set(True, "#5A5AE8", "#FFFFFF", "#2E2E2E")              # (on: a white knob on the accent)
        sw.set(False, "#8A8A8A", "#2E2E2E", "#2E2E2E")             # (off: a grey ink knob, on a dark track)
        self.assertEqual(sw.u, 0.0)
        self.assertEqual(sw.shown[1], "#8A8A8A")
        sw.set(True, "#5A5AE8", "#FFFFFF", "#2E2E2E")
        self.assertEqual(sw.shown[1], "#FFFFFF")
        sw.destroy()


if __name__ == "__main__":
    unittest.main()
