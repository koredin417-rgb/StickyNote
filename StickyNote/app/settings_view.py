"""Settings in a note: its list of settings and their pages (SettingsPages), the tables they are made
from, and the switch (split from ui_views.py, v1.2.25)."""
from __future__ import annotations

import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import colorchooser, filedialog
import texts
import version
from store import BIN_DAY_CHOICES, PIN_LIMIT_MAX
from texts import tr
from settings_list import SettingsList  # noqa: E402  (Settings' list, drawn on one canvas)
from settings_pages import SettingsPages  # noqa: E402  (the pages of Settings, made when opened)
from ui_common import *  # noqa: F401,F403
from list_cards import *  # noqa: F401,F403


# --------------------------------------------------------------------------- settings page
SETTING_GROUPS = (
    ("grp_memo", ("set_color", "set_font")),
    ("grp_look", ("set_default_color", "set_theme_color", "set_transparency")),     # (the cursor: on the theme page)
    ("grp_place", ("set_snap", "set_auto_layout", "set_group_drag", "set_rail_hide", "set_minimize", "set_motion")),
    ("grp_general", ("set_language", "set_date_format", "set_pin_limit", "set_bin_days")),
    ("grp_help", ("set_keys", "set_tour", "set_folder", "set_report", "set_update")),   # (v1.2.6: General
                                                                                        # split in two; the
                                                                                        # version last)
)


# Keys and gestures (U1): (the key, what it does) and (the gesture, what it does)
GESTURE_ROWS = (
    ("gest_fold", "keys_fold"), ("gest_menu", "keys_menu"), ("gest_text_menu", "keys_text_menu"),
    ("gest_alt", "keys_alt"), ("gest_snap_resize", "keys_snap_resize"), ("gest_cal_click", "keys_cal_click"),
    ("gest_cal_day", "keys_cal_day"), ("gest_cal_span", "keys_cal_span"), ("gest_cal_move", "keys_cal_move"),
    ("gest_color", "keys_color"),
)


SETTING_HELP = {
    "set_color": "help_color", "set_font": "help_font", "set_default_color": "help_default_color",
    "set_theme_color": "help_theme_color", "set_cursor": "help_cursor", "set_transparency": "help_transparency",
    "set_snap": "help_snap", "set_auto_layout": "help_auto_layout", "set_rail_hide": "help_rail_hide", "set_minimize": "tip_minimize_style", "set_motion": "help_motion",
    "set_language": "help_language", "set_date_format": "help_date_format", "set_pin_limit": "help_pin_limit",
    "set_bin_days": "help_bin_days", "set_keys": "help_keys", "set_tour": "help_tour", "set_folder": "help_folder",
    "set_update": "help_update", "set_group_drag": "help_group_drag", "set_report": "help_report",
}


# Settings C (2026-11-28): each row's icon (Segoe Fluent), and the rows whose choice is in the row
SETTING_ICONS = {
    "set_color": "\ue790", "set_font": "\ue8d2", "set_default_color": "\ue771", "set_theme_color": "\ue7a1",
    "set_cursor": "\ue933", "set_transparency": "\ue746", "set_snap": "\ue71b", "set_auto_layout": "\ue8a9",
    "set_minimize": "\ue921", "set_motion": "\ue9f3", "set_language": "\ue775", "set_date_format": "\ue787",
    "set_pin_limit": "\ue718", "set_bin_days": "\ue74d", "set_keys": "\ue765", "set_folder": "\ue8b7",
    "set_update": "\ue896", "set_rail_hide": "\ue8a0", "set_tour": "\ue897", "set_group_drag": "\ue7c2",
    "set_report": "\ued15",
}


QUICK = ("set_language", "set_motion", "set_bin_days", "set_auto_layout", "set_group_drag", "set_rail_hide",
         "set_pin_limit")   # (the pinned count: − n + in its row, no page of its own)


# Settings, clear cards (2026-11-28, the user's pick): every card reads on any note colour
SET_CARD_LIFT = (0.62, 0.08)     # a card: the page mixed this far toward white (light page, dark page)


SET_CARD_EDGE = 0.16             # ... ringed 1 px in the page mixed this far toward its ink


SET_ROW_HOVER = 0.06             # a row under the mouse: the card this far toward its ink


SET_CHOICE_LIFT = (0.75, 0.16)   # the choice in use: a raised chip, the card toward white (light, dark)


UPDATE_NOTE_LINES = 12           # the release notes on the Update page: longer ones are cut with …


SETTING_COLORS = {"set_color": "memo", "set_default_color": "default", "set_theme_color": "theme"}


SETTING_SLIDE_MS = anim.LONG     # a setting's page slides in over the list


class Switch(tk.Label):
    """An on/off switch (Settings C: auto layout). A click calls ``command(not on)``; ``set`` shows a
    state (the picture comes from switch_photo's cache)."""

    def __init__(self, master, app, command):
        super().__init__(master, bd=0, cursor="hand2")
        self.app, self.command, self.on = app, command, False
        self.bind("<ButtonRelease-1>", lambda e: self.command(not self.on))

    def set(self, on, ink, pale, bg):
        """On: an ``ink`` track with a ``pale`` knob. Off: a ``pale`` track ringed in ``ink`` with an
        ``ink`` knob (an off switch never reads as on: Windows' own look)."""
        self.on = bool(on)
        photo = (switch_photo(self.app, True, ink, pale) if self.on
                 else switch_photo(self.app, False, pale, ink, outline=ink))
        self.configure(bg=bg, image=photo)


class SettingsView(SettingsPages):
    def __init__(self, nw: NoteWindow):
        self.nw, self.app = nw, nw.app
        px = self.app.px
        self._syncing = False
        self.frame = tk.Frame(nw.views, bd=0)
        # two pages over each other: the list of settings, and one setting opened from it
        self.list_area = ScrollArea(self.frame, self.app)
        self.list_area.canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.detail_area = ScrollArea(self.frame, self.app)
        self.area = self.list_area
        self.opened: str | None = None          # the setting open now (a SETTING_ROWS key)
        self._page_u = 0.0                      # 0: the list shows, 1: a setting's page (_slide_page)
        self.labels, self.flat, self.muted = [], [], []
        self.key_chips = []                     # the keys on the Keys and gestures page
        self.pages: dict = {}                   # key -> its page in detail_area
        self.quick: dict = {}                   # key -> the choice in its row (QUICK)
        self.cards: list = []                   # (card, its strips): one a group
        self.segs: list = []                    # the quick choices' wells
        self.lines = []                         # thin lines under the rows
        pad = dict(padx=px(14))

        self._init_pages()                     # (pages are made when first opened: settings_pages)

        # ---- the list: a row per setting with its value now, in groups, on one canvas (v1.2.14:
        # some 170 widgets took Tk 130-210 ms to lay out at each opening, the user: it stuttered)
        self.list = SettingsList(self, self.list_area, SETTING_GROUPS, QUICK, SETTING_COLORS, SETTING_ICONS,
                                 SETTING_HELP, self._quick_row_control,
                                 lambda key: tr(key).split(" (")[0] if key != "set_language" else tr(key))
        # (v1.2.6, the user's trim: no Memos card. Export is on the memo folder's page; this memo to the
        # bin is in the note menu and Ctrl+D, not a fourth time here)
        self.action_rows = []
        self.rule = None

    def release(self):
        """The window closes: the Updater must not keep this page (and its window) alive."""
        updater = self.__dict__.get("_updater")
        if updater is not None:
            try:
                updater.listeners.remove(self._sync_update)
            except ValueError:
                pass

    # -- the list and opening one setting
    @property
    def list_rows(self) -> dict:
        """key -> its row on the list's canvas (settings_list.Row)."""
        return self.list.rows

    def _quick_row_control(self, master, key):
        control = self.quick[key] = self._quick_control(master, key)
        return control

    def _quick_control(self, row, key):
        """A QUICK setting's choice: a small well of choices (the one in use stands out: sync), or the
        auto layout switch."""
        px = self.app.px
        if key == "set_auto_layout":
            self.auto_switch = Switch(row, self.app, self.app.set_auto_layout)
            return self.auto_switch
        if key == "set_rail_hide":
            self.rail_switch = Switch(row, self.app, self.app.set_rail_hide)
            return self.rail_switch
        if key == "set_group_drag":         # (v1.2.6: from the note menu)
            self.group_switch = Switch(row, self.app, self.app.set_group_drag)
            return self.group_switch
        if key == "set_pin_limit":
            self.pin_step = Stepper(row, self.app, 0, PIN_LIMIT_MAX, self.app.set_pin_limit)
            return self.pin_step
        return self._choice_seg(row, key)

    def _choice_seg(self, row, key):
        """A small well of choices for ``key`` (the one in use stands out: sync)."""
        px = self.app.px
        seg = tk.Frame(row, bd=0)            # (v1.2.6, item 11: no square well; the chips are round)
        self.segs.append(seg)
        options = {
            "set_language": [(code, name, lambda c=code: self._choose_language(c)) for code, name in texts.LANGUAGES],
            "set_cursor": [(m, tr(f"cursor_{m}"), lambda m=m: self.app.set_cursor_mode(m)) for m in ("opposite", "text")],
            "set_motion": [(m, tr(f"motion_{m}"), lambda m=m: self.app.set_motion(m)) for m in ("full", "reduced", "off")],
            "set_bin_days": [(d, tr("bin_day_choice", n=d), lambda d=d: self.app.set_bin_days(d))
                             for d in BIN_DAY_CHOICES],
        }[key]
        buttons = {}
        for i, (value, label, command) in enumerate(options):
            b = FlatButton(seg, label, command)
            b.configure(padx=px(6), pady=px(1))
            b.pack(side="left", padx=(px(3) if i else 0, 0))
            buttons[value] = b
            self.flat.append(b)
        setattr(self, {"set_language": "lang_buttons", "set_cursor": "cursor_buttons", "set_motion": "motion_buttons",
                       "set_bin_days": "bin_buttons"}[key], buttons)
        return seg

    def _well(self, c, k):
        """The quick choices' well: the card a step toward its ink (on a dark card too)."""
        return _mix(self.frame, k.rest, c.fg, 0.09)

    def _card_colors(self):
        """The cards' colours (clear cards): a surface a set step off the page with a 1 px edge, so a
        card reads on a pale note too (the list's recipe left 1.05:1 on yellow), and a hover tint."""
        c = self.nw.colors
        key = ("settings", str(c.bg).upper(), str(c.fg).upper())
        k = _CARD_COLORS.get(key)
        if k is None:
            base = card_colors(self.frame, self.nw.note.color, c.bg)
            dark = luminance(self.frame, c.bg) < 0.18
            rest = _mix(self.frame, c.bg, "#FFFFFF", SET_CARD_LIFT[1] if dark else SET_CARD_LIFT[0])
            lit = _mix(self.frame, rest, c.fg, SET_ROW_HOVER)
            muted = readable(self.frame, c.muted, lit, TEXT_CONTRAST)
            edge = _mix(self.frame, c.bg, c.fg, SET_CARD_EDGE)
            k = _CARD_COLORS[key] = base._replace(rest=rest, lit=lit, muted=muted, edge=edge)
        return k

    def _choice_colors(self, c, track):
        """A choice row's colours: (track, the chosen chip, its 1 px edge). The one in use is raised: a
        lighter chip with an edge on the darker track (it read as pressed when it was darker)."""
        dark = luminance(self.frame, track) < 0.18
        chip = _mix(self.frame, track, "#FFFFFF", SET_CHOICE_LIFT[1] if dark else SET_CHOICE_LIFT[0])
        return track, chip, _mix(self.frame, track, c.fg, 0.22)

    def _paint_choices(self, buttons, now, track):
        c = self.nw.colors
        track, chip, edge = self._choice_colors(c, track)
        for value, b in buttons.items():
            chosen = value == now
            b._bg = chip if chosen else track
            b.configure(bg=b._bg, font=ui_font(9, chosen), highlightthickness=self.app.px(1),
                        highlightbackground=edge if chosen else track, highlightcolor=edge if chosen else track)

    def _value_text(self, key) -> str:
        n, p, prefs = self.nw.note, self.nw.pad, self.app.prefs
        if key in SETTING_COLORS:
            color = self._shown_color(SETTING_COLORS[key])
            name = next((nm for nm, c in PALETTE if c.upper() == color), None)
            return tr(f"color_{name.lower()}") if name else color
        return {
            "set_font": lambda: f"{n.font_family} {n.font_size}",
            "set_cursor": lambda: tr(f"cursor_{prefs.cursor_color}"),
            "set_transparency": lambda: f"{p.transparency}%",
            "set_snap": lambda: tr("snap_off") if prefs.snap_gap is None else f"{prefs.snap_gap}px",
            "set_auto_layout": lambda: tr("auto_on" if prefs.auto_layout else "auto_off"),
            "set_minimize": lambda: tr(f"min_{prefs.minimize_style}"),
            "set_motion": lambda: tr(f"motion_{self.app.clock.mode}"),
            "set_language": lambda: dict(texts.LANGUAGES).get(texts.language(), ""),
            "set_date_format": lambda: texts.day_label(date.today(), texts.date_format()),
            "set_pin_limit": lambda: str(prefs.pin_limit),
            "set_bin_days": lambda: tr("bin_day_choice", n=prefs.bin_days),
            "set_keys": lambda: "",
            "set_tour": lambda: "",
            "set_rail_hide": lambda: "",
            "set_group_drag": lambda: "",
            "set_folder": lambda: Path(self.app.store.folder).name,
            "set_update": lambda: f"v{version.VERSION}",
            "set_report": lambda: "",
        }[key]()

    def _shown_color(self, which):
        """The color in use: no theme color chosen means the default memo color (App.theme_colors)."""
        prefs = self.app.prefs
        if which == "theme":
            return (prefs.theme_color or prefs.default_color or PALETTE[0][1]).upper()
        return self._current(which) or PALETTE[0][1].upper()

    def _sync_rows(self):
        self.list.sync_values(self._value_text, lambda key: self._shown_color(SETTING_COLORS[key]),
                              self._card_colors())

    def open(self, key, animated=True):
        """One setting's page slides in from the right over the list, which steps back a little
        (``animated`` False: it is just there, as from ⋯ > Keys and gestures)."""
        if getattr(self, "recording", None) is not None:    # (choosing a key: it stops, v1.2.18)
            self._rec_stop()
        if key == "set_tour":                # (an action, no page: the tour again, on the memo)
            self.nw.show_home()
            self.app.start_tour(replay=True)
            return
        if self.opened is not None or not self.has_page(key):
            return
        before = self.nw._page_area_picture()   # (the list as it shows: the picture that slides away)
        self.pages[key]                         # (made now, the first time)
        self.opened = key
        self.nw._draw_row()                     # (the top bar shows its name)
        for k, p in self.pages.items():
            if k != key:
                p.pack_forget()
        self.pages[key].pack(fill="x")
        self.detail_area.to_top()
        lst, det = self.list_area.canvas, self.detail_area.canvas
        anim.clock_of(self.frame).stop(self.frame, "place:settings")
        self._page_u = 1.0                      # the page in place at once, under a picture of the list
        det.place(relx=0, rely=0, relwidth=1, relheight=1)      # that slides away and fades (the note's
        tk.Misc.tkraise(det)                                   # own page change): one picture moves, not
        lst.place_forget()                                     # the ~150 widgets of the list (the user: it
        if animated and before is not None:                    # was very jittery; frames of 70-270 ms)
            self.nw._drill(before, True)       # (one running: its picture taken over, not ended first)       # (drill-in: the user's pick, v1.2.14)

    def close(self, animated=True):
        """Back to the list (the back arrow, Esc). True if a setting was open."""
        if self.opened is None:
            return False
        before = self.nw._page_area_picture() if animated else None    # (the page as it shows)
        self.opened = None
        self.nw._draw_row()
        self._sync_rows()
        lst, det = self.list_area.canvas, self.detail_area.canvas
        anim.clock_of(self.frame).stop(self.frame, "place:settings")
        self._page_u = 0.0                      # the list back at once, the page's picture going away
        lst.place(relx=0, rely=0, relwidth=1, relheight=1)
        tk.Misc.tkraise(lst)
        det.place_forget()
        if before is not None:
            self.nw._drill(before, False)       # (drill-in: the user's pick, v1.2.14)
        return True

    def reset(self):
        """The list, from its top: how the page opens."""
        self.close(animated=False)
        lst = self.list_area.canvas
        anim.clock_of(self.frame).stop(self.frame, "place:settings")
        self._page_u = 0.0
        lst.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.detail_area.canvas.place_forget()
        self.list_area.to_top()

    def wheel(self, event):
        (self.detail_area if self.opened else self.list_area).wheel(event)

    # -- palettes: 10 colors and 4 personal ones
    def _sync_warning(self, which):
        warn, words, switch, tip, box, pad = self.warnings[which]
        color = self._current(which)
        if not color or not needs_tint(self.frame, color):
            warn.pack_forget()
            return
        kept = color in Colors.solid
        words.configure(text=tr("solid_kept" if kept else "solid_tinted"))
        switch.configure(text=tr("use_tint" if kept else "keep_solid"))
        tip.text = tr("tip_solid", ratio=f"{text_contrast(self.frame, color):.1f}")
        warn.pack(fill="x", after=box, pady=(0, self.app.px(4)), **pad)

    def _toggle_solid(self, which):
        color = self._current(which)
        if color:
            self.app.keep_solid_color(color, keep=color not in Colors.solid)

    def _current(self, which):
        prefs = self.app.prefs
        color = {"memo": self.nw.note.color, "default": prefs.default_color, "theme": prefs.theme_color}[which]
        return (color or "").upper()

    def _pick(self, which, color):
        if which == "memo":
            self.nw.set_color(color)
        elif which == "theme":
            self.app.set_theme_color(color)
        else:
            self.app.set_default_color(color)

    def _ask(self, color):
        _rgb, hexv = colorchooser.askcolor(color=color or PALETTE[0][1], parent=self.nw.win,
                                           title=tr("set_custom_color"))
        return hexv.upper() if hexv else None

    def custom_click(self, which, i):
        """A personal-color square: the + box adds a color (in order, up to four); a
        filled one is used; clicking the one in use again changes it to a new color."""
        colors = self.app.prefs.custom_colors
        if i < len(colors):
            if colors[i] != self._current(which):
                self._pick(which, colors[i])
                return
            new = self._ask(colors[i])
            if new:
                self.app.replace_custom_color(i, new)
                self._pick(which, new)
            return
        new = self._ask(self._current(which))
        if new and self.app.add_custom_color(new) is not None:
            self._pick(which, new)

    def _custom_menu(self, event, which, i):
        if i >= len(self.app.prefs.custom_colors):
            return

        def change():
            new = self._ask(self.app.prefs.custom_colors[i])
            if new:
                self.app.replace_custom_color(i, new)
                self._pick(which, new)
        (PopupMenu(self.app, self.frame, self.nw.colors)
         .add(tr("menu_change_color"), change)
         .add(tr("menu_remove_color"), lambda: self.app.remove_custom_color(i), danger=True)
         .popup(event.x_root, event.y_root))

    def _sync_palette_steps(self, which):
        """_sync_palette a few swatches a step (a generator: a colour page made ahead, v1.2.17)."""
        from settings_pages import SWATCHES_A_STEP
        basic, custom = self.palettes[which]
        current = self._current(which)
        for i, (cv, color) in enumerate(basic):
            if i and i % SWATCHES_A_STEP == 0:
                yield
            self._draw_swatch(cv, color, color.upper() == current)
        yield
        colors = self.app.prefs.custom_colors
        for i, cv in enumerate(custom):
            if i < len(colors):
                self._draw_swatch(cv, colors[i], colors[i] == current)
                cv.configure(cursor="hand2")
            else:
                self._draw_empty(cv, add=i == len(colors))
        self._sync_warning(which)

    def make_ahead(self):
        """The list showing and the app quiet: its pages made, one at a time (a page made at its first
        opening was 23 ms of the 95 before the drill's first frame, timed on the user's desktop,
        v1.2.14), a piece of one a quiet moment (AHEAD_PIECE_MS: the keys page was ~65 ms in one go,
        v1.2.17). Unseen: made, not packed. They go with the view (_free_settings)."""
        if getattr(self, "_ahead_asked", False):
            return
        self._ahead_asked = True
        import weakref
        ref = weakref.ref(self)             # (not holding a closed note's view till the app is quiet)
        self.app.clock.idle(lambda: ref() is not None and ref()._make_next())

    def _make_next(self):
        self._ahead_asked = False
        if self.nw._settings_view is not self or self.nw.view != "settings" or self.nw._closing:
            return
        from settings_pages import AHEAD_PIECE_MS
        for key in self.list.rows:
            if self.has_page(key) and not self.page_made(key):
                try:
                    done = self.make_some(key, AHEAD_PIECE_MS)
                except (KeyError, tk.TclError):
                    return
                import weakref              # (the next page soon: 80 ms on if nothing moves, else when quiet;
                ref = weakref.ref(self)     # the rest of this one when next quiet, a press handled between)
                if done:
                    self.app.root.after(80, lambda: ref() is not None and ref()._next_soon())
                else:
                    self.app.clock.quiet(lambda: ref() is not None and ref()._next_soon())
                return

    def _next_soon(self):
        if self.app.clock.busy:
            self.make_ahead()
        else:
            self._make_next()

    def sync(self):
        self.make_ahead()
        self._syncing = True
        try:
            c = self.nw.colors
            prefs = self.app.prefs
            k = self._card_colors()
            self._sync_choices(c, k)
            self.pin_step.set(prefs.pin_limit)
            accent = readable(self.frame, accent_color(self.frame, self.nw.note.color, k.rest),
                              k.rest, MARK_CONTRAST)    # on: the note's own colour, deep (v1.2.7, the user's
                                                        # pick A; the theme's opposite clashed on a mint note)
            white = contrast(self.frame, accent, "#FFFFFF") >= MARK_CONTRAST     # (Windows' own: a white knob
            knob = "#FFFFFF" if white else "#202020"                             # on the accent, where it reads)
            off = readable(self.frame, c.muted, k.rest, MARK_CONTRAST)     # off: a quieter ring and knob
            for switch, on in ((self.auto_switch, prefs.auto_layout), (self.rail_switch, bool(prefs.rail_hide)),
                               (self.group_switch, bool(prefs.group_drag))):
                switch.set(on, ink=accent if on else off, pale=knob if on else k.rest, bg=k.rest)
            self._sync_rows()
            self._sync_pages()
            self.frame.after_idle(self.list.layout)      # (a bold choice is wider: it may not fit now)
        finally:
            self._syncing = False

    def _sync_choices(self, c, k):
        """The chosen one of each row of choices marked (language, cursor, bin, animations)."""
        prefs = self.app.prefs
        well = self._well(c, k)
        for buttons, now in ((self.lang_buttons, texts.language()),
                             (self.__dict__.get("cursor_buttons", {}), prefs.cursor_color),   # (theme page)
                             (self.bin_buttons, prefs.bin_days), (self.motion_buttons, self.app.clock.mode)):
            self._paint_choices(buttons, now, well)

    def recolor(self, c):
        self.frame.configure(bg=c.bg)
        self.list_area.recolor(c.bg)
        self.detail_area.recolor(c.bg)
        for w in self.rows:
            w.configure(bg=c.bg)
        for lbl in self.labels:
            lbl.configure(bg=c.bg, fg=c.fg)
        for lbl in self.muted:
            lbl.configure(bg=c.bg, fg=c.muted_text)
        k = self._card_colors()
        words = k.muted                                     # (readable on the hovered row, k.lit, too)
        ink = readable(self.frame, readable(self.frame, c.muted, k.rest, MARK_CONTRAST), k.lit, MARK_CONTRAST)
        for card, strips in self.cards:     # (clear cards: a 1 px edge round each)
            card.configure(bg=k.rest, highlightthickness=self.app.px(1), highlightbackground=k.edge,
                           highlightcolor=k.edge)
            for strip, color in zip(strips, k.rest_strips):
                strip.configure(bg=color)
        danger = readable(self.frame, c.danger, k.lit, TEXT_CONTRAST)
        for parts, glyph, is_danger in getattr(self, "action_rows", ()):
            for w in parts:
                w.configure(bg=k.rest)
            parts[2].configure(fg=danger if is_danger else c.fg)
            paint_glyph(self.app, parts[1], glyph, danger if is_danger else ink, box=ICON_BOX)
        self.list.recolor(c, k, ink, words)
        for seg in self.segs:               # (the card under the chips: their corners read on it)
            seg.configure(bg=k.rest)
        self.pin_step.recolor(k.rest, c.fg, readable(self.frame, c.muted, k.rest, MARK_CONTRAST), k.edge, k.lit)
        self._recolor_pages(c, k)
        for b in self.flat:                 # (after the cards: a round chip's corners take what is around
            b.recolor(c)                    # it, and on a dark note they kept the old white, the user)
        self.sync()

    def _alpha_moved(self, value):
        if not self._syncing:               # every note (v1.2.19: "this note only" is under the palette);
            self.app.set_transparency(value)   # every slider and number follows: App._sync_alpha_views

    def _alpha_typed(self, value):
        if not self._syncing:
            self.app.set_transparency(value)

    def _export(self):
        name = f"{tr('export_name')}-{date.today().isoformat()}.txt"
        path = filedialog.asksaveasfilename(parent=self.nw.win, title=tr("export_title"), initialfile=name,
                                            defaultextension=".txt",
                                            filetypes=[(tr("files_text"), "*.txt"), (tr("files_all"), "*.*")])
        if not path:
            return
        self.app.export_text(path, self.nw)

    def _choose_language(self, code):
        # after_idle: switching rebuilds this window, including the button being clicked
        self.app.root.after_idle(lambda: self.app.set_language(code))


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
