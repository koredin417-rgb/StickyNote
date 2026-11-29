"""Polish, phase B (v1.2.6, from the app review): round chips, bin cards like the list's, the big
calendar, smooth period lines, a way back to this month, menus from the keyboard, focus rings, and
the menu and Settings trims with a Settings gear on the rail."""
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from _support import close_app, make_app, patched, pump
from texts import tr
from ui_common import FlatButton, PopupMenu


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

    def key(self, widget, seq):
        widget.event_generate(seq, when="tail")
        self.settle(0.2)


class ChipTest(Case):
    """Item 11: a text button is a smooth rounded chip (a picture behind its words), its corners on
    what is around it; the chosen choice keeps its edge ring."""

    def test_flat_button_is_a_rounded_picture(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        b = nw.settings_view.motion_buttons[self.app.clock.mode]
        self.assertTrue(str(b.cget("image")).startswith("pyimage"))
        self.assertEqual(str(b.master.cget("bg")), str(super(FlatButton, b).cget("bg")))    # (corners blend)
        self.assertEqual(b.cget("highlightthickness"), 1)                                 # (chosen: its ring)


class BinCardTest(Case):
    """Item 12: a bin card is drawn as the list's: the title first, a quiet footer with the days
    left, restore and delete as icons under the mouse."""

    def test_bin_card_like_a_list_card(self):
        app, nw = self.app, self.nw
        note = app.blank_note()
        note.body = "장보기\n우유"
        app.trash_note(note.id)
        nw.show_bin()
        self.settle()
        bv = nw.bin_view
        restore, delete = bv.buttons[note.id]
        card = bv.cards[note.id]
        self.assertEqual(card.winfo_class(), "Canvas")              # (one canvas, as the list's cards)
        self.assertTrue(hasattr(card, "lifts"))
        self.assertFalse(card.lifts.icons_shown)                    # at rest: no icons
        self.assertEqual(card.itemcget(delete, "state"), "hidden")
        self.assertEqual(bv.notices[note.id].cget("text"), bv.time_left(note))
        bv.delete_forever(note)                                       # first click: it asks again
        self.assertEqual(bv.notices[note.id].cget("text"), tr("confirm_delete"))
        self.assertIn(note.id, app.notes)


class CalendarTest(Case):
    def open_big(self):
        nw = self.nw
        self.app.set_motion("off")
        nw.toggle_calendar()
        self.settle(0.5)
        cal = nw.calendar
        cal.click_view("big")
        self.settle(0.5)
        return cal

    def test_a_last_row_of_next_month_gives_its_room(self):
        """Item 13: a week row all of next month is dropped in the big view; the grid as tall."""
        cal = self.open_big()
        cal._page_to((2026, 11))            # (its sixth row is all December)
        self.settle(0.3)
        rows = sorted({c[1] for c in cal._cells})
        self.assertEqual(len(rows), 5)
        self.assertEqual(int(cal.grid.cget("height")), cal.head_h + 6 * cal.cell_h)

    def test_period_lines_are_smooth_pictures(self):
        """Item 16: the small view's period line is a picture (Tk's round caps were rough)."""
        app, nw = self.app, self.nw
        t = date.today()
        n = app.blank_note(date=(t - timedelta(days=2)).isoformat())
        n.body, n.end_date = "여행", t.isoformat()
        nw.toggle_calendar()
        self.settle(0.5)
        g = nw.calendar.grid
        items = g.find_withtag("period")
        self.assertTrue(items)
        self.assertTrue(all(g.type(i) == "image" for i in items))

    def test_month_number_goes_back_to_this_month(self):
        """Item 22: a click (not a drag) on the month's number, another month showing: this month."""
        nw = self.nw
        nw.toggle_calendar()
        self.settle(0.5)
        cal = nw.calendar
        t = date.today()
        cal._page_to((t.year + t.month // 12, t.month % 12 + 1))
        self.settle(0.3)
        self.assertTrue(cal._away())
        cv = cal.head_cv
        x0, y0, x1, y1 = cv.bbox(cv.find_withtag("monthnum")[0])
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        rx, ry = cv.winfo_rootx() + x, cv.winfo_rooty() + y
        cv.event_generate("<ButtonPress-1>", x=x, y=y, rootx=rx, rooty=ry, when="tail")
        cv.event_generate("<ButtonRelease-1>", x=x, y=y, rootx=rx, rooty=ry, when="tail")
        self.settle(0.4)
        self.assertFalse(cal._away())


class KeyboardTest(Case):
    def test_shift_f10_in_the_text_opens_its_menu(self):
        """Item 14: Shift+F10 (or the Menu key) in the memo text: the text's menu, at the caret."""
        nw = self.nw
        nw.body.focus_force()
        self.settle(0.1)
        self.key(nw.body, "<Shift-F10>")
        menu = PopupMenu.current
        self.assertIsNotNone(menu)
        self.assertIn(tr("menu_cut"), menu.labels())

    def test_menu_key_elsewhere_opens_the_note_menu(self):
        nw = self.nw
        nw.btn_settings.focus_force()
        self.settle(0.1)
        self.key(nw.btn_settings, "<App>")
        menu = PopupMenu.current
        self.assertIsNotNone(menu)
        self.assertIn(tr("menu_tidy"), menu.labels())

    def test_buttons_take_the_keys_with_a_ring(self):
        """Item 23: Tab reaches a button; it shows a ring while it has the keys; Enter presses it."""
        nw = self.nw
        b = nw.btn_settings
        self.assertEqual(str(b.cget("takefocus")), "1")
        b.focus_force()
        self.settle(0.1)
        self.assertTrue(b.find_withtag("focusring"))
        self.key(b, "<Return>")
        self.assertEqual(nw.view, "settings")
        nw.show_home()                          # (back on the memo, the text takes the keys)
        nw.body.focus_force()
        self.settle(0.2)
        self.assertFalse(b.find_withtag("focusring"))


class HexTest(Case):
    """A colour by its hex code on the colour pages (the user: "#FFF1DE" or "FFF1DE", both)."""

    def test_both_forms_read(self):
        from ui_common import parse_hex
        self.assertEqual(parse_hex("#FFF1DE"), "#FFF1DE")
        self.assertEqual(parse_hex("fff1de"), "#FFF1DE")
        self.assertEqual(parse_hex(" #ff f1de "), "#FFF1DE")
        for bad in ("", "#FFF", "FFF1D", "#GGGGGG", "FFF1DE0"):
            self.assertIsNone(parse_hex(bad), bad)

    def type_into(self, entry, text):
        entry.focus_force()
        self.settle(0.1)
        for ch in text:
            entry.event_generate("<KeyPress>", keysym="numbersign" if ch == "#" else ch, when="tail")
        entry.event_generate("<KeyPress>", keysym="Return", when="tail")
        self.settle(0.3)

    def test_typed_code_sets_the_memo_colour(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        sv = nw.settings_view
        sv.open("set_color", animated=False)
        self.settle(0.3)
        row, dot, well, var, entry, hint, bad = sv.hex_rows["memo"]
        self.type_into(entry, "fff1de")
        self.assertEqual(nw.note.color.upper(), "#FFF1DE")
        self.assertIn("#FFF1DE", self.app.prefs.custom_colors)      # (kept among the personal colours)
        self.assertEqual(var.get(), "")
        self.type_into(entry, "zz12")
        self.assertEqual(bad.cget("text"), tr("hex_bad"))
        self.assertEqual(nw.note.color.upper(), "#FFF1DE")         # (unchanged)


class RailWhileMovingTest(Case):
    """The rail coming back while notes are dragged: no slide (its picture stayed behind, the user)."""

    def test_no_slide_while_moving(self):
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        rc.hide()
        self.settle(1.0)
        self.assertTrue(rc.hidden)
        app.moving = True
        try:
            rc.show()
            self.assertIsNone(rc._cover)
            self.assertFalse(rc.hidden)
        finally:
            app.moving = False


class FinalPassTest(Case):
    """v1.2.7, the final check: no page makes Settings but Settings; a one-time tip stays on its page;
    the room under Settings' last card is the page's colour (it showed white)."""

    def test_other_pages_do_not_make_settings(self):
        nw = self.nw
        nw.show_list()
        self.settle()
        nw.show_bin()
        self.settle()
        self.assertIsNone(nw._settings_view)            # (a dict of all three pages made it: ~300 ms)

    def test_a_tip_goes_with_its_page(self):
        nw, app = self.nw, self.app
        app.prefs.tips_seen = []
        self.assertTrue(nw.show_tip("calendar"))
        self.settle(0.2)
        self.assertTrue(nw.toast.winfo_ismapped())
        nw.show_list()
        self.settle()
        self.assertFalse(nw.toast.winfo_ismapped())

    def test_room_under_the_last_card_is_the_page(self):
        nw = self.nw
        nw.show_settings()
        self.settle()
        sv = nw.settings_view                           # (v1.2.14: the list's canvas is the page round its cards)
        cv = sv.list_area.canvas
        self.assertEqual(str(cv.cget("bg")).upper(), str(nw.colors.bg).upper())
        last = sv.list.groups[-1][3][-1]
        self.assertEqual(sv.list.height - cv.coords(last)[3], self.app.px(14))


class ListJitterTest(Case):
    """v1.2.7 jitter sweep: the list is made once when it first opens (its first width, the page area
    before the rail came back, made it all again 150 ms later, mid-slide), and kept as it is when
    nothing on it changed (made again, its new windows cost a 100 ms step coming back from the bin)."""

    def setUp(self):
        super().setUp()
        app = self.app
        today = date.today()
        for i in range(12):
            n = app.blank_note(date=(today - timedelta(days=i)).isoformat())
            n.body = f"memo {i}\nsecond line"
        self.settle()

    def _count_refreshes(self):
        view, made = self.nw.list_view, []
        orig = view.refresh
        def refresh(*a, **k):
            made.append(bool(view.rows))
            return orig(*a, **k)
        view.refresh = refresh
        return made

    def test_first_open_makes_the_list_once(self):
        nw = self.nw
        nw.rail_calm.hide()                             # (resting rail: the page area is wider on the memo)
        self.settle()
        self.assertTrue(nw.rail_calm.hidden)
        made = self._count_refreshes()
        nw.show_list()
        self.settle(0.5)
        self.assertEqual(len(made), 1, made)
        self.assertEqual(nw.list_view._width, nw.list_view.area.canvas.winfo_width())

    def test_back_from_the_bin_keeps_the_cards(self):
        nw, app = self.nw, self.app
        nw.show_list()
        self.settle()
        cards = dict(nw.list_view.cards)
        self.assertTrue(cards)
        nw.show_bin()
        self.settle()
        nw.go_back()
        self.settle()
        self.assertEqual(nw.view, "list")
        self.assertEqual(nw.list_view.cards, cards)    # the same widgets
        note = next(n for n in app.notes.values() if n.id in cards)
        note.body = "changed\nhere"                     # a memo changed: made again
        nw.show_bin()
        self.settle()
        nw.go_back()
        self.settle()
        self.assertNotEqual(nw.list_view.cards.get(note.id), cards[note.id])

    def test_resizing_with_the_list_open_is_a_picture(self):
        from types import SimpleNamespace
        nw = self.nw
        nw.show_list()
        self.settle()
        g = nw.grip
        x0, y0 = g.winfo_rootx() + 4, g.winfo_rooty() + 4
        nw._resize_start(SimpleNamespace(x_root=x0, y_root=y0, state=0))
        self.assertIsNotNone(nw._cover)             # (its widgets are not laid out at every step)
        nw._resize_move(SimpleNamespace(x_root=x0 + 60, y_root=y0 + 40, state=0))
        pump(self.app, timeout=0.1)
        nw._drag_end(SimpleNamespace(x_root=x0 + 60, y_root=y0 + 40, state=0))
        self.settle(0.5)
        self.assertIsNone(nw._cover)                # laid out once, at the new size
        self.assertEqual(nw.list_view._width, nw.list_view.area.canvas.winfo_width())

    def test_a_kept_card_is_at_rest(self):
        nw = self.nw
        nw.show_list()
        self.settle()
        view = nw.list_view
        first = view.shown_ids()[0]
        view.step_pick(1)                               # picked with the arrow keys: lifted
        self.settle()
        self.assertEqual(view._picked, first)
        nw.show_bin()
        self.settle()
        nw.go_back()
        self.settle()
        self.assertIsNone(view._picked)
        self.assertEqual(view.cards[first][1].lifts.level, 0)


class BorderTest(Case):
    """v1.2.7: DWM's edge of a note (and its calendar) in the note's frame colour, active or not
    (Windows' own went darker on the active window, across the colour tab: 1-2 px, the user)."""

    def test_note_and_calendar_edges_in_their_colour(self):
        import winapi
        nw = self.nw
        if nw.edge != 0:
            self.skipTest("DWM rounding is not available here")
        def rgb(color):
            r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            return r | (g << 8) | (b << 16)
        self.assertEqual(winapi._BORDER_RGB.get(winapi.hwnd_of(nw.win)), rgb(nw.colors.frame))
        nw.set_color("#B8E6C9")
        self.settle()
        self.assertEqual(winapi._BORDER_RGB.get(winapi.hwnd_of(nw.win)), rgb(nw.colors.frame))
        nw.toggle_calendar()
        self.settle(0.8)
        cal = nw.calendar
        if cal.edge == 0:
            self.assertEqual(winapi._BORDER_RGB.get(winapi.hwnd_of(cal.top)), rgb(cal.colors.frame))


class RegionShadowTest(Case):
    """v1.2.11, the user's recording: resizing see-through notes showed faint larger copies round them,
    DWM's shadow drawn round each window's real size while a region showed only the note. Off while a
    region is set, back with the window's own style when it goes."""

    def test_shadow_off_while_a_region_is_set(self):
        import winapi
        from _support import Spy, patched
        nw = self.nw
        frame = Spy()
        with patched(winapi, "_dwm_frame", frame):
            winapi.clip_box(nw.win, 200, 150, 8)
            winapi.clip_box(nw.win, 220, 160, 8)            # (still set: no second call)
            winapi.clip_height(nw.win)
        self.assertEqual([c[0][1] for c in frame.calls], [False, True])


class MorphCornersTest(Case):
    """v1.2.7: the calendar's zoom paints its pictures' corners in the card's paper (on the screen they
    come out black outside DWM's rounding; scaled up as it grew they showed: the user)."""

    def test_black_corners_become_paper(self):
        import winapi
        from PIL import Image, ImageDraw
        import ui_calendar
        nw = self.nw
        nw.toggle_calendar()
        self.settle(0.8)
        cal = nw.calendar
        if cal.edge != 0:
            self.skipTest("DWM rounding is not available here")
        w, h, raw = winapi.snapshot(cal.top)
        img = Image.frombuffer("RGB", (w, h), raw, "raw", "BGRX", 0, 1).copy()
        paper = img.getpixel((w // 2, h - 3))
        m = Image.new("L", (w, h), 255)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=self.app.px(8) + 1, fill=0)
        img.paste((0, 0, 0), (0, 0), m)             # as the screen's capture gives them
        morph = ui_calendar._Morph(cal, img, 1.0)
        try:
            for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (1, 2), (w - 3, h - 2)):
                self.assertEqual(morph.img.getpixel((x, y)), paper, (x, y))
            self.assertEqual(morph.paper_corners(img).getpixel((0, 0)), paper)
        finally:
            morph.top.destroy()


class SettingsRoomTest(Case):
    """v1.2.7: Settings at its own size (the window bigger than the note) moves the notes it would
    cover aside, and they go back when it closes (the user: the note must not overlap them)."""

    def test_neighbours_make_way_and_come_back(self):
        from geom import pad_box
        app, nw = self.app, self.nw
        px = app.px
        app.prefs.auto_layout = False
        app.apply({nw.pad.id: (100, 100, 100 + px(260), 100 + px(220))})
        self.settle()
        other = app.new_window(from_window=nw)
        self.settle()
        gap = app._gap()
        x1 = pad_box(nw.pad)[2]
        home = (x1 + gap, 100, x1 + gap + px(260), 100 + px(220))
        app.apply({other.pad.id: home})
        self.settle()
        self.assertEqual(tuple(pad_box(other.pad)), home)
        nw.win.focus_force()
        nw.show_settings()
        self.settle(0.6)
        self.assertTrue(nw._wide)
        x, y, w, h = nw._wide_box
        b = pad_box(other.pad)
        covered = max(0, min(x + w, b[2]) - max(x, b[0])) * max(0, min(y + h, b[3]) - max(y, b[1]))
        self.assertEqual(covered, 0, ((x, y, w, h), b))
        self.assertEqual(tuple(pad_box(nw.pad)), (100, 100, 100 + px(260), 100 + px(220)))   # its own box kept
        nw.show_home()
        self.settle(0.6)
        self.assertFalse(nw._wide)
        self.assertEqual(tuple(pad_box(other.pad)), home)
        self.assertIsNone(other.pad.cal_mark)


class RailWhileTypingTest(Case):
    """A key while the rail slides: the slide's picture goes at once (it hid what was typed till the
    slide ended, the user), and while keys come the rail swaps without a slide."""

    def test_a_key_ends_the_slide(self):
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        nw.body.focus_force()
        self.settle(0.1)
        rc.hide()
        if rc._cover is None:
            self.skipTest("no picture here (no shot of the note)")
        nw.body.event_generate("<KeyPress>", keysym="a", when="tail")
        pump(self.app, timeout=0.05)
        self.assertIsNone(rc._cover)
        self.assertFalse(rc.hidden)             # (v1.2.14: a key while it goes gives up the rest: the rail
        self.assertTrue(nw.rail.winfo_manager())    # stays, never gone then back, the user's blink)
        rc.hide()                               # (keys just now: no slide)
        self.assertIsNone(rc._cover)

    def test_no_resting_while_keys_come(self):
        import time as _t
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        rc._typed_at = _t.monotonic()          # (a key just now)
        rc._rested()                            # (its rest is due)
        self.assertFalse(rc.hidden)             # it waits for a pause in the typing
        self.assertIsNotNone(rc._job)


class AnimationCollisionTest(Case):
    """v1.2.7 final revision: animations that met. A key the text binds itself, or a click, ends the
    rail's slide; folding ends a page change's picture; Settings' grow card is ended with the other
    covers; stopping a fade by its own key stops it."""

    def _sliding(self):
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        nw.body.focus_force()
        self.settle(0.1)
        rc.hide()
        if rc._cover is None:
            self.skipTest("no picture here (no shot of the note)")
        return rc

    def test_a_key_the_text_binds_ends_the_slide(self):
        rc = self._sliding()
        self.nw.body.event_generate("<Control-b>", when="tail")     # (bold: the text's own key, "break")
        pump(self.app, timeout=0.05)
        self.assertIsNone(rc._cover)

    def test_a_click_on_the_slide_reaches_the_note(self):
        rc = self._sliding()
        nw, got = self.nw, []
        nw.body.bind("<ButtonPress-1>", lambda e: got.append(e), add="+")
        cv = rc._cover.cv
        x = nw.body.winfo_rootx() + 20 - rc._cover.winfo_rootx()
        y = nw.body.winfo_rooty() + 10 - rc._cover.winfo_rooty()
        cv.event_generate("<ButtonPress-1>", x=x, y=y, rootx=x + rc._cover.winfo_rootx(),
                          rooty=y + rc._cover.winfo_rooty(), when="tail")
        pump(self.app, timeout=0.1)
        self.assertIsNone(rc._cover)
        self.assertTrue(got)                    # the press went on to the text under it

    def test_folding_ends_a_page_change(self):
        nw = self.nw
        nw.show_list()
        if getattr(nw, "_page_cover", None) is None:
            self.skipTest("no page picture here")
        nw.toggle_collapse()
        self.assertIsNone(nw._page_cover)
        self.settle(0.6)

    def test_the_grow_card_goes_with_the_covers(self):
        nw = self.nw
        nw.set_size(self.app.px(260), self.app.px(220))
        self.settle()
        nw.show_settings()
        if getattr(nw, "_grow_top", None) is None:
            self.skipTest("no grow card here")
        card = nw._grow_top
        nw.end_covers()
        self.assertIsNone(nw._grow_top)
        self.assertFalse(card.winfo_exists())
        self.settle(0.6)

    def test_see_through_grow_card_never_flashes_solid(self):
        # (v1.2.12, the user: Settings on a see-through note flashed it solid: the card over it was
        # opaque) the card is as see-through as the note, the note hidden under it, then they cross:
        # at no frame is either above the note's own alpha, and the note ends at it again
        nw = self.nw
        nw.set_transparency(50)
        nw.set_size(self.app.px(260), self.app.px(220))
        self.settle()
        a = nw.pad.alpha
        self.assertLess(a, 0.9)
        seen = []

        nw.show_settings()
        card = getattr(nw, "_grow_top", None)
        if card is None:
            self.skipTest("no grow card here")
        end = time.perf_counter() + 1.0
        while time.perf_counter() < end:
            try:
                ca = float(card.attributes("-alpha")) if card.winfo_exists() else 0.0
            except Exception:
                ca = 0.0
            na = float(nw.win.attributes("-alpha"))
            seen.append((ca, na))
            self.assertLessEqual(ca, a + 0.01, seen[-5:])           # the card: never solid
            self.assertLessEqual(na, a + 0.01, seen[-5:])
            self.app.root.update()
            time.sleep(0.005)
        self.assertFalse(card.winfo_exists())
        self.assertAlmostEqual(float(nw.win.attributes("-alpha")), a, places=2)    # the note as it was
        self.assertTrue(any(ca > 0.05 and na < 0.05 for ca, na in seen))           # (it did stand in)

    def test_resting_on_the_gear_makes_settings_ahead(self):
        # (v1.2.12, the user: note -> Settings not smooth) made at the click, Settings' page ran ~100 ms
        # before the note grew; resting on the gear makes it ahead, and the click only shows it
        nw = self.nw
        self.settle()
        self.assertIsNone(nw._settings_view)
        gear = nw.btn_settings
        gear.event_generate("<Enter>", x=4, y=4, when="tail")
        pump(self.app, lambda: nw._settings_view is not None, timeout=1.0)
        self.assertIsNotNone(nw._settings_view)
        made = nw._settings_view
        nw.show_settings()
        self.assertIs(nw._settings_view, made)          # (shown, not made again)
        self.settle(0.6)

    def test_passing_over_the_gear_makes_nothing(self):
        nw = self.nw
        self.settle()
        gear = nw.btn_settings
        gear.event_generate("<Enter>", x=4, y=4, when="tail")
        gear.after(30, lambda: gear.event_generate("<Leave>", x=4, y=4, when="tail"))
        pump(self.app, timeout=0.4)
        self.assertIsNone(nw._settings_view)

    def font_list(self):
        nw = self.nw
        nw.show_settings()
        self.settle(0.6)
        nw.settings_view.open("set_font", animated=False)
        self.settle(0.4)
        fp = nw.settings_view.font_picker
        fp.label.event_generate("<ButtonRelease-1>", x=5, y=5, when="tail")
        pump(self.app, lambda: fp.popup is not None, timeout=0.5)
        self.settle(0.3)
        return fp

    def test_font_list_opens_inside_the_note(self):
        # (v1.2.14, the user: closing the list stuttered on a see-through note while it came back to
        # its transparency) the list is drawn in the note's own window: no window of its own, no focus
        # taken from the note, nothing to compose again when it goes
        fp = self.font_list()
        self.assertIs(fp.popup.winfo_toplevel(), self.nw.win)
        self.assertTrue(fp.listbox.winfo_ismapped())
        self.assertGreater(fp.listbox.size(), 0)
        self.assertGreaterEqual(fp.popup.winfo_rooty(), fp.winfo_rooty() + fp.winfo_height())

    def test_font_list_click_elsewhere_closes(self):
        fp = self.font_list()
        head = self.nw.settings_view.heroes["set_font"][1]      # (the page's title: outside the list)
        head.event_generate("<ButtonPress-1>", x=2, y=2, when="tail")
        pump(self.app, lambda: fp.popup is None, timeout=0.5)
        self.assertIsNone(fp.popup)

    def test_font_list_choice_sets_the_font(self):
        fp = self.font_list()
        lb = fp.listbox
        i = min(3, lb.size() - 1)
        lb.see(i)
        self.settle(0.1)
        x, y, _w, h = lb.bbox(i)
        family = lb.get(i)
        lb.event_generate("<ButtonPress-1>", x=x + 4, y=y + h // 2, when="tail")
        lb.event_generate("<ButtonRelease-1>", x=x + 4, y=y + h // 2, when="tail")
        pump(self.app, lambda: fp.popup is None, timeout=0.5)
        self.assertIsNone(fp.popup)
        self.assertEqual(self.nw.note.font_family, family)

    def test_font_list_wheel_scrolls_the_list_not_the_page(self):
        fp = self.font_list()
        lb, page = fp.listbox, self.nw.settings_view.detail_area.canvas
        top, page_top = lb.yview()[0], page.yview()[0]
        lb.event_generate("<MouseWheel>", delta=-120, x=10, y=10, when="tail")
        self.settle(0.4)
        self.assertGreater(lb.yview()[0], top)
        self.assertEqual(page.yview()[0], page_top)

    def test_settings_picture_is_shared_by_notes_alike(self):
        # (v1.2.13) the picture of Settings that stands in while a note grows is the app's: a second
        # note of the same colour and size shows it at its own first opening (no blank card)
        import inspect
        import ui_note
        a = self.nw
        a.set_size(self.app.px(260), self.app.px(220))
        self.settle()
        a.show_settings()
        if getattr(a, "_grow_top", None) is None:
            self.skipTest("no grow card here")
        pump(self.app, lambda: ui_note._settings_pics(self.app), timeout=2.0)
        self.assertTrue(ui_note._settings_pics(self.app))         # kept, once it showed still
        a.show_home()
        self.settle(0.6)
        b = self.app.new_window(a)
        b.set_size(self.app.px(260), self.app.px(220))
        self.settle(0.6)
        self.assertIsNone(b._settings_view)
        taken = []
        real = self.app.shots.fresh
        def fresh(nw, *args, **kw):
            if any(f.function == "_grow_cover" for f in inspect.stack()[1:4]):
                taken.append(nw)
            return real(nw, *args, **kw)
        with patched(self.app.shots, "fresh", fresh):
            b.show_settings()
        self.assertIsNotNone(b._grow_top)
        self.assertEqual(taken, [])                               # its card: the kept picture of Settings
        self.settle(0.6)

    def test_stopping_show_stops_the_fade(self):
        import tkinter as tk
        from ui_common import animating, fade, stop_animation
        top = tk.Toplevel(self.app.root)
        top.attributes("-alpha", 1.0)
        fade(top, "show", 1.0, 0.0, 500)
        self.assertTrue(animating(top, "alpha"))
        stop_animation(top, "show")
        self.assertFalse(animating(top, "alpha"))
        top.destroy()


class TabRestsTest(Case):
    """The colour tab rests with the rail (the user's pick 1): it fades out as the rail goes and back
    as it comes; its place is kept, so the date row does not move."""

    def test_tab_goes_and_comes_with_the_rail(self):
        nw, app = self.nw, self.app
        app.prefs.rail_hide = True
        rc = nw.rail_calm
        width = nw.btn_color.winfo_width()
        rc.hide()
        pump(self.app, lambda: rc._cover is None, timeout=4)
        self.settle(0.2)
        self.assertTrue(nw.btn_color.resting)
        self.assertFalse(nw.btn_color.find_all())               # (nothing drawn)
        self.assertEqual(nw.btn_color.winfo_width(), width)      # (its place kept)
        rc.show()                                               # (v1.2.13: just after a rest it waits a
        pump(self.app, lambda: not rc.hidden and rc._cover is None, timeout=4)   # moment, then slides back)
        self.settle(0.2)
        self.assertFalse(nw.btn_color.resting)
        self.assertTrue(nw.btn_color.find_all())


class TrimTest(Case):
    """The user's trim (v1.2.6): Settings on the rail at every size, the menus without repeats."""

    def test_gear_opens_settings(self):
        nw = self.nw
        b = nw.btn_settings
        b.event_generate("<Enter>", when="tail")
        b.event_generate("<ButtonPress-1>", x=4, y=4, when="tail")
        b.event_generate("<ButtonRelease-1>", x=4, y=4, when="tail")
        self.settle(0.4)
        self.assertEqual(nw.view, "settings")

    def test_folded_note_menu_still_has_settings(self):
        nw = self.nw
        nw.toggle_collapse(instant=True)
        self.settle()
        labels = nw._note_menu(nw.win.winfo_rootx() + 20, nw.win.winfo_rooty() + 10).labels()
        self.assertIn(tr("menu_settings"), labels)
        self.assertIn(tr("menu_calendar"), labels)          # (no rail: the view buttons are here)


if __name__ == "__main__":
    unittest.main()
