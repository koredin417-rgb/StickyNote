"""Settings pages, redesigned (2026-11-28, the user's pick from the mockups): every page opened from
the Settings list has one shape. Its name and a one-line description under an icon, what it sets
inside a clear card, and a preview card wherever the setting changes how something looks.

A page is made the first time it is opened (or asked for by name: ``pages[key]``, or one of its
widgets: PAGE_ATTRS), not with the list: Settings opens faster and holds only what was used.
SettingsView (ui_views) takes this in; ``sync`` and ``recolor`` there run each made page's own.
"""
from __future__ import annotations

import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageTk

import shortcuts
import texts
import version
import winapi
from store import BACKUPS_KEPT, CUSTOM_COLORS, SNAP_GAPS
from texts import tr
from ui_common import (GLYPH, ICON_BOX, MARK_CONTRAST, PALETTE, TEXT_CONTRAST, UI_FONT, CheckBox, Colors, EntryHint,
                       FlatButton,
                       FontPicker, NumberBox, Slider, Stepper, Tooltip, _finish_typing_first, _mix, accent_color,
                       contrast, dot_photo, fit_text, hero_photo, keycap_photo, luminance, paint_glyph, readable,
                       parse_hex, ui_font)

PAGE_KEYS = ("set_color", "set_font", "set_default_color", "set_theme_color", "set_transparency",
             "set_snap", "set_minimize", "set_date_format", "set_keys", "set_folder", "set_update")
PAGE_SUBTITLES = {"set_minimize": "help_minimize_short"}     # (its long help became the option rows)
HERO_PX = 34                    # a page's round icon
SWATCH_PX = 26                  # a colour page's swatches
KEYCAP_PX = 10                  # the text on a keycap
MIN_STYLES = ("bar", "fold", "sticker")
UPDATE_ICONS = {"latest": "", "available": "", "error": "", "checking": "",
                "downloading": "", "installing": ""}


def _middle_cut(text: str, room: int, measure) -> str:
    """``text`` cut in the middle with … to ``room`` px (a path keeps its drive and its folder)."""
    if measure(text) <= room:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        k = (lo + hi + 1) // 2
        head, tail = text[: (k + 1) // 2], text[len(text) - k // 2:] if k // 2 else ""
        if measure(head + "…" + tail) <= room:
            lo = k
        else:
            hi = k - 1
    head, tail = text[: (lo + 1) // 2], text[len(text) - lo // 2:] if lo // 2 else ""
    return head + "…" + tail


AHEAD_PIECE_MS = 6                  # a page made ahead: this much of it a quiet moment (at least a step)
KEY_ROWS_A_STEP = 3                 # keys page rows made a step, made ahead
KEYCAPS_A_STEP = 8                  # keycap pictures drawn a step, made ahead (each ~0.6 ms)
SWATCHES_A_STEP = 5                 # colour swatches painted a step, made ahead


def run_out(steps):
    """Every step of ``steps`` (a generator), now."""
    for _ in steps:
        pass


class _Pages(dict):
    """key -> its page; a page not made yet is made when asked for (``pages[key]``). A page made ahead
    a little at a time (SettingsPages.make_some) is half made meanwhile: asked for, the rest of it is
    made at once (v1.2.17)."""

    def __init__(self, make):
        super().__init__()
        self._make = make
        self.half: dict = {}                # key -> the rest of its making (a generator)

    def __getitem__(self, key):
        rest = self.half.pop(key, None)
        if rest is not None:
            run_out(rest)
        return super().__getitem__(key)

    def made(self, key) -> bool:
        return dict.__contains__(self, key) and key not in self.half

    def __missing__(self, key):
        page = self._make(key)
        if page is None:
            raise KeyError(key)
        return page


class SettingsPages:
    # the widgets a page owns: asked for by name, the page is made (older callers and tests)
    PAGE_ATTRS = {
        "alpha": "set_transparency", "alpha_box": "set_transparency", "calendar_switch": "set_theme_color",
        "font_picker": "set_font", "size_box": "set_font",
        "date_rows": "set_date_format", "snap_buttons": "set_snap", "snap_unit": "set_snap",
        "min_rows": "set_minimize", "folder_path": "set_folder", "key_rows": "set_keys",
        "update_check": "set_update", "update_status": "set_update", "update_notes": "set_update",
        "update_now": "set_update", "update_later": "set_update", "update_box": "set_update",
        "update_buttons": "set_update", "update_elsewhere": "set_update",
    }

    def __getattr__(self, name):
        key = SettingsPages.PAGE_ATTRS.get(name)
        if key is None or "pages" not in self.__dict__:
            raise AttributeError(name)
        self.pages[key]
        try:
            return self.__dict__[name]
        except KeyError:
            raise AttributeError(name) from None

    # -- the frame of every page
    def _init_pages(self):
        self.rows, self.palettes, self.warnings = [], {}, {}
        self.pages = _Pages(self._make_page)
        self.page_syncs: dict = {}              # key -> its sync (made pages only)
        self.page_recolors: dict = {}           # key -> its recolor
        self.page_sync_steps: dict = {}         # key -> its sync, a step at a time (a generator; v1.2.17)
        self.page_recolor_steps: dict = {}      # key -> its recolor, a step at a time
        self.heroes: dict = {}                  # key -> (icon, title, words)
        self.alphas: dict = {}                  # page key -> its transparency (Slider, NumberBox) (v1.2.18)
        self.alpha_checks: dict = {}            # page key -> its "Apply to all notes" CheckBox
        self.on_card: list = []                 # page widgets on a card: the card's colour
        self.card_labels: list = []             # ... text in the note's ink
        self.card_muted: list = []              # ... quieter text
        self._builders = {"set_color": lambda p: self._b_color(p, "memo"),
                          "set_default_color": lambda p: self._b_color(p, "default"),
                          "set_theme_color": lambda p: self._b_color(p, "theme"),
                          "set_transparency": self._b_alpha, "set_font": self._b_font,
                          "set_date_format": self._b_date, "set_snap": self._b_snap,
                          "set_minimize": self._b_minimize, "set_folder": self._b_folder,
                          "set_keys": self._b_keys, "set_update": self._b_update,
                          "set_report": self._b_report}

    def has_page(self, key) -> bool:
        return key in self._builders

    # what a page's widgets go into (SettingsView.recolor colours them all)
    _MADE_LISTS = ("rows", "labels", "muted", "cards", "segs", "flat", "on_card", "card_labels", "card_muted")

    def _make_page(self, key):
        """``key``'s page made now, all of it (asked for: ``pages[key]``)."""
        steps = self._page_steps(key)
        if steps is None:
            return None
        run_out(steps)
        return dict.get(self.pages, key)

    def page_made(self, key) -> bool:
        return self.pages.made(key)

    def make_some(self, key, ms) -> bool:
        """Some of ``key``'s page made (ahead, the app quiet): its steps for about ``ms`` (at least one);
        True once it is all made. The keys page was ~65 ms in one go, a press meanwhile waiting that
        long (v1.2.17, timed)."""
        pages = self.pages
        rest = pages.half.pop(key, None)
        if rest is None:
            if dict.__contains__(pages, key):
                return True
            rest = self._page_steps(key)
            if rest is None:
                return True
        end = time.perf_counter() + ms / 1000
        for _ in rest:                      # (out of the dict while it runs: asked for meanwhile, by its own
            if time.perf_counter() >= end:  # making, it is the page as it is so far)
                pages.half[key] = rest
                return False
        return True

    def _page_steps(self, key):
        build = self._builders.get(key)
        return None if build is None else self._steps(key, build)

    def _steps(self, key, build):
        """Making ``key``'s page, a step at a time (a generator): its frame and widgets (a builder that
        is a generator, between its parts too), then its colours and sync (_recolor_made)."""
        marks = {n: len(getattr(self, n)) for n in self._MADE_LISTS}
        p = self._page_frame(key)
        dict.__setitem__(self.pages, key, p)
        parts = build(p)
        if parts is not None:               # (built in parts: the keys' cards, the colours' swatches ...)
            yield
            yield from parts
        yield
        try:
            yield from self._recolor_made(key, marks)  # (its own widgets only: v1.2.16)
        except tk.TclError:
            pass

    def _recolor_made(self, key, marks):
        """A page just made takes the note's colours and its own sync, as a whole recolour would give
        it (SettingsView.recolor, for its widgets only), a step at a time (a generator: the colours
        read anew at each, a recolour meanwhile kept). The whole recolour and sync, at every page made,
        did every page made before too: 76 of the 100 ms a page took, made ahead one by one while the
        list showed (v1.2.16, traced)."""
        c, k, px = self.nw.colors, self._card_colors(), self.app.px
        new = {n: getattr(self, n)[marks[n]:] for n in self._MADE_LISTS}
        for w in new["rows"]:
            w.configure(bg=c.bg)
        for lbl in new["labels"]:
            lbl.configure(bg=c.bg, fg=c.fg)
        for lbl in new["muted"]:
            lbl.configure(bg=c.bg, fg=c.muted_text)
        for card, strips in new["cards"]:
            card.configure(bg=k.rest, highlightthickness=px(1), highlightbackground=k.edge, highlightcolor=k.edge)
            for strip, color in zip(strips, k.rest_strips):
                strip.configure(bg=color)
        for seg in new["segs"]:
            seg.configure(bg=k.rest)
        if key in self.heroes:              # (_recolor_pages, for this page)
            from ui_views import SETTING_ICONS
            icon = self.heroes[key][0]
            ink = readable(self.frame, c.muted, k.rest, MARK_CONTRAST)
            icon._photo = hero_photo(self.app, SETTING_ICONS[key], ink, k.rest, k.edge, px(HERO_PX))
            icon.configure(image=icon._photo or "", bg=c.bg)
        for w in new["on_card"]:
            w.configure(bg=k.rest)
        for w in new["card_labels"]:
            w.configure(bg=k.rest, fg=c.fg)
        for w in new["card_muted"]:
            w.configure(bg=k.rest, fg=readable(self.frame, c.muted, k.rest, TEXT_CONTRAST))
        yield
        c, k = self.nw.colors, self._card_colors()
        steps = self.page_recolor_steps.get(key)
        if steps is not None:
            yield from steps(c, k)
        else:
            own = self.page_recolors.get(key)
            if own is not None:
                own(c, k)
        c, k = self.nw.colors, self._card_colors()
        self._recolor_hex(c)
        for b in new["flat"]:
            b.recolor(c)
        yield
        c, k = self.nw.colors, self._card_colors()
        self._sync_choices(c, k)            # (SettingsView.sync, for this page)
        yield
        steps = self.page_sync_steps.get(key)
        if steps is not None:
            yield from steps()
        else:
            own = self.page_syncs.get(key)
            if own is not None:
                own()

    def _wrap(self, label, least=120):
        px = self.app.px
        label.bind("<Configure>", lambda e, w=label: w.configure(wraplength=max(px(least), e.width)))
        return label

    def _page_frame(self, key):
        from ui_views import SETTING_HELP
        px = self.app.px
        p = tk.Frame(self.detail_area.inner, bd=0)
        self.rows.append(p)
        hero = tk.Frame(p, bd=0)
        hero.pack(fill="x", padx=px(14), pady=(px(12), px(12)))
        self.rows.append(hero)
        icon = tk.Label(hero, bd=0)
        icon.pack(side="left", anchor="n", padx=(0, px(10)))
        words = tk.Frame(hero, bd=0)
        words.pack(side="left", fill="x", expand=True)
        self.rows.append(words)
        title = self._wrap(tk.Label(words, text=tr(key), font=ui_font(11, True), anchor="w", justify="left"))
        title.pack(fill="x")
        self.labels.append(title)
        sub = self._wrap(tk.Label(words, text=tr(PAGE_SUBTITLES.get(key, SETTING_HELP[key])), font=(UI_FONT, 9),
                                  anchor="w", justify="left"))
        sub.pack(fill="x", pady=(px(2), 0))
        self.muted.append(sub)
        self.heroes[key] = (icon, title, sub)
        return p

    def _card(self, p, caption=None):
        """A clear card on page ``p`` (under its ``caption``); returns its inside."""
        px = self.app.px
        if caption:
            cap = tk.Label(p, text=caption, font=(UI_FONT, 8), anchor="w")
            cap.pack(fill="x", padx=px(16), pady=(0, px(4)))
            self.muted.append(cap)
        card = tk.Frame(p, bd=0)
        card.pack(fill="x", padx=px(14))
        strips = []
        for _ in range(3):
            strip = tk.Frame(p, height=1, bd=0)
            strip.pack(fill="x", padx=px(14))
            strips.append(strip)
        self.cards.append((card, strips))
        gap = tk.Frame(p, height=px(10), bd=0)
        gap.pack(fill="x")
        self.rows.append(gap)
        inner = tk.Frame(card, bd=0)
        inner.pack(fill="x", padx=px(10), pady=px(8))
        self.on_card.append(inner)
        return inner

    def _on_card(self, *widgets):
        self.on_card.extend(widgets)
        return widgets[0] if len(widgets) == 1 else widgets

    def _card_text(self, master, text="", muted=False, font=None, wrap=False, **kw):
        lbl = tk.Label(master, text=text, font=font or (UI_FONT, 9), anchor="w", justify="left", **kw)
        (self.card_muted if muted else self.card_labels).append(lbl)
        return self._wrap(lbl, 60) if wrap else lbl

    def _recolor_pages(self, c, k):
        """The made pages' shared parts (SettingsView.recolor runs this): icons, cards, their text."""
        px = self.app.px
        ink = readable(self.frame, c.muted, k.rest, MARK_CONTRAST)
        for key, (icon, _title, _words) in self.heroes.items():
            from ui_views import SETTING_ICONS
            icon._photo = hero_photo(self.app, SETTING_ICONS[key], ink, k.rest, k.edge, px(HERO_PX))
            icon.configure(image=icon._photo or "", bg=c.bg)
        for w in self.on_card:
            w.configure(bg=k.rest)
        for w in self.card_labels:
            w.configure(bg=k.rest, fg=c.fg)
        for w in self.card_muted:
            w.configure(bg=k.rest, fg=readable(self.frame, c.muted, k.rest, TEXT_CONTRAST))
        for fn in self.page_recolors.values():
            fn(c, k)
        self._recolor_hex(c)

    def _sync_pages(self):
        for fn in self.page_syncs.values():
            fn()

    def _chip(self, c, k):
        """The chosen row's colours on a card: (fill, edge) — raised, like the chosen choice."""
        return self._choice_colors(c, k.rest)[1:]

    def _choice_rows(self, inner, items, choose):
        """Rows to choose one of (date format, minimize): each ``(value, parts builder)``; the chosen
        one raised with a ✓. Returns value -> (row, [its widgets], check)."""
        steps = self._choice_row_steps(inner, items, choose)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def _choice_row_steps(self, inner, items, choose):
        """_choice_rows a row at a step (a generator; its rows are what it returns)."""
        px = self.app.px
        rows = {}
        for i, (value, build) in enumerate(items):
            if i:
                yield
            row = tk.Frame(inner, bd=0, cursor="hand2", highlightthickness=px(1))
            row.pack(fill="x", pady=(0, px(2)))
            check = tk.Label(row, bd=0, cursor="hand2")
            check.pack(side="right", padx=(px(6), px(8)))
            parts = build(row)
            widgets = [row, check] + list(parts)
            for w in widgets:
                w.bind("<ButtonRelease-1>", lambda e, v=value: choose(v))
            rows[value] = (row, widgets, check)
        return rows

    def _paint_rows(self, rows, now):
        c, k = self.nw.colors, self._card_colors()
        fill, edge = self._chip(c, k)
        tick = readable(self.frame, accent_color(self.frame, self.app.theme_colors().color, fill), fill, MARK_CONTRAST)
        for value, (row, widgets, check) in rows.items():
            on = value == now
            bg = fill if on else k.rest
            for w in widgets:
                w.configure(bg=bg)
            row.configure(highlightbackground=edge if on else k.rest, highlightcolor=edge if on else k.rest)
            if on:
                paint_glyph(self.app, check, GLYPH["check"], tick, box=ICON_BOX)
            else:
                check.configure(image="", text="")

    # -- the colour pages: round swatches, my colours, a preview
    def _b_color(self, p, which):
        px = self.app.px
        inner = self._card(p)
        size = px(SWATCH_PX)
        gap = px(6)
        grid = self._on_card(tk.Frame(inner, bd=0))
        grid.pack(anchor="w")
        basic, custom = [], []
        for i, (name, color) in enumerate(PALETTE):
            cv = self._on_card(tk.Canvas(grid, width=size, height=size, highlightthickness=0, bd=0, cursor="hand2"))
            cv.grid(row=i // 5, column=i % 5, padx=(0, gap), pady=(0, gap))
            cv.bind("<ButtonRelease-1>", lambda e, c=color: self._pick(which, c))
            Tooltip(cv, tr(f"color_{name.lower()}"))
            basic.append((cv, color))
        yield
        self._card_text(inner, tr("my_colors"), muted=True, font=(UI_FONT, 8)).pack(anchor="w", pady=(px(4), px(4)))
        mine = self._on_card(tk.Frame(inner, bd=0))
        mine.pack(anchor="w")
        for i in range(CUSTOM_COLORS):
            cv = self._on_card(tk.Canvas(mine, width=size, height=size, highlightthickness=0, bd=0, cursor="hand2"))
            cv.grid(row=0, column=i, padx=(0, gap))
            cv.bind("<ButtonRelease-1>", lambda e, i=i: self.custom_click(which, i))
            cv.bind("<Button-3>", lambda e, i=i: self._custom_menu(e, which, i))
            Tooltip(cv, tr("tip_custom_color"))
            custom.append(cv)
        self.palettes[which] = (basic, custom)
        yield
        self._hex_row(inner, which)
        warn = self._on_card(tk.Frame(inner, bd=0))       # a colour too strong for text: what happens
        words = self._card_text(warn, muted=True, wrap=True)
        words.pack(fill="x")
        switch = FlatButton(warn, tr("keep_solid"), lambda: self._toggle_solid(which))
        switch.pack(anchor="w", pady=(px(3), px(2)))
        self.flat.append(switch)
        self.warnings[which] = (warn, words, switch, Tooltip(words, ""), mine, dict(padx=0))
        yield
        if which == "memo":                 # its transparency here too (v1.2.18: the user's ask)
            self.page_recolors["set_color"] = self._alpha_card(p, "set_color", tr("set_transparency"))
            yield
        prev = self._card(p, tr("preview"))
        if which == "theme":                # the calendar's today and the text cursor in that colour
            row = self._on_card(tk.Frame(prev, bd=0))
            row.pack(fill="x")
            today = self._on_card(tk.Label(row, bd=0))
            today.pack(side="left")
            self._card_text(row, tr("today_label")).pack(side="left", padx=(px(6), px(14)))
            caret = self._on_card(tk.Frame(row, width=px(2), height=px(16), bd=0))
            caret.pack(side="left")
            self._card_text(row, tr("cursor_label")).pack(side="left", padx=(px(6), 0))
            parts = (today, caret)
            cur = self._card(p, tr("set_cursor"))      # (v1.2.6: its own row in the list before)
            self._choice_seg(cur, "set_cursor").pack(anchor="w")
            from ui_views import Switch
            cal = self._card(p, tr("calendar"))        # calendars in their memo's colour (v1.2.18)
            row = self._on_card(tk.Frame(cal, bd=0))
            row.pack(fill="x")
            self.calendar_switch = Switch(row, self.app, self.app.set_calendar_memo_color)
            self.calendar_switch.pack(side="right")
            self._card_text(row, tr("calendar_memo_color"), wrap=True).pack(side="left", fill="x", expand=True)
        else:                               # a small note in that colour
            note = tk.Frame(prev, bd=0, highlightthickness=1)
            note.pack(fill="x")
            day = tk.Label(note, text=texts.date_row(date.today())[0] + "  " + texts.date_row(date.today())[1],
                           font=ui_font(9, True), anchor="w")
            day.pack(fill="x", padx=px(8), pady=(px(6), 0))
            line = tk.Label(note, text=tr("preview_memo"), font=(UI_FONT, 9), anchor="w")
            line.pack(fill="x", padx=px(8), pady=(px(2), px(8)))
            parts = (note, day, line)

        def sync():
            run_out(sync_steps())

        def sync_steps():                   # (its swatches a few at a step: made ahead, v1.2.17)
            yield from self._sync_palette_steps(which)
            key = {"memo": "set_color", "default": "set_default_color", "theme": "set_theme_color"}[which]
            self.heroes[key][1].configure(text=f"{tr(key)} · {self._value_text(key)}")
            if which == "memo":
                self.sync_alpha()
            color = self._shown_color(which)
            if which == "theme":
                today, caret = parts
                k = self._card_colors()
                self.paint_switch(self.calendar_switch, self.app.prefs.calendar_memo_color)
                self._paint_choices(self.cursor_buttons, self.app.prefs.cursor_color, self._well(self.nw.colors, k))
                today._photo = dot_photo(self.app, color, readable(self.frame, Colors.of(today, color, solid=True).border,
                                                                   k.rest, MARK_CONTRAST), px(18), 1)
                today.configure(image=today._photo)
                caret.configure(bg=self.app.cursor_color(k.rest))
            else:
                note, day, line = parts
                pc = Colors.of(note, color)
                for w in (note, day, line):
                    w.configure(bg=pc.bg)
                day.configure(fg=pc.fg)
                line.configure(fg=pc.fg)
                note.configure(highlightbackground=pc.border, highlightcolor=pc.border)
        key = {"memo": "set_color", "default": "set_default_color", "theme": "set_theme_color"}[which]
        self.page_syncs[key], self.page_sync_steps[key] = sync, sync_steps

    def _hex_row(self, inner, which):
        """A colour by its hex code (v1.2.6, the user: "#FFF1DE" or "FFF1DE"): a swatch that shows the
        code as it is typed, the field, and Use (or Enter). Used at once, and kept among the personal
        colours when there is room and it is not one already."""
        px = self.app.px
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(anchor="w", pady=(px(8), 0))
        size = px(SWATCH_PX) - px(4)
        dot = self._on_card(tk.Canvas(row, width=size, height=size, highlightthickness=0, bd=0))
        dot.pack(side="left", padx=(0, px(6)))
        well = tk.Frame(row, bd=0)
        well.pack(side="left")
        var = tk.StringVar(well)
        entry = tk.Entry(well, textvariable=var, width=9, bd=0, relief="flat", highlightthickness=0,
                         font=(UI_FONT, 10))
        entry.pack(side="left", ipady=px(3), padx=px(6))
        hint = EntryHint(entry, "#FFF1DE", var)
        use = FlatButton(row, tr("hex_use"), lambda: self._apply_hex(which))
        use.pack(side="left", padx=(px(6), 0))
        self.flat.append(use)
        bad = self._card_text(inner, "", font=(UI_FONT, 8))
        bad.pack(anchor="w")
        entry.bind("<Return>", lambda e: (self._apply_hex(which), "break")[1])
        var.trace_add("write", lambda *a: self._show_hex(which))
        self.__dict__.setdefault("hex_rows", {})[which] = (row, dot, well, var, entry, hint, bad)

    def _show_hex(self, which):
        """The swatch shows the code being typed when it reads as a colour; the warning goes."""
        row, dot, well, var, entry, hint, bad = self.hex_rows[which]
        color = parse_hex(var.get())
        dot.delete("all")
        if color is not None:
            size = int(dot.cget("width"))
            k = self._card_colors()
            ring = readable(dot, Colors.of(dot, color, solid=True).border, k.rest, MARK_CONTRAST)
            dot._photo = dot_photo(self.app, color, ring, size, self.app.px(1))
            dot.create_image(size // 2, size // 2, image=dot._photo)
        bad.configure(text="")

    def _apply_hex(self, which):
        row, dot, well, var, entry, hint, bad = self.hex_rows[which]
        text = var.get()
        if not text.strip():
            return
        color = parse_hex(text)
        if color is None:
            bad.configure(text=tr("hex_bad"), fg=readable(bad, self.nw.colors.danger, self._card_colors().rest,
                                                           MARK_CONTRAST))
            return
        palette = {c.upper() for _n, c in PALETTE}
        if color not in palette and color not in self.app.prefs.custom_colors:
            self.app.add_custom_color(color)         # (kept, when there is room)
        self._pick(which, color)
        var.set("")

    def _recolor_hex(self, c):
        k = self._card_colors()
        for row, dot, well, var, entry, hint, bad in self.__dict__.get("hex_rows", {}).values():
            well.configure(bg=c.well)
            entry.configure(bg=c.well, fg=c.fg, insertbackground=self.app.cursor_color(c.well),
                            selectbackground=c.select, selectforeground=c.fg)
            hint.update()

    def _draw_swatch(self, cv, color, selected):
        """A round swatch on the card: the colour itself, ringed so it shows on its own colour; the
        one in use has a tick and a stronger ring."""
        c = Colors.of(cv, color, solid=True)
        card = self._card_colors().rest
        cv.delete("all")
        size = int(cv.cget("width"))
        ring = readable(cv, c.fg if selected else c.border, card, MARK_CONTRAST if selected else 1.4)
        cv._photo = dot_photo(self.app, color, ring, size, 2 if selected else 1, check=c.fg if selected else None)
        cv.create_image(size // 2, size // 2, image=cv._photo)

    def _draw_empty(self, cv, add):
        """An empty round slot; the next one to fill has a + in it."""
        c, card = self.nw.colors, self._card_colors().rest
        cv.delete("all")
        size = int(cv.cget("width"))
        cv._photo = dot_photo(self.app, card, c.muted if add else c.border, size, 1)
        cv.create_image(size // 2, size // 2, image=cv._photo)
        if add:
            m, arm = size // 2, max(3, size // 5)
            cv.create_line(m - arm, m, m + arm + 1, m, fill=c.muted)
            cv.create_line(m, m - arm, m, m + arm + 1, fill=c.muted)
        cv.configure(cursor="hand2" if add else "")

    # -- transparency: the slider and its number, marks, a note fading over a desktop
    def _alpha_card(self, p, key, caption=None):
        """The transparency slider, its number and marks, and "Apply to all notes" on a card of ``key``'s
        page (the Transparency page; the memo colour page too, v1.2.18). Returns its recolor."""
        px = self.app.px
        inner = self._card(p, caption)
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x")
        col = self._on_card(tk.Frame(row, bd=0))      # (packed after the number: it takes what is left)
        slider = Slider(col, self.app, 0, 90, self._alpha_moved)
        slider.pack(fill="x")
        marks = self._on_card(tk.Frame(col, bd=0, height=px(14)))
        marks.pack(fill="x")
        for v in (0, 25, 50, 75, 90):       # (the ends kept inside: the first from its left, the last its right)
            m = self._card_text(marks, str(v), muted=True, font=(UI_FONT, 8))
            m.place(relx=0.03 + 0.94 * v / 90, rely=0, anchor={0: "nw", 90: "ne"}.get(v, "n"))
        self._card_text(row, "%", muted=True).pack(side="right", anchor="n", pady=px(3))
        box = NumberBox(row, self.app, 0, 90, self._alpha_typed)
        box.pack(side="right", anchor="n", padx=(px(8), px(2)))
        col.pack(side="left", fill="x", expand=True)
        _finish_typing_first(box.entry)
        box.entry.bind("<FocusIn>", lambda e: winapi.hide_ime_box(self.nw.win.winfo_id()), add="+")
        check = CheckBox(inner, self.app, tr("alpha_all"),
                         lambda on: self.app.set_transparency_all(on, self.nw))
        check.pack(anchor="w", pady=(px(6), 0))
        self.alphas[key] = (slider, box)
        self.alpha_checks[key] = check

        def recolor(c, k):
            slider.recolor(c)
            slider.configure(bg=k.rest)
            box.recolor(c)
            check.set(check.on, readable(self.frame, c.fg, k.rest, TEXT_CONTRAST), k.rest)
        return recolor

    def paint_switch(self, switch, on):
        """A Switch on a page's card, as the list paints its own (on: the note's colour, deep)."""
        k = self._card_colors()
        accent = readable(self.frame, accent_color(self.frame, self.nw.note.color, k.rest), k.rest, MARK_CONTRAST)
        knob = "#FFFFFF" if contrast(self.frame, accent, "#FFFFFF") >= MARK_CONTRAST else "#202020"
        off = readable(self.frame, self.nw.colors.muted, k.rest, MARK_CONTRAST)
        switch.set(on, ink=accent if on else off, pale=knob if on else k.rest, bg=k.rest)

    def sync_alpha(self):
        """Every transparency slider, number and "Apply to all notes" on this Settings' pages as they
        are now (one moved here or in another note's Settings, v1.2.18)."""
        t, on = self.nw.pad.transparency, self.app.prefs.transparency_all
        was, self._syncing = self._syncing, True
        try:
            for slider, box in self.alphas.values():
                slider.set(t)
                if str(box.var.get()) != str(t):
                    box.set(t)
            if self.alpha_checks:
                c, k = self.nw.colors, self._card_colors()
                ink = readable(self.frame, c.fg, k.rest, TEXT_CONTRAST)
                for check in self.alpha_checks.values():
                    check.set(on, ink, k.rest)
            shown = getattr(self, "_alpha_shown", None)
            if shown is not None:
                shown._photo = self._alpha_preview(t)
                shown.configure(image=shown._photo)
        finally:
            self._syncing = was

    def _b_alpha(self, p):
        recolor = self._alpha_card(p, "set_transparency")
        self.alpha, self.alpha_box = self.alphas["set_transparency"]
        prev = self._card(p, tr("preview"))
        shown = self._alpha_shown = self._on_card(tk.Label(prev, bd=0))
        shown.pack(anchor="w")
        self.page_syncs["set_transparency"] = self.sync_alpha
        self.page_recolors["set_transparency"] = recolor

    def _alpha_preview(self, t):
        """A desktop of stripes with a note in this note's colour over it, ``t`` % see-through."""
        px, c = self.app.px, self.nw.colors
        key = ("alpha_preview", t, c.bg, c.fg, px(1))
        photo = self.app.icons._photos.get(key)
        if photo is not None:
            return photo
        w, h = px(220), px(96)
        img = Image.new("RGB", (w, h), (47, 77, 105))
        d = ImageDraw.Draw(img)
        for x in range(-h, w, px(12)):
            d.polygon([(x, h), (x + px(6), h), (x + px(6) + h, 0), (x + h, 0)], fill=(59, 91, 122))
        for i, y in enumerate((px(12), px(26), px(40))):            # the words of a window behind it
            d.rectangle((px(10), y, px(10) + px(70 - 14 * i), y + px(5)), fill=(200, 214, 226))
        note = Image.new("RGB", (px(132), px(62)), ImageColor.getrgb(c.bg))
        nd = ImageDraw.Draw(note)
        nd.rectangle((px(8), px(8), px(40), px(16)), fill=ImageColor.getrgb(c.fg))
        nd.rectangle((px(8), px(26), px(96), px(31)), fill=ImageColor.getrgb(c.muted))
        nd.rectangle((px(8), px(38), px(76), px(43)), fill=ImageColor.getrgb(c.muted))
        box = (px(60), px(18))
        under = img.crop((box[0], box[1], box[0] + note.width, box[1] + note.height))
        img.paste(Image.blend(note, under, t / 100), box)
        photo = self.app.icons._photos[key] = ImageTk.PhotoImage(img, master=self.app.icons.root)
        return photo

    # -- font: the picker, − size +, a sample in the font
    def _b_font(self, p):
        px = self.app.px
        inner = self._card(p)
        self.font_picker = FontPicker(inner, self.app, lambda fam: self.nw.set_font(family=fam))
        self.font_picker.pack(fill="x")
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x", pady=(px(8), 0))
        self._card_text(row, tr("font_size")).pack(side="left")
        self.size_box = Stepper(row, self.app, 8, 48, lambda v: self.nw.set_font(size=v))
        self.size_box.pack(side="right")
        prev = self._card(p, tr("preview"))
        sample = self._card_text(prev, tr("font_preview"), wrap=True)
        sample.pack(fill="x")

        def sync():
            n = self.nw.note
            self.font_picker.set(n.font_family)
            self.size_box.set(n.font_size)
            sample.configure(font=(n.font_family, n.font_size))

        def recolor(c, k):
            self.font_picker.recolor(c)
            self.size_box.recolor(k.rest, c.fg, k.muted, k.edge, k.lit)
        self.page_syncs["set_font"] = sync
        self.page_recolors["set_font"] = recolor

    # -- date format: a row per format with today in it, and a list card's date
    def _b_date(self, p):
        px = self.app.px
        inner = self._card(p)
        today = date.today()

        def maker(fmt):
            def build(row):
                text = tk.Label(row, text=texts.day_label(today, fmt), font=(UI_FONT, 9), anchor="w", cursor="hand2")
                text.pack(side="left", fill="x", expand=True, padx=(px(8), 0), pady=px(5))
                self.card_labels.append(text)
                return (text,)
            return build
        self.date_rows = self._choice_rows(inner, [(fmt, maker(fmt)) for fmt in texts.DATE_FORMATS],
                                           self.app.set_date_format)
        prev = self._card(p, tr("preview"))
        card = self._on_card(tk.Frame(prev, bd=0))
        card.pack(fill="x")
        bar = tk.Frame(card, width=px(3), bd=0)
        bar.pack(side="left", fill="y")
        body = self._on_card(tk.Frame(card, bd=0))
        body.pack(side="left", fill="x", expand=True, padx=(px(8), 0))
        title = self._card_text(body, font=ui_font(9, True))
        title.pack(fill="x")
        when = self._card_text(body, muted=True)
        when.pack(fill="x")

        def sync():
            self._paint_rows(self.date_rows, texts.date_format())
            title.configure(text=self.nw.win.title() or tr("untitled"))
            when.configure(text=f"{tr('current')} · {texts.day_label(date.today(), texts.date_format())}")

        def recolor(c, k):
            bar.configure(bg=accent_color(self.frame, self.app.theme_colors().color, k.rest))
        self.page_syncs["set_date_format"] = sync
        self.page_recolors["set_date_format"] = recolor

    # -- snap: the gap chips, two notes drawn that far apart
    def _b_snap(self, p):
        px = self.app.px
        inner = self._card(p)
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x")
        seg = tk.Frame(row, bd=0)            # (round chips, no square well: item 11)
        seg.pack(side="left")
        self.segs.append(seg)
        self.snap_buttons = {}
        for i, gap in enumerate((None, *SNAP_GAPS)):
            b = FlatButton(seg, tr("snap_off") if gap is None else f"{gap}", lambda g=gap: self.app.set_snap_gap(g))
            b.configure(padx=px(7), pady=px(1))
            b.pack(side="left", padx=(px(3) if i else 0, 0))
            self.snap_buttons[gap] = b
            self.flat.append(b)
        self.snap_unit = self._card_text(row, "px", muted=True)
        self.snap_unit.pack(side="left", padx=(px(6), 0))
        prev = self._card(p, tr("preview"))
        cv = self._on_card(tk.Canvas(prev, width=px(220), height=px(84), bd=0, highlightthickness=0))
        cv.pack(anchor="w")

        def sync():
            c, k = self.nw.colors, self._card_colors()
            gap = self.app.prefs.snap_gap
            cv.delete("all")
            w, h = px(220), px(84)
            cv.create_rectangle(0, 0, w, h, fill=_mix(self.frame, k.rest, c.fg, 0.10), width=0)
            x0, y0, nw_, nh = px(18), px(14), px(78), px(56)
            cv.create_rectangle(x0, y0, x0 + nw_, y0 + nh, fill=c.bg, outline=c.border)
            far = gap is None
            g = px(34) if far else round(px(gap) * 1.6)
            x1 = x0 + nw_ + g
            other = Colors.of(cv, "#CFE6FF" if str(c.bg).upper() != "#CFE6FF" else "#FFE0B8")
            cv.create_rectangle(x1, y0, x1 + nw_, y0 + nh, fill=other.bg, outline=other.border)
            ink = readable(self.frame, c.muted, k.rest, MARK_CONTRAST)
            if not far and g:
                for x in (x0 + nw_, x1):
                    cv.create_line(x, px(6), x, h - px(16), fill=ink, dash=(2, 2))
            label = tr("snap_off") if far else f"{gap}px"
            cv.create_text(x0 + nw_ + g / 2, h - px(8), text=label, fill=ink, font=(UI_FONT, 8))
            self._paint_choices(self.snap_buttons, gap, self._well(c, k))
        self.page_syncs["set_snap"] = sync

    # -- minimize: three options, each drawn, a line each
    def _b_minimize(self, p):
        px = self.app.px
        inner = self._card(p)

        def maker(style):
            def build(row):
                pic = tk.Label(row, bd=0, cursor="hand2")
                pic.pack(side="left", padx=(px(6), px(10)), pady=px(6))
                words = tk.Frame(row, bd=0, cursor="hand2")
                words.pack(side="left", fill="x", expand=True, pady=px(6))
                name = tk.Label(words, text=tr(f"min_{style}"), font=ui_font(9, True), anchor="w", cursor="hand2")
                name.pack(fill="x")
                self.card_labels.append(name)
                desc = self._wrap(tk.Label(words, text=tr(f"min_{style}_desc"), font=(UI_FONT, 8), anchor="w",
                                           justify="left", cursor="hand2"), 60)
                desc.pack(fill="x")
                self.card_muted.append(desc)
                self._min_pics[style] = pic
                return (pic, words, name, desc)
            return build
        self._min_pics = {}
        self.min_rows = yield from self._choice_row_steps(inner, [(s, maker(s)) for s in MIN_STYLES],
                                                          self.app.set_minimize_style)

        def sync():
            run_out(sync_steps())

        def sync_steps():                   # (a picture a step: made ahead, v1.2.17)
            self._paint_rows(self.min_rows, self.app.prefs.minimize_style)
            for style, pic in self._min_pics.items():
                yield
                pic._photo = self._min_photo(style)
                pic.configure(image=pic._photo)
        self.page_syncs["set_minimize"], self.page_sync_steps["set_minimize"] = sync, sync_steps

    def _min_photo(self, style):
        """What − does, drawn small (smooth): the desk, and the note as it is left on it."""
        px, c = self.app.px, self.nw.colors
        desk = _mix(self.frame, self._card_colors().rest, c.fg, 0.12)
        key = ("min_pic", style, desk, c.bg, c.border, px(1))
        photo = self.app.icons._photos.get(key)
        if photo is not None:
            return photo
        w, h, s = px(58), px(38), 8
        big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=px(4) * s, fill=ImageColor.getrgb(desk))
        note, edge = ImageColor.getrgb(c.bg), ImageColor.getrgb(c.border)
        if style == "bar":                  # the top bar left where the note was
            d.rounded_rectangle((px(6) * s, px(6) * s, (w - px(6)) * s, px(14) * s), radius=px(2) * s,
                                fill=note, outline=edge, width=s)
        elif style == "fold":               # gone to the taskbar: a small button on its bar
            d.rectangle((0, (h - px(8)) * s, w * s, h * s), fill=ImageColor.getrgb(_mix(self.frame, desk, c.fg, 0.25)))
            d.rounded_rectangle((px(22) * s, (h - px(7)) * s, px(36) * s, (h - px(1)) * s), radius=px(1) * s,
                                fill=note, outline=edge, width=s)
        else:                               # a round sticker on the desk
            r = px(8) * s
            cx, cy = w * s // 2, h * s // 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=note, outline=edge, width=s * 2)
        photo = self.app.icons._photos[key] = ImageTk.PhotoImage(big.reduce(s), master=self.app.icons.root)
        return photo

    # -- memo folder: its name, the path cut in the middle, open and copy, what is in it
    def _b_folder(self, p):
        px = self.app.px
        folder = Path(self.app.store.folder)
        inner = self._card(p)
        self._card_text(inner, folder.name, font=ui_font(10, True)).pack(fill="x")
        self.folder_path = self._card_text(inner, str(folder), muted=True)
        self.folder_path.pack(fill="x")
        Tooltip(self.folder_path, str(folder))
        f = tkfont.Font(font=(UI_FONT, 9))
        self.folder_path.bind("<Configure>", lambda e: self.folder_path.configure(
            text=_middle_cut(str(folder), max(px(60), e.width - px(4)), f.measure)))
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x", pady=(px(8), 0))
        open_b = FlatButton(row, tr("open_folder"), self.app.open_folder)
        open_b.pack(side="left")
        copy_b = FlatButton(row, tr("copy_path"), lambda: self._copy_path(copy_b, folder))
        copy_b.pack(side="left", padx=(px(6), 0))
        export_b = FlatButton(inner, tr("set_export"), self._export)      # (v1.2.6: the Memos card's row)
        export_b.pack(anchor="w", pady=(px(6), 0))
        Tooltip(export_b, tr("tip_backups"))
        self.flat += [open_b, copy_b, export_b]
        stats = self._card(p)
        cols = []
        for caption in ("stat_memos", "stat_pictures", "stat_backups"):
            col = self._on_card(tk.Frame(stats, bd=0))
            col.pack(side="left", fill="x", expand=True)
            num = self._card_text(col, font=ui_font(13, True))
            num.pack(anchor="w")
            self._card_text(col, tr(caption), muted=True, font=(UI_FONT, 8)).pack(anchor="w")
            cols.append(num)

        def sync():
            memos = sum(1 for n in self.app.notes.values() if not n.deleted and not n.is_empty)
            try:
                pictures = sum(1 for _ in self.app.store.images.iterdir()) if self.app.store.images.exists() else 0
                backups = folder / "backups"
                kept = min(BACKUPS_KEPT, sum(1 for _ in backups.glob("*.json"))) if backups.exists() else 0
            except OSError:
                pictures, kept = 0, 0
            days = tr("days_1") if kept == 1 else tr("days_n", n=kept)
            for num, value in zip(cols, (str(memos), str(pictures), days)):
                num.configure(text=value)
        self.page_syncs["set_folder"] = sync

    def _copy_path(self, button, folder):
        try:
            self.frame.clipboard_clear()
            self.frame.clipboard_append(str(folder))
        except tk.TclError:
            return
        button.configure(text=tr("copied"))
        self.frame.after(1600, lambda: button.winfo_exists() and button.configure(text=tr("copy_path")))

    # -- keys: cards by what they are for, each key a keycap; a function's key chosen by the user (v1.2.18)
    def _b_keys(self, p):
        from ui_views import GESTURE_ROWS
        px = self.app.px
        self.key_rows: dict = {}            # row -> the widgets its keys show in (keycaps, "+", "/" ...)
        self.key_words: dict = {}           # action -> its name (click: press its new keys)
        self.key_restore: dict = {}         # action -> its Restore (shown while changed)
        self._key_lines: dict = {}          # row -> (its keys' frame, the line under it, its note)
        self._key_fit: dict = {}            # row -> [box, its line, its names, its keys, keys under?]
        self.recording = None               # the action whose keys are being pressed
        self._rec_combo = self._rec_shown = None
        self._rec_words = ""
        self.key_note = None                # the line under the row being chosen (its hint, or why not)
        self.key_listener = lis = tk.Frame(p, width=1, height=1, bd=0, takefocus=1)
        lis.place(x=0, y=0)                 # (takes the keys while choosing: nothing else gets them)
        lis.bind("<KeyPress>", self._rec_key)
        lis.bind("<KeyRelease>", self._rec_release)
        lis.bind("<FocusOut>", lambda e: self.app.root.after(60, self._rec_focus_check))
        for i, (head, rows) in enumerate(shortcuts.GROUPS):
            if i:
                yield                       # (a card a step: made ahead, v1.2.17)
            inner = self._card(p, tr(head))
            for j, row_id in enumerate(rows):
                if j and j % KEY_ROWS_A_STEP == 0:
                    yield
                self._key_row(inner, row_id)
        yield
        inner = self._card(p, tr("keys_mouse"))
        for first, words in GESTURE_ROWS:
            row = self._on_card(tk.Frame(inner, bd=0))
            row.pack(fill="x", pady=px(3))
            self._card_text(row, tr(words), wrap=True).pack(fill="x")
            self._card_text(row, tr(first), muted=True, font=(UI_FONT, 8), wrap=True).pack(fill="x")

        def recolor(c, k):
            run_out(recolor_steps(c, k))

        def recolor_steps(c, k):            # (its rows a few at a step: made ahead, v1.2.17)
            for i, row_id in enumerate(self._key_lines):
                if i and i % KEY_ROWS_A_STEP == 0:
                    yield
                self._paint_key_row(row_id)
        self.page_recolors["set_keys"], self.page_recolor_steps["set_keys"] = recolor, recolor_steps
        self.page_syncs["set_keys"] = self.sync_keys

    def _key_row(self, inner, row_id):
        """One row: its function names (each clickable when its key may be chosen), its keys, and a line
        under it for Restore and for what happens while choosing."""
        px = self.app.px
        box = self._on_card(tk.Frame(inner, bd=0))
        box.pack(fill="x", pady=px(3))
        row = self._on_card(tk.Frame(box, bd=0))
        row.pack(fill="x")
        caps = self._on_card(tk.Frame(box, bd=0))       # (in the row; on a line of its own when the
        words = self._on_card(tk.Frame(row, bd=0))       # names and keys do not fit side by side)
        words.pack(side="left", fill="x", expand=True)
        caps.pack(in_=row, side="right", before=words)
        self._key_fit[row_id] = [box, row, words, caps, False]
        for w in (box, caps):               # (a narrower note; keys chosen wider or narrower)
            w.bind("<Configure>", lambda e, r=row_id: self._fit_soon(r), add="+")
        if row_id in shortcuts.FIXED:
            self._card_text(words, tr(shortcuts.FIXED[row_id][1]), wrap=True).pack(side="left")
        else:
            for i, action in enumerate(shortcuts.ROWS[row_id]):
                if i:
                    self._card_text(words, "·", muted=True).pack(side="left", padx=px(3))
                w = self._card_text(words, tr(shortcuts.NAMES[action]), cursor="hand2")
                w.pack(side="left")
                w.bind("<ButtonRelease-1>", lambda e, a=action: self._rec_start(a))
                w.bind("<Enter>", lambda e, w=w: w.configure(font=(UI_FONT, 9, "underline")))
                w.bind("<Leave>", lambda e, w=w, a=action: self._key_word_font(w, a))
                self.key_words[action] = w
        under = self._on_card(tk.Frame(box, bd=0))
        note = self._card_text(under, muted=True, font=(UI_FONT, 8))
        many = len(shortcuts.ROWS.get(row_id, ())) > 1
        for action in shortcuts.ROWS.get(row_id, ()):
            words_ = tr("keys_restore_one", name=tr(shortcuts.NAMES[action])) if many else tr("keys_restore")
            r = self._card_text(under, words_, muted=True, font=(UI_FONT, 8, "underline"), cursor="hand2")
            r.bind("<ButtonRelease-1>", lambda e, a=action: self._restore_key(a))
            self.key_restore[action] = r
        self._key_lines[row_id] = (caps, under, note)
        self.key_rows[row_id] = []

    def _fit_soon(self, row_id):
        """_fit_key_row once things are quiet: never inside a <Configure> (packing there, Tk crashed)."""
        pending = self.__dict__.setdefault("_fit_pending", set())
        if row_id in pending:
            return
        pending.add(row_id)

        def run():
            pending.discard(row_id)
            self._fit_key_row(row_id)
        self.app.root.after_idle(run)

    def _fit_key_row(self, row_id):
        """The keys beside the names when both fit, else on a line of their own under them, to the
        right (the format row's four names and keys did not fit a small note: the keys hid "취소선")."""
        fit = self._key_fit.get(row_id)
        if fit is None:
            return
        box, row, words, caps, two = fit
        try:
            width = box.winfo_width()
            need = words.winfo_reqwidth() + caps.winfo_reqwidth() + self.app.px(10)
        except tk.TclError:
            return
        if width <= 1:
            return
        want = need > width
        if want == two:
            return
        fit[4] = want
        caps.pack_forget()
        if want:
            caps.pack(in_=box, after=row, anchor="e", pady=(self.app.px(2), 0))
        else:
            caps.pack(in_=row, side="right", before=words)

    def _key_word_font(self, w, action):
        w.configure(font=(UI_FONT, 9, "underline") if self.recording == action else (UI_FONT, 9))

    def _paint_key_row(self, row_id):
        """``row_id``'s keys as they are (being chosen: what is pressed), its Restore and its note."""
        caps, under, note = self._key_lines[row_id]
        px, c, k = self.app.px, self.nw.colors, self._card_colors()
        chosen = self.app.prefs.shortcuts
        rec = self.recording if self.recording in shortcuts.ROWS.get(row_id, ()) else None
        if rec is None:
            parts = shortcuts.row_tokens(chosen, row_id)
        elif self._rec_shown:
            parts = list(self._rec_shown)
        else:
            parts = [tr("keys_press")]
        dark = luminance(self.frame, k.rest) < 0.18
        fill = _mix(self.frame, k.rest, "#FFFFFF", 0.12 if dark else 0.75)
        edge = _mix(self.frame, k.rest, c.fg, 0.28)
        muted = readable(self.frame, c.muted, k.rest, TEXT_CONTRAST)
        shown = self.key_rows.get(row_id, [])
        if [w.cget("text") for w in shown] != parts:     # (the same keys: painted in place, a recolour)
            for w in shown:
                w.destroy()
            shown = []
            for part in parts:
                w = tk.Label(caps, text=part, bd=0)
                plain = part in ("+", "/", "·", "…") or part == tr("keys_press")
                w.pack(side="left", padx=(px(3), px(1)) if plain else (px(2), 0))
                shown.append(w)
            self.key_rows[row_id] = shown
        for w in shown:
            part = w.cget("text")
            if part in ("+", "/", "·", "…") or part == tr("keys_press"):
                w.configure(bg=k.rest, fg=muted, font=(UI_FONT, 9))
            else:
                w._photo = keycap_photo(self.app, part, c.fg, fill, edge, px(KEYCAP_PX))
                w.configure(image=w._photo, bg=k.rest)
        for action in shortcuts.ROWS.get(row_id, ()):
            r = self.key_restore[action]
            if action in chosen and rec is None:
                r.pack(side="right", padx=(px(8), 0))
            else:
                r.pack_forget()
            self._key_word_font(self.key_words[action], action)
        if rec is not None:
            note.configure(text=self._rec_words)
            note.pack(side="right")
        else:
            note.pack_forget()
        if rec is not None or any(a in chosen for a in shortcuts.ROWS.get(row_id, ())):
            under.pack(fill="x")
        else:
            under.pack_forget()

    def sync_keys(self):
        """Every row as the keys in force are (one chosen here or in another note's Settings)."""
        if not getattr(self, "_key_lines", None):
            return
        for row_id in self._key_lines:
            self._paint_key_row(row_id)

    def _row_of(self, action):
        return next(r for r, acts in shortcuts.ROWS.items() if action in acts)

    def _rec_start(self, action):
        """Its name clicked: its new keys are pressed now (clicked again: stop)."""
        was = self.recording
        self._rec_stop()
        if was == action:
            return
        self.recording, self._rec_combo, self._rec_shown = action, None, None
        self._rec_words = tr("keys_hint")
        self.key_note = self._key_lines[self._row_of(action)][2]
        self._paint_key_row(self._row_of(action))
        try:
            winapi.hide_ime_box(self.nw.win.winfo_id())
        except Exception:
            pass
        self.key_listener.focus_force()

    def _rec_stop(self):
        action, self.recording = self.recording, None
        self._rec_combo = self._rec_shown = None
        if action is not None:
            self._paint_key_row(self._row_of(action))

    def _rec_key(self, event):
        """A key pressed while choosing: shown; Enter takes it (when it may be), Esc stops."""
        action = self.recording
        if action is None:
            return None
        mods = shortcuts.held(event.state)
        if event.keysym == "Escape" and not mods:
            self._rec_stop()
            return "break"
        if event.keysym in ("Return", "KP_Enter") and not ({"Ctrl", "Alt"} & set(mods)):
            combo = self._rec_combo
            if combo is not None:
                self._rec_stop()
                self.app.set_shortcut(action, combo)
            return "break"
        is_mod = event.keysym in ("Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R")
        combo = None if is_mod else shortcuts.combo_of(event.state, event.keycode)
        if combo is None:                   # (a modifier: what is held so far)
            if self._rec_combo is None:
                down = shortcuts.held(event.state, event.keysym)
                self._rec_shown = [t for m in down for t in (m, "+")] + ["…"] if down else None
                self._paint_key_row(self._row_of(action))
            return "break"
        why = shortcuts.problem(self.app.prefs.shortcuts, action, combo)
        self._rec_shown = shortcuts.combo_tokens(combo)
        self._rec_combo = combo if why is None else None
        self._rec_words = self._why_words(why)
        self._paint_key_row(self._row_of(action))
        return "break"

    def _rec_release(self, event):
        if self.recording is None:
            return None
        if self._rec_combo is None and self._rec_shown and self._rec_shown[-1] == "…":
            self._rec_shown = None          # (the modifiers let go: ask again)
            self._paint_key_row(self._row_of(self.recording))
        return "break"

    def _rec_focus_check(self):
        """The keys went elsewhere (a click on another part of the app): choosing stops."""
        if self.recording is None:
            return
        try:
            now = self.key_listener.focus_get()
        except (KeyError, tk.TclError):
            now = None
        if now is not None and now is not self.key_listener:
            self._rec_stop()

    def _why_words(self, why):
        if why is None:
            return tr("keys_hint")
        kind, what = why
        if kind == "taken":
            return tr("keys_taken", name=tr(shortcuts.NAMES[what]))
        if kind == "editing":
            return tr("keys_editing", name=tr(what))
        return tr("keys_modifier" if kind == "modifier" else "keys_unusable")

    def _restore_key(self, action):
        """Its default back; when another function has it now, why not, in the row."""
        self._rec_stop()
        why = shortcuts.problem(self.app.prefs.shortcuts, action, shortcuts.ACTIONS[action])
        if why is not None:
            caps, under, note = self._key_lines[self._row_of(action)]
            note.configure(text=self._why_words(why))
            note.pack(side="right")
            under.pack(fill="x")
            return
        self.app.set_shortcut(action, None)

    # -- update: the version large, its state with an icon, when it was checked, the notes
    def _b_update(self, p):
        px = self.app.px
        inner = self._card(p)
        top = self._on_card(tk.Frame(inner, bd=0))
        top.pack(fill="x")
        self._card_text(top, f"v{version.VERSION}", font=ui_font(16, True)).pack(side="left")
        self._card_text(top, tr("upd_installed", v=version.VERSION), muted=True).pack(side="left", padx=(px(8), 0),
                                                                                     anchor="s", pady=(0, px(3)))
        state = self._on_card(tk.Frame(inner, bd=0))
        state.pack(fill="x", pady=(px(6), 0))
        self._update_icon = self._on_card(tk.Label(state, bd=0))
        self._update_icon.pack(side="left", padx=(0, px(4)))
        self.update_status = self._card_text(state, font=ui_font(9, True), wrap=True)
        self.update_status.pack(side="left", fill="x", expand=True)
        self._update_when = self._card_text(inner, muted=True, font=(UI_FONT, 8))
        self._update_when.pack(fill="x")
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x", pady=(px(8), 0))
        self.update_check = FlatButton(row, tr("upd_check"), self.app.update_check)
        self.update_check.pack(side="left")
        self.flat.append(self.update_check)
        self.update_box = tk.Frame(p, bd=0)              # the offer: the notes, Update now / Not now
        self.update_box.pack(fill="x", padx=px(14))
        self.rows.append(self.update_box)
        self.update_notes = self._wrap(tk.Label(self.update_box, font=(UI_FONT, 9), anchor="w", justify="left"))
        self.muted.append(self.update_notes)
        self.update_buttons = tk.Frame(self.update_box, bd=0)
        self.rows.append(self.update_buttons)
        self.update_now = FlatButton(self.update_buttons, tr("upd_now"), self.app.update_install)
        self.update_now.pack(side="left", padx=(0, px(6)))
        self.update_later = FlatButton(self.update_buttons, tr("upd_later"), lambda: self.app.updater.dismiss())
        self.update_later.pack(side="left")
        self.flat += [self.update_now, self.update_later]
        self.update_elsewhere = self._wrap(tk.Label(self.update_box, font=(UI_FONT, 9), anchor="w", justify="left"))
        self.update_elsewhere.configure(text=tr("upd_elsewhere"))
        self.muted.append(self.update_elsewhere)
        self._updater = self.app.updater
        self._updater.listeners.append(self._sync_update)
        self.page_syncs["set_update"] = self._sync_update

    def _b_report(self, p):
        """Report a problem (v1.2.7): the newest error, and the button that opens it on GitHub, ready-filled
        (report.py); what goes, and what never does."""
        px = self.app.px
        inner = self._card(p)
        self.report_status = self._card_text(inner, font=ui_font(9, True), wrap=True)
        self.report_status.pack(fill="x")
        row = self._on_card(tk.Frame(inner, bd=0))
        row.pack(fill="x", pady=(px(8), 0))
        self.report_send = FlatButton(row, tr("rep_send"), self.app.report_problem)
        self.report_send.pack(side="left")
        self.report_log = FlatButton(row, tr("rep_log"), self.app.show_error_log)    # (or the file itself, by
        self.report_log.pack(side="left", padx=(px(6), 0))                            # mail or chat: the user)
        Tooltip(self.report_log, tr("rep_log_tip"))
        self.flat += [self.report_send, self.report_log]
        self._card_text(inner, tr("rep_private"), muted=True, font=(UI_FONT, 8), wrap=True).pack(
            fill="x", pady=(px(8), 0))
        self.page_syncs["set_report"] = self._sync_report

    def _sync_report(self):
        if "set_report" not in self.pages:
            return
        last = self.app.last_error()
        if last is None:
            text = tr("rep_none")
        else:
            when, what = last
            text = tr("rep_last", when=when.strftime("%Y-%m-%d %H:%M")) + "\n" + what
        self.report_status.configure(text=text)

    def _sync_update(self):
        if "set_update" not in self.pages:
            return
        u, px = self.app.updater, self.app.px
        c, k = self.nw.colors, self._card_colors()
        if getattr(self, "_update_seen", None) == "checking" and u.state in ("latest", "available", "error"):
            u.checked_at = datetime.now()           # (every note's page shows the same time)
        self._update_seen = u.state
        for w in self.update_box.winfo_children():
            w.pack_forget()
        release = u.release
        status = {"checking": lambda: tr("upd_checking"), "latest": lambda: tr("upd_latest"),
                  "error": lambda: tr(u.error, e=u.error_detail) if u.error else "",
                  "available": lambda: tr("upd_new", v=release.version) if release else "",
                  "downloading": lambda: tr("upd_downloading", pct=round(u.progress * 100)),
                  "installing": lambda: tr("upd_installing")}.get(u.state, lambda: "")()
        self.update_status.configure(text=status or tr("upd_not_checked"))
        tone = {"latest": c.done if hasattr(c, "done") else c.fg, "error": c.danger}.get(u.state, c.fg)
        ink = readable(self.frame, tone, k.rest, TEXT_CONTRAST)
        self.update_status.configure(fg=ink)
        glyph = UPDATE_ICONS.get(u.state)
        if glyph:
            paint_glyph(self.app, self._update_icon, glyph, ink, box=ICON_BOX)
        else:
            self._update_icon.configure(image="")
        at = getattr(u, "checked_at", None)
        self._update_when.configure(text=tr("upd_checked", t=at.strftime("%H:%M")) if at else "")
        if u.state == "available" and release is not None:
            from ui_views import UPDATE_NOTE_LINES
            lines = release.notes.split("\n") if release.notes else []
            if len(lines) > UPDATE_NOTE_LINES:
                lines = lines[:UPDATE_NOTE_LINES] + ["…"]
            if lines:
                self.update_notes.configure(text="\n".join(lines))
                self.update_notes.pack(fill="x", pady=(px(2), 0))
            if u.can_install:
                self.update_buttons.pack(anchor="w", pady=(px(8), px(10)))
            else:                               # (a run from the repo or an unzipped folder)
                self.update_elsewhere.pack(fill="x", pady=(px(8), px(10)))
        busy = u.state in ("checking", "downloading", "installing")     # Check does nothing then
        self.update_check.configure(fg=c.muted if busy else c.fg, cursor="" if busy else "hand2")
