"""Smooth pictures: icon glyphs, chips, dots, switches, tabs and other round shapes, drawn large and
shrunk, cached (split from ui_common.py, v1.2.23)."""
from __future__ import annotations

import functools
import inspect

from ui_color import *  # noqa: F401,F403  (the parts before this one)

def _kept(make=None, *, trim=False):
    """A picture maker ``make(app, ...)`` that returns a PIL image (or None: no picture) made once per its
    arguments: its PhotoImage kept in the app's picture cache (v1.2.23: the steps each maker repeated).
    ``trim``: past 600 kept pictures in all, 200 of this maker's oldest go (sizes that change with the
    text)."""
    def wrap(make):
        name, sig = make.__name__, inspect.signature(make)

        @functools.wraps(make)
        def photo(app, *args, **kw):
            kept = app.icons._photos
            given = sig.bind(app, *args, **kw)      # (the same picture asked for by position, by name or
            given.apply_defaults()                  # by default: one key, one picture)
            key = (name, *list(given.arguments.values())[1:])
            got = kept.get(key)
            if got is None:
                img = make(app, *args, **kw)
                if img is None:
                    return None
                if trim and len(kept) > 600:
                    for k in [k for k in kept if k[0] == name][:200]:
                        kept.pop(k, None)
                got = kept[key] = ImageTk.PhotoImage(img, master=app.icons.root)
                got._pil = img                      # (its source: a page change's picture paints it in, 2026-12-13)
            return got
        return photo
    return wrap(make) if make is not None else wrap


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


def _icon_font_file(family):
    name = ICON_FONT_FILES.get(family)
    if not name:
        return None
    for folder in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                   Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"):
        if (folder / name).is_file():
            return folder / name
    return None


class IconPainter:
    """Draws icon-font glyphs as images. Each glyph is cut to its ink and scaled into
    the same square, so every icon looks equally big and sits exactly in the middle,
    whatever room the font leaves around it. Without the font file, icons fall back
    to plain text."""

    RENDER = 256
    _masks: dict = {}               # (font, glyph, box, mirror) -> L image, shared by all windows

    def __init__(self, root, family):
        self.root = root
        self.path = _icon_font_file(family)
        self._photos: dict = {}
        try:
            self._font = ImageFont.truetype(str(self.path), self.RENDER) if self.path else None
        except Exception:
            self._font = None
        self.available = self._font is not None

    def mask(self, glyph, box, mirror=False):
        key = (str(self.path), glyph, box, mirror)
        if key not in IconPainter._masks:
            s = self.RENDER
            if glyph == TODAY_GLYPH:                    # drawn, not a font character
                img = _today_mask(s + 32)
            else:
                img = Image.new("L", (s * 2, s * 2), 0)
                ImageDraw.Draw(img).text((s // 2, s // 2), glyph, font=self._font, fill=255)
            img = img.crop(img.getbbox() or (0, 0, 1, 1))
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

    def photo(self, glyph, color, box, mirror=False):
        key = (glyph, color, box, mirror)
        if key not in self._photos:
            mask = self.mask(glyph, box, mirror)
            rgba = Image.new("RGBA", mask.size, ImageColor.getrgb(color)[:3] + (0,))
            rgba.putalpha(mask)
            self._photos[key] = ImageTk.PhotoImage(rgba, master=self.root)
        return self._photos[key]


@_kept
def chip_photo(app, glyph, fg, chip, box, pad=CHIP_PAD):
    """``glyph`` in ``fg`` on a small rounded chip of ``chip`` (icons C: a button or a menu item that
    is on), ``box`` + 2 ``pad`` px a side. Cached like every icon (by glyph, colours and size), so a
    switch on or off draws nothing new. None without the icon font."""
    if not app.icons.available:
        return None
    b, p = app.px(box), app.px(pad)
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
    return Image.alpha_composite(img, ink)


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


@_kept
def todo_box_photo(app, size, done, edge, fill, tick, page):
    """A to-do's box, ``size`` px, drawn smooth (8x and shrunk) on ``page``: open, a rounded square
    ringed in ``edge``; done, filled with ``fill`` and ticked in ``tick``. (The font's ☐ ☑ were thin
    and changed with the font.) Cached by its colours and size."""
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
    return img


@_kept(trim=True)
def soft_card_photo(app, w, h, radius, fill):
    """A ``w`` x ``h`` card of ``fill`` with ``radius`` corners, its edge anti-aliased against whatever
    it sits on (alpha; drawn 8x and shrunk). Cached by size and colour."""
    s = 8
    mask = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=radius * s, fill=255)
    img = Image.new("RGBA", (w, h), ImageColor.getrgb(fill)[:3] + (0,))
    img.putalpha(mask.reduce(s))
    return img


@_kept
def hero_photo(app, glyph, ink, fill, ring, size):
    """A setting page's icon: ``glyph`` in ``ink`` on a round ``fill`` ringed in ``ring``, ``size`` px
    (smooth: drawn 8x and shrunk; cached by its colours and size). None without the icon font."""
    if not app.icons.available:
        return None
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
    return img


@_kept
def keycap_photo(app, text, ink, fill, edge, size_px):
    """A key on the keyboard (the Keys page): ``text`` in Pretendard Bold on a small rounded cap of
    ``fill`` with a 1 px ``edge`` and a 2 px lower lip, ``size_px`` text. Smooth, cached."""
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
    return img


@_kept
def pill_photo(app, text, ink, fill, size_px):
    """``text`` in Pretendard Medium on a pill of ``fill`` (the palette's transparency number, v1.2.19).
    Drawn 8x and shrunk, cached."""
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
    return img


@_kept
def dot_photo(app, fill, ring, size, ring_w=1, check=None):
    """A smooth round swatch ``size`` px (drawn 8x and shrunk: no jagged edge), ringed ``ring_w`` px
    in ``ring``; ``check``: a tick in that colour on it. Cached by its colours and size."""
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
    return img


@_kept(trim=True)
def switch_photo(app, on, track, knob, w=28, h=16, outline=None):
    """An on/off switch (Settings C): a round-ended ``track`` with a round ``knob`` at its right end
    (on) or left (off), ``w`` x ``h`` px at 100 %. ``on`` may be a fraction: the knob that far across
    (a switch sliding over, Switch). Smooth, and cached like the icons."""
    W, H = app.px(w), app.px(h)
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
    cx = (m + r) + float(on) * (W * s - 2 * (m + r))
    dot = Image.new("L", (W * s, H * s), 0)
    ImageDraw.Draw(dot).ellipse((cx - r, H * s // 2 - r, cx + r, H * s // 2 + r), fill=255)
    top = Image.new("RGBA", (W, H), ImageColor.getrgb(knob)[:3] + (0,))
    top.putalpha(dot.reduce(s))
    return Image.alpha_composite(img, top)


def glass_track_image(app, w, h, paper, light, dark, edge, x0, x1):
    """The transparency slider's track (2026-12-07, the user's pick C1): ``w`` x ``h`` px, round-ended,
    the note's ``paper`` laid over a checkerboard (``light``/``dark``) solid at ``x0`` (0 %) and fading
    to a tenth of itself at ``x1`` (90 %): glass. Ringed thinly in ``edge``. Smooth (drawn 8x)."""
    from PIL import ImageChops
    s, cell = 8, max(1, app.px(2))
    board = Image.new("RGB", (w, h), ImageColor.getrgb(light))
    d = ImageDraw.Draw(board)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if (x // cell + y // cell) % 2:
                d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=ImageColor.getrgb(dark))
    span = max(1, x1 - x0)
    ramp = Image.new("L", (w, 1))
    ramp.putdata([round(255 * (1 - 0.9 * min(1.0, max(0.0, (x + 0.5 - x0) / span)))) for x in range(w)])
    glass = Image.composite(Image.new("RGB", (w, h), ImageColor.getrgb(paper)), board, ramp.resize((w, h)))
    shape = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=h * s // 2, fill=255)
    e = max(2, round(0.75 * s * app.scale))
    inner = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(inner).rounded_rectangle((e, e, w * s - 1 - e, h * s - 1 - e), radius=max(1, h * s // 2 - e),
                                            fill=255)
    ring = ImageChops.subtract(shape, inner).reduce(s)
    img = Image.composite(Image.new("RGB", (w, h), ImageColor.getrgb(edge)), glass, ring).convert("RGBA")
    img.putalpha(shape.reduce(s))
    return img


glass_track_photo = _kept(glass_track_image, trim=True)


def ring_knob_image(app, ring):
    """The transparency slider's knob (C1): a white disc ringed in ``ring``, a soft shadow under it.
    Smooth (drawn 8x, the shadow blurred), its centre at the picture's centre."""
    from PIL import ImageFilter
    s, size = 8, app.px(18)
    big, c = size * s, size * s / 2
    r, lw, dy = app.px(13) * s / 2, max(1, round(1.4 * s * app.scale)), 0.8 * s * app.scale
    blur = Image.new("L", (big, big), 0)
    ImageDraw.Draw(blur).ellipse((c - r, c - r + dy, c + r, c + r + dy), fill=255)
    blur = blur.filter(ImageFilter.GaussianBlur(s * app.scale)).reduce(s).point(lambda a: a * 50 // 255)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.putalpha(blur)
    for rad, color in ((r, ImageColor.getrgb(ring)), (r - lw, (255, 255, 255))):
        disc = Image.new("L", (big, big), 0)
        ImageDraw.Draw(disc).ellipse((c - rad, c - rad, c + rad, c + rad), fill=255)
        top = Image.new("RGBA", (size, size), color[:3] + (0,))
        top.putalpha(disc.reduce(s))
        img = Image.alpha_composite(img, top)
    return img


ring_knob_photo = _kept(ring_knob_image)


@_kept
def bin_photo(app, color, dot=None, box=BIN_ICON_BOX):
    """The bin icon, ``box`` px big, in ``color``. With ``dot`` (a colour): a small dot on the icon's
    top-right corner, with a thin ring of the icon cut away around it so the dot reads on any page.
    Drawn smooth (coverage from 16 x 16 samples a pixel). None without the icon font."""
    if not app.icons.available:
        return None
    px = app.px
    b, pad = px(box), px(4)                 # room above and to the right for the dot's ring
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
    return img


@_kept
def size_icon(app, which, color, box=SMALL_ICON_BOX):
    """A small / medium / large rounded box (the tidy sizes), drawn smooth."""
    box = app.px(box)
    s = 4
    full = box * s
    k = {"small": 0.5, "medium": 0.72, "large": 0.96}[which]
    w, h = round(full * k), round(full * k * 0.82)
    x0, y0 = (full - w) // 2, (full - h) // 2
    img = Image.new("RGBA", (full, full), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((x0, y0, x0 + w - 1, y0 + h - 1), radius=s * 2,
                                          outline=ImageColor.getrgb(color)[:3] + (255,), width=round(s * 1.3))
    return img.resize((box, box), Image.LANCZOS)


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


def paint_glyph(app, label, glyph, fg, box=SMALL_ICON_BOX, mirror=False):
    """Show an icon on a plain Label (same drawing as the bar buttons)."""
    if app.icons.available:
        label.configure(image=app.icons.photo(glyph, fg, app.px(box), mirror=mirror), text="")
    else:
        label.configure(text=glyph, fg=fg, font=(app.icon_font, max(6, round(box * 0.7))))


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


@_kept
def tab_photo(app, w, h, fill):
    """tab_image as a cached picture."""
    return tab_image(w, h, fill)


@_kept
def ring_photo(app, w, h, color, radius, width=2):
    """A smooth rounded ring ``w`` x ``h`` in ``color``, see-through inside and out (keyboard focus,
    v1.2.6 item 23): drawn 8x and shrunk, cached."""
    s = 8
    outer = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(outer)
    d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=radius * s, fill=255)
    i = width * s
    d.rounded_rectangle((i, i, w * s - 1 - i, h * s - 1 - i), radius=max(0, (radius - width) * s), fill=0)
    img = Image.new("RGBA", (w, h), ImageColor.getrgb(color)[:3] + (0,))
    img.putalpha(outer.reduce(s))
    return img


@_kept
def bar_photo(app, w, h, color, round_left=True, round_right=True):
    """A smooth bar ``w`` x ``h`` in ``color`` (a period memo's line), its ends round where it
    starts and ends: drawn 8x and shrunk, see-through around it, cached (v1.2.6, item 16: Tk's own
    round caps were rough)."""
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
    return img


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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
