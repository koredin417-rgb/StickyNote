"""Motion: animate and fade on the clock, menus in and out, the group ring, scrolling (split from
ui_common.py, v1.2.23)."""
from __future__ import annotations

from ui_pictures import *  # noqa: F401,F403  (the parts before this one)

def animate(widget, key, ms, step, done=None, ease=anim.ease_out, kind="move", ambient=False):
    """Call ``step(k)`` once a frame for ``ms`` milliseconds, k easing (``ease``, out by
    default) from 0 to 1, then ``done()``: on the app's one frame clock (anim.FrameClock),
    paced to the display. The same key on the same widget replaces the running one. Stops
    quietly when the widget is gone. ``kind``: "move" or "fade" (Animations: Reduced keeps fades)."""
    anim.clock_of(widget).animate(widget, key, ms, step, done, ease, kind, ambient)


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


_RING_CORNERS: dict = {}            # radius -> the four anti-aliased corner pieces (TL, TR, BL, BR)


def _ring_corners(rad: int):
    """A quarter disc of radius ``rad`` px, drawn 8x and shrunk (soft edge), for each corner."""
    got = _RING_CORNERS.get(rad)
    if got is None:
        big = Image.new("L", (8 * rad, 8 * rad), 0)
        ImageDraw.Draw(big).ellipse((0, 0, 16 * rad, 16 * rad), fill=255)
        tl = big.resize((rad, rad), Image.BOX)
        got = _RING_CORNERS[rad] = (tl, tl.transpose(Image.FLIP_LEFT_RIGHT), tl.transpose(Image.FLIP_TOP_BOTTOM),
                                    tl.transpose(Image.ROTATE_180))
    return got


def _fill_round(img, box, rad: int, color) -> None:
    """Paint ``color`` over the rounded rectangle ``box`` in ``img`` (L: coverage), its corners
    soft: a pixel a corner covers in part is mixed by how much. Three rectangles and four corner
    pieces, nothing else touched."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    rad = max(0, min(rad, w // 2, h // 2))
    if w - 2 * rad > 0:
        img.paste(color, (x0 + rad, y0, x1 - rad, y1))
    if h - 2 * rad > 0 and rad > 0:
        img.paste(color, (x0, y0 + rad, x0 + rad, y1 - rad))
        img.paste(color, (x1 - rad, y0 + rad, x1, y1 - rad))
    if rad > 0:
        tl, tr, bl, br = _ring_corners(rad)
        img.paste(color, (x0, y0, x0 + rad, y0 + rad), tl)
        img.paste(color, (x1 - rad, y0, x1, y0 + rad), tr)
        img.paste(color, (x0, y1 - rad, x0 + rad, y1), bl)
        img.paste(color, (x1 - rad, y1 - rad, x1, y1), br)


def ring_mask(w: int, h: int, shape, gap: int, r: int, lw: int):
    """The line round boxes (``shape``: x0, y0, x1, y1 in a w x h picture) as one outline, how much
    of each pixel it covers (L, 0-255): every box grown by gap and line, rounded (r + lw), painted
    in; then every box grown by the gap only, rounded (r), painted out. What is left is the line,
    soft at its edges. Only those boxes are touched."""
    m = Image.new("L", (w, h), 0)
    e = gap + lw
    for a0, b0, a1, b1 in shape:
        _fill_round(m, (a0 - e, b0 - e, a1 + e, b1 + e), r + lw, 255)
    for a0, b0, a1, b1 in shape:
        _fill_round(m, (a0 - gap, b0 - gap, a1 + gap, b1 + gap), r, 0)
    return m


_RING_PALETTES: dict = {}           # rgb -> a palette: coverage a -> the line's B, G, R premultiplied, a


def _ring_palette(rgb):
    pal = _RING_PALETTES.get(rgb)
    if pal is None:
        pal = _RING_PALETTES[rgb] = [v for a in range(256) for v in
                                     ((rgb[2] * a + 127) // 255, (rgb[1] * a + 127) // 255,
                                      (rgb[0] * a + 127) // 255, a)]
    return pal


def ring_picture(mask, rgb):
    """``mask`` (ring_mask) in the line's colour, as winapi.LayeredBitmap wants it once in an RGBA
    picture: B, G, R, A, premultiplied. Made a palette picture in place (same bytes, P): its one
    look-up a pixel is done where it is pasted, only there."""
    mask.putpalette(_ring_palette(rgb), rawmode="RGBA")
    return mask


def ring_bands(shape, gap: int, r: int, lw: int, w: int, h: int):
    """Where ring_mask can be other than 0: along each box's outer edge, as deep as its corner
    (r + lw). Deeper in, a box's own gap covers it; outside every box's line there is nothing."""
    e, d = gap + lw, r + lw
    out = []
    for a0, b0, a1, b1 in shape:
        x0, y0, x1, y1 = a0 - e, b0 - e, a1 + e, b1 + e
        for b in ((x0, y0, x1, y0 + d), (x0, y1 - d, x1, y1), (x0, y0 + d, x0 + d, y1 - d),
                  (x1 - d, y0 + d, x1, y1 - d)):
            b = (max(0, b[0]), max(0, b[1]), min(w, b[2]), min(h, b[3]))
            if b[0] < b[2] and b[1] < b[3]:
                out.append(b)
    return out


def _drawable(bmp):
    """A PIL picture on the LayeredBitmap's own memory (drawing in it draws in the bitmap), or None
    if PIL would copy it (then the bytes are written in)."""
    if bmp.bits is None:
        return None
    try:
        view = Image.frombuffer("RGBA", (bmp.w, bmp.h), bmp.bits, "raw", "RGBA", 0, 1)
        view.readonly = 0           # (PIL marks pictures on outside memory read-only: it is ours)
        view.putpixel((0, 0), (1, 2, 3, 4))
        shared = bytes(bmp.bits[0:4]) == bytes((1, 2, 3, 4))
        view.putpixel((0, 0), (0, 0, 0, 0))
    except Exception:
        return None
    return view if shared else None


class GroupRing:
    """One rounded line in the main theme color around the notes (and docked calendars)
    moving or resizing together: they read as one piece. A see-through window over them.

    v1.2.36: the line is a picture with soft edges (it was Tk's curve, its corners steps of whole
    pixels), shown by a window see-through pixel by pixel (winapi.LayeredBitmap); clicks pass
    through it. It is drawn only when the outline's shape changes: a drag moves the window."""

    RING_SLACK = 96                 # px at 100 %: room the window keeps around the line, so a resize
                                    # (the line grows a little every frame) does not resize the window

    def __init__(self, app):
        self.app, self.top, self._size, self._frame = app, None, None, None
        self.layered, self._mask, self._a = False, None, 0.0
        self._bmp = self._view = None
        self._at, self._bands = (0, 0, 0, 0), []

    @property
    def picture(self):
        """What the window shows: the line in its colour, the rest see-through (RGBA)."""
        a = Image.new("L", (self._bmp.w, self._bmp.h), 0)
        a.paste(Image.frombytes("L", self._mask.size, self._mask.tobytes()), self._at[:2])
        pic = Image.new("RGBA", a.size, ImageColor.getrgb(self.color) + (0,))
        pic.putalpha(a)
        return pic

    def show(self, boxes, near, alpha=1.0):
        """``alpha``: as see-through as the notes it goes around."""
        if self.top is not None:
            stop_animation(self.top, "show")
        else:
            t = self.top = tk.Toplevel(self.app.root)
            t.withdraw()
            t.overrideredirect(True)
            try:                            # (withdrawn, its frame window is made: styled before it shows)
                t.update_idletasks()
            except tk.TclError:
                pass
            winapi.make_layered(t)
        self.color = accent_color(near, self.app.theme_colors().bg, "#FFFFFF")
        self._size = self._frame = self._need = None
        self._a = 0.0
        self.move(boxes, now=True)          # (withdrawn: drawn and put there now, before it shows)
        self.top.deiconify()
        self.top.attributes("-topmost", True)
        try:                                # mapped now: its frame window (what a frame's batch moves)
            self.top.update_idletasks()     # exists before the first drag frame, not one frame late
        except tk.TclError:
            pass
        winapi.no_shadow(self.top)          # (only the line shows: no shadow round its whole window)

        def step(k):
            self._a = alpha * k
            winapi.layered_alpha(self.top, self._a)
        animate(self.top, "show", MENU_FADE_MS, step, kind="fade")

    def _paint(self, shape, w, h, pos):
        """Draw the line for ``shape`` and give it to the window (at ``pos`` and size w x h, in the
        same step, when given). The bitmap is kept while the window keeps its size, and only the
        bands where a line can be (ring_bands) are written: the last line's cleared, the new one's
        drawn; the rest of it stays see-through."""
        if self._bmp is None or (self._bmp.w, self._bmp.h) != (w, h):
            if self._bmp is not None:
                self._bmp.close()
            self._bmp = winapi.LayeredBitmap(w, h)
            self._view = _drawable(self._bmp)
            if self._view is not None:
                self._view.paste((0, 0, 0, 0), (0, 0, w, h))
            self._bands = []
        gap, r, lw = (self.app.px(v) for v in GROUP_RING)
        e = gap + lw
        at = (max(0, min(s[0] for s in shape) - e), max(0, min(s[1] for s in shape) - e),
              min(w, max(s[2] for s in shape) + e), min(h, max(s[3] for s in shape) + e))
        ax, ay = at[0], at[1]
        mask = ring_mask(at[2] - ax, at[3] - ay, [(a0 - ax, b0 - ay, a1 - ax, b1 - ay)
                                                  for a0, b0, a1, b1 in shape], gap, r, lw)
        self._mask, self._at = ring_picture(mask, ImageColor.getrgb(self.color)), at
        if self._view is not None:                  # (in the bitmap itself)
            for b in self._bands:
                self._view.paste((0, 0, 0, 0), b)
            self._bands = ring_bands(shape, gap, r, lw, w, h)
            for b in self._bands:
                self._view.paste(self._mask.crop((b[0] - ax, b[1] - ay, b[2] - ax, b[3] - ay)), b[:2])
        else:
            whole = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            whole.paste(self._mask, at[:2])
            self._bmp.write(whole.tobytes())
        self.layered = self._bmp.show(self.top, self._a, pos)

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
        geo = f"{w}x{h}+{x0}+{y0}"
        moved = geo != getattr(self, "_geo", None)
        if now and moved:
            self.top.geometry(geo)          # (withdrawn: Tk's own idea of it, before it maps)
        if shape != self._size:             # the line follows the outline of the boxes, not their bounding box
            self._size = shape              # (ring_mask). A new size of window comes with its picture, in one
            bmp = self._bmp                 # step: never the old picture in the new box
            sized = now or bmp is None or (w, h) != (bmp.w, bmp.h)
            self._paint(shape, w, h, (x0, y0) if sized else None)
        if moved:
            self._geo = geo
            if not now:                     # (the frame's batch: with the notes; after a new size it is
                anim.clock_of(self.top).move(self.top, x0, y0, w, h)     # where the picture put it already)

    def hide(self):
        if self.top is not None:
            stop_animation(self.top, "show")
            self.top.withdraw()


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
        top = target.winfo_toplevel()
        near = top.bind("<Motion>", self._near, add="+")
        target.configure(yscrollcommand=self._set)
        cv = self.cv
        cv.bind("<Destroy>", lambda e: self._unbind_near(top, near), add="+")   # (v1.2.32: Settings is
                                    # built again after it is freed; each left one more handler on the note)
        cv.bind("<Configure>", lambda e: self._draw())
        cv.bind("<Enter>", lambda e: self._set_hover(True))
        cv.bind("<Leave>", lambda e: self._set_hover(False))
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._motion)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<MouseWheel>", self._wheel)

    @staticmethod
    def _unbind_near(top, funcid):
        try:
            top.unbind("<Motion>", funcid)      # (only this one: the note's own handlers stay)
        except tk.TclError:
            pass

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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
