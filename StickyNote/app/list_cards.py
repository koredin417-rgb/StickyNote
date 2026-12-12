"""The memo cards' colours and their lift under the pointer, shared by the list and the bin (split
from ui_views.py, v1.2.25)."""
from __future__ import annotations

import tkinter as tk
from typing import NamedTuple
from ui_common import *  # noqa: F401,F403


# ---- list cards (Phase 9, 2026-11-28): title first, paper lift, the current memo in its own tone
CARD_LEVELS = CAL_HOVER_STEPS    # a card lifts through this many colours (0 rest .. 5 lit), like a calendar day


CARD_LIFT_IN_MS, CARD_LIFT_OUT_MS = CAL_HOVER_IN_MS, CAL_HOVER_OUT_MS


CARD_RISE_AT = 3                 # ... and rises 1 px at this level (a 1 px step has no in-between)


SHADOW_REST = (0.10, 0.06, 0.03)         # the strips under a card: the page toward black (paper lift)


SHADOW_LIT = (0.14, 0.10, 0.06, 0.03)    # ... a step deeper under a lifted card


SHADOW_DARK = 3.0                # ... these many times as strong on a dark page


CARD_MIN_TINT = 1.12             # a lifted card differs from its rest colour at least this much (pale colours too)


CARD_ON_PAGE = (0.45, 0.08)      # a card the page's own colour is mixed this far toward white (light, dark page)


CARD_EDGE_CONTRAST = 2.2         # the current memo's edge on its card


CARD_GAP = 4                     # px at 100 % between one card's shadow and the next card


class CardColors(NamedTuple):
    rest: str               # the card at rest
    lit: str                # ... under the mouse or picked with the arrow keys
    fg: str
    muted: str              # dates and the done to-dos (readable on ``lit`` too)
    edge: str               # the current memo's edge: a mid tone of its own colour
    label: str              # "현재 메모": that colour's readable dark (or light) shade
    rest_strips: tuple      # the four 1 px strips under the card (the last one is the page)
    lit_strips: tuple
    ramp: list              # level -> (card colour, strips), 0 .. CARD_LEVELS
    pressed: str = ""       # a Settings row held down (deeper than ``lit``, 2026-12-13)


CARD_HOVER = "D"                 # a card under the mouse: "A" a half-step tint, "D" the same fill and a ring


CARD_ICON_PAD = 4                # a card's pin and bin: room round each (px at 100 %) ...


CARD_ICON_GAP = 6                # ... and between them (the user: "too close together")


CARD_LIT_K = 0.5                 # a card under the mouse / picked: this much of the full step (option A)


_CARD_COLORS: dict = {}          # (memo colour, page colour) -> CardColors: cards are built while scrolling


def card_colors(widget, note_color, page_bg) -> CardColors:
    """A list card's colours (cached: the same few colour pairs come back at every scroll)."""
    key = (str(note_color).upper(), str(page_bg).upper())
    k = _CARD_COLORS.get(key)
    if k is None:
        if len(_CARD_COLORS) > 256:
            _CARD_COLORS.clear()
        k = _CARD_COLORS[key] = _card_colors(widget, note_color, page_bg)
    return k


def _card_colors(widget, note_color, page_bg) -> CardColors:
    """A list card's colours, worked out once: all from the memo's own colour and the page."""
    c = Colors.of(widget, note_color)
    rest = c.bg
    if str(rest).upper() == str(page_bg).upper():           # it would vanish into the page
        rest = _mix(widget, rest, "#FFFFFF", CARD_ON_PAGE[1] if c.dark else CARD_ON_PAGE[0])
    lit, steps = shade(widget, rest, 1), 1
    while contrast(widget, rest, lit) < CARD_MIN_TINT and steps < 8:
        steps += 1
        lit = shade(widget, rest, steps)
    lit = rest if CARD_HOVER == "D" else _mix(widget, rest, lit, CARD_LIT_K)   # (A: half the step; D: no tint)
    base = c.color if c.tinted else shade(widget, rest, 4)
    edge = readable(widget, base, rest, CARD_EDGE_CONTRAST)
    label = readable(widget, edge, lit, TEXT_CONTRAST)
    muted = readable(widget, c.muted, lit, TEXT_CONTRAST)
    k = SHADOW_DARK if luminance(widget, page_bg) < 0.18 else 1.0
    rest_strips = tuple(_mix(widget, page_bg, "#000000", min(1.0, w * k)) for w in SHADOW_REST) + (page_bg,)
    lit_strips = tuple(_mix(widget, page_bg, "#000000", min(1.0, w * k)) for w in SHADOW_LIT)
    n = CARD_LEVELS
    ramp = [(rest, rest_strips)]
    for i in range(1, n):
        ramp.append((_mix(widget, rest, lit, i / n),
                     tuple(_mix(widget, a, b, i / n) for a, b in zip(rest_strips, lit_strips))))
    ramp.append((lit, lit_strips))
    return CardColors(rest, lit, c.fg, muted, edge, label, rest_strips, lit_strips, ramp)


class CardLift:
    """A list card's lift, level 0 (rest) .. CARD_LEVELS (lit): its colour deepens one step, the
    shadow deepens to four strips, and at CARD_RISE_AT it rises 1 px (the card moves up into the
    gap above it, so the row's height never changes). The pin and trash show while lifted.
    The card is one canvas (v1.2.8: its 15 widgets were 15 windows, ~15 ms each to show while
    scrolling): ``card`` is the canvas, the rest are its items."""

    def __init__(self, app, card, colors, body, ring, strips, icons, edge=None, title=None, rise=1):
        self.app, self.card, self.colors = app, card, colors
        self.body, self.ring, self.strips = body, ring, strips
        self.icons = icons                  # [(item, glyph, colour, colour under the mouse, always shown)]
        self.edge, self.title, self._rise_px = edge, title, rise
        self.level, self.risen, self.icons_shown = 0, False, None
        self.pointed = set()                # the icons under the mouse (it may reach one before the lift)
        self._show_icons(False)
        for item, *_ in icons:
            card.tag_bind(item, "<Enter>", lambda e, it=item: self.point(it, True), add="+")
            card.tag_bind(item, "<Leave>", lambda e, it=item: self.point(it, False), add="+")

    def point(self, item, on):
        (self.pointed.add if on else self.pointed.discard)(item)
        self._paint_icon(item)

    def _paint_icon(self, item):
        for it, glyph, color, hover, always in self.icons:
            if it != item:
                continue
            try:
                if (self.icons_shown or always) and self.app.icons.available:
                    photo = self.app.icons.photo(glyph, hover if it in self.pointed else color,
                                                 self.app.px(SMALL_ICON_BOX))
                    self.card.itemconfigure(it, image=photo, state="normal")
                else:
                    self.card.itemconfigure(it, state="hidden")
            except tk.TclError:
                pass

    def _show_icons(self, on):
        if on == self.icons_shown:
            return
        self.icons_shown = on
        for item, *_ in self.icons:
            self._paint_icon(item)

    def set(self, level):
        level = max(0, min(CARD_LEVELS, level))
        bg, strips = self.colors.ramp[level]
        cv = self.card
        try:
            cv.itemconfigure(self.body, fill=bg)
            ring = (_mix(cv, self.colors.rest, self.colors.edge, level / CARD_LEVELS)
                    if CARD_HOVER == "D" else bg)    # (D: the ring comes in with the lift, the fill stays)
            cv.itemconfigure(self.ring, fill=ring)
            for s, color in zip(self.strips, strips):
                cv.itemconfigure(s, fill=color)
            rise = level >= CARD_RISE_AT
            if rise != self.risen:
                self.risen = rise
                cv.move("lift", 0, -self._rise_px if rise else self._rise_px)
        except tk.TclError:
            return
        self.level = level
        self._show_icons(level > 0)

    def to(self, target, fade=True):
        """Lift (target CARD_LEVELS) or settle (0), from wherever it is now."""
        target = max(0, min(CARD_LEVELS, target))
        stop_animation(self.card, "lift")
        start = self.level
        if target == start:
            return
        if not fade:
            self.set(target)
            return
        up = target > start
        ms = (CARD_LIFT_IN_MS if up else CARD_LIFT_OUT_MS) * abs(target - start) / CARD_LEVELS

        def step(k):
            level = round(start + (target - start) * k)
            if level != self.level:
                self.set(level)
        animate(self.card, "lift", max(1, round(ms)), step, lambda: self.set(target),
                ease=anim.ease_out if up else anim.ease_in, kind="fade")


class _ItemText:
    """A canvas text item that answers as a label does (cget / configure text and fg): the bin card's
    "n days left", which the delete step turns into "click again" (BinView._confirm). ``after``: the
    text right of it, moved along when it changes width."""

    def __init__(self, cv, item, font, after=None):
        self.cv, self.item, self.font, self.after = cv, item, font, after

    def cget(self, key):
        return self.cv.itemcget(self.item, {"fg": "fill"}.get(key, key))

    def configure(self, **kw):
        if "fg" in kw:
            kw["fill"] = kw.pop("fg")
        old = font_of(self.cv, self.font).measure(self.cv.itemcget(self.item, "text"))
        self.cv.itemconfigure(self.item, **kw)
        if self.after is not None and "text" in kw:
            self.cv.move(self.after, font_of(self.cv, self.font).measure(kw["text"]) - old, 0)
    config = configure

    def winfo_exists(self):
        try:
            return bool(self.cv.winfo_exists())
        except tk.TclError:
            return False


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
