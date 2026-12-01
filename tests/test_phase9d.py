"""Phase 9, part D (2026-11-28): icons C (one size scale, one "on" chip) and Settings C (cards,
row icons, quick choices in the row). Spec: 2026-11-28-settings-icons-design.md."""
import tempfile
import unittest
from pathlib import Path

from _support import close_app, make_app, pump
from texts import tr
from ui_common import (ICON_BOX, MIN_H, MIN_W, RAIL_ICON_BOX, SETTINGS_MIN_H, SETTINGS_MIN_W, SECTION_ICON_BOX, SMALL_ICON_BOX, TEXT_CONTRAST, PopupMenu,
                       chip_photo, contrast)
from geom import pad_box as _pad_box
from store import NoteStore
from ui_views import QUICK, SETTING_GROUPS, SETTING_ICONS, card_colors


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

    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.settle(0.1)


class IconScaleTest(Case):
    def test_sizes(self):
        self.assertEqual((RAIL_ICON_BOX, ICON_BOX, SMALL_ICON_BOX, SECTION_ICON_BOX), (16, 14, 12, 12))
        nw = self.nw
        for b in (nw.btn_memo, nw.btn_list, nw.btn_cal, nw.btn_pin, nw.btn_bold, nw.btn_more):
            self.assertEqual(b.box, RAIL_ICON_BOX)
        self.assertEqual(nw.btn_close.box, ICON_BOX)


class OnChipTest(Case):
    def chip_shown(self, b):
        photo = chip_photo(self.app, b.glyph, b._on_fg, b._on_bg, b.box)   # (on: the strong ink)
        return str(b.photo) == str(photo) and str(b.cget("bg")) == str(b._bg)

    def test_keep_on_top_shows_on(self):
        nw = self.nw
        self.assertFalse(nw.btn_pin.active)
        nw.toggle_pin()
        self.settle(0.1)
        self.assertTrue(nw.btn_pin.active)
        self.assertTrue(self.chip_shown(nw.btn_pin))
        nw.toggle_pin()
        self.settle(0.1)
        self.assertFalse(nw.btn_pin.active)

    def test_calendar_shows_on(self):
        nw = self.nw
        nw.toggle_calendar()
        self.settle()
        self.assertTrue(nw.btn_cal.active)
        self.assertTrue(self.chip_shown(nw.btn_cal))
        nw.toggle_calendar()
        self.settle()
        self.assertFalse(nw.btn_cal.active)

    def test_format_button_chip(self):
        nw = self.nw
        nw.body.focus_force()
        nw.body.insert("1.0", "굵게")
        nw.body.tag_add("sel", "1.0", "1.2")
        nw.toggle_format("b")
        self.settle(0.1)
        self.assertTrue(nw.btn_bold.active)
        self.assertTrue(self.chip_shown(nw.btn_bold))

    def test_chip_photo_cached(self):
        a = chip_photo(self.app, "", "#000000", "#DDDDDD", 14)
        self.assertIs(a, chip_photo(self.app, "", "#000000", "#DDDDDD", 14))

    def test_checked_menu_item_on_chip(self):
        nw = self.nw                            # (v1.2.6: "Use this size" in the tidy menu is a checked item)
        self.app.set_note_size(nw)
        self.settle(0.1)
        nw._tidy_menu(nw.win.winfo_rootx() + 40, nw.win.winfo_rooty() + 40)
        menu = PopupMenu.current
        row = next(r for r, _t, item in menu.rows if item[0] == tr("menu_default_size"))
        mark, pic = row.winfo_children()[:2]
        self.assertEqual(str(mark.cget("text")), "")
        self.assertTrue(str(pic.cget("image")).startswith("pyimage"))
        self.assertEqual(getattr(pic, "chip", False), True)


class SettingsCardsTest(Case):
    def open(self):
        self.nw.show_settings()
        self.settle()
        return self.nw.settings_view

    def test_rows_on_cards_with_icons(self):
        sv, nw = self.open(), self.nw
        k = sv._card_colors()                           # (clear cards: Settings' own lift)
        cv = sv.list.cv                        # (v1.2.14: rows drawn on the list's canvas)
        self.assertEqual(len(sv.list.groups), 5)        # the five groups, a card each
        for _cap, _edge, card, _strips, keys in sv.list.groups:
            cx0, cy0, cx1, cy1 = cv.coords(card)
            for key in keys:
                r = sv.list_rows[key]
                x0, y0, x1, y1 = cv.coords(r.bg)
                self.assertTrue(cx0 <= x0 and x1 <= cx1 and cy0 <= y0 and y1 <= cy1, key)   # (on its card)
                self.assertEqual(cv.itemcget(r.bg, "fill").upper(), k.rest.upper(), key)
                self.assertIn(key, SETTING_ICONS)
                self.assertTrue(str(cv.itemcget(r.icon, "image")), key)
                self.assertGreaterEqual(contrast(nw.win, cv.itemcget(r.name, "fill"), cv.itemcget(r.bg, "fill")),
                                        TEXT_CONTRAST - 0.01)

    def test_quick_choices_change_in_place(self):
        sv, prefs = self.open(), self.app.prefs
        for key in QUICK:
            self.assertNotIn(key, sv.pages, key)
        sv.list.show("set_motion")                      # (v1.2.14: a control shows only once in view)
        self.settle(0.05)
        self.click(sv.motion_buttons["off"])
        self.assertEqual(prefs.motion, "off")
        sv.list.show("set_bin_days")
        self.settle(0.05)
        self.click(sv.bin_buttons[30])
        self.assertEqual(prefs.bin_days, 30)
        sv.list.show("set_group_drag")
        self.settle(0.05)
        self.click(sv.group_switch)                     # (v1.2.6: from the note menu)
        self.assertFalse(prefs.group_drag)
        self.assertEqual(set(sv.lang_buttons), {"ko", "en"})
        self.assertIsNone(sv.opened)                    # nothing slid in
        self.assertNotIn("cursor_buttons", sv.__dict__)  # (on the theme page now, made when opened)

    def test_auto_layout_switch(self):
        sv, prefs = self.open(), self.app.prefs
        self.assertFalse(sv.auto_switch.on)
        self.click(sv.auto_switch)
        self.settle()
        self.assertTrue(prefs.auto_layout)
        self.assertTrue(sv.auto_switch.on)
        self.click(sv.auto_switch)
        self.settle()
        self.assertFalse(prefs.auto_layout)
        self.assertFalse(sv.auto_switch.on)

    def test_page_rows_still_open(self):
        sv = self.open()
        cv, r = sv.list.cv, sv.list_rows["set_font"]
        x0, y0, x1, y1 = cv.bbox(r.name)                # (a release on its name, on the list's canvas)
        x, y = int((x0 + x1) / 2 - cv.canvasx(0)), int((y0 + y1) / 2 - cv.canvasy(0))
        cv.event_generate("<ButtonPress-1>", x=x, y=y)  # (a click: press and release on the row)
        cv.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.settle(0.1)
        self.assertEqual(sv.opened, "set_font")

    def test_narrow_note_puts_the_choice_under_the_name(self):
        nw, px = self.nw, self.app.px
        sv = self.open()
        cv, r = sv.list.cv, sv.list_rows["set_language"]
        seg = sv.lang_buttons["ko"].master

        def name_mid():                                 # (the name's middle on the screen: an item now)
            _x0, y0, _x1, y1 = cv.bbox(r.name)
            return cv.winfo_rooty() + (y0 + y1) / 2 - cv.canvasy(0)
        nw.win.geometry(f"{px(MIN_W)}x{px(400)}")     # (a screen too small for Settings' own size)
        self.settle()
        sv.list.layout(px(MIN_W) - px(40))              # (narrower than this screen leaves: the choice wraps)
        sv.list.show("set_language")
        self.settle()
        self.assertGreater(seg.winfo_rooty(), name_mid())
        nw.win.geometry(f"{px(420)}x{px(400)}")
        self.settle()
        self.assertLess(abs(seg.winfo_rooty() + seg.winfo_height() // 2 - name_mid()), px(6))

    def test_quick_rows_say_what_they_do(self):
        sv = self.open()
        self.assertEqual(sv.list_rows["set_motion"].help, tr("help_motion"))


class SettingsSizeTest(Case):
    """A small note opens Settings at SETTINGS_MIN_W x SETTINGS_MIN_H (the window only: its saved
    size and its place among the others stay), inside the screen, and is its size again after."""

    def small(self, x=200, y=200):
        nw, px = self.nw, self.app.px
        nw.set_size(px(MIN_W), px(MIN_H))
        self.settle()
        nw.win.geometry(f"+{x}+{y}")
        self.settle()
        return nw

    def box(self):
        w = self.nw.win
        return w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()

    def test_grows_and_comes_back(self):
        nw, px = self.small(), self.app.px
        saved = _pad_box(nw.pad)
        nw.show_settings()
        self.settle()
        x, y, w, h = self.box()
        self.assertGreaterEqual(w, px(SETTINGS_MIN_W))
        self.assertGreaterEqual(h, px(SETTINGS_MIN_H))
        self.assertEqual((x, y), saved[:2])                 # (room to the right and below: grows there)
        self.assertEqual(_pad_box(nw.pad), saved)           # the saved size never changes
        self.app.save_now(force=True)
        pad = next(p for p in NoteStore(Path(self.tmp.name)).load().pads if p.id == nw.pad.id)
        self.assertEqual((pad.width, pad.height), (saved[2] - saved[0], saved[3] - saved[1]))
        nw.go_back()
        self.settle()
        self.assertEqual(self.box(), (saved[0], saved[1], saved[2] - saved[0], saved[3] - saved[1]))

    def test_big_note_stays(self):
        nw, px = self.nw, self.app.px
        nw.set_size(px(SETTINGS_MIN_W) + px(40), px(SETTINGS_MIN_H) + px(40))
        self.settle()
        before = self.box()
        nw.show_settings()
        self.settle()
        self.assertEqual(self.box(), before)

    def test_bottom_right_corner_grows_inward(self):
        px = self.app.px
        _l, _t, right, bottom = self.app.area_of((1900, 1000, 1910, 1010))   # where notes may be
        nw = self.small(right - px(MIN_W), bottom - px(MIN_H))
        before = self.box()
        nw.show_settings()
        self.settle()
        x, y, w, h = self.box()
        self.assertEqual((x + w, y + h), (before[0] + before[2], before[1] + before[3]))   # far edges stay
        self.assertLess((x, y), before[:2])
        self.assertGreaterEqual(w, px(SETTINGS_MIN_W))
        nw.show_home()
        self.settle()
        self.assertEqual(self.box(), before)

    def test_top_left_corner_grows_outward(self):
        left, top, right, _b = self.app.area_of((0, 0, 10, 10))
        nw = self.small(left, top)
        before = self.box()
        nw.show_settings()
        self.settle()
        x, y, w, h = self.box()
        self.assertEqual((x, y), before[:2])
        self.assertLessEqual(x + w, right)

    def test_leaving_by_any_page_restores(self):
        nw, px = self.small(), self.app.px
        for leave in (nw.show_list, nw.show_home):
            nw.show_settings()
            self.settle()
            leave()
            self.settle()
            self.assertEqual(self.box()[2:], (px(MIN_W), px(MIN_H)), leave.__name__)

    def test_folding_in_settings_restores(self):
        nw = self.small()
        nw.show_settings()
        self.settle()
        nw.toggle_collapse(instant=True)
        self.settle()
        self.assertEqual(self.box()[2], self.app.px(MIN_W))
        self.assertFalse(nw._wide)



class EmptyTitleTest(Case):
    """The user's idea (2026-11-28): "(빈 메모)" in the list reads as greyed out, not as a title."""

    def test_empty_memo_title_is_muted(self):
        from store import Note
        nw = self.nw
        empty = self.app.add_note(Note(body="", style="image", images=["gone.png"]))   # (pictures only)
        named = self.app.add_note(Note(body="장보기"))
        nw.show_list()
        self.settle()
        k = card_colors(nw.frame, empty.color, nw.colors.bg)

        def title_fg(note):                 # (v1.2.8: a card is one canvas; its title an item on it)
            cv, _ = nw.list_view.cards[note.id]
            title = cv.lifts.title
            return str(cv.itemcget(title, "fill")).upper(), str(cv.itemcget(title, "text"))
        fg, text = title_fg(empty)
        self.assertEqual(text, tr("untitled"))
        self.assertEqual(fg, k.muted.upper())
        self.assertEqual(title_fg(named)[0], card_colors(nw.frame, named.color, nw.colors.bg).fg.upper())


class WideReviewTest(SettingsSizeTest):
    """The review of Settings' own size (2026-11-28): the bigger window never gets out of step."""

    def test_auto_layout_switch_in_settings(self):
        nw = self.small()
        nw.show_settings()
        self.settle()
        self.click(nw.settings_view.auto_switch)        # arrange() moves this very note
        self.settle(0.6)
        x0, y0, x1, y1 = _pad_box(nw.pad)
        if nw._wide:
            self.assertEqual(self.box(), tuple(nw._wide_box))
        else:
            self.assertEqual(self.box(), (x0, y0, x1 - x0, y1 - y0))
        self.click(nw.settings_view.auto_switch)
        self.settle(0.6)

    def test_a_click_keeps_it_wide(self):
        nw = self.small()
        nw.show_settings()
        self.settle()
        x, y = nw.row.winfo_rootx() + 30, nw.row.winfo_rooty() + 5
        nw.row.event_generate("<ButtonPress-1>", x=30, y=5, rootx=x, rooty=y)
        nw.row.event_generate("<ButtonRelease-1>", x=30, y=5, rootx=x, rooty=y)
        self.settle()
        self.assertTrue(nw._wide)

    def test_a_drag_keeps_it_wide(self):
        """The user: dragging a small note in Settings shrank the page. It moves as it is now, the
        pad under it, and Back puts the note where it was dragged."""
        nw = self.small()
        nw.show_settings()
        self.settle()
        wide = self.box()
        saved = _pad_box(nw.pad)
        x, y = nw.row.winfo_rootx() + 30, nw.row.winfo_rooty() + 5
        nw.row.event_generate("<ButtonPress-1>", x=30, y=5, rootx=x, rooty=y)
        for i in range(1, 7):
            nw.row.event_generate("<B1-Motion>", x=30 + 10 * i, y=5 + 6 * i,
                                  rootx=x + 10 * i, rooty=y + 6 * i, state=0x100)
            self.settle(0.03)
            self.assertTrue(nw._wide)
            self.assertEqual(self.box()[2:], wide[2:])          # never shrinks while it moves
        nw.row.event_generate("<ButtonRelease-1>", x=90, y=41, rootx=x + 60, rooty=y + 36)
        self.settle()
        self.assertTrue(nw._wide)
        self.assertEqual(self.box(), (wide[0] + 60, wide[1] + 36, *wide[2:]))
        self.assertEqual(_pad_box(nw.pad)[:2], (saved[0] + 60, saved[1] + 36))
        self.assertEqual(tuple(nw._wide_box), self.box())
        nw.go_back()
        self.settle()
        self.assertEqual(self.box(), (saved[0] + 60, saved[1] + 36, saved[2] - saved[0], saved[3] - saved[1]))

    def test_docked_calendar_keeps_it_wide(self):
        """The user's layout froze: with a docked calendar, a <Configure> came before the bigger
        size took, ended wide, and the pad saved Settings' size as its own."""
        nw = self.small(300, 200)
        nw.toggle_calendar()
        self.settle(0.6)
        self.assertIsNotNone(nw.calendar)
        saved = _pad_box(nw.pad)
        nw.show_settings()
        self.settle(0.6)
        self.assertTrue(nw._wide)
        self.assertEqual(self.box(), tuple(nw._wide_box))
        self.assertEqual(_pad_box(nw.pad), saved)
        nw.go_back()
        self.settle()
        self.assertEqual(self.box(), (saved[0], saved[1], saved[2] - saved[0], saved[3] - saved[1]))

    def test_expanding_its_calendar_keeps_it_wide(self):
        """The user: expanding the docked calendar while in Settings shrank the page."""
        nw = self.small(300, 200)
        nw.toggle_calendar()
        self.settle(0.6)
        saved = _pad_box(nw.pad)
        nw.show_settings()
        self.settle(0.6)
        self.assertTrue(nw._wide)
        wide = self.box()
        for _ in range(2):                              # big, then mini again
            nw.calendar.toggle_expand()
            self.settle(0.8)
            if _pad_box(nw.pad) == saved:               # (the note stayed: so does Settings' window)
                self.assertTrue(nw._wide)
                self.assertEqual(self.box(), wide)
            else:                                       # (it moved: big again once it is still)
                self.assertTrue(nw._wide)
                self.assertEqual(self.box()[2:], wide[2:])

    def test_its_calendar_moves_beside_the_settings_window(self):
        """The user: in Settings the bigger window sat on its own docked calendar, and expanding the
        calendar made no room. It moves beside the window seen (others stay), and comes back."""
        nw = self.small(300, 200)
        nw.toggle_calendar()
        self.settle(0.6)
        cal = nw.calendar
        home = tuple(cal.target_box)
        nw.show_settings()
        self.settle(0.8)
        self.assertTrue(nw._wide)
        x, y, w, h = self.box()

        def clear_of_window():
            b = cal.target_box
            return min(b[2], x + w) <= max(b[0], x) or min(b[3], y + h) <= max(b[1], y)
        self.assertTrue(clear_of_window(), (cal.target_box, self.box()))
        cal.toggle_expand()
        self.settle(1.0)
        self.assertTrue(cal.expanded)
        self.assertTrue(clear_of_window(), (cal.target_box, self.box()))
        self.assertEqual(self.box(), (x, y, w, h))                  # (Settings' window as it was)
        cal.toggle_expand()
        self.settle(1.0)
        nw.go_back()
        self.settle(1.0)
        self.assertEqual(tuple(cal.target_box), home)               # back beside the note itself

    def test_bottom_corner_calendar_comes_back_beside_it(self):
        """The corners check (2026-11-28): bottom left, expanded in Settings, then Back: it stays big on its
        side, beside the note (the pair rises to make room), never hopping above it or standing off;
        back to mini, both are where they were."""
        nw, px = self.nw, self.app.px
        nw.set_size(px(MIN_W), px(MIN_H) + px(80))
        self.settle()
        area = self.app.area_of(_pad_box(nw.pad))
        nw.win.geometry(f"+{area[0] + px(8)}+{area[3] - px(8) - nw.pad.height}")
        self.settle()
        nw.toggle_calendar()
        self.settle(0.6)
        cal = nw.calendar
        home, side = tuple(cal.target_box), nw.pad.calendar_side
        nw.show_settings()
        self.settle(0.8)
        cal.toggle_expand()
        self.settle(1.0)
        nw.go_back()
        self.settle(1.2)
        self.assertEqual(nw.pad.calendar_side, side)
        self.assertTrue(cal.expanded)
        b, n = tuple(cal.target_box), _pad_box(nw.pad)
        self.assertEqual(b[0], n[2] + self.app._gap())              # docked against it, top-aligned
        self.assertEqual(b[1], n[1])
        self.assertLessEqual(b[3], area[3])                         # on the screen
        cal.toggle_expand()
        self.settle(1.2)
        self.assertEqual(tuple(cal.target_box), home)

    def test_expanding_near_the_bottom_makes_room(self):
        """The user: expanding the calendar in a corner was blocked (no room below on its side: it
        stayed mini). The pair rises just enough; back to mini, both come down where they were."""
        nw, px = self.nw, self.app.px
        nw.set_size(px(MIN_W), px(MIN_H) + px(80))
        self.settle()
        area = self.app.area_of(_pad_box(nw.pad))
        nw.win.geometry(f"+{area[0] + px(8)}+{area[3] - px(8) - nw.pad.height}")
        self.settle()
        nw.toggle_calendar()
        self.settle(0.6)
        cal = nw.calendar
        note0, cal0 = _pad_box(nw.pad), tuple(cal.target_box)
        cal.toggle_expand()
        self.settle(1.2)
        self.assertTrue(cal.expanded)
        n, b = _pad_box(nw.pad), tuple(cal.target_box)
        self.assertLess(n[1], note0[1])                         # it rose
        self.assertLessEqual(b[3], area[3])                     # the big calendar on the screen
        self.assertEqual(b[1], n[1])                            # docked, top-aligned
        cal.toggle_expand()
        self.settle(1.2)
        self.assertEqual((_pad_box(nw.pad), tuple(cal.target_box)), (note0, cal0))

    def test_expanding_by_the_left_edge_makes_room(self):
        """The user's recording: the calendar docked on the left of a note near the screen's left edge
        did not expand (no room for big there). The pair slides in, at home and in Settings."""
        nw, px = self.nw, self.app.px
        nw.set_size(px(MIN_W), px(MIN_H) + px(110))
        self.settle()
        area = self.app.area_of(_pad_box(nw.pad))
        nw.win.geometry(f"+{area[0] + px(240)}+{area[1] + px(10)}")
        self.settle()
        nw.pad.calendar_side = "left"
        nw.toggle_calendar()
        self.settle(0.6)
        cal = nw.calendar
        self.assertEqual(nw.pad.calendar_side, "left")
        note0, cal0 = _pad_box(nw.pad), tuple(cal.target_box)
        cal.toggle_expand()
        self.settle(1.2)
        self.assertTrue(cal.expanded)
        self.assertGreaterEqual(cal.target_box[0], area[0])
        self.assertEqual(cal.target_box[2] + self.app._gap(), _pad_box(nw.pad)[0])   # docked on its left
        cal.toggle_expand()
        self.settle(1.2)
        self.assertEqual((_pad_box(nw.pad), tuple(cal.target_box)), (note0, cal0))
        nw.show_settings()                              # in Settings: its window slides in instead
        self.settle(0.8)
        cal.toggle_expand()
        self.settle(1.2)
        self.assertTrue(cal.expanded)
        x, y, w, h = self.box()
        self.assertGreaterEqual(cal.target_box[0], area[0])
        self.assertEqual(cal.target_box[2] + self.app._gap(), x)
        self.assertEqual(_pad_box(nw.pad), note0)       # (the note's own place is kept)

    def test_folded_note_widens_after_unfolding(self):
        nw = self.small()
        nw.toggle_collapse(instant=True)
        self.settle()
        nw.show_settings()
        pump(self.app, lambda: nw._wide, timeout=3)          # (once the unfold is over: slower under load)
        self.settle()
        self.assertFalse(nw.pad.collapsed)
        self.assertTrue(nw._wide)
        self.assertGreaterEqual(self.box()[2], self.app.px(SETTINGS_MIN_W))

    def test_back_lays_the_note_out_for_its_size(self):
        nw = self.small()
        nw.show_settings()
        self.settle()
        sizes = []
        real = nw._sized
        nw._sized = lambda w, h=None: (sizes.append((w, h)), real(w, h))[1]
        nw.go_back()
        self.settle()
        x0, y0, x1, y1 = _pad_box(nw.pad)
        self.assertIn((x1 - x0, y1 - y0), sizes)


class ClearCardsTest(Case):
    """Settings, clear cards (the user's pick, 2026-11-28): cards read on a pale note, the chosen choice
    is a raised chip, a switch that is on takes the theme's colour, the memo actions are rows."""

    def open(self):
        self.nw.show_settings()
        self.settle()
        return self.nw.settings_view

    def test_cards_read_on_a_pale_note(self):
        from ui_common import contrast
        for color in ("#FFF4A3", "#FFFFFF", "#2E2E2E"):
            self.nw.set_color(color)
            sv = self.open()
            k = sv._card_colors()
            cv = sv.list.cv
            _cap, edge, card, _strips, _keys = sv.list.groups[0]     # (a 1 px edge round each card)
            self.assertEqual(cv.coords(card)[0] - cv.coords(edge)[0], self.app.px(1))
            self.assertEqual(cv.itemcget(edge, "fill").upper(), k.edge.upper())
            self.assertGreaterEqual(contrast(self.nw.win, k.edge, self.nw.colors.bg), 1.2, color)
            self.nw.go_back()
            self.settle()

    def test_chosen_choice_is_raised(self):
        sv = self.open()
        chosen = sv.motion_buttons[self.app.clock.mode]
        other = next(b for m, b in sv.motion_buttons.items() if m != self.app.clock.mode)
        self.assertNotEqual(str(chosen.cget("bg")), str(other.cget("bg")))
        self.assertNotEqual(str(chosen.cget("highlightbackground")), str(chosen.cget("bg")))   # (its edge)

    def test_trimmed_list(self):
        """v1.2.6 (the user's trim): no Memos card (export is on the folder page, the bin in the note
        menu); the cursor's choice on the theme page; General split, Help and app apart."""
        sv = self.open()
        self.assertEqual(sv.action_rows, [])
        self.assertNotIn("set_cursor", sv.list_rows)
        groups = dict(SETTING_GROUPS)
        self.assertEqual(groups["grp_help"], ("set_keys", "set_tour", "set_folder", "set_report", "set_update"))
        self.assertIn("set_group_drag", groups["grp_place"])
        sv.open("set_theme_color", animated=False)
        self.settle(0.2)
        self.click(sv.cursor_buttons["text"])
        self.assertEqual(self.app.prefs.cursor_color, "text")
        sv.close(animated=False)
        sv.open("set_folder", animated=False)
        self.settle(0.2)
        self.assertIn(tr("set_export"), [str(b.cget("text")) for b in sv.flat if b.winfo_exists()])


class SettingsPagesTest(Case):
    """The pages redesign (2026-11-28, from the mockups the user approved): one shape for every page,
    made when first opened; the pinned count is a stepper in the list."""

    def open(self):
        self.nw.show_settings()
        self.settle()
        return self.nw.settings_view

    def test_pages_are_made_when_opened(self):
        sv = self.open()
        self.assertEqual(dict(sv.pages), {})                     # the list only, at first
        sv.open("set_font", animated=False)
        self.settle(0.1)
        self.assertEqual(set(dict(sv.pages)), {"set_font"})

    def test_every_page_has_its_icon_title_and_a_card(self):
        import settings_pages
        sv = self.open()
        for key in settings_pages.PAGE_KEYS:
            sv.open(key, animated=False)
            self.settle(0.05)
            icon, title, words = sv.heroes[key]
            self.assertTrue(str(icon.cget("image")), key)
            self.assertTrue(title.cget("text").startswith(tr(key)), key)
            self.assertTrue(words.cget("text"), key)
            page = str(sv.pages[key])                   # (a card of its own: v1.2.14 pages are made ahead,
            self.assertTrue(any(str(card).startswith(page + ".") for card, _s in sv.cards), key)   # not at opening)
            sv.close(animated=False)
        self.assertFalse(sv.has_page("set_pin_limit"))           # (no page: a stepper in its row)

    def test_pinned_count_steps_in_its_row(self):
        sv = self.open()
        limit = self.app.prefs.pin_limit
        sv.list.show("set_pin_limit")                   # (v1.2.14: a control shows only once in view)
        self.settle(0.05)
        sv.pin_step.plus.event_generate("<ButtonRelease-1>")
        self.settle(0.05)
        self.assertEqual(self.app.prefs.pin_limit, min(limit + 1, sv.pin_step.hi))
        self.assertEqual(sv.pin_step.num.cget("text"), str(self.app.prefs.pin_limit))

    def test_pinned_count_shows_the_same_in_every_settings(self):
        """v1.2.26 (review): the count raised in one note's Settings showed the old one in another's, and
        stepping from there brought it down again (unpinning memos)."""
        sv = self.open()
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        other.show_settings()
        self.settle()
        sv2 = other.settings_view
        limit = self.app.prefs.pin_limit
        sv.list.show("set_pin_limit")
        self.settle(0.05)
        sv.pin_step.plus.event_generate("<ButtonRelease-1>")
        self.settle(0.05)
        self.assertEqual(self.app.prefs.pin_limit, limit + 1)
        self.assertEqual(sv2.pin_step.value, limit + 1)
        sv2.list.show("set_pin_limit")
        self.settle(0.05)
        sv2.pin_step.plus.event_generate("<ButtonRelease-1>")
        self.settle(0.05)
        self.assertEqual(self.app.prefs.pin_limit, limit + 2)    # (from what it shows, which is the count)

    def test_transparency_preview_keeps_one_picture(self):
        """v1.2.26 (review): every value the slider passed kept its own preview picture for good (up to 91
        per note colour, ~190 KB each at 150 %). One picture, drawn again in place."""
        sv = self.open()
        sv.open("set_transparency", animated=False)
        self.settle(0.1)
        kept = self.app.icons._photos
        first = None
        for t in range(0, 91, 3):
            self.app.set_transparency(t)
            self.settle(0.01)
            if first is None:
                first = sv._alpha_shown._photo
        self.assertLessEqual(len([k for k in kept if k and k[0] == "alpha_preview"]), 1)
        shown = sv._alpha_shown._photo
        self.assertEqual(str(sv._alpha_shown.cget("image")), str(shown))
        self.assertEqual(shown.width(), first.width())
        def pixel():
            return str(self.app.root.tk.call(str(sv._alpha_shown._photo), "get", self.app.px(100), self.app.px(40)))
        self.app.set_transparency(0)                        # (it shows the value: the note's patch changed)
        self.settle(0.01)
        r1 = pixel()
        self.app.set_transparency(90)
        self.settle(0.01)
        self.assertNotEqual(r1, pixel())

    def test_top_bar_names_the_open_page(self):
        sv, nw = self.open(), self.nw
        sv.open("set_snap", animated=False)
        self.settle(0.05)
        shown = [nw.row.itemcget(i, "text") for i in nw.row.find_withtag("text")]
        self.assertIn(tr("set_snap").split(" (")[0], shown[0])
        sv.close(animated=False)
        self.settle(0.05)
        shown = [nw.row.itemcget(i, "text") for i in nw.row.find_withtag("text")]
        self.assertEqual(shown[0], tr("title_settings"))

    def test_minimize_rows_choose(self):
        sv = self.open()
        sv.open("set_minimize", animated=False)
        self.settle(0.05)
        row, widgets, check = sv.min_rows["sticker"]
        row.event_generate("<ButtonRelease-1>")
        self.settle(0.1)
        self.assertEqual(self.app.prefs.minimize_style, "sticker")
        self.assertTrue(str(check.cget("image")))
        self.assertFalse(str(sv.min_rows["bar"][2].cget("image")))

    def test_transparency_preview_follows(self):
        sv = self.open()
        sv.open("set_transparency", animated=False)
        self.settle(0.05)
        def pixel():                        # (v1.2.26: one picture drawn again in place: what it shows)
            return str(self.app.root.tk.call(str(sv._alpha_shown._photo), "get", self.app.px(100), self.app.px(40)))
        before = pixel()
        self.app.set_transparency(40)
        self.settle(0.1)
        self.assertEqual(sv.alpha_box.var.get(), "40")
        self.assertNotEqual(pixel(), before)


class ChipHoverTest(Case):
    def test_chip_stronger_under_hover(self):
        nw = self.nw
        nw.toggle_pin()
        self.settle(0.1)
        b = nw.btn_pin
        b._hover_to(True)
        self.assertEqual(str(b.photo), str(chip_photo(self.app, b.glyph, b._on_fg, b._on_hover, b.box)))
        b._hover_to(False)
        self.assertEqual(str(b.photo), str(chip_photo(self.app, b.glyph, b._on_fg, b._on_bg, b.box)))



class NoResizeInSettingsTest(Case):
    """The user (2026-11-28): Settings has its own size; the note is not resized there."""

    def test_no_grip_on_settings(self):
        nw = self.nw
        self.assertTrue(nw.grip.winfo_ismapped())
        nw.show_settings()
        self.settle()
        self.assertFalse(nw.grip.winfo_ismapped())
        nw.go_back()
        nw.show_home()
        self.settle()
        self.assertTrue(nw.grip.winfo_ismapped())
        nw.show_list()
        self.settle()
        self.assertEqual(bool(nw.grip.winfo_ismapped()), nw._grip_near())    # (pages: only at the corner, v1.2.5)


if __name__ == "__main__":
    unittest.main()
