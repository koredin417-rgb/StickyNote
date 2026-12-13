"""The UI's constants and small text helpers: the first part of the UI (split from ui_common.py,
v1.2.23)."""
from __future__ import annotations

import colorsys
from collections import OrderedDict
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
import math
from datetime import date
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageGrab, ImageTk

import anim
import shortcuts
import texts
import winapi
from geom import CAL, PILE_STEP    # noqa: F401  (shared with the Tk-free modules)
from geom import overlap as _overlap, pad_box as _pad_box, shown_h as _shown_h  # noqa: F401
from store import EMPTY_TITLE, INLINE, Note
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
PRESS_MIX = 0.10                 # a button held down: its hover this far toward its ink (v1.2.27: it showed
                                 # nothing until the release)
DISABLED_MIX = 0.6               # a button that is off: its icon this far toward its ground (v1.2.37)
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
LIST_AHEAD_MS = 4000            # a note's list made this long after it shows, once the app is quiet (v1.2.27:
                                # its first opening was cold, 69 ms against ~20 later; after Settings', not with it)
SETTINGS_AHEAD_MS = 2500        # a note's Settings made this long after it shows, once the app is quiet (v1.2.14:
                                # the first opening only shows it; its list is a dozen widgets, kept)
PAGE_PREFETCH_MS = 120          # resting on the gear, the list button or the bin link this long makes that
                                # page ahead of the click (Settings v1.2.12; the list and bin v1.2.27)
SAVE_DELAY_MS = 400
SAVE_POLL_MS = 30                # a background save's outcome looked for this often, while one is out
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
FADE_END_GRACE_MS = 120         # a Reduced minimize / restore ends this long after its fade's time, even if
                                # the fade was stopped on the way (v1.2.26)
CAL_SHOW_MS = anim.BASE          # the calendar slides out from its note and fades in (and back)
CAL_SLIDE = 8                    # ... this far (px at 100 %)
HOVER_FADE_MS = anim.FAST        # the calendar turns solid under the mouse
PAGE_MS = anim.BASE              # moving between the memo, list, settings and bin pages: the new one fades in
PAGE_SHIFT = 12                  # ... sliding this far (px at 100 %): forward from the right, back from the left
DRILL_MS = 330                   # Settings' list <-> a page: drill-in (the user's pick C, v1.2.14), this long in all
DRILL_OUT_MS = 90                # ... the page shown leaves (grows a little, fades into the page's colour) this fast
DRILL_IN_AT_MS = 90              # ... and the new one comes up once it has gone (from 94 %): hand-over, never
                                 # one page over the other (2026-12-13, the user's recording: the old page's rows
                                 # and buttons trailed behind the new one; from 0 till then; in v1.2.14 the list
                                 # going first, 80 of 120 ms, read as Settings loading again: on trial)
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


# --------------------------------------------------------------------------- small widgets
TIP_KEY = "#010203"                 # a color no tooltip uses: see-through, for the rounded corners


TIP_DELAY_MS = 500


TIP_MAX_W = 340                     # px at 100 %: longer lines wrap


TODAY_GLYPH = "\x00today"       # not a font character: IconPainter draws it with _today_mask


TAB_W, TAB_H, TAB_PULL = 12, 22, 3     # the memo-colour tab (px at 100 %); under the mouse it hangs this much lower


def parse_hex(text):
    """A colour typed as a hex code: "#FFF1DE" or "FFF1DE" (any case, spaces ignored) -> "#FFF1DE";
    anything else -> None (the user: recognize them both)."""
    t = "".join(str(text).split()).lstrip("#")
    if len(t) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in t):
        return "#" + t.upper()
    return None


FLAT_RADIUS = 6                  # a text button's corners (px at 100 %): a smooth rounded chip (v1.2.6, item 11)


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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
