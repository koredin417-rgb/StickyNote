"""Colours: shades, contrast and readable ink, and a note's Colors (split from ui_common.py, v1.2.23)."""
from __future__ import annotations

from ui_tokens import *  # noqa: F401,F403  (the parts before this one)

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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
