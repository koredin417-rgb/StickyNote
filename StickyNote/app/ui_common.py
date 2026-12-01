"""Shared pieces of the Sticky Note UI: constants, colors, animation, icons, small widgets, menus."""
from __future__ import annotations

import calendar as _calendar
import colorsys
from collections import OrderedDict
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageGrab, ImageTk

import anim
import holidays
import shortcuts
import texts
import perf
import winapi
from geom import CAL, PILE_RESET, PILE_STEP, TILE_SHRINK_STEP    # noqa: F401  (shared with the Tk-free modules)
from geom import overlap as _overlap, pad_box as _pad_box, shown_h as _shown_h, touching as _touching  # noqa: F401
from icon import draw_icon
from store import (BIN_DAY_CHOICES, CURSOR_COLORS, CUSTOM_COLORS, EMPTY_TITLE, INLINE, LIST_SORTS, MARK_KINDS,
                   PIN_LIMIT_MAX, SNAP_GAPS, STYLES, TIDY_ORDERS, Note, NoteStore, Pad, Prefs)
from texts import tr
_APP_PART = True                # marks the modules that make up the UI (set_shared)


APP_NAME = "Sticky Note"
FONT_DIR = Path(__file__).resolve().parent / "fonts"      # Pretendard, the default memo font

GLYPH = {
    "add": "", "note": "", "list": "", "calendar": "",
    "style": "", "pin": "", "pinned": "", "gear": "",
    "minimize": "", "close": "", "check": "", "back": "",
    "search": "", "prev": "", "next": "",
}
GLYPH["trash"] = ""                 # Delete (bin)
GLYPH["on_top"] = ""         # keep on top: Windows' own icon (Calculator); the pin is the list's (Q4)
GLYPH["select"] = "\ue762"         # the memo list's select mode (backlog 4)
GLYPH["folder"] = "\ue8b7"         # Open folder (a failed save; Settings, memo folder)
GLYPH["report"] = "\ued15"         # Feedback: report a problem (v1.2.7)
GLYPH.update(copy="\ue8c8", select_all="\ue8b3")     # the memo text's menu (U2)
GLYPH.update(bold="\ue8dd", italic="\ue8db", underline="\ue8dc", strike="\uede0",
             bullets="\ue8fd", todo="\ue73a", picture="\ueb9f")       # the format bar under the memo
GLYPH.update(undo="\ue72c", remove="\ue711", more="\ue712")     # more: the rail's \u22ef
GLYPH.update(lock="\ue72e", unlock="\ue785", expand="\ue740", shrink="\ue73f")    # calendar header
GLYPH.update(fold="\ue70d", unfold="\ue76c", sort="\ue8cb")     # list part heads: open / folded, sort switch
# menus, the bin, the undo bar, empty pages (icons in place of words; the words stay in tooltips)
GLYPH.update(undo_action="\ue7a7", restore="\ue777", open_window="\ue8a7", unpin="\ue77a", tidy="\uf0e2",
             one_day="\ue8bf", info="\ue946", link="\ue71b", cut="\ue8c6", fit="\ue9a6", paste="\ue77f",
             empty_note="\ue70b", fold_up="\ue70e", fold_down="\ue70d")
     # on a to-do line under the mouse (undo: drawn mirrored)
ICON_FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
ICON_FONT_FILES = {"Segoe Fluent Icons": "SegoeIcons.ttf", "Segoe MDL2 Assets": "segmdl2.ttf"}
# icons C (2026-11-28): one size scale — rail 16, bars and rows 14, the list 12, the small arrows 12
RAIL_ICON_BOX = 16               # the rail's buttons (px at 100 %), centred in their button
ICON_BOX = 14                    # every other bar icon (the top bar, the bottom bar, Settings rows)
SMALL_ICON_BOX = 12              # icons inside the list
SECTION_ICON_BOX = 12            # ▾ / ▸ and the sort icon beside the list's part heads, Settings' ›
CHIP_PAD = 3                     # a button that is on: its icon on a rounded chip this much bigger a side
FORMAT_CONFIRM_MS = anim.BASE    # phase 10 I: a button's chip grows in (or out) once; the text's tint
                                 # fades over twice this
BIN_ICON_BOX = 18                # the bin's icon under the memo list (px at 100 %)
OPTICAL_SCALE = {GLYPH["minimize"]: 0.8, GLYPH["close"]: 0.8}   # they fill the box corners: draw smaller
UI_FONT = texts.UI_FONTS[texts.DEFAULT]    # changes with the language (Korean: Malgun Gothic)
UI_BOLD = texts.UI_BOLD_FONTS[texts.DEFAULT]     # bold UI text: (UI_BOLD, size, "bold")

PALETTE = (
    ("Yellow", "#FFF4A3"), ("Orange", "#FFE0B8"), ("Pink", "#FFD6E7"),
    ("Purple", "#E3D7FF"), ("Blue", "#CFE6FF"), ("Green", "#CDEFC4"),
    ("Mint", "#C9F0E8"), ("White", "#FFFFFF"), ("Gray", "#E6E6E8"),
    ("Charcoal", "#2E2E2E"),
)

MIN_W, MIN_H = 260, 205         # (v1.2.6: the five view buttons with their divider, the Settings gear and ⋯ always fit)
GRIP_REACH = 28                  # on the list and bin pages the grip shows only this close to the corner
TOAST_RADIUS, TOAST_INSET = 9, 3   # the bottom bar: a rounded card this round, its words this far in
SETTINGS_MIN_W, SETTINGS_MIN_H = 320, 420     # Settings opens at least this big (the window only: D)
SETTINGS_KEEP_MS = 60_000       # a note's Settings page is kept this long after it is left (back again: at
                                # once), then freed: some 2-3 MB of widgets a note, made again when opened
SETTINGS_AHEAD_MS = 2500        # a note's Settings made this long after it shows, once the app is quiet (v1.2.14:
                                # the first opening only shows it; its list is a dozen widgets, kept)
SETTINGS_PREFETCH_MS = 120      # resting on the gear this long makes Settings' page ahead of the click
SAVE_DELAY_MS = 400
SAVE_SOON_MS = 1000              # save_soon: once the motion an action started is over, at most this late
SIGNAL_POLL_MS = 10_000          # the signal files (an older launcher or installer): the port is the way now
DOUBLE_CLICK_MS = 260
BIN_DAYS = 7                     # memos stay in the bin this long, then are deleted for good (Settings)
UNDO_MS = 8000                   # how long the "Moved to the bin · Undo" bar stays
SAVE_FAILS_NOTICE = 2            # saves failed in a row before every note says so (Q8)
SAVED_DOT = 6                    # phase 10 K: the dot by the date after a save (px at 100 %) ...
SAVED_DOT_MS = 3 * anim.LONG     # ... fading in and out over this ...
SAVED_DOT_PAUSE_MS = 1200        # ... once the memo was saved and no key came for this long
BACKUP_NOTICE_MS = 300           # memos loaded from the backup: the notice after start (Q8)
CONFIRM_MS = 3000                # "click again to delete" waits this long for the second click
NOTICE_MS = 3500                 # a short notice in the bottom bar
TIP_MS = 10000                   # a one-time tip stays this long (or until its ×)
PREVIEW_DELAY_MS = 250           # resting on a memo card this long shows the whole memo
PREVIEW_HIDE_MS = 300            # after leaving the card (time to move onto the preview)
TEXT_MIN_LINES = 3               # on a small image memo the picture shrinks so the text keeps this many lines
SNAP_REACH = 14                  # a dragged note snaps when an edge comes this close (px at 100 %; 24 drew it in
                                 # from too far, the user, v1.2.11)
SNAP_HOLD = 24                   # ... and stays snapped until the pointer goes this far from there
SNAP_SETTLE_S = 0.18             # ... a snap eases in (and out) on a critically damped spring: 90 % in 180 ms,
                                 # from the speed the note had, no overshoot (B8; a 65 ms lag read as a bump, v1.2.11)
SNAP_SPRING_W = 3.89 / SNAP_SETTLE_S     # (its rate: (1 + wt) e^-wt = 0.1 at SNAP_SETTLE_S)
THROW_WINDOW_S, THROW_MIN_S = 0.08, 0.03   # a drop's speed: the pointer's last 80 ms (none under 30 ms)
SNAP_ALIGN_PULL = 0.10           # touching a note on one side, its edges line up from this far (share of the size)
SNAP_ALIGN_MAX = 32              # ... at most this far (px at 100 %: a quarter of a tall note, ~80 px, pulled it
                                 # into line from too far, the user, v1.2.11)
NEW_SNAP_PULL = 0.30             # a new note goes into the slot it lands this near to (share of its size)
CLOSE_ALL_S = 2.0                # notes closed this shortly before the last one count as "close all"
IMAGE_PATTERNS = "*.png *.jpg *.jpeg *.gif *.bmp *.webp"
BULLET = "• "                     # a bulleted line starts with this
TODO, DONE = "\u2610 ", "\u2611 "  # a to-do line starts with an empty box, a done one with a ticked box
LINE_MARKS = (BULLET, TODO, DONE)   # all two characters long
BOX_FONT = "Segoe UI Symbol"        # draws the boxes the same in any memo font
FINISH_TYPING_TAG = "FinishTyping"  # bind tag: a click in a text field first finishes a Korean syllable
DATE_ROW_H = 36                  # a note's date row along its top, its edge included: the folded strip
RAIL_W = 38                      # the rail down a note's left side, with its controls
RAIL_BUTTON = (30, 26)           # ... its buttons (w, h)
RAIL_PAD = 6                     # ... the room above its first button and under its ⋯
RAIL_GAP = 9                     # ... between its nav and format buttons (a short line in the middle)
DATE_NUM_PX = 18                 # the date row: today's day, bold (px, not pt; 22 before v1.2.6, item 19: the memo's title first) ...
DATE_SMALL_PX = 13               # ... the month and weekday beside it, a folded memo's text, a page's name
CAL_NUM_PX = 28                  # the calendar's head: the month's number, bold (px) ...
CAL_YEAR_PX = 13                 # ... and the year beside it, on its baseline (like the note's date row)
GLIDE_MS = anim.LONG             # a note sliding back onto the screen / detaching
FLASH_MS = 400                   # a new or reopened note's top bar fades from the theme color this long
NEW_SLIDE_MS = anim.LONG         # a new note slides out from behind the note it was made from
GROUP_RING = (6, 9, 2)           # the line around notes moving together: gap, corner radius, width (px at 100 %)
# short animations (ms): windows fade or slide; Tk cannot fade the widgets inside a window
TIP_FADE_MS = anim.FAST          # a tooltip fades in
PEEK_OFFSET = (12, 18)           # a day's memo preview: down-right of the pointer (px at 100 %)
PEEK_DROP = 10                   # ... it drops this far into place when the day changes
PEEK_DROP_MS = anim.BASE 
ROLL_MS = anim.BASE              # folding: the note rolls up to its top bar
MINIMIZE_MS = 280                # minimize: it rolls up, and (overlapping) its bar slides down and fades (B5)
SCREEN_POLL_MS = 15_000          # the monitors are read this often anyway (a change is an event: "screens")
SCREEN_SETTLE_POLL_MS = 300      # ... and this often while a change settles
SCREEN_SETTLE_MS = 600           # ... and a change is taken in once it has stayed this long
SCREEN_SETTLE_MAX_MS = 3000      # ... or, if it keeps changing (a taskbar settling), after this long anyway
MULTI_MIN_MS = 60                # minimize messages this close together are Win+M: no animation
MENU_FADE_MS = anim.FAST         # a menu fades in (and drops MENU_DROP px into place), and fades out in exit_ms of it
MENU_DROP = 6                    # ... px at 100 %
BADGE_COLOR = "#E5484D"          # the dot of news on a button (a newer version on the gear, v1.2.19)
OPEN_FADE_MS = 160               # a new or reopened note fades in (and blinks)
CLOSE_FADE_MS = anim.FAST        # a closed note fades out (ease-in: it lets go, then goes)
CAL_SHOW_MS = anim.BASE          # the calendar slides out from its note and fades in (and back)
CAL_SLIDE = 8                    # ... this far (px at 100 %)
HOVER_FADE_MS = anim.FAST        # the calendar turns solid under the mouse
PAGE_MS = anim.BASE              # moving between the memo, list, settings and bin pages: the new one fades in
PAGE_SHIFT = 12                  # ... sliding this far (px at 100 %): forward from the right, back from the left
DRILL_MS = 330                   # Settings' list <-> a page: drill-in (the user's pick C, v1.2.14), this long in all
DRILL_OUT_MS = 90                # ... the page shown leaves (grows a little, fades into the page's colour) this fast
DRILL_IN_AT_MS = 0               # ... and the new one comes up from the start (from 94 %), over it: the list going
                                 # first read as Settings loading again (the user, v1.2.14; was 80 of 120 ms)
DRILL_LEAD_MS = 16               # ... each frame drawn this far on (where it is as it reaches the screen): the first
                                 # one at 0 was the list as it showed, one frame of nothing moving
DRILL_GROW, DRILL_FROM = 0.04, 0.94   # ... how much the leaving page grows, what the coming one grows from
DRILL_NUDGE = 2                  # its window's alpha this many bytes under and back each frame: Windows shows a
                                 # layered window anew only then (see rail_calm.RAIL_NUDGE)
PAGE_DEPTH = {"home": 0, "list": 1, "settings": 1, "bin": 2}   # deeper (or level) is forward: the bin is in the list
CAL_HEAD_BUTTON_W = 20           # the calendar head's buttons (px at 100 %): six of them fill what five of 24 did
CAL_HOVER_IN_MS, CAL_HOVER_OUT_MS = anim.FAST, anim.BASE   # a day under the mouse fades in, the one left out ...
CAL_HOVER_STEPS = 5              # ... through this many colours (a fixed ramp: no new picture per frame)
HEAD_INK_STEPS = 6               # the month head's "this month" icon fades through this many steps
MONTH_SLIDE_MS = anim.LONG       # paging months: the shown one slides out as the next slides in
VIEW_DIP_MS = anim.FAST          # big <-> mini by the user's click: the calendar dips out this fast, then fades back
DELETE_FLY_MS = anim.LONG        # a deleted memo's picture flies into the bin icon
TOAST_RISE_MS = anim.BASE        # the Undo / notice bar rises into place ...
TOAST_RISE = 10                  # ... from this far below (px at 100 %)
PICTURE_FADE_MS = anim.BASE      # the next picture (tab) fades over the last one
CHIP_SETTLE_MS = anim.FAST       # a dropped memo title slides into its new day
DONE_FADE_MS = anim.BASE         # a ticked to-do shows dark, then fades to its done color
BIG_CELL = (100, 84)             # a day in the big month view (px at 100 %), until resized
BIG_CELL_MIN, BIG_CELL_MAX = (64, 52), BIG_CELL     # never bigger than its default size (grip, docked or not)
SMALL_CELL = (32, 30)            # a day in the small month view (px at 100 %)
SMALL_CELL_MIN, SMALL_CELL_MAX = SMALL_CELL, SMALL_CELL     # the mini is locked at this size: bigger is the big view
PERIOD_BAND_H = 15               # a period memo's band in the big view (px at 100 %): 8 pt text
MEMO_CHIP_H = 18                 # a memo title in the big view (px at 100 %): 9 pt text
CAL_MIN_ALPHA = 0.92             # the calendar is never more see-through than this: what is behind stays out of its text
TOP_BUTTON_H = 28                # icon buttons in the top bar
assert PILE_STEP == DATE_ROW_H       # a folded note's height; geom keeps the 100 % value (it cannot import this module)
TIDY_SIZES = {"small": (260, 200), "medium": (320, 280), "large": (400, 360)}   # "Tidy up" (px at 100 %)


def today_label(d: date, lang: str | None = None) -> str:
    """``d`` in the date format chosen in Settings."""
    return texts.day_label(d, lang=lang)


def set_shared(name, value):
    """A setting the code reads as a plain name (UI_FONT, BIN_DAYS) changed while running:
    every part of the UI (ui_common … app) holds its own copy of the name, so all get it."""
    for module in list(sys.modules.values()):
        if getattr(module, "_APP_PART", False):
            setattr(module, name, value)


def use_language(code: str) -> str:
    """Switch the words and the UI font. Windows made afterwards use them."""
    code = texts.set_language(code)
    set_shared("UI_FONT", texts.UI_FONTS[code])
    set_shared("UI_BOLD", texts.UI_BOLD_FONTS[code])
    return code


def ui_font(size, bold=False):
    """UI text at ``size``: plain (Pretendard Medium) or bold (Pretendard's own Bold face)."""
    return (UI_BOLD, size, "bold") if bold else (UI_FONT, size, "normal")


def memo_title(note: Note) -> str:
    return tr("untitled") if note.title == EMPTY_TITLE else note.title


def _date_label(iso: str) -> str:
    try:
        return today_label(date.fromisoformat(iso))
    except (TypeError, ValueError):
        return ""


# --------------------------------------------------------------------------- colors
def _rgb(widget, color):
    if isinstance(color, str) and len(color) == 7 and color[0] == "#":     # "#RRGGBB": no need to ask Tk
        try:
            return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        except ValueError:
            pass
    return tuple(v / 65535 for v in widget.winfo_rgb(color))


def _mix(widget, a, b, t):
    ra, rb = _rgb(widget, a), _rgb(widget, b)
    return "#%02X%02X%02X" % tuple(round((x + (y - x) * t) * 255) for x, y in zip(ra, rb))


def shade(widget, color, steps=1):
    """``color`` ``steps`` steps darker (lighter on dark colors), keeping its hue."""
    r, g, b = _rgb(widget, color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    dark = 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.5
    l = min(1.0, l + 0.06 * steps) if dark else max(0.0, l - 0.07 * steps)
    return "#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def opposite_color(widget, theme, bg):
    """The text cursor's color: the main theme color's opposite hue (보색), made dark on a
    light memo and light on a dark one so the thin cursor is easy to see. A theme with no
    hue (white, gray, black) gives a plain gray cursor."""
    r, g, b = _rgb(widget, theme)
    h, _l, s = colorsys.rgb_to_hls(r, g, b)
    br, bg_, bb = _rgb(widget, bg)
    dark_bg = 0.2126 * br + 0.7152 * bg_ + 0.0722 * bb < 0.5
    s = 0.0 if s < 0.08 or max(r, g, b) - min(r, g, b) < 0.04 else max(s, 0.7)
    l = 0.72 if dark_bg else 0.38
    return "#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb((h + 0.5) % 1.0, l, s))


# readable colors (WCAG 2 contrast): text and marks are worked out to reach a contrast with
# what they sit on, so any memo or theme color, a strong red too, stays readable
TEXT_CONTRAST = 4.5         # text: memo text, day numbers, weekday letters
MARK_CONTRAST = 3.0         # marks and icons: memo bars under a day, selection lines
TINT_BELOW = 7.0            # a color whose best text reads under this gets a pale page in its hue
TINT_LUMINANCE = 0.80       # ... this light (WCAG luminance); the color itself goes on the bar and frame
DARK_INK, LIGHT_INK = "#202020", "#F3F3F3"
_readable_made: dict = {}


def _hls(h, l, s):
    return "#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def luminance(widget, color) -> float:
    """WCAG relative luminance: 0 black .. 1 white."""
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in _rgb(widget, color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(widget, a, b) -> float:
    """WCAG contrast ratio of two colors: 1 .. 21."""
    la, lb = sorted((luminance(widget, a), luminance(widget, b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_for(widget, bg) -> str:
    """Text on ``bg``: the near-black or near-white that reads better there (pure black or
    white when that one stays under TEXT_CONTRAST)."""
    dark = contrast(widget, "#000000", bg) >= contrast(widget, "#FFFFFF", bg)
    ink, plain = (DARK_INK, "#000000") if dark else (LIGHT_INK, "#FFFFFF")
    return ink if contrast(widget, ink, bg) >= TEXT_CONTRAST else plain


def text_contrast(widget, color) -> float:
    """How well text reads on ``color``: its ink's contrast."""
    return contrast(widget, ink_for(widget, color), color)


def needs_tint(widget, color) -> bool:
    """A color too strong for text: it gets a pale page unless kept solid (Settings)."""
    return text_contrast(widget, color) < TINT_BELOW


def readable(widget, color, bg, need) -> str:
    """``color``, lighter or darker (same hue and saturation) just enough to reach ``need``
    against ``bg``; unchanged when it does already. If no shade of it gets there, ``bg``'s ink."""
    key = (str(color).upper(), str(bg).upper(), need)
    if key not in _readable_made:
        found = color if contrast(widget, color, bg) >= need else None
        h, l0, s = colorsys.rgb_to_hls(*_rgb(widget, color))
        for step in range(1, 101) if found is None else ():
            for l in (l0 - step / 100, l0 + step / 100):
                if found is None and 0 <= l <= 1 and contrast(widget, _hls(h, l, s), bg) >= need:
                    found = _hls(h, l, s)
            if found is not None:
                break
        _readable_made[key] = found or ink_for(widget, bg)
    return _readable_made[key]


def pale(widget, color) -> str:
    """A pale page in ``color``'s hue, as light as TINT_LUMINANCE."""
    h, l, s = colorsys.rgb_to_hls(*_rgb(widget, color))
    s = min(s, 0.85)
    while l < 1 and luminance(widget, _hls(h, l, s)) < TINT_LUMINANCE:
        l = min(1.0, l + 0.005)
    return _hls(h, l, s)


def _at_least(widget, bg, toward, t, need):
    """``bg`` mixed ``t`` of the way to ``toward``, or further until it reaches ``need`` against ``bg``."""
    while t < 1 and contrast(widget, _mix(widget, bg, toward, t), bg) < need:
        t = min(1.0, t + 0.02)
    return _mix(widget, bg, toward, t)


def accent_color(widget, theme, bg):
    """A stronger shade of the main theme color for outlines ("here it is"): its hue, made
    vivid, dark enough on a light memo and light enough on a dark one. A theme with no hue
    gives gray."""
    r, g, b = _rgb(widget, theme)
    h, _l, s = colorsys.rgb_to_hls(r, g, b)
    br, bg_, bb = _rgb(widget, bg)
    dark_bg = 0.2126 * br + 0.7152 * bg_ + 0.0722 * bb < 0.5
    s = 0.0 if s < 0.08 or max(r, g, b) - min(r, g, b) < 0.04 else max(s, 0.7)
    l = 0.7 if dark_bg else 0.55
    return "#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def _span_label(note) -> str:
    """The memo's day, or its period ("11/21 ~ 11/25")."""
    if note.end_date:
        return f"{_date_label(note.date)} ~ {_date_label(note.end_date)}"
    return _date_label(note.date)


def fit_text(text: str, room: int, measure, min_char: int, ellipsis: str = "…") -> str:
    """``text`` cut to fit ``room`` px with ``ellipsis`` after it, by binary search (a long memo
    took a measure per character). The same rule as before: the whole text only if text +
    ellipsis fits; else the longest prefix that fits with it, separators trimmed; else the
    ellipsis alone. ``min_char``: the narrowest glyph's width, to cut a long text short first."""
    if not text:
        return ""
    if measure(text + ellipsis) <= room:
        return text
    lo, hi = 0, min(len(text) - 1, room // max(1, min_char) + 2)
    while lo < hi:                          # the longest prefix with measure(prefix + ellipsis) <= room
        mid = (lo + hi + 1) // 2
        if measure(text[:mid] + ellipsis) <= room:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip(" ·") + ellipsis


def _ease_out(t):
    return 1 - (1 - t) ** 3


def animate(widget, key, ms, step, done=None, ease=_ease_out, kind="move", ambient=False):
    """Call ``step(k)`` once a frame for ``ms`` milliseconds, k easing (``ease``, out by
    default) from 0 to 1, then ``done()``: on the app's one frame clock (anim.FrameClock),
    paced to the display. The same key on the same widget replaces the running one. Stops
    quietly when the widget is gone. ``kind``: "move" or "fade" (Animations: Reduced keeps fades)."""
    anim.clock_of(widget).animate(widget, key, ms, step, done, ease, kind, ambient)


def font_of(widget, spec):
    """A tkfont.Font for ``spec`` (a font description: a tuple, or a string like "Pretendard 9"), made
    once per Tk root and kept: measuring made and dropped one at every draw, repaint or <Configure>
    (v1.2.7 review). A named font ("font12") is not kept: it may change."""
    if isinstance(spec, str) and spec.startswith("font") and spec[4:].isdigit():
        return tkfont.Font(font=spec)
    try:
        root = widget._root()
    except AttributeError:
        return tkfont.Font(font=spec)
    fonts = root.__dict__.setdefault("_kept_fonts", {})
    key = spec if isinstance(spec, (str, tuple)) else str(spec)
    f = fonts.get(key)
    if f is None:
        f = fonts[key] = tkfont.Font(root, font=spec)
    return f


def stop_animation(widget, key):
    try:
        clock = anim.clock_of(widget)
        clock.stop(widget, key)
        if key in ("show", "fade"):         # (a window's fade is one "alpha" tween whatever its key: fade();
            clock.stop(widget, "alpha")     # stopping "show" or "fade" stopped nothing, v1.2.7 review)
    except tk.TclError:
        pass


def animating(widget, key) -> bool:
    try:
        return anim.clock_of(widget).active(widget, key)
    except tk.TclError:
        return False


def fade(win, key, start, end, ms, done=None, ease=anim.ease_out):
    """Fade a whole window's opacity (Tk can only fade windows, not the widgets in them). Every
    fade of a window is one "alpha" tween (``key`` is kept for the callers but not used): a fade
    started while another runs turns from where that one is, never jumping to ``start``. A
    fade-out that goes with a move away uses ``ease=anim.ease_in`` (B7)."""
    clock = anim.clock_of(win)
    clock.tween(win, "alpha", end, ms, read=lambda: _alpha(win),
                write=lambda v: win.attributes("-alpha", v),
                frm=None if clock.active(win, "alpha") else start, done=done, ease=ease)


def menu_in(win, x, y, w, h, drop) -> None:
    """A menu or drop-down list opens at (x, y), w x h: it drops ``drop`` px into place (negative:
    it rises, opening upward) while it fades in, over MENU_FADE_MS. Where the Animations setting
    cuts movement it is just there."""
    clock = anim.clock_of(win)
    moves = not clock._instant("move")
    y0 = y - drop if moves else y
    win.geometry(f"{w}x{h}+{x}+{y0}")
    win.attributes("-alpha", 0.0)
    win.deiconify()
    fade(win, "show", 0.0, 1.0, MENU_FADE_MS)
    if moves:
        clock.glide(win, (x, y, x + w, y + h), MENU_FADE_MS, frm=(x, y0, x + w, y0 + h))


def menu_out(win) -> None:
    """A menu closes: it takes no input from now, fades out (ease-in, exit_ms of MENU_FADE_MS), and
    goes."""
    def gone():
        try:
            win.destroy()
        except tk.TclError:
            pass
    try:                                    # click-through while it fades (clicks reach what is under it;
        a0 = min(_alpha(win), 0.999)        # a disabled window would eat them, with a ding): below 1.0
        win.attributes("-alpha", a0)
        winapi.set_click_through(win, True)
    except tk.TclError:
        gone()
        return
    fade(win, "show", a0, 0.0, anim.exit_ms(MENU_FADE_MS), done=gone, ease=anim.ease_in)


def _alpha(win) -> float:
    try:
        return float(win.attributes("-alpha"))
    except (tk.TclError, ValueError):
        return 1.0


class Colors:
    """Every shade a note needs, derived from its one color. A color too strong for text
    (needs_tint) gets a pale page in its hue, and the color itself goes on the top bar, the
    frame and today's tile, unless Settings keeps it solid (``Colors.keep_solid``).
    ``Colors.of`` reuses the set made earlier for the same color."""

    _made: dict = {}
    solid: frozenset = frozenset()      # colors kept solid (Settings), upper case

    @classmethod
    def of(cls, widget, bg, solid=None):
        """``solid``: True for a surface that must stay this color (a top bar); None: as Settings says."""
        key = str(bg).upper()
        key = (key, key in cls.solid if solid is None else bool(solid))
        if key not in cls._made:
            cls._made[key] = cls(widget, bg, key[1])
        return cls._made[key]

    @classmethod
    def keep_solid(cls, colors):
        cls.solid = frozenset(str(c).upper() for c in colors)

    def __init__(self, widget, bg, solid=False):
        self.color = bg                                   # the color as chosen
        self.tinted = not solid and needs_tint(widget, bg)
        bg = self.bg = pale(widget, bg) if self.tinted else bg
        self.fg = ink_for(widget, bg)
        self.dark = luminance(widget, self.fg) > 0.5      # light text: a dark page
        text = TEXT_CONTRAST if contrast(widget, self.fg, bg) >= TINT_BELOW else MARK_CONTRAST
        self.muted = _at_least(widget, bg, self.fg, 0.55, MARK_CONTRAST)
        self.muted_text = readable(widget, self.muted, bg, TEXT_CONTRAST)    # grey words (Q9); icons keep muted
        self.hover = _at_least(widget, bg, self.fg, 0.10, 1.15)
        self.border = _at_least(widget, bg, self.fg, 0.25, 1.4)
        self.select = _at_least(widget, bg, self.fg, 0.22, 1.5)
        self.well = _mix(widget, bg, self.fg, 0.06)
        self.active = _at_least(widget, bg, self.fg, 0.16, 1.3)    # a format button that is on
        self.line = _mix(widget, bg, self.fg, 0.12)       # thin separator lines
        self.bar = self.color if self.tinted else shade(widget, bg, 1)     # top bar, like Windows Sticky Notes
        self.frame = self.color if self.tinted else self.border          # the window's thin edge
        self.today = self.color if self.tinted else self.fg              # today's tile in the calendar ...
        self.today_fg = ink_for(widget, self.color) if self.tinted else bg     # ... and its number
        self.danger = readable(widget, "#FF8A80" if self.dark else "#B3261E", self.well, text)
        self.sunday = readable(widget, _mix(widget, "#E5484D", self.fg, 0.15), bg, text)
        self.saturday = readable(widget, _mix(widget, "#3E7BFA", self.fg, 0.15), bg, text)


# --------------------------------------------------------------------------- small widgets
TIP_KEY = "#010203"                 # a color no tooltip uses: see-through, for the rounded corners
TIP_DELAY_MS = 500
TIP_MAX_W = 340                     # px at 100 %: longer lines wrap


def _rounded_card(w, h, radius, fill, border):
    """A rounded card for a window whose TIP_KEY color is see-through. The edge pixels are
    either card or key (no blending with the key color, which would leave a dark rim)."""
    s = 4
    big = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=radius * s, fill=255)
    shape = big.resize((w, h), Image.LANCZOS).point(lambda v: 255 if v >= 128 else 0)
    inner = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(inner).rounded_rectangle((s, s, w * s - 1 - s, h * s - 1 - s), radius=(radius - 1) * s,
                                            fill=255)
    inner = inner.resize((w, h), Image.LANCZOS)
    card = Image.composite(Image.new("RGB", (w, h), ImageColor.getrgb(fill)),
                           Image.new("RGB", (w, h), ImageColor.getrgb(border)), inner)
    return Image.composite(card, Image.new("RGB", (w, h), ImageColor.getrgb(TIP_KEY)), shape)


def _round_rect(x0, y0, x1, y1, r):
    """Points of a rounded rectangle for Canvas.create_polygon(..., smooth=True)."""
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]


class GroupRing:
    """One rounded line in the main theme color around the notes (and docked calendars)
    moving or resizing together: they read as one piece. A see-through window over them."""

    RING_SLACK = 96                 # px at 100 %: room the window keeps around the line, so a resize
                                    # (the line grows a little every frame) does not resize the window

    def __init__(self, app):
        self.app, self.top, self._size, self._frame = app, None, None, None

    def show(self, boxes, near, alpha=1.0):
        """``alpha``: as see-through as the notes it goes around."""
        if self.top is None:
            t = self.top = tk.Toplevel(self.app.root)
            t.withdraw()
            t.overrideredirect(True)
            t.configure(bg=TIP_KEY)
            try:
                t.attributes("-transparentcolor", TIP_KEY)
            except tk.TclError:
                pass
            self.cv = tk.Canvas(t, bg=TIP_KEY, bd=0, highlightthickness=0)
            self.cv.pack(fill="both", expand=True)
        self.color = accent_color(near, self.app.theme_colors().bg, "#FFFFFF")
        self._size = self._frame = self._need = None
        self.move(boxes, now=True)          # (withdrawn: put there now, before it shows)
        self.top.attributes("-alpha", 0.0)
        self.top.deiconify()
        self.top.attributes("-topmost", True)
        try:                                # mapped now: its frame window (what a frame's batch moves)
            self.top.update_idletasks()     # exists before the first drag frame, not one frame late
        except tk.TclError:
            pass
        winapi.no_shadow(self.top)          # (only the line shows: no shadow round its whole window)
        fade(self.top, "show", 0.0, alpha, MENU_FADE_MS)

    def move(self, boxes, now=False):
        """Around ``boxes``: the window goes in the frame's one batch with the notes it goes around
        (B6: never a frame behind them); ``now``: at once."""
        if self.top is None or not boxes:
            return
        px = self.app.px
        gap, r, lw = (px(v) for v in GROUP_RING)
        need = (min(b[0] for b in boxes) - gap - lw, min(b[1] for b in boxes) - gap - lw,
                max(b[2] for b in boxes) + gap + lw, max(b[3] for b in boxes) + gap + lw)
        rel = tuple(sorted(tuple(int(v) for v in (b[0] - need[0], b[1] - need[1], b[2] - need[0], b[3] - need[1]))
                           for b in boxes))
        f, last = self._frame, getattr(self, "_need", None)
        if f is not None and last is not None and rel == self._rel and need != last:
            dx, dy = need[0] - last[0], need[1] - last[1]       # the same outline, moved (a drag): the
            f = self._frame = (f[0] + dx, f[1] + dy, f[2] + dx, f[3] + dy)     # window moves, no redraw
        self._need, self._rel = need, rel
        if f is None or need[0] < f[0] or need[1] < f[1] or need[2] > f[2] or need[3] > f[3]:
            if f is None:                   # (the window: the line's box with room to grow; a move
                pad_ = 0                    # shifts it whole, so only a first resize frame takes room)
            else:
                pad_ = px(self.RING_SLACK)
            f = self._frame = (need[0] - pad_, need[1] - pad_, need[2] + pad_, need[3] + pad_)
            self._size = None
        x0, y0 = f[0], f[1]
        w, h = f[2] - f[0], f[3] - f[1]
        shape = tuple(sorted(tuple(int(v) for v in (b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0)) for b in boxes))
        if shape != self._size:             # the line follows the outline of the boxes, not their bounding box:
            self._size = shape              # each box grown by the gap and the line, in the line's color,
            self.cv.delete("all")           # then each grown by the gap only, see-through
            for a0, b0, a1, b1 in shape:
                self.cv.create_polygon(_round_rect(a0 - gap - lw, b0 - gap - lw, a1 + gap + lw, b1 + gap + lw, r + lw),
                                       smooth=True, fill=self.color, outline="")
            for a0, b0, a1, b1 in shape:
                self.cv.create_polygon(_round_rect(a0 - gap, b0 - gap, a1 + gap, b1 + gap, r),
                                       smooth=True, fill=TIP_KEY, outline="")
        geo = f"{w}x{h}+{x0}+{y0}"
        if geo != getattr(self, "_geo", None):
            self._geo = geo
            if now:
                self.top.geometry(geo)
            else:
                anim.clock_of(self.top).move(self.top, x0, y0, w, h)

    def hide(self):
        if self.top is not None:
            stop_animation(self.top, "show")
            self.top.withdraw()


class Tooltip:
    """A rounded card under the widget (above it near the screen's bottom) after a short
    rest, in the main theme's colors. A tip with more than one line shows its first line
    as a bold title and the rest smaller and gray."""

    app = None                      # set by App: theme colors and screen scale

    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        self.box = None                     # (x, y, w, h) on the screen it stands under, else its widget
        self._photo = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def _schedule(self, _event=None):
        self.hide()
        self.job = self.widget.after(TIP_DELAY_MS, self._show)

    def _show(self):
        self.job = None
        w = self.widget
        if not w.winfo_ismapped() or not self.text:
            return
        app = Tooltip.app
        c = app.theme_colors() if app is not None else Colors.of(w, "#F3F3F3")
        px = app.px if app is not None else (lambda v: v)
        tip = self.tip = tk.Toplevel(w)
        tip.withdraw()
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tip.configure(bg=TIP_KEY)
        try:
            tip.attributes("-transparentcolor", TIP_KEY)
        except tk.TclError:
            pass
        cv = tk.Canvas(tip, bg=TIP_KEY, bd=0, highlightthickness=0)
        cv.pack()
        lines = shortcuts.keyed(self.text).split("\n")     # (the keys the user chose, v1.2.18)
        padx, pady, wrap = px(12), px(8), px(TIP_MAX_W)
        y = pady
        title = cv.create_text(padx, y, anchor="nw", text=lines[0], fill=c.fg, width=wrap,
                               font=ui_font(10, len(lines) > 1))
        y = cv.bbox(title)[3] + px(3)
        if len(lines) > 1:
            cv.create_text(padx, y, anchor="nw", text="\n".join(lines[1:]), fill=c.muted_text, width=wrap,
                           font=(UI_FONT, 9))
        x0, y0, x1, y1 = cv.bbox("all")
        width, height = x1 + padx, y1 + pady
        self._photo = ImageTk.PhotoImage(_rounded_card(width, height, px(7), c.bg, c.border), master=tip)
        cv.configure(width=width, height=height)
        cv.tag_lower(cv.create_image(0, 0, anchor="nw", image=self._photo))
        x0, y0, ww, wh = (self.box() if callable(self.box) else
                          (w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()))
        # a pop-up takes no space but stays on its widget's screen (S1)
        area = app.area_of((x0, y0, x0 + ww, y0 + wh)) if app is not None else None
        x = x0 + ww // 2 - width // 2
        y = y0 + wh + px(6)
        if area is not None:
            x = min(max(x, area[0] + 4), area[2] - width - 4)
            if y + height > area[3]:
                y = y0 - height - px(6)
        tip.geometry(f"+{x}+{y}")
        tip.attributes("-alpha", 0.0)
        tip.deiconify()
        fade(tip, "show", 0.0, 1.0, TIP_FADE_MS)

    def hide(self, _event=None):
        if self.job:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        tip, self.tip = self.tip, None
        if tip is not None:                 # it fades out (exit_ms: quicker than it came, easing in),
            tip.photo, self._photo = self._photo, None      # then goes, its card's picture with it
            gone = getattr(_event, "type", None) in (tk.EventType.Destroy, "17")
            try:
                if gone or not tip.winfo_exists():
                    tip.destroy()
                else:
                    def write(v, tip=tip):
                        if tip.winfo_exists():
                            tip.attributes("-alpha", v)

                    def done(tip=tip):
                        if tip.winfo_exists():
                            tip.destroy()
                    anim.clock_of(tip).tween(tip, "alpha", 0.0, anim.exit_ms(TIP_FADE_MS), read=lambda: _alpha(tip),
                                             write=write, ease=anim.ease_in, done=done)
            except tk.TclError:
                pass
        self._photo = None


def _icon_font_file(family):
    name = ICON_FONT_FILES.get(family)
    if not name:
        return None
    for folder in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                   Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"):
        if (folder / name).is_file():
            return folder / name
    return None


def _with_plus_badge(img):
    """Cut a round hole in the bottom-right corner of a glyph and put a + in it."""
    w, h = img.size
    canvas = Image.new("L", (int(w * 1.12), int(h * 1.12)), 0)
    canvas.paste(img, (0, 0))
    d = ImageDraw.Draw(canvas)
    cx, cy, r = w * 0.80, h * 0.80, w * 0.34
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
    arm, half = w * 0.24, max(1.0, w * 0.045)
    d.rectangle((cx - arm, cy - half, cx + arm, cy + half), fill=255)
    d.rectangle((cx - half, cy - arm, cx + half, cy + arm), fill=255)
    return canvas.crop(canvas.getbbox())


class IconPainter:
    """Draws icon-font glyphs as images. Each glyph is cut to its ink and scaled into
    the same square, so every icon looks equally big and sits exactly in the middle,
    whatever room the font leaves around it. Without the font file, icons fall back
    to plain text."""

    RENDER = 256
    _masks: dict = {}               # (font, glyph, box, badge) -> L image, shared by all windows

    def __init__(self, root, family):
        self.root = root
        self.path = _icon_font_file(family)
        self._photos: dict = {}
        try:
            self._font = ImageFont.truetype(str(self.path), self.RENDER) if self.path else None
        except Exception:
            self._font = None
        self.available = self._font is not None

    def mask(self, glyph, box, badge=False, mirror=False):
        key = (str(self.path), glyph, box, badge, mirror)
        if key not in IconPainter._masks:
            s = self.RENDER
            if glyph == TODAY_GLYPH:                    # drawn, not a font character
                img = _today_mask(s + 32)
            else:
                img = Image.new("L", (s * 2, s * 2), 0)
                ImageDraw.Draw(img).text((s // 2, s // 2), glyph, font=self._font, fill=255)
            img = img.crop(img.getbbox() or (0, 0, 1, 1))
            if badge:
                img = _with_plus_badge(img)
            w, h = img.size
            # one scale for every glyph: the font's own proportions (its icons are drawn to look alike at
            # one size), the calendar's icon filling the box; each fitted to the box by its ink made thin
            # ones tall and wide ones wide (v1.2.7: the user, the calendar head not uniform)
            ref = self._ref_ink()
            fit = box / max(w, h)
            scale = min(fit, box / ref) if glyph != TODAY_GLYPH and ref else fit
            scale *= OPTICAL_SCALE.get(glyph, 1.0)
            size = (max(1, round(w * scale)), max(1, round(h * scale)))
            img = img.resize(size, Image.LANCZOS)
            if mirror:
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
            square = Image.new("L", (box, box), 0)
            square.paste(img, ((box - size[0]) // 2, (box - size[1]) // 2))
            IconPainter._masks[key] = square
        return IconPainter._masks[key]

    def _ref_ink(self):
        """The calendar glyph's ink size at RENDER (the one scale's measure), or None."""
        ref = getattr(self, "_ref", None)
        if ref is None and self._font is not None:
            s = self.RENDER
            img = Image.new("L", (s * 2, s * 2), 0)
            ImageDraw.Draw(img).text((s // 2, s // 2), GLYPH["calendar"], font=self._font, fill=255)
            bb = img.getbbox()
            ref = self._ref = max(bb[2] - bb[0], bb[3] - bb[1]) if bb else 0
        return ref

    def photo(self, glyph, color, box, badge=False, mirror=False):
        key = (glyph, color, box, badge, mirror)
        if key not in self._photos:
            mask = self.mask(glyph, box, badge, mirror)
            rgba = Image.new("RGBA", mask.size, ImageColor.getrgb(color)[:3] + (0,))
            rgba.putalpha(mask)
            self._photos[key] = ImageTk.PhotoImage(rgba, master=self.root)
        return self._photos[key]


def chip_photo(app, glyph, fg, chip, box, pad=CHIP_PAD):
    """``glyph`` in ``fg`` on a small rounded chip of ``chip`` (icons C: a button or a menu item that
    is on), ``box`` + 2 ``pad`` px a side. Cached like every icon (by glyph, colours and size), so a
    switch on or off draws nothing new. None without the icon font."""
    if not app.icons.available:
        return None
    b, p = app.px(box), app.px(pad)
    key = ("chip", glyph, fg, chip, b, p)
    photo = app.icons._photos.get(key)
    if photo is None:
        size, s = b + 2 * p, 8                  # (the corners drawn 8x and shrunk: smooth)
        corner = Image.new("L", (size * s, size * s), 0)
        ImageDraw.Draw(corner).rounded_rectangle((0, 0, size * s - 1, size * s - 1),
                                                 radius=round(size * s * 0.27), fill=255)
        img = Image.new("RGBA", (size, size), ImageColor.getrgb(chip)[:3] + (0,))
        img.putalpha(corner.reduce(s))
        ink = Image.new("RGBA", (size, size), ImageColor.getrgb(fg)[:3] + (0,))
        alpha = Image.new("L", (size, size), 0)
        alpha.paste(app.icons.mask(glyph, b), (p, p))
        ink.putalpha(alpha)
        photo = app.icons._photos[key] = ImageTk.PhotoImage(Image.alpha_composite(img, ink),
                                                            master=app.icons.root)
    return photo


def thumb_caps(app, w, fill, bg):
    """The scroll thumb's round ends, ``w`` px across in ``fill`` on ``bg``: (top, bottom) pictures
    of a circle drawn 8x and shrunk (smooth, not Tk's jagged round line cap); the straight part
    between them is a plain rectangle. Cached by width and colours."""
    key = ("thumb", w, fill, bg)
    caps = app.icons._photos.get(key)
    if caps is None:
        s = 8
        mask = Image.new("L", (w * s, w * s), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, w * s - 1, w * s - 1), fill=255)
        img = Image.new("RGB", (w, w), bg)
        img.paste(Image.new("RGB", (w, w), fill), (0, 0), mask.reduce(s))
        half = w // 2
        caps = app.icons._photos[key] = (ImageTk.PhotoImage(img.crop((0, 0, w, half)), master=app.icons.root),
                                         ImageTk.PhotoImage(img.crop((0, half, w, w)), master=app.icons.root))
    return caps


def todo_box_photo(app, size, done, edge, fill, tick, page):
    """A to-do's box, ``size`` px, drawn smooth (8x and shrunk) on ``page``: open, a rounded square
    ringed in ``edge``; done, filled with ``fill`` and ticked in ``tick``. (The font's ☐ ☑ were thin
    and changed with the font.) Cached by its colours and size."""
    key = ("todobox", size, bool(done), edge, fill, tick, page)
    photo = app.icons._photos.get(key)
    if photo is None:
        s = 8
        big = Image.new("RGBA", (size * s, size * s), ImageColor.getrgb(page)[:3] + (0,))
        d = ImageDraw.Draw(big)
        r, w = max(2, round(size * 0.24)) * s, max(1, round(size / 9)) * s
        if done:
            d.rounded_rectangle((0, 0, size * s - 1, size * s - 1), radius=r, fill=ImageColor.getrgb(fill))
        else:
            d.rounded_rectangle((0, 0, size * s - 1, size * s - 1), radius=r, fill=ImageColor.getrgb(edge))
            d.rounded_rectangle((w, w, size * s - 1 - w, size * s - 1 - w), radius=max(1, r - w),
                                fill=ImageColor.getrgb(page))
        img = big.reduce(s)
        if done and app.icons.available:
            box = max(6, round(size * 0.78))
            ink = Image.new("RGBA", (box, box), ImageColor.getrgb(tick)[:3] + (0,))
            ink.putalpha(app.icons.mask(GLYPH["check"], box))
            img.alpha_composite(ink, ((size - box) // 2, (size - box) // 2))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def soft_card_photo(app, w, h, radius, fill):
    """A ``w`` x ``h`` card of ``fill`` with ``radius`` corners, its edge anti-aliased against whatever
    it sits on (alpha; drawn 8x and shrunk). Cached by size and colour."""
    key = ("softcard", w, h, radius, fill)
    photo = app.icons._photos.get(key)
    if photo is None:
        s = 8
        mask = Image.new("L", (w * s, h * s), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=radius * s, fill=255)
        img = Image.new("RGBA", (w, h), ImageColor.getrgb(fill)[:3] + (0,))
        img.putalpha(mask.reduce(s))
        if len(app.icons._photos) > 600:            # (sizes change with the text: keep the cache small)
            for k in [k for k in app.icons._photos if k[0] == "softcard"][:200]:
                app.icons._photos.pop(k, None)
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def hero_photo(app, glyph, ink, fill, ring, size):
    """A setting page's icon: ``glyph`` in ``ink`` on a round ``fill`` ringed in ``ring``, ``size`` px
    (smooth: drawn 8x and shrunk; cached by its colours and size). None without the icon font."""
    if not app.icons.available:
        return None
    key = ("hero", glyph, ink, fill, ring, size)
    photo = app.icons._photos.get(key)
    if photo is None:
        s, big = 8, size * 8
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((0, 0, big - 1, big - 1), fill=ImageColor.getrgb(ring))
        d.ellipse((s, s, big - 1 - s, big - 1 - s), fill=ImageColor.getrgb(fill))
        img = img.resize((size, size), Image.LANCZOS)
        box = max(8, round(size * 0.5))
        mark = Image.new("RGBA", (box, box), ImageColor.getrgb(ink)[:3] + (0,))
        mark.putalpha(app.icons.mask(glyph, box))
        img.alpha_composite(mark, ((size - box) // 2, (size - box) // 2))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def keycap_photo(app, text, ink, fill, edge, size_px):
    """A key on the keyboard (the Keys page): ``text`` in Pretendard Bold on a small rounded cap of
    ``fill`` with a 1 px ``edge`` and a 2 px lower lip, ``size_px`` text. Smooth, cached."""
    key = ("keycap", text, ink, fill, edge, size_px)
    photo = app.icons._photos.get(key)
    if photo is None:
        font = ImageFont.truetype(str(FONT_DIR / "Pretendard-Bold.ttf"), size_px)
        x0, y0, x1, y1 = font.getbbox(text)
        pad_x, pad_y, lip = round(size_px * 0.55), round(size_px * 0.32), max(1, round(size_px / 6))
        w = max(x1 - x0 + 2 * pad_x, round(size_px * 1.7))
        h = round(size_px * 1.05) + 2 * pad_y + lip
        s = 8
        big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        r = round(size_px * 0.35) * s
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r, fill=ImageColor.getrgb(edge))
        d.rounded_rectangle((s, s, w * s - 1 - s, (h - lip) * s - 1 - s), radius=r - s, fill=ImageColor.getrgb(fill))
        img = big.reduce(s)
        text_h = round(size_px * 1.05) + 2 * pad_y
        ImageDraw.Draw(img).text(((w - (x1 - x0)) / 2 - x0, (text_h - (y1 - y0)) / 2 - y0), text, font=font,
                                 fill=ImageColor.getrgb(ink))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def pill_photo(app, text, ink, fill, size_px):
    """``text`` in Pretendard Medium on a pill of ``fill`` (the palette's transparency number, v1.2.19).
    Drawn 8x and shrunk, cached."""
    key = ("pill", text, ink, fill, size_px)
    photo = app.icons._photos.get(key)
    if photo is None:
        font = ImageFont.truetype(str(FONT_DIR / "Pretendard-Medium.ttf"), size_px)
        x0, y0, x1, y1 = font.getbbox(text)
        h = round(size_px * 1.05) + 2 * round(size_px * 0.3)
        w = max(x1 - x0 + 2 * round(size_px * 0.65), h)
        s = 8
        big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=h * s // 2,
                                              fill=ImageColor.getrgb(fill))
        img = big.reduce(s)
        ImageDraw.Draw(img).text(((w - (x1 - x0)) / 2 - x0, (h - (y1 - y0)) / 2 - y0), text, font=font,
                                 fill=ImageColor.getrgb(ink))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


class Stepper(tk.Frame):
    """− value + (the pinned count in the Settings list, the font size): a click steps by one
    between ``lo`` and ``hi`` and calls ``command(value)``; the wheel steps too."""

    def __init__(self, master, app, lo, hi, command):
        super().__init__(master, bd=0, highlightthickness=0)
        self.app, self.lo, self.hi, self.command, self.value = app, lo, hi, command, lo
        px = app.px                         # (v1.2.6, item 11: − and + are round chips, no square box)
        self.minus = FlatButton(self, "−", lambda: self.step(-1))
        self.num = tk.Label(self, font=ui_font(9, True), width=3)
        self.plus = FlatButton(self, "+", lambda: self.step(1))
        for b in (self.minus, self.plus):
            b.configure(font=(UI_FONT, 10), padx=px(7), pady=0)
        for w in (self.minus, self.num, self.plus):
            w.pack(side="left")
        for w in (self, self.minus, self.num, self.plus):
            w.bind("<MouseWheel>", lambda e: (self.step(1 if e.delta > 0 else -1), "break")[1])
        self._colors = None

    def set(self, value):
        self.value = max(self.lo, min(self.hi, int(value)))
        self.num.configure(text=str(self.value))
        if self._colors is not None:
            self._paint()

    def step(self, d):
        v = max(self.lo, min(self.hi, self.value + d))
        if v != self.value:
            self.set(v)
            self.command(v)

    def recolor(self, bg, fg, muted, edge, hover):
        self._colors = (bg, fg, muted, edge, hover)
        self.configure(bg=bg)
        well = _mix(self, edge, bg, 0.45)   # (the chips: a step off the card, lit on hover)
        for b in (self.minus, self.plus):
            b._bg, b._hover = well, hover
        self._paint()

    def _paint(self):
        bg, fg, muted, _edge, _hover = self._colors
        self.num.configure(bg=bg, fg=fg)
        self.minus.configure(bg=self.minus._bg, fg=muted if self.value <= self.lo else fg)
        self.plus.configure(bg=self.plus._bg, fg=muted if self.value >= self.hi else fg)


def dot_photo(app, fill, ring, size, ring_w=1, check=None):
    """A smooth round swatch ``size`` px (drawn 8x and shrunk: no jagged edge), ringed ``ring_w`` px
    in ``ring``; ``check``: a tick in that colour on it. Cached by its colours and size."""
    key = ("dot", fill, ring, size, ring_w, check)
    photo = app.icons._photos.get(key)
    if photo is None:
        s, big = 8, size * 8
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        rw = max(1, ring_w) * s
        d.ellipse((0, 0, big - 1, big - 1), fill=ImageColor.getrgb(ring))
        d.ellipse((rw, rw, big - 1 - rw, big - 1 - rw), fill=ImageColor.getrgb(fill))
        img = img.resize((size, size), Image.LANCZOS)
        if check and app.icons.available:
            box = max(6, round(size * 0.62))
            ink = Image.new("RGBA", (box, box), ImageColor.getrgb(check)[:3] + (0,))
            ink.putalpha(app.icons.mask(GLYPH["check"], box))
            img.alpha_composite(ink, ((size - box) // 2, (size - box) // 2))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def switch_photo(app, on, track, knob, w=28, h=16, outline=None):
    """An on/off switch (Settings C): a round-ended ``track`` with a round ``knob`` at its right end
    (on) or left (off), ``w`` x ``h`` px at 100 %. Smooth, and cached like the icons."""
    W, H = app.px(w), app.px(h)
    key = ("switch", bool(on), track, knob, outline, W, H)
    photo = app.icons._photos.get(key)
    if photo is None:
        s = 8
        shape = Image.new("L", (W * s, H * s), 0)
        ImageDraw.Draw(shape).rounded_rectangle((0, 0, W * s - 1, H * s - 1), radius=H * s // 2, fill=255)
        img = Image.new("RGBA", (W, H), ImageColor.getrgb(outline or track)[:3] + (0,))
        img.putalpha(shape.reduce(s))
        if outline:                         # a 1 px ring of ``outline`` round the track
            b = app.px(1) * s
            inner = Image.new("L", (W * s, H * s), 0)
            ImageDraw.Draw(inner).rounded_rectangle((b, b, W * s - 1 - b, H * s - 1 - b),
                                                    radius=H * s // 2 - b, fill=255)
            fill = Image.new("RGBA", (W, H), ImageColor.getrgb(track)[:3] + (0,))
            fill.putalpha(inner.reduce(s))
            img = Image.alpha_composite(img, fill)
        r, m = (H * s) // 2 - app.px(2) * s, app.px(2) * s
        cx = W * s - m - r if on else m + r
        dot = Image.new("L", (W * s, H * s), 0)
        ImageDraw.Draw(dot).ellipse((cx - r, H * s // 2 - r, cx + r, H * s // 2 + r), fill=255)
        top = Image.new("RGBA", (W, H), ImageColor.getrgb(knob)[:3] + (0,))
        top.putalpha(dot.reduce(s))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(Image.alpha_composite(img, top),
                                                            master=app.icons.root)
    return photo


def bin_photo(app, color, dot=None, box=BIN_ICON_BOX):
    """The bin icon, ``box`` px big, in ``color``. With ``dot`` (a colour): a small dot on the icon's
    top-right corner, with a thin ring of the icon cut away around it so the dot reads on any page.
    Drawn smooth (coverage from 16 x 16 samples a pixel). None without the icon font."""
    if not app.icons.available:
        return None
    px = app.px
    b, pad = px(box), px(4)                 # room above and to the right for the dot's ring
    key = ("bin", color, dot, b)
    photo = app.icons._photos.get(key)
    if photo is None:
        mask = app.icons.mask(GLYPH["trash"], b)
        alpha = Image.new("L", (b + pad, b + pad), 0)
        alpha.paste(mask, (0, pad))
        img = Image.new("RGBA", alpha.size, ImageColor.getrgb(color)[:3] + (0,))
        if dot:
            s = 16
            ink = mask.getbbox() or (0, 0, b, b)
            cx, cy = (ink[2] - px(1)) * s, (pad + ink[1] + px(1)) * s     # on the lid's right end
            big = (alpha.width * s, alpha.height * s)

            def disc(r):
                layer = Image.new("L", big, 0)
                ImageDraw.Draw(layer).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
                return layer.reduce(s)
            hole, spot = disc(4.3 * app.scale * s), disc(2.8 * app.scale * s)
            alpha = Image.composite(Image.new("L", alpha.size, 0), alpha, hole)   # the ring cut away
            img.putalpha(alpha)
            top = Image.new("RGBA", alpha.size, ImageColor.getrgb(dot)[:3] + (0,))
            top.putalpha(spot)
            img = Image.alpha_composite(img, top)
        else:
            img.putalpha(alpha)
        photo = ImageTk.PhotoImage(img, master=app.root)
        app.icons._photos[key] = photo
    return photo


def size_icon(app, which, color, box=SMALL_ICON_BOX):
    """A small / medium / large rounded box (the tidy sizes), drawn smooth."""
    box = app.px(box)
    key = ("size", which, color, box)
    photo = app.icons._photos.get(key)
    if photo is None:
        s = 4
        full = box * s
        k = {"small": 0.5, "medium": 0.72, "large": 0.96}[which]
        w, h = round(full * k), round(full * k * 0.82)
        x0, y0 = (full - w) // 2, (full - h) // 2
        img = Image.new("RGBA", (full, full), (0, 0, 0, 0))
        ImageDraw.Draw(img).rounded_rectangle((x0, y0, x0 + w - 1, y0 + h - 1), radius=s * 2,
                                              outline=ImageColor.getrgb(color)[:3] + (255,), width=round(s * 1.3))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img.resize((box, box), Image.LANCZOS),
                                                            master=app.root)
    return photo


def blank_icon(app):
    """A see-through square: keeps an icon's place (a Label's width counts in pixels only with an image)."""
    photo = app.icons._photos.get("blank")
    if photo is None:
        box = app.px(SMALL_ICON_BOX)
        photo = app.icons._photos["blank"] = ImageTk.PhotoImage(Image.new("RGBA", (box, box), (0, 0, 0, 0)),
                                                                master=app.root)
    return photo


def menu_icon(app, label, icon, fg):
    if isinstance(icon, tuple) and icon[0] == "size":
        label.configure(image=size_icon(app, icon[1], fg), text="")
    else:
        paint_glyph(app, label, icon, fg)


def empty_page(app, parent, c, glyph, text):
    """An empty list or bin: a big faint icon over one line."""
    px = app.px
    box = tk.Frame(parent, bg=c.bg, bd=0)
    box.pack(pady=(px(18), px(6)))
    pic = tk.Label(box, bg=c.bg, bd=0)
    pic.pack()
    paint_glyph(app, pic, glyph, _mix(parent, c.muted, c.bg, 0.35), box=24)
    tk.Label(box, text=text, bg=c.bg, fg=c.muted_text, font=(UI_FONT, 9)).pack(pady=(px(6), 0))
    return box


def paint_glyph(app, label, glyph, fg, box=SMALL_ICON_BOX, mirror=False):
    """Show an icon on a plain Label (same drawing as the bar buttons)."""
    if app.icons.available:
        label.configure(image=app.icons.photo(glyph, fg, app.px(box), mirror=mirror), text="")
    else:
        label.configure(text=glyph, fg=fg, font=(app.icon_font, max(6, round(box * 0.7))))


class IconButton(tk.Canvas):
    """A flat icon button that darkens on hover. ``overlay`` adds a small + badge
    (the sticky-note-with-plus icon)."""

    def __init__(self, master, app, glyph, command, tip, overlay=None, box=ICON_BOX, width=24, height=30):
        super().__init__(master, width=app.px(width), height=app.px(height), bd=0, highlightthickness=0)
        self.app, self.glyph, self.overlay, self.box = app, glyph, overlay, box
        self._command = command
        self._bg = self._hover = self._on_bg = self._on_hover = "#FFFFFF"
        self._fg = self.ink_color = self._on_fg = "#000000"
        self._x0 = self._y0 = 0
        self.photo = None
        self.active = False             # on (a format, the calendar, keep on top): its icon on a chip
        self.badge = False              # a dot on its corner: news here (the gear: a newer version, v1.2.19)
        self._pulse_pad = None          # (phase 10 I: the chip's size while it pulses)
        self.tooltip = Tooltip(self, tip)
        self._hovered = False
        self._focused = False                   # (item 23: Tab reaches it; a ring shows it has the keys)
        self.configure(takefocus=1)
        self.bind("<Enter>", lambda e: self._hover_to(True), add="+")
        self.bind("<Leave>", lambda e: self._hover_to(False), add="+")
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus_to(True), add="+")
        self.bind("<FocusOut>", lambda e: self._focus_to(False), add="+")
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: (self._command(), "break")[1])

    def _focus_to(self, on):
        if on != self._focused:
            self._focused = on
            self._draw()

    def _focus_ring(self):
        if not self._focused or not self.app.icons.available:
            return
        w, h = int(self.cget("width")), int(self.cget("height"))
        m = self.app.px(1)
        self._ring = ring_photo(self.app, max(4, w - 2 * m), max(4, h - 2 * m), self._fg, self.app.px(6),
                                max(1, self.app.px(2)))
        self.create_image(m, m, anchor="nw", image=self._ring, tags=("focusring",))

    def _rest(self):
        return self._bg

    def _hover_to(self, on):
        self._hovered = on
        self.configure(bg=self._hover if on else self._rest())
        if self.active:                     # the chip a step stronger, so it shows on the hover too
            self._draw()

    def set_active(self, on):
        if bool(on) != self.active:
            self.active = bool(on)
            self._draw()

    def _release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self._command()

    def pulse(self):
        """Phase 10 I: switched on (or off), the chip grows in (or shrinks out) once: three cached
        chip sizes, one redraw each."""
        if not self.app.icons.available:
            return
        steps = (1, 2, CHIP_PAD) if self.active else (CHIP_PAD, 2, 1)

        def step(k):
            pad = steps[min(len(steps) - 1, int(k * len(steps)))]
            if pad != self._pulse_pad:
                self._pulse_pad = pad
                self._draw()

        def done():
            self._pulse_pad = None
            self._draw()
        animate(self, "pulse", FORMAT_CONFIRM_MS, step, done, kind="fade")

    def set_glyph(self, glyph):
        self.glyph = glyph
        self._draw()

    def set_badge(self, on):
        if bool(on) != self.badge:
            self.badge = bool(on)
            self._draw()

    def _draw_badge(self):
        """The dot on the icon's upper right corner: a smooth picture (dot_photo), ringed in the
        button's own colour so it stands off the icon."""
        if not self.badge or not self.app.icons.available:
            return
        box, size = self.app.px(self.box), self.app.px(8)
        red = readable(self, BADGE_COLOR, self._rest(), MARK_CONTRAST)
        self._badge_photo = dot_photo(self.app, red, self._rest(), size, max(1, self.app.px(1.5)))
        self.create_image(self._x0 + box - size * 0.45, self._y0 - size * 0.15, anchor="n",
                          image=self._badge_photo, tags=("badge",))

    def _draw(self):
        self.delete("all")
        w, h = int(self.cget("width")), int(self.cget("height"))
        box = self.app.px(self.box)
        cw = getattr(self, "center_w", None) or w     # (centred in its first center_w px: a wider hit area
        self._x0, self._y0 = (cw - box) // 2, (h - box) // 2   # at the edge, the icon in line with its row)
        pulse = self._pulse_pad
        if (self.active or pulse is not None) and self.app.icons.available:     # on: the icon on its chip
            unit = CHIP_PAD if pulse is None else pulse
            pad = self.app.px(unit)
            chip = self._on_hover if self._hovered else self._on_bg
            self.photo = chip_photo(self.app, self.glyph, self._on_fg, chip, self.box, unit)
            self.create_image(self._x0 - pad, self._y0 - pad, anchor="nw", image=self.photo)
            self._draw_badge()
            self._focus_ring()
            return
        if self.app.icons.available:
            self.photo = self.app.icons.photo(self.glyph, self._fg, box, badge=self.overlay is not None)
            self.create_image(self._x0, self._y0, anchor="nw", image=self.photo)
            self._draw_badge()
            self._focus_ring()
            return
        size = max(6, round(self.box * 0.72))           # no icon font file: plain text glyphs
        self.create_text(w / 2, h / 2, text=self.glyph, font=(self.app.icon_font, size), fill=self._fg)
        if self.overlay:
            self.create_text(w / 2 - 1, h / 2 - 1, text=self.overlay,
                             font=(self.app.icon_font, max(5, size - 4), "bold"), fill=self._fg)

    def set_ink(self, color):
        """Draw the icon in ``color`` (a fade steps through colours: see CalendarPopup._draw_head)."""
        if color != self._fg:
            self._fg = self.ink_color = color
            self._draw()

    def recolor(self, colors, strong=False):
        self._bg, self._hover = colors.bg, colors.hover
        self._on_bg, self._on_hover = colors.active, colors.select
        self._fg = self.ink_color = colors.fg if strong else colors.muted
        self._on_fg = colors.fg
        self.configure(bg=self._rest())
        self._draw()


TODAY_GLYPH = "\x00today"       # not a font character: IconPainter draws it with _today_mask


def _today_mask(size):
    """The "today" icon: a calendar page with two rings and a dot. Drawn like the font
    icons, 16-unit strokes on a 224-unit page, so IconPainter cuts and scales it exactly
    like the lock, expand and close icons next to it."""
    st = 16
    img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    left, top = 16, 30
    right, bottom = left + 224, top + 224
    d.rounded_rectangle((left, top, right, bottom), radius=38, outline=255, width=st)
    band = top + 66                                          # the line under the page's head
    d.rectangle((left, band, right, band + st - 1), fill=255)
    for x in (left + 65, left + 159):                        # the two rings, round at both ends
        d.rectangle((x - st // 2, top - 13, x + st // 2 - 1, top + 40), fill=255)
        for y in (top - 13, top + 40):
            d.ellipse((x - st // 2, y - st // 2, x + st // 2 - 1, y + st // 2 - 1), fill=255)
    cx, cy, r = left + 112, top + 145, 29                    # the dot: today
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    return img


TAB_W, TAB_H, TAB_PULL = 12, 22, 3     # the memo-colour tab (px at 100 %); under the mouse it hangs this much lower


_CORNER_MASKS: dict = {}


def fill_corners(img, radius, rgb, threshold=None):
    """``img`` (RGB, changed in place and returned) with its four corners outside a rounding of
    ``radius`` px in ``rgb``: a window's picture, black there on the screen outside DWM's rounding
    (rail slides, Settings' grow cover, the calendar's zoom). One corner mask, drawn 4x and shrunk,
    cached by radius, pasted at the four corners: the same pixels as a whole-picture mask, ~0.4 ms
    instead of 5-25 (v1.2.7 review). ``threshold``: pixels more than this see-through become wholly
    ``rgb`` (a half-black pixel showed as a dotted ring when the picture was scaled up)."""
    w, h = img.size
    r = min(int(radius), w // 2, h // 2)
    if r < 1:
        return img
    key = (r, threshold)
    quads = _CORNER_MASKS.get(key)
    if quads is None:
        n, s = 2 * (r + 4), 4                  # (room for the shrink's reach past the arc: same pixels)
        big = Image.new("L", (n * s, n * s), 255)
        ImageDraw.Draw(big).rounded_rectangle((0, 0, n * s - 1, n * s - 1), radius=r * s, fill=0)
        m = big.resize((n, n), Image.LANCZOS)
        if threshold is not None:
            m = m.point(lambda a: 255 if a > threshold else 0)
        q = n // 2
        quads = _CORNER_MASKS[key] = (m.crop((0, 0, q, q)), m.crop((q, 0, n, q)),
                                      m.crop((0, q, q, n)), m.crop((q, q, n, n)))
    q = quads[0].width
    if w < 2 * q or h < 2 * q:                  # (a picture too small for the corner masks: the whole one)
        s = 4
        big = Image.new("L", (w * s, h * s), 255)
        ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r * s, fill=0)
        m = big.resize((w, h), Image.LANCZOS)
        if threshold is not None:
            m = m.point(lambda a: 255 if a > threshold else 0)
        img.paste(Image.new("RGB", (w, h), tuple(rgb[:3])), (0, 0), m)
        return img
    paper = Image.new("RGB", (q, q), tuple(rgb[:3]))
    for mask, (x, y) in zip(quads, ((0, 0), (w - q, 0), (0, h - q), (w - q, h - q))):
        img.paste(paper, (x, y), mask)
    return img


def tab_image(w, h, fill):
    """A bookmark tab ``w`` x ``h`` in ``fill`` (RGBA): square at its top (it hangs from the note's top
    edge), round at its foot, drawn 8x and shrunk (v1.2.7, the user's pick ④)."""
    s = 8
    m = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, -w * s, w * s - 1, h * s - 1), radius=w * s // 2, fill=255)
    img = Image.new("RGBA", (w, h), ImageColor.getrgb(fill)[:3] + (0,))
    img.putalpha(m.reduce(s))
    return img


def tab_photo(app, w, h, fill):
    """tab_image as a cached picture."""
    key = ("tab", w, h, fill)
    photo = app.icons._photos.get(key)
    if photo is None:
        photo = app.icons._photos[key] = ImageTk.PhotoImage(tab_image(w, h, fill), master=app.icons.root)
    return photo


class ColorDot(tk.Canvas):
    """The memo's colour on the top bar: a bookmark tab hanging from the note's top edge, in the note's
    own deep tone (v1.2.7, the user's pick ④ of six; it was a dot); under the mouse it hangs a little
    lower, as if pulled. A click opens the palette (``command``)."""

    def __init__(self, master, app, command, tip, width=30, height=30):
        super().__init__(master, width=app.px(width), height=app.px(height), bd=0, highlightthickness=0,
                         cursor="hand2")
        self.app, self.command = app, command
        self.color, self._bg, self._fill = "#FFFFFF", "#FFFFFF", "#888888"
        self._drawn = None                      # (what is drawn: (resting, length px, fill): drawn only anew)
        self.resting = False                    # the note resting (its rail away): the tab goes with it
        self._len = float(TAB_H)                # its length now (px at 100 %): the pull glides
        self.tooltip = Tooltip(self, tip)
        self.bind("<Enter>", lambda e: self._pull(True), add="+")
        self.bind("<Leave>", lambda e: self._pull(False), add="+")
        self.bind("<ButtonRelease-1>", lambda e: self.command())

    def _rest(self):
        return self._bg

    def _pull(self, on):
        """Under the mouse it hangs a little lower, gliding there (anim.FAST), and back."""
        start, end = self._len, float(TAB_H + (TAB_PULL if on else 0))
        clock = anim.clock_of(self)
        if clock.mode == "off":
            self._len = end
            self._draw()
            return

        def step(k):
            self._len = start + (end - start) * k
            self._draw()
        animate(self, "pull", anim.FAST, step, kind="move")

    def rest(self, on):
        """The note rests (its rail away) or not: the tab is drawn or not (its place kept)."""
        if bool(on) != self.resting:
            self.resting = bool(on)
            self._draw()

    def set(self, color, colors):
        self.color = str(color).upper()
        self._bg = colors.bg
        self._fill = readable(self, accent_color(self, self.color, colors.bg), colors.bg, MARK_CONTRAST)
        self.configure(bg=self._bg)
        self._draw()

    def _draw(self):
        px = self.app.px
        th = px(round(self._len))
        now = (self.resting, th, self._fill)
        if now == self._drawn and self.find_all():
            return
        self._drawn = now
        self.delete("all")
        if self.resting:
            return
        w = int(self.cget("width"))
        tw = px(TAB_W)
        self._photo = tab_photo(self.app, tw, th, self._fill)
        self.create_image((w - tw) // 2, 0, anchor="nw", image=self._photo)


def parse_hex(text):
    """A colour typed as a hex code: "#FFF1DE" or "FFF1DE" (any case, spaces ignored) -> "#FFF1DE";
    anything else -> None (the user: recognize them both)."""
    t = "".join(str(text).split()).lstrip("#")
    if len(t) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in t):
        return "#" + t.upper()
    return None


FLAT_RADIUS = 6                  # a text button's corners (px at 100 %): a smooth rounded chip (v1.2.6, item 11)


def ring_photo(app, w, h, color, radius, width=2):
    """A smooth rounded ring ``w`` x ``h`` in ``color``, see-through inside and out (keyboard focus,
    v1.2.6 item 23): drawn 8x and shrunk, cached."""
    key = ("ring", w, h, color, radius, width)
    photo = app.icons._photos.get(key)
    if photo is None:
        s = 8
        outer = Image.new("L", (w * s, h * s), 0)
        d = ImageDraw.Draw(outer)
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=radius * s, fill=255)
        i = width * s
        d.rounded_rectangle((i, i, w * s - 1 - i, h * s - 1 - i), radius=max(0, (radius - width) * s), fill=0)
        img = Image.new("RGBA", (w, h), ImageColor.getrgb(color)[:3] + (0,))
        img.putalpha(outer.reduce(s))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def bar_photo(app, w, h, color, round_left=True, round_right=True):
    """A smooth bar ``w`` x ``h`` in ``color`` (a period memo's line), its ends round where it
    starts and ends: drawn 8x and shrunk, see-through around it, cached (v1.2.6, item 16: Tk's own
    round caps were rough)."""
    key = ("bar", w, h, color, round_left, round_right)
    photo = app.icons._photos.get(key)
    if photo is None:
        s, r = 8, h / 2
        big = Image.new("L", (max(1, w) * s, max(1, h) * s), 0)
        d = ImageDraw.Draw(big)
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=round(r * s), fill=255)
        if not round_left:
            d.rectangle((0, 0, round(r * s), h * s - 1), fill=255)
        if not round_right:
            d.rectangle((w * s - 1 - round(r * s), 0, w * s - 1, h * s - 1), fill=255)
        img = Image.new("RGBA", (max(1, w), max(1, h)), ImageColor.getrgb(color)[:3] + (0,))
        img.putalpha(big.reduce(s))
        photo = app.icons._photos[key] = ImageTk.PhotoImage(img, master=app.icons.root)
    return photo


def chip_back(widget, w, h, fill, edge, radius, ground):
    """A rounded chip ``w`` x ``h`` in ``fill`` (with a 1 px ``edge`` ring, or None) on ``ground``:
    drawn 8x and shrunk (smooth), cached on its Tk root (the last 256: a picture belongs to one root)."""
    root = widget._root()
    backs = root.__dict__.setdefault("_chip_backs", OrderedDict())
    key = (w, h, fill, edge, radius, ground)
    photo = backs.get(key)
    if photo is not None:
        backs.move_to_end(key)
        return photo
    s, r = 8, min(radius, h // 2, w // 2)

    def mask(inset):
        m = Image.new("L", (w * s, h * s), 0)
        i = inset * s
        ImageDraw.Draw(m).rounded_rectangle((i, i, w * s - 1 - i, h * s - 1 - i), radius=max(0, (r - inset) * s), fill=255)
        return m.reduce(s)
    rgb = lambda c: tuple(round(v * 255) for v in _rgb(widget, c))
    img = Image.new("RGB", (w, h), rgb(ground))
    if edge is not None:
        img.paste(Image.new("RGB", (w, h), rgb(edge)), (0, 0), mask(0))
        img.paste(Image.new("RGB", (w, h), rgb(fill)), (0, 0), mask(1))
    else:
        img.paste(Image.new("RGB", (w, h), rgb(fill)), (0, 0), mask(0))
    photo = backs[key] = ImageTk.PhotoImage(img, master=root)
    while len(backs) > 256:
        backs.popitem(last=False)
    return photo


class FlatButton(tk.Label):
    """A text button that looks like part of the note: a smooth rounded chip (its back a picture,
    chip_back; v1.2.6, item 11: they were square). ``configure(bg=...)`` sets the chip's colour (the
    label's own background is what is around it, for the corners); a 1 px ``highlightthickness``
    with ``highlightbackground`` draws the chip's edge ring."""

    def __init__(self, master, text, command, danger=False, **kw):
        k = max(1.0, master.winfo_fpixels("1i") / 96)      # (App.scale)
        self._k = k
        self._pad = (round(9 * k), round(4 * k))
        self._fill, self._edge, self._ring = None, None, False
        self._icon = False                      # an icon button (its own picture): flat, as before
        self._focused = False                   # (item 23: Tab reaches it; its ring shows it has the keys)
        super().__init__(master, text=text, cursor="hand2", bd=0, padx=0, pady=0, compound="center",
                         font=(UI_FONT, 9), highlightthickness=0)
        self._command, self.danger = command, danger
        self._bg = self._hover = "#FFFFFF"
        if kw:
            self.configure(**kw)
        super().configure(takefocus=1)
        self.bind("<Enter>", lambda e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self._bg))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus_to(True), add="+")
        self.bind("<FocusOut>", lambda e: self._focus_to(False), add="+")
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: (self._command(), "break")[1])

    def _focus_to(self, on):
        if on != self._focused:
            self._focused = on
            self._paint()

    def configure(self, cnf=None, **kw):
        if cnf:
            kw = {**cnf, **kw}
        if not kw:
            return super().configure()
        fill = kw.pop("bg", kw.pop("background", None))
        ring = kw.pop("highlightthickness", None)
        edge = kw.pop("highlightbackground", None)
        kw.pop("highlightcolor", None)
        padx, pady = kw.pop("padx", None), kw.pop("pady", None)
        if padx is not None or pady is not None:
            self._pad = (self._pad[0] if padx is None else int(padx), self._pad[1] if pady is None else int(pady))
        if "image" in kw:                       # (someone else's picture on it: an icon, not a chip back)
            self._icon = bool(str(kw["image"]))
        if kw:
            super().configure(**kw)
        if fill is not None:
            self._fill = fill
        if ring is not None:
            self._ring = int(ring) > 0
        if edge is not None:
            self._edge = edge
        self._paint()
    config = configure

    def cget(self, key):
        if key in ("bg", "background") and self._fill is not None:
            return self._fill                   # (the chip's colour, as a flat label's was)
        if key in ("highlightbackground", "highlightcolor") and self._edge is not None:
            return self._edge                   # (its edge ring)
        if key == "highlightthickness":
            return 1 if self._ring else 0
        return super().cget(key)
    __getitem__ = cget

    def _paint(self):
        if self._fill is None:
            return
        if self._icon:
            super().configure(bg=self._fill, activebackground=self._fill, padx=self._pad[0], pady=self._pad[1])
            return
        try:
            ground = self.master.cget("bg")
            f = font_of(self, super().cget("font"))
            text = str(super().cget("text"))
        except tk.TclError:
            return
        w = max(1, f.measure(text) + 2 * self._pad[0])
        h = max(1, f.metrics("linespace") + 2 * self._pad[1])
        edge = self._edge if self._ring and self._edge and self._edge != self._fill else None
        if self._focused:                       # (the keys are on it: its ring in its ink)
            edge = str(super().cget("fg"))
        photo = chip_back(self, w, h, self._fill, edge, round(FLAT_RADIUS * self._k), ground)
        super().configure(image=photo, bg=ground, activebackground=ground)
        self._photo = photo

    def _release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self._command()

    def recolor(self, colors):
        self._bg, self._hover = colors.well, colors.hover
        self.configure(bg=colors.well, fg=colors.danger if self.danger else colors.fg)


class Slider(tk.Canvas):
    """A thin track with a round knob, drawn in the note's colors.
    Click anywhere on the track to jump there; drag to adjust."""

    def __init__(self, master, app, from_, to, command, ticks=None):
        super().__init__(master, height=app.px(24 if ticks else 20), bd=0, highlightthickness=0, cursor="hand2")
        self.app, self.lo, self.hi, self.command = app, from_, to, command
        self.ticks = tuple(ticks) if ticks else None    # (values with a small dot under the track: v1.2.19)
        self.value = from_
        self.colors = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._pointer)
        self.bind("<B1-Motion>", self._pointer)

    def _span(self):
        r = self.app.px(7)
        return r + 1, max(r + 2, self.winfo_width() - r - 1)

    def _pointer(self, event):
        x0, x1 = self._span()
        frac = min(1.0, max(0.0, (event.x - x0) / (x1 - x0)))
        self.set(round(self.lo + frac * (self.hi - self.lo)))
        self.command(self.value)

    def set(self, value):
        self.value = min(self.hi, max(self.lo, int(round(float(value)))))
        self._draw()

    def ticks_on(self):
        """The ticks the value has reached (their dots filled)."""
        return [v for v in self.ticks or () if v <= self.value]

    def _draw(self):
        """Drawn 4x larger with Pillow and scaled down, so the knob and track are smooth."""
        c = self.colors
        if c is None:
            return
        w, h = max(8, self.winfo_width()), int(self.cget("height"))
        s = 4
        x0, x1 = self._span()
        y, r, t = (self.app.px(9) if self.ticks else h / 2), self.app.px(7), self.app.px(2)
        x = x0 + (self.value - self.lo) / (self.hi - self.lo) * (x1 - x0)
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((x0 * s, (y - t) * s, x1 * s, (y + t) * s), radius=t * s, fill=c.border)
        d.rounded_rectangle((x0 * s, (y - t) * s, max(x, x0 + 2 * t) * s, (y + t) * s), radius=t * s, fill=c.muted)
        dr, ty = self.app.px(1.5), h - self.app.px(3)
        for v in self.ticks or ():          # (under the track: reached ones in ink, the rest in its line colour)
            tx = x0 + (v - self.lo) / (self.hi - self.lo) * (x1 - x0)
            d.ellipse(((tx - dr) * s, (ty - dr) * s, (tx + dr) * s, (ty + dr) * s),
                      fill=c.fg if v <= self.value else c.border)
        d.ellipse(((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s), fill=c.fg, outline=c.bg, width=2 * s)
        photo = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS), master=self)
        self.delete("all")                  # items first: Tk 9 dislikes images freed under them
        self.create_image(0, 0, anchor="nw", image=photo)
        self._photo = photo

    def recolor(self, colors):
        self.colors = colors
        self.configure(bg=colors.bg)
        self._draw()


class CheckBox(tk.Frame):
    """A box to tick and its words (v1.2.18: "Apply to all notes"). A click on either calls
    ``command(not on)``; ``set`` shows a state. The box is a smooth picture (todo_box_photo)."""

    def __init__(self, master, app, text, command):
        super().__init__(master, bd=0, cursor="hand2")
        self.app, self.command, self.on = app, command, False
        self.box = tk.Label(self, bd=0, cursor="hand2")
        self.box.pack(side="left")
        self.words = tk.Label(self, text=text, bd=0, cursor="hand2", font=(UI_FONT, 9))
        self.words.pack(side="left", padx=(app.px(6), 0))
        for w in (self, self.box, self.words):
            w.bind("<ButtonRelease-1>", lambda e: self.command(not self.on))

    def set(self, on, ink, bg):
        """On: a box filled in ``ink`` with a tick in ``bg``; off: ringed in ``ink``."""
        self.on = bool(on)
        photo = todo_box_photo(self.app, self.app.px(14), self.on, ink, ink, bg, bg)
        self.configure(bg=bg)
        self.box.configure(image=photo, bg=bg)
        self.box._photo = photo
        self.words.configure(bg=bg, fg=ink)


def _triangle(color, size, up):
    """A smooth (anti-aliased) triangle pointing up or down, as a Pillow image."""
    s = 4
    w, h = size
    img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    top, bottom, left, right = h * s * 0.22, h * s * 0.78, w * s * 0.12, w * s * 0.88
    pts = ([(w * s / 2, top), (right, bottom), (left, bottom)] if up
           else [(left, top), (right, top), (w * s / 2, bottom)])
    ImageDraw.Draw(img).polygon(pts, fill=color)
    return img.resize((w, h), Image.LANCZOS)


class NumberBox(tk.Frame):
    """A whole-number field with small smooth up/down triangles, in the note's colors.
    Type a number (Enter or leaving the field applies it), click a triangle, use the
    mouse wheel or the Up/Down keys."""

    def __init__(self, master, app, from_, to, command, width=3):
        super().__init__(master, bd=0)
        self.app, self.lo, self.hi, self.command = app, from_, to, command
        self.var = tk.StringVar(master)
        self._last = from_
        self._photos = ()
        px = app.px
        self.entry = tk.Entry(self, textvariable=self.var, width=width, bd=0, relief="flat",
                              highlightthickness=0, font=(UI_FONT, 10), justify="center")
        self.entry.pack(side="left", ipady=px(3), padx=(px(4), 0))
        self.arrows = tk.Canvas(self, width=px(12), height=px(22), bd=0, highlightthickness=0, cursor="hand2")
        self.arrows.pack(side="left", padx=(px(1), px(3)))
        self.arrows.bind("<ButtonRelease-1>", lambda e: self.step(1 if e.y < self.arrows.winfo_height() / 2 else -1))
        for w in (self, self.entry, self.arrows):
            w.bind("<MouseWheel>", lambda e: (self.step(1 if e.delta > 0 else -1), "break")[1])
        self.entry.bind("<Return>", lambda e: self.apply())
        self.entry.bind("<FocusOut>", lambda e: self.apply())
        self.entry.bind("<Up>", lambda e: (self.step(1), "break")[1])
        self.entry.bind("<Down>", lambda e: (self.step(-1), "break")[1])

    def set(self, value):
        self._last = int(value)
        self.var.set(str(self._last))

    def _clamp(self, value):
        return max(self.lo, min(self.hi, int(value)))

    def apply(self):
        try:
            value = self._clamp(round(float(self.var.get().strip().rstrip("%"))))
        except ValueError:
            self.var.set(str(self._last))
            return
        self.var.set(str(value))
        if value != self._last:
            self._last = value
            self.command(value)

    def step(self, delta):
        try:
            current = int(float(self.var.get()))
        except ValueError:
            current = self._last
        self.var.set(str(self._clamp(current + delta)))
        self.apply()

    def recolor(self, c):
        px = self.app.px
        self.configure(bg=c.well)
        self.entry.configure(bg=c.well, fg=c.fg, insertbackground=self.app.cursor_color(c.well),
                             selectbackground=c.select, selectforeground=c.fg)
        self.arrows.configure(bg=c.well)
        size = (px(9), px(7))
        up = ImageTk.PhotoImage(_triangle(c.muted, size, True), master=self.arrows)
        down = ImageTk.PhotoImage(_triangle(c.muted, size, False), master=self.arrows)
        h = int(self.arrows.cget("height"))
        self.arrows.delete("all")
        self.arrows.create_image(px(6), h / 2 - px(1), anchor="s", image=up)
        self.arrows.create_image(px(6), h / 2 + px(1), anchor="n", image=down)
        self._photos = (up, down)


class FontPicker(tk.Frame):
    """The font name in a flat field with a smooth down-triangle; clicking opens a
    list of fonts in the note's own colors (type a letter to jump)."""

    def __init__(self, master, app, command):
        super().__init__(master, bd=0, cursor="hand2")
        self.app, self.command = app, command
        self.value = ""
        self.colors = None
        self.popup = None
        self._photo = None
        px = app.px
        self.label = tk.Label(self, anchor="w", font=(UI_FONT, 10), padx=px(6), pady=px(3), cursor="hand2")
        self.label.pack(side="left", fill="x", expand=True)
        self.arrow = tk.Label(self, bd=0, padx=px(6), cursor="hand2")
        self.arrow.pack(side="right")
        for w in (self, self.label, self.arrow):
            w.bind("<ButtonRelease-1>", lambda e: self.open())

    def set(self, family):
        self.value = family
        self.label.configure(text=family)

    def open(self):
        """The list of fonts, drawn in the note's own window under the field (v1.2.14, the user: a list
        in a window of its own stuttered as it closed, the note composed anew at its transparency; and
        it took the note's focus, v1.2.12). It drops open, revealed from the field; a click anywhere
        else, Esc or a choice closes it."""
        if self.popup is not None:
            self.close()
            return
        c, px = self.colors, self.app.px
        win = self.winfo_toplevel()
        clip = tk.Frame(win, bg=c.border, bd=0, highlightthickness=0)   # (its 1 px edge; it clips while opening)
        lb = tk.Listbox(clip, bd=0, highlightthickness=0, activestyle="none", exportselection=False,
                        bg=c.bg, fg=c.fg, selectbackground=c.select, selectforeground=c.fg,
                        font=(UI_FONT, 10), height=12)
        families = self.app.font_families()
        for fam in families:
            lb.insert("end", fam)
        if self.value in families:
            i = families.index(self.value)
            lb.selection_set(i)
            lb.activate(i)
            lb.see(i)
        self.popup, self.listbox = clip, lb
        lb.bind("<ButtonRelease-1>", lambda e: self._choose_index(lb.nearest(e.y)))
        lb.bind("<Return>", lambda e: self._choose_index(lb.index("active")))
        lb.bind("<Escape>", lambda e: (self.close(), "break")[1])
        lb.bind("<Key>", self._jump)
        lb.bind("<MouseWheel>", lambda e: (lb.yview_scroll(-3 if e.delta > 0 else 3, "units"), "break")[1])
        try:                                # (where the field is in its window, and the room round it)
            fx, fy = self.winfo_rootx() - win.winfo_rootx(), self.winfo_rooty() - win.winfo_rooty()
            fh, wh = self.winfo_height(), win.winfo_height()
        except tk.TclError:
            return
        w = max(self.winfo_width(), px(160))
        h = lb.winfo_reqheight() + 2
        below, above = wh - (fy + fh + px(2)) - px(4), fy - px(2) - px(4)
        up = h > below and above > below
        h = max(px(60), min(h, above if up else below))
        y = fy - px(2) - h if up else fy + fh + px(2)
        lb.place(x=1, y=1, width=w - 2, height=h - 2)
        clip.place(x=fx, y=y, width=w, height=h)
        tk.Misc.tkraise(clip)
        lb.focus_set()                      # (the keys: in the note's window, it keeps its focus)
        self._away = win.bind("<ButtonPress>", self._click_away, add="+")
        self._gone = self.bind("<Unmap>", lambda e: self.close(), add="+")      # (its page went)
        self._reveal(clip, lb, y, h, up, 0.0, 1.0, MENU_FADE_MS)

    def _reveal(self, clip, lb, y, h, up, u0, u1, ms, done=None):
        """The list opening (u 0 -> 1) or closing: shown from the field's side, as a menu drops."""
        def write(u):
            u = max(0.0, min(1.0, u))
            cur = max(1, round(h * u))
            try:
                if up:                      # (rising: its bottom first, by the field)
                    clip.place_configure(y=y + h - cur, height=cur)
                    lb.place_configure(y=1 - (h - cur))
                else:
                    clip.place_configure(height=cur)
            except tk.TclError:
                pass
        clock = anim.clock_of(clip)
        if clock._instant("move"):
            write(u1)
            if done is not None:
                done()
            return
        clip._u = u0
        write(u0)

        def put(u):
            clip._u = u
            write(u)
        clock.tween(clip, "reveal", u1, ms, read=lambda: clip._u, write=put, done=done)

    def _click_away(self, e):
        """A press anywhere in the note but on the list (or its field, which closes it itself)."""
        if self.popup is None:
            return
        w = e.widget
        while w is not None:
            if w is self.popup or w is self:
                return
            w = getattr(w, "master", None)
        self.close()

    def _jump(self, event):
        ch = (event.char or "").casefold()
        if not ch.strip():
            return None
        names = self.listbox.get(0, "end")
        start = (self.listbox.curselection() or (-1,))[0] + 1
        for i in list(range(start, len(names))) + list(range(0, start)):
            if names[i].casefold().startswith(ch):
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(i)
                self.listbox.activate(i)
                self.listbox.see(i)
                break
        return "break"

    def choose(self, family):
        self.set(family)
        self.close()
        self.command(family)

    def _choose_index(self, index):
        if self.popup is not None and 0 <= index < self.listbox.size():
            self.choose(self.listbox.get(index))

    def close(self):
        if self.popup is None:
            return
        clip, self.popup = self.popup, None
        win = self.winfo_toplevel()
        for seq, fid, w in (("<ButtonPress>", getattr(self, "_away", None), win),
                            ("<Unmap>", getattr(self, "_gone", None), self)):
            if fid is not None:
                try:
                    w.unbind(seq, fid)
                except tk.TclError:
                    pass
        self._away = self._gone = None

        def gone():
            try:
                clip.destroy()
            except tk.TclError:
                pass
        try:
            h, y = clip.winfo_height(), clip.winfo_y()
            up = y < self.winfo_rooty() - win.winfo_rooty()
            self._reveal(clip, self.listbox, y, h, up, getattr(clip, "_u", 1.0), 0.0,
                         anim.exit_ms(MENU_FADE_MS), done=gone)
        except tk.TclError:
            gone()

    def recolor(self, c):
        self.colors = c
        self.configure(bg=c.well)
        self.label.configure(bg=c.well, fg=c.fg)
        self.arrow.configure(bg=c.well)
        self._photo = ImageTk.PhotoImage(_triangle(c.muted, (self.app.px(9), self.app.px(7)), False),
                                         master=self.arrow)
        self.arrow.configure(image=self._photo)


SCROLL_W = 5                     # the scroll thumb shown while scrolling (px at 100 %) ...
SCROLL_W_HOVER = 8               # ... under the mouse or dragged
SCROLL_MIN = 24                  # ... never shorter than this
RAIL_REST_MS = 600               # phase 11: the rail hides this long after the note has no focus, no pointer
RAIL_FADE_MS = 160               # ... the last picture fades off the live note this fast
SCROLL_EDGE = 12                 # phase 10: the pointer this near the right edge shows the thumb
SCROLL_SMOOTH_MS = anim.FAST     # ... a wheel notch glides this long; the thumb widens this fast
SCROLL_BOUNCE = 12               # ... a page at its end gives this much and comes back (px at 100 %)
SCROLL_HIDE_MS = 900             # it fades out this long after the view last moved ...
SCROLL_FADE_MS = anim.LONG       # ... taking this long


class OverlayScroll:
    """A thin rounded thumb in the main theme color over the right edge of ``target`` (a Text
    or a Canvas): it shows while the view moves (wheel, typing, a drag) and fades out after
    SCROLL_HIDE_MS. Dragging it scrolls; a click beside it jumps there. It takes ``target``'s
    yscrollcommand. Placed ``in_`` the target, so it hides with it."""

    def __init__(self, target, app, units=1):
        self.target, self.app, self.units = target, app, units
        px = app.px
        self.width = px(SCROLL_W_HOVER) + px(3)
        self.cv = tk.Canvas(target.master, width=self.width, bd=0, highlightthickness=0, cursor="arrow")
        self.bg, self.thumb = "#FFFFFF", "#888888"
        self._view = (0.0, 1.0)
        self._shown = self._hover = False
        self._k = 1.0                       # 1 = solid, 0 = faded into the page
        self._drag = None
        self._job = None
        self._wk = 0.0                      # 0: SCROLL_W, 1: SCROLL_W_HOVER (eased between)
        self.on_scroll = None               # called when the view moves (the note's caret follows it)
        self.wheel_to = None                # the wheel over the thumb goes here (a smooth scroll)
        target.winfo_toplevel().bind("<Motion>", self._near, add="+")
        target.configure(yscrollcommand=self._set)
        cv = self.cv
        cv.bind("<Configure>", lambda e: self._draw())
        cv.bind("<Enter>", lambda e: self._set_hover(True))
        cv.bind("<Leave>", lambda e: self._set_hover(False))
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._motion)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<MouseWheel>", self._wheel)

    def recolor(self, bg):
        self.bg = bg
        accent = accent_color(self.target, bg, bg)     # the page's own colour, deep (v1.2.7, the user's pick A:
        self.thumb = readable(self.target, accent, bg, MARK_CONTRAST)    # not the theme's opposite on every note)
        self.cv.configure(bg=bg)
        self._draw()

    def _overflows(self):
        return self._view[1] - self._view[0] < 0.999

    def _set(self, first, last):
        old, self._view = self._view, (float(first), float(last))
        if not self._overflows():
            self._hide(now=True)
            return
        if self._view[0] != old[0]:         # the view moved (not just more text laid out)
            self.flash()
            if self.on_scroll is not None:
                self.on_scroll()
        elif self._shown:
            self._draw()

    def flash(self):
        """Show the thumb (solid) and fade it out a moment after."""
        if not self._overflows():
            return
        stop_animation(self.cv, "fade")
        self._k = 1.0
        if not self._shown:
            self._shown = True
            self.cv.place(in_=self.target, relx=1.0, rely=0.0, relheight=1.0, anchor="ne", width=self.width)
            tk.Misc.tkraise(self.cv)
        self._draw()
        if self._job is not None:
            self.cv.after_cancel(self._job)
        self._job = self.cv.after(SCROLL_HIDE_MS, self._hide)

    def _hide(self, now=False):
        self._job = None
        if not self._shown:
            return
        if now:
            stop_animation(self.cv, "fade")
            self._shown = False
            self.cv.place_forget()
            return
        if self._hover or self._drag is not None:   # it stays while it is in use
            self._job = self.cv.after(SCROLL_HIDE_MS, self._hide)
            return

        def step(k):
            self._k = 1.0 - k
            self._draw()
        animate(self.cv, "fade", SCROLL_FADE_MS, step, lambda: self._hide(now=True), ease=anim.ease_in, kind="fade")

    def _geometry(self):
        """(x, y0, y1, w) of the thumb's line on the canvas."""
        px = self.app.px
        h = max(1, self.cv.winfo_height())
        pad = px(3)
        track = max(1, h - 2 * pad)
        first, last = self._view
        length = max(px(SCROLL_MIN), (last - first) * track)
        free = max(0.0, track - length)
        span = max(1e-6, 1.0 - (last - first))
        y0 = pad + free * min(1.0, first / span)
        w = px(SCROLL_W) + (px(SCROLL_W_HOVER) - px(SCROLL_W)) * self._wk
        x = self.width - px(2) - w / 2
        return x, y0 + w / 2, y0 + length - w / 2, w, track, length

    def _draw(self):
        cv = self.cv
        cv.delete("all")
        if not self._shown:
            return
        x, y0, y1, w, _track, _len = self._geometry()
        color = _mix(cv, self.bg, self.thumb, round(self._k * 16) / 16)    # (16 shades: a small cache)
        w = max(2, round(w))                # a pill: two smooth round ends and a straight part
        left, top = round(x - w / 2), round(y0 - w / 2)
        bottom = max(top + w, round(max(y0, y1) + w / 2))
        cap_top, cap_bottom = thumb_caps(self.app, w, color, self.bg)
        half = w // 2
        cv.create_image(left, top, anchor="nw", image=cap_top)
        if bottom - (w - half) > top + half:
            cv.create_rectangle(left, top + half, left + w, bottom - (w - half), fill=color, outline="", width=0)
        cv.create_image(left, bottom - (w - half), anchor="nw", image=cap_bottom)

    def _set_hover(self, on):
        self._hover = on
        if on:
            self.flash()
        self._ease_width()

    def _ease_width(self):
        """Wider under the mouse or while dragged, thin again after: eased (phase 10), no jump."""
        to = 1.0 if (self._hover or self._drag is not None) else 0.0
        start = self._wk
        if start == to:
            return

        def step(k):
            self._wk = start + (to - start) * k
            self._draw()
        animate(self.cv, "width", SCROLL_SMOOTH_MS, step, kind="fade")

    def _near(self, e):
        """The pointer near the right edge of a view that scrolls shows the thumb (phase 10)."""
        if self._shown or not self._overflows():
            return
        t = self.target
        try:
            x, y = e.x_root - t.winfo_rootx(), e.y_root - t.winfo_rooty()
            w = t.winfo_width()
            if w - self.app.px(SCROLL_EDGE) <= x < w and 0 <= y < t.winfo_height() and t.winfo_ismapped():
                self.flash()
        except tk.TclError:
            pass

    def _press(self, e):
        _x, y0, y1, w, track, length = self._geometry()
        if not (y0 - w / 2 <= e.y <= y1 + w / 2):   # beside the thumb: jump so it is centred there
            first = (e.y - self.app.px(3) - length / 2) / track
            self.target.yview_moveto(max(0.0, first))
        self._drag = (e.y, self._view[0], track)
        self.flash()
        self._ease_width()

    def _motion(self, e):
        if self._drag is None:
            return
        y, first, track = self._drag
        _x, _y0, _y1, _w, _t, length = self._geometry()
        visible = self._view[1] - self._view[0]
        free = max(1.0, track - length)
        span = 1.0 - visible
        self.target.yview_moveto(max(0.0, first + (e.y - y) / free * span))

    def _release(self, _e):
        self._drag = None
        self.flash()
        self._ease_width()

    def _wheel(self, e):
        if self.wheel_to is not None:
            self.wheel_to(e)
            return "break"
        steps = -1 if e.delta > 0 else 1
        self.target.yview_scroll(steps * self.units, "units")
        return "break"


class WheelGlide:
    """A wheel's glide (SCROLL_SMOOTH_MS, a "move": Reduced and Off jump). A notch moves where it
    is going; a glide already going turns toward that keeping its speed (the clock's tween), so fast
    wheeling flows instead of kicking at each notch. ``scroll(n)`` moves the view n px (relative:
    a row measured meanwhile keeps its correction)."""

    def __init__(self, widget, scroll):
        self.widget, self.scroll = widget, scroll
        self.applied, self.target = 0, 0.0

    def active(self) -> bool:
        return animating(self.widget, "smooth")

    def left(self) -> float:
        """Px still to go (0 when it is not gliding)."""
        return self.target - self.applied if self.active() else 0

    def add(self, px) -> None:
        if not self.active():
            self.applied, self.target = 0, 0.0
        self.target += px
        try:
            anim.clock_of(self.widget).tween(self.widget, "smooth", self.target, SCROLL_SMOOTH_MS,
                                             read=lambda: float(self.applied), write=self._write, kind="move")
        except tk.TclError:
            pass

    def _write(self, v) -> None:
        want = round(v)
        if want != self.applied:
            n, self.applied = want - self.applied, want
            try:
                self.scroll(n)
            except tk.TclError:
                pass

    def stop(self) -> None:
        stop_animation(self.widget, "smooth")
        self.applied, self.target = 0, 0.0


class ScrollArea:
    """A vertically scrolling frame (mouse wheel; a thin theme-colored thumb while it moves)."""

    def __init__(self, master, app):
        self.canvas = tk.Canvas(master, bd=0, highlightthickness=0, yscrollincrement=1)   # (to the pixel: it glides)
        self.inner = tk.Frame(self.canvas, bd=0)
        self._item = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))   # (its own size: a bounce moving it never shifts the view)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._item, width=e.width))
        self.scroll = OverlayScroll(self.canvas, app)
        self._listeners: list = []
        self.step = app.px(24)              # px a wheel notch scrolls (see fine_steps)
        self._glide = WheelGlide(self.canvas, lambda n: self.canvas.yview_scroll(n, "units"))
        self.scroll.wheel_to = self.wheel

    def offset(self) -> int:
        """How far a bounce has moved the content from its place now (0 at rest)."""
        return int(self.canvas.coords(self._item)[1])

    def fine_steps(self, notch):
        """Scroll to the pixel (the view can be put anywhere), ``notch`` px a wheel notch."""
        self.step = notch

    def listen(self, fn):
        """``fn()`` after every change of the view (scrolled, resized, a new scroll room)."""
        if not self._listeners:
            self.canvas.configure(yscrollcommand=self._yscroll)
        self._listeners.append(fn)

    def _yscroll(self, first, last):
        self.scroll._set(first, last)
        for fn in self._listeners:
            fn()

    def wheel(self, event):
        """A notch glides SCROLL_SMOOTH_MS (a "move": Reduced and Off jump); one more meanwhile goes
        on from where the glide was going. At an end, the page gives a little and comes back."""
        c = self.canvas
        first, last = c.yview()
        if first <= 0.0 and last >= 1.0:
            return
        sign = -1 if event.delta > 0 else 1
        if self._glide.left() == 0 and ((first <= 0.0 and sign < 0) or (last >= 1.0 and sign > 0)):
            self._bounce(sign)
            return
        self._glide.add(sign * self.step)

    def stop_glide(self):
        """A jump by code (to the top, to a row): a glide still going would undo it."""
        self._glide.stop()

    def _bounce(self, sign):
        """The page eases SCROLL_BOUNCE px past its end and back (a "move": none when Reduced)."""
        if animating(self.canvas, "bounce"):
            return
        c, item, depth = self.canvas, self._item, -sign * self.scroll.app.px(SCROLL_BOUNCE)

        def step(k):
            c.coords(item, 0, round(depth * math.sin(math.pi * k)))
        animate(c, "bounce", 2 * SCROLL_SMOOTH_MS, step, lambda: c.coords(item, 0, 0), ease=lambda t: t,
                kind="move")

    def to_top(self):
        self.stop_glide()
        self.canvas.yview_moveto(0)

    def show(self, widget):
        """Scroll just enough that ``widget`` (inside the area) is fully seen."""
        self.stop_glide()
        self.canvas.update_idletasks()
        total = max(1, self.inner.winfo_height())
        view = self.canvas.winfo_height()
        top = widget.winfo_y()
        bottom = top + widget.winfo_height()
        first = self.canvas.canvasy(0)
        if top < first:
            self.canvas.yview_moveto(top / total)
        elif bottom > first + view:
            self.canvas.yview_moveto(max(0, bottom - view) / total)

    def recolor(self, bg):
        self.canvas.configure(bg=bg)
        self.inner.configure(bg=bg)
        self.scroll.recolor(bg)


def _clipboard_image():
    """An image on the clipboard (copied picture or copied image file), else None."""
    try:
        data = ImageGrab.grabclipboard()
    except Exception:
        return None
    if isinstance(data, Image.Image):
        return data
    for path in data if isinstance(data, list) else ():
        try:
            return _open_image(path)
        except Exception:
            continue
    return None


def _open_image(path):
    with Image.open(path) as img:
        img.load()
        return img.copy()


# Every change to a Text widget goes through its Tcl command. Renaming that command
# and putting this proc in its place lets the app see each insert (typing, paste,
# IME, undo) and each cursor move, after Tk has done it. Errors pass through as is.
_TEXT_PROXY = r"""
namespace eval ::sticky {}
proc ::sticky::text_proxy {w callback args} {
    set orig "${w}__orig"
    switch -- [lindex $args 0] {
        insert {
            set at [$orig index [lindex $args 1]]
            if {[$orig compare $at == end]} {set at [$orig index end-1c]}
            set chars ""
            foreach {s t} [lrange $args 2 end] {append chars $s}
            set result [$orig {*}$args]
            $callback inserted $at [$orig index "$at + [string length $chars] chars"]
            return $result
        }
        delete {
            set at [$orig index [lindex $args 1]]
            set result [$orig {*}$args]
            $callback deleted $at
            return $result
        }
        mark {
            set result [$orig {*}$args]
            if {[lindex $args 1] eq "set" && [lindex $args 2] eq "insert"} {$callback moved}
            return $result
        }
        default {return [$orig {*}$args]}
    }
}
"""


def _picture_photo(app, name, box, master):
    """Memo picture ``name`` shrunk to fit ``box`` (width, height), as a PhotoImage;
    None if the file cannot be read."""
    try:
        img = _open_image(app.store.image_path(name))
        img.thumbnail(box)
        return ImageTk.PhotoImage(img, master=master)
    except Exception:
        return None


def _fill_rich_text(text: tk.Text, body, marks, inline, embed):
    """Add a stored text at the end of ``text``: each INLINE character becomes the next
    picture of ``inline`` (``embed(index, name)`` puts it there) and ``marks`` become tags.
    Positions count a picture as one, as the stored text does."""
    start = text.index("end-1c")
    text.insert("end", body)
    places = [i for i, ch in enumerate(body) if ch == INLINE]
    for pos, name in reversed(list(zip(places, inline))):     # from the end: earlier places stay put
        index = text.index(f"{start}+{pos} indices")
        text.delete(index)
        embed(index, name)
    for kind, s, e in marks:
        text.tag_add(kind, f"{start}+{s} indices", f"{start}+{e} indices")


def _watch_text(text: tk.Text, callback):
    """Call ``callback("inserted", start, end)`` after every insert, ``callback("deleted", at)``
    after every delete and ``callback("moved")`` after every cursor move in ``text``."""
    t = text.tk
    if not t.call("info", "commands", "::sticky::text_proxy"):
        t.eval(_TEXT_PROXY)
    name = text.register(callback)
    t.call("rename", text._w, text._w + "__orig")
    t.call("interp", "alias", "", text._w, "", "::sticky::text_proxy", text._w, name)
    t.call("bind", text._w, "<Destroy>", "+catch {rename %W {}}")


class EntryHint:
    """A quiet placeholder in an empty one-line entry (the memo's title, the list's search): it
    shows while the entry is empty and has no caret, goes when the caret comes in (a click, Tab,
    the list opening on its search) or a letter is typed, and a click on it is a click in the entry."""

    def __init__(self, entry, text, var):
        self.entry, self.var, self.text = entry, var, text
        self.label = tk.Label(entry, text=text, bd=0, padx=0, pady=0, cursor="xterm", anchor="w")
        self.label.bind("<ButtonPress-1>", lambda e: (entry.focus_set(), entry.icursor("end")))
        var.trace_add("write", lambda *a: self.update())
        entry.bind("<KeyPress>", lambda e: entry.after_idle(self.update), add="+")
        entry.bind("<KeyRelease>", lambda e: self.update(), add="+")
        entry.bind("<Configure>", lambda e: self.update(), add="+")
        entry.bind("<FocusIn>", lambda e: self.update(), add="+")
        entry.bind("<FocusOut>", lambda e: self.update(), add="+")

    def update(self):
        e = self.entry
        try:
            if not e.winfo_exists():
                return
            focused = e.focus_get() is e
        except (KeyError, tk.TclError):
            focused = False
        try:                                # the caret in it: gone (the user: the caret sat behind the
            if self.var.get() or focused:   # hint, over the label; the hint is for an empty, idle box)
                self.label.place_forget()
                return
            bg, fg = e.cget("bg"), e.cget("fg")     # (quiet, yet readable: the app's text contrast)
            self.label.configure(text=self.text, font=e.cget("font"), bg=bg,
                                 fg=readable(e, _mix(e, fg, bg, 0.55), bg, TEXT_CONTRAST))
            inset = int(e.cget("bd")) + int(e.cget("highlightthickness"))
            self.label.place(x=inset, rely=0.5, anchor="w")
        except tk.TclError:
            pass


class EntryPreedit:
    """Korean in a one-line entry (the list's search, a memo's title): the syllable the IME is putting
    together, shown at the insert point as if already typed. The IME's own (white) box is off for
    the whole note window (winapi.hook_ime), and only the memo text drew the syllable itself
    (NoteWindow._show_preedit): in an entry it was not seen until it was finished."""

    POLL_MS = 120                   # while a syllable is open: looked at again this often

    def __init__(self, entry):
        self.entry, self.job = entry, None
        self.label = tk.Label(entry, bd=0, padx=0, pady=0)
        entry.bind("<KeyPress>", lambda e: entry.after_idle(self.show), add="+")
        entry.bind("<KeyRelease>", lambda e: self.show(), add="+")
        entry.bind("<FocusOut>", lambda e: self.hide(), add="+")

    def hide(self):
        if self.job is not None:
            try:
                self.entry.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        try:
            self.label.place_forget()
        except tk.TclError:
            pass

    def _insert_x(self) -> int:
        e = self.entry
        i, n = e.index("insert"), len(e.get())
        try:
            if i < n:
                return e.bbox(i)[0]
            if n:
                b = e.bbox(n - 1)
                return b[0] + b[2]
        except (tk.TclError, TypeError):
            pass
        return int(e.cget("bd")) + int(e.cget("highlightthickness"))     # (empty: where text starts)

    def show(self):
        self.job = None
        e = self.entry
        try:
            typing = e.focus_get() is e
        except (KeyError, tk.TclError):
            typing = False
        text = winapi.composition(e.winfo_toplevel().winfo_id()) if typing else ""
        if not text:
            self.hide()
            return
        try:
            self.label.configure(text=text, font=e.cget("font"), bg=e.cget("bg"), fg=e.cget("fg"))
            self.label.place(x=self._insert_x(), y=0, relheight=1, bordermode="ignore")
            self.job = e.after(self.POLL_MS, self.show)
        except tk.TclError:
            pass


def _finish_typing_first(widget):
    """A click in this text field finishes a half-typed Korean syllable before the
    click moves the cursor (App.finish_typing), so the syllable stays where it was typed."""
    widget.bindtags((FINISH_TYPING_TAG,) + tuple(widget.bindtags()))


def _bind_tree(widget, sequence, handler):
    widget.bind(sequence, handler, add="+")
    for child in widget.winfo_children():
        _bind_tree(child, sequence, handler)


# --------------------------------------------------------------------------- menus
class PopupMenu:
    """A small menu drawn in the memo's own colors. (Tk's menus on Windows ignore
    colors and always look like system menus.) Closes on a choice, Esc, or a
    click anywhere else."""

    current: PopupMenu | None = None

    def __init__(self, app, owner, colors=None):
        # every menu is drawn in the main theme color (Settings), whichever memo it is for
        self.app, self.owner, self.colors = app, owner, app.theme_colors()
        self.items: list = []           # (label, command, checked, danger, icon, key) or None for a line
        self.rows: list = []            # (row frame, text label, item)
        self.swatch_cells: list = []    # (colour, its canvas): the swatch row at the top (phase 11)
        self._swatch = None             # (colours, the one in use, command(colour))
        self._alpha = None              # (percent, all on, on_move, on_all): transparency under them (v1.2.19)
        self._icon_row = None           # [(glyph, command, on, tip)]: a row of icon buttons at the top
        self.icon_cells: list = []
        self.top = self.body = None
        self._active = None
        self._had_focus = False

    def add(self, label, command, checked=False, danger=False, icon=None, key=None) -> PopupMenu:
        """``icon``: a GLYPH, or ("size", "small" | "medium" | "large"); ``key``: its shortcut,
        shown as a small chip on the right."""
        self.items.append((label, command, checked, danger, icon, shortcuts.keyed(key) if key else key))
        return self

    def icon_row(self, entries) -> PopupMenu:
        """A row of icon buttons at the menu's top (B I U S on a small note: one row, not four): each
        ``(glyph, command, on, tip)``; ``on`` shows it on its chip; a click closes the menu and runs it."""
        self._icon_row = list(entries)
        return self

    def _icon_buttons(self, body, c):
        px = self.app.px
        row = tk.Frame(body, bg=c.bg, bd=0)
        row.pack(fill="x", padx=px(8), pady=(px(2), px(4)))
        for glyph, command, on, tip in self._icon_row:
            cell = tk.Label(row, bg=c.bg, bd=0, cursor="hand2", width=px(28), height=px(26))
            cell.pack(side="left", padx=(0, px(2)))
            if on and self.app.icons.available:
                cell.configure(image=chip_photo(self.app, glyph, c.fg, c.select, SMALL_ICON_BOX, 4))
            else:
                menu_icon(self.app, cell, glyph, c.fg)
            cell.bind("<Enter>", lambda e, w=cell: w.configure(bg=c.hover))
            cell.bind("<Leave>", lambda e, w=cell: w.configure(bg=c.bg))
            cell.bind("<ButtonRelease-1>", lambda e, run=command: (self.close(), run()))
            cell.tooltip = Tooltip(cell, tip)
            self.icon_cells.append(cell)
        if self.items:
            tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=px(3))

    def swatches(self, colors, current, command) -> PopupMenu:
        """A row of colour swatches at the menu's top (phase 11: colour from the note); the one in
        use is ticked; a click closes the menu and calls ``command(colour)``."""
        self._swatch = ([c.upper() for c in colors], str(current).upper(), command)
        return self

    def alpha(self, value, all_on, on_move, on_all) -> PopupMenu:
        """Under the swatches (v1.2.19, the user's place for it): the transparency slider at ``value``
        and "Apply to all notes" (``all_on``). A move calls ``on_move(percent)``, a click on the box
        ``on_all(on)``; neither closes the menu."""
        self._alpha = (value, all_on, on_move, on_all)
        return self

    def _alpha_row(self, body, c):
        px = self.app.px
        value, all_on, on_move, on_all = self._alpha
        tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=(0, px(4)))
        box = tk.Frame(body, bg=c.bg, bd=0)
        box.pack(fill="x", padx=px(10), pady=(0, px(4)))
        head = tk.Frame(box, bg=c.bg, bd=0)
        head.pack(fill="x")
        tk.Label(head, text=tr("set_transparency"), bg=c.bg, fg=c.fg, font=(UI_FONT, 9), bd=0).pack(side="left")
        shown = self.alpha_value = tk.Label(head, bg=c.bg, bd=0)     # (look C, the user's pick: a pill)
        shown.pack(side="right")

        def number(v):
            shown.configure(text=f"{v}%", image=pill_photo(self.app, f"{v}%", c.fg, c.select, px(11)))

        def moved(v):
            number(v)
            on_move(v)
        number(value)
        slider = self.alpha_slider = Slider(box, self.app, 0, 90, moved, ticks=(0, 25, 50, 75, 90))
        slider.configure(width=px(100))     # (the menu as wide as its colours; a Canvas asks 378 px)
        slider.recolor(c)
        slider.set(value)
        slider.pack(fill="x", pady=(px(2), 0))
        ink = readable(box, c.fg, c.bg, TEXT_CONTRAST)

        def toggled(on):
            on_all(on)
            check.set(on, ink, c.bg)
        check = self.alpha_check = CheckBox(box, self.app, tr("alpha_all"), toggled)
        check.set(all_on, ink, c.bg)
        check.pack(anchor="w", pady=(px(4), 0))
        if self.items:
            tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=px(3))

    @property
    def swatch_current(self):
        return self._swatch[1] if self._swatch else None

    def choose_swatch(self, color):
        command = self._swatch[2]
        self.close()
        command(color)

    def _swatch_row(self, body, c):
        px = self.app.px
        colors, current, _command = self._swatch
        row = tk.Frame(body, bg=c.bg, bd=0)
        row.pack(fill="x", padx=px(10), pady=(px(2), px(6)))
        size, per = px(18), 5             # (item 18: the 10 colours as 5 x 2, personal ones in rows after)
        for i, color in enumerate(colors):
            cv = tk.Canvas(row, width=size, height=size, bd=0, highlightthickness=0, bg=c.bg, cursor="hand2")
            cv.grid(row=i // per, column=i % per, padx=(0, px(4)), pady=(0, px(4)))
            sc = Colors.of(cv, color, solid=True)
            ring = readable(cv, sc.border, c.bg, MARK_CONTRAST)
            tick = sc.fg if color == current else None
            rest = dot_photo(self.app, color, ring, size, px(1), tick)          # smooth (no jagged ovals),
            hover = dot_photo(self.app, color, c.fg, size, px(2), tick)         # the hover a firmer ring
            item = cv.create_image(size // 2, size // 2, image=rest)
            cv._photos = (rest, hover)
            cv.bind("<Enter>", lambda e, cv=cv, it=item: cv.itemconfigure(it, image=cv._photos[1]))
            cv.bind("<Leave>", lambda e, cv=cv, it=item: cv.itemconfigure(it, image=cv._photos[0]))
            cv.bind("<ButtonRelease-1>", lambda e, col=color: self.choose_swatch(col))
            self.swatch_cells.append((color, cv))
        if self.items:
            tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=px(3))

    def separator(self) -> PopupMenu:
        self.items.append(None)
        return self

    def labels(self):
        return [item[0] for item in self.items if item]

    def checked(self):
        return [item[0] for item in self.items if item and item[2]]

    @classmethod
    def close_current(cls):
        if cls.current is not None:
            cls.current.close()

    def popup(self, x, y):
        PopupMenu.close_current()
        c, px = self.colors, self.app.px
        top = self.top = tk.Toplevel(self.owner.winfo_toplevel())
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg=c.border)
        body = self.body = tk.Frame(top, bg=c.bg, bd=0)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Frame(body, bg=c.bg, height=px(4)).pack(fill="x")
        if self._swatch:
            self._swatch_row(body, c)
        if self._alpha:
            self._alpha_row(body, c)
        if self._icon_row:
            self._icon_buttons(body, c)
        icons = any(item and item[4] for item in self.items)
        for item in self.items:
            if item is None:
                tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=px(3))
                continue
            label, _command, checked, danger, icon, key = item
            row = tk.Frame(body, bg=c.bg, cursor="hand2")
            row.pack(fill="x")
            on_chip = bool(checked and icon and not isinstance(icon, tuple) and self.app.icons.available)
            mark = tk.Label(row, text=GLYPH["check"] if checked and not on_chip else "", width=2, bg=c.bg, fg=c.fg,
                            font=(self.app.icon_font, 8))
            mark.pack(side="left", padx=(px(6), 0))
            parts = [row, mark]
            if icons:                       # one column of icons, blank where an item has none
                pic = tk.Label(row, bg=c.bg, bd=0, image=blank_icon(self.app), width=px(16))   # px: has an image
                pic.pack(side="left", padx=(0, px(6)))
                if on_chip:                 # on: the icon on the rail's chip (icons C)
                    pic.configure(image=chip_photo(self.app, icon, c.fg, c.select, SMALL_ICON_BOX, 2))
                    pic.chip = True
                elif icon:
                    menu_icon(self.app, pic, icon, c.danger if danger else c.muted)
                parts.append(pic)
            if key:
                chip = tk.Label(row, text=key, bg=c.bg, fg=c.muted_text, font=(UI_FONT, 9), padx=px(3), pady=0,
                                highlightthickness=1, highlightbackground=c.border, highlightcolor=c.border)
                chip.pack(side="right", padx=(px(6), px(10)))
                parts.append(chip)
            text = tk.Label(row, text=label, bg=c.bg, fg=c.danger if danger else c.fg, anchor="w",
                            font=(UI_FONT, 9), pady=px(4))
            text.pack(side="left", fill="x", expand=True, padx=(px(2), px(6) if key else px(16)))
            parts.append(text)
            self.rows.append((row, text, item))
            for w in parts:
                w.bind("<Enter>", lambda e, i=len(self.rows) - 1: self._hover(i))
                w.bind("<ButtonRelease-1>", lambda e, it=item: self._choose(it))
        tk.Frame(body, bg=c.bg, height=px(4)).pack(fill="x")

        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        area = self.app.area_of((int(x), int(y), int(x), int(y)))      # the screen it opens on (S1)
        if x + w > area[2]:
            x = max(area[0], x - w)
        up = y + h > area[3]                # (no room under the pointer: it opens upward, rising)
        if up:
            y = max(area[1], y - h)
        menu_in(top, int(x), int(y), w, h, self.app.px(MENU_DROP) * (-1 if up else 1))
        top.attributes("-topmost", True)
        try:                                # Windows 11: rounded like its own menus, with their soft
            top.update_idletasks()          # shadow; then DWM draws the edge, not our 1 px line
            if winapi.round_corners(top, small=True):
                top.configure(bg=c.bg)
                body.pack_configure(padx=0, pady=0)
        except tk.TclError:
            pass
        top.lift()
        top.bind("<ButtonPress>", self._press, add="+")
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Up>", lambda e: self._step(-1))
        top.bind("<Down>", lambda e: self._step(1))
        top.bind("<Return>", lambda e: self._active is not None and self._choose(self.rows[self._active][2]))
        top.bind("<FocusIn>", self._focus_in)
        top.bind("<FocusOut>", self._focus_out)
        PopupMenu.current = self
        top.focus_force()
        try:
            top.grab_set()              # clicks elsewhere in the app come here, and close the menu
        except tk.TclError:
            pass

    def invoke(self, label):
        self._choose(next(item for item in self.items if item and item[0] == label))

    def close(self):
        if PopupMenu.current is self:
            PopupMenu.current = None
        top, self.top = self.top, None
        if top is not None:
            try:
                top.grab_release()
            except tk.TclError:
                pass
            menu_out(top)                   # (it fades out; a new menu may open meanwhile)

    def _choose(self, item):
        self.close()
        item[1]()

    def _hover(self, index):
        self._active = index
        for i, (row, _text, _item) in enumerate(self.rows):
            bg = self.colors.hover if i == index else self.colors.bg
            for w in (row, *row.winfo_children()):
                w.configure(bg=bg)

    def _step(self, delta):
        if self.rows:
            self._hover(((self._active if self._active is not None else -delta) + delta) % len(self.rows))

    def _press(self, event):
        t = self.top
        if t is None:                       # (closed meanwhile)
            return
        inside = (t.winfo_rootx() <= event.x_root < t.winfo_rootx() + t.winfo_width()
                  and t.winfo_rooty() <= event.y_root < t.winfo_rooty() + t.winfo_height())
        if not inside:
            self.close()

    def _focus_in(self, _event):
        self._had_focus = True

    def _focus_out(self, _event):
        if self._had_focus and self.top is not None:   # e.g. a click in another program
            self.top.after(30, self._check_focus)

    def _check_focus(self):
        if self.top is None:                # (closed meanwhile)
            return
        try:
            if self.top.winfo_exists() and self.top.focus_get() is None:
                self.close()
        except (tk.TclError, KeyError):
            self.close()


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
