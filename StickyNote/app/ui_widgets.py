"""Small widgets: tooltips, buttons, steppers, sliders, switches, number boxes, font picker (split
from ui_common.py, v1.2.23)."""
from __future__ import annotations

from ui_motion import *  # noqa: F401,F403  (the parts before this one)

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


class IconButton(tk.Canvas):
    """A flat icon button that darkens on hover."""

    def __init__(self, master, app, glyph, command, tip, box=ICON_BOX, width=24, height=30, prepare=None):
        super().__init__(master, width=app.px(width), height=app.px(height), bd=0, highlightthickness=0)
        self.app, self.glyph, self.box = app, glyph, box
        self._command = command
        self.prepare = prepare          # run at the press, once it shows pressed (a page made by the release)
        self._pressed = False           # held down on it (v1.2.27: it showed nothing until the release)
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
        self.enabled = True             # off (set_enabled): dimmed, and nothing it does (v1.2.37: minimize on
        self.configure(takefocus=1)     # Settings, the user)
        self.bind("<Enter>", lambda e: self._hover_to(True), add="+")
        self.bind("<Leave>", lambda e: self._hover_to(False), add="+")
        self.bind("<ButtonPress-1>", self._press_down, add="+")
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus_to(True), add="+")
        self.bind("<FocusOut>", lambda e: self._focus_to(False), add="+")
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: (self._command() if self.enabled else None, "break")[1])

    def set_enabled(self, on):
        """On, or off: its icon dimmed (_ink), no hover or press shade, a click or a key does nothing,
        and Tab passes it by."""
        on = bool(on)
        if on == self.enabled:
            return
        self.enabled = on
        self._pressed = False
        self.configure(takefocus=1 if on else 0, bg=self._shade())
        self._draw()

    def _ink(self):
        """The icon's colour now: its own, or dimmed toward its ground when it is off."""
        return self._fg if self.enabled else _mix(self, self._fg, self._bg, DISABLED_MIX)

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
        self.configure(bg=self._shade())
        if self.active:                     # the chip a step stronger, so it shows on the hover too
            self._draw()

    def _shade(self):
        """Its ground now: pressed (held and under the pointer), hovered, or at rest (always, when off)."""
        if not self.enabled:
            return self._rest()
        if self._pressed and self._hovered:     # (a step past its hover, toward its ink: from the hover set
            return _mix(self, self._hover, self._fg, PRESS_MIX)     # now, a red bin button's too)
        return self._hover if self._hovered else self._rest()

    def _press_down(self, event):
        """Pressed: it shows so at once (painted now, before anything the press starts), then
        ``prepare`` runs; the release (on it) runs the command as before. Off: nothing."""
        if not self.enabled:
            return
        self._pressed = self._hovered = True
        self.configure(bg=self._shade())
        try:
            self.update_idletasks()
            winapi.paint_now(self)
        except tk.TclError:
            return
        if self.prepare is not None:
            self.prepare()

    def set_active(self, on):
        if bool(on) != self.active:
            self.active = bool(on)
            self._draw()

    def _release(self, event):
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self._pressed = False
        self._hovered = inside
        self.configure(bg=self._shade())
        if inside and self.enabled:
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
            self.photo = self.app.icons.photo(self.glyph, self._ink(), box)
            self.create_image(self._x0, self._y0, anchor="nw", image=self.photo)
            self._draw_badge()
            self._focus_ring()
            return
        size = max(6, round(self.box * 0.72))           # no icon font file: plain text glyphs
        self.create_text(w / 2, h / 2, text=self.glyph, font=(self.app.icon_font, size), fill=self._ink())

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


CHIP_GLOW_IN, CHIP_GLOW_OUT = 220, 320   # ms: a choice chip glowing under the mouse, and back (2026-12-07,
                                        # the user: "a bit slowed glow")
CHIP_PICK_MS = 260                      # ms: a new choice's chip fading in, the old one's out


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
        self.glows = False                      # (a choice chip: its colours fade, fade_to)
        self._hovering, self._goal = False, None
        if kw:
            self.configure(**kw)
        super().configure(takefocus=1)
        self.bind("<Enter>", lambda e: self._hover_to(True))
        self.bind("<Leave>", lambda e: self._hover_to(False))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus_to(True), add="+")
        self.bind("<FocusOut>", lambda e: self._focus_to(False), add="+")
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: (self._command(), "break")[1])

    def _focus_to(self, on):
        if on != self._focused:
            self._focused = on
            self._paint()

    def _hover_to(self, on):
        self._hovering = on
        fill = self._hover if on else self._bg
        if self.glows:
            self.fade_to(fill, ms=CHIP_GLOW_IN if on else CHIP_GLOW_OUT)
        else:
            self.configure(bg=fill)

    def fade_to(self, fill, edge=None, ms=CHIP_PICK_MS):
        """The chip's colour (and its edge ring's) over ``ms`` to ``fill`` (``edge``), from where they
        are now, turning if a fade runs. Hidden, never painted, or Animations off: at once. Asked again
        for where it is going already: nothing (a sync does not start it over)."""
        edge = edge if edge is not None else (self._goal[1] if self._goal else self._edge)
        goal = (str(fill), str(edge) if edge else None)
        if goal == self._goal:
            return
        self._goal = goal
        clock = anim.clock_of(self)
        if self._fill is None or not self.winfo_viewable():
            clock.stop(self, "chip")
            self._chip_colors(fill, edge)
            return
        rgb = lambda col: tuple(v * 255 for v in _rgb(self, col))
        now = (self._fill, self._edge or self._fill)
        clock.tween(self, "chip", rgb(fill) + rgb(edge or fill), ms, kind="fade",
                    read=lambda: rgb(now[0]) + rgb(now[1]),
                    write=lambda v: self._chip_colors("#%02X%02X%02X" % tuple(round(x) for x in v[:3]),
                                                      "#%02X%02X%02X" % tuple(round(x) for x in v[3:])))

    def _chip_colors(self, fill, edge):
        self._fill = fill
        if edge is not None:
            self._edge = edge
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
            self._fill, self._goal = fill, None
            if self.glows:
                anim.clock_of(self).stop(self, "chip")      # (set outright: a fade must not paint over it)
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


SWITCH_MS = anim.BASE           # an on/off switch slides across in this long (2026-12-07, the user: "smoother")
SWITCH_STEPS = 24               # ... through this many pictures (cached: each made once per colours)


class Slider(tk.Canvas):
    """The transparency slider (2026-12-07, the user's pick C1): a thin track tinted like glass, the
    note's paper solid at the low end fading into a checkerboard at the high end, and a hollow white
    knob. Both are smooth pictures made once (cached); a drag only moves the knob's. Click anywhere on
    the track to jump there; drag to adjust."""

    def __init__(self, master, app, from_, to, command):
        super().__init__(master, height=app.px(20), bd=0, highlightthickness=0, cursor="hand2")
        self.app, self.lo, self.hi, self.command = app, from_, to, command
        self.value = from_
        self.colors, self.paper = None, None
        self.track_photo = self.knob_photo = self.track_item = self.knob_item = None
        self.track_look = self.knob_look = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._pointer)
        self.bind("<B1-Motion>", self._pointer)

    def _span(self):
        """Where the knob's centre goes, from the lowest value to the highest."""
        r = self.app.px(7)
        return r + 1, max(r + 2, self.winfo_width() - r - 1)

    def _knob_x(self):
        x0, x1 = self._span()
        return x0 + (self.value - self.lo) / (self.hi - self.lo) * (x1 - x0)

    def _pointer(self, event):
        x0, x1 = self._span()
        frac = min(1.0, max(0.0, (event.x - x0) / (x1 - x0)))
        self.set(round(self.lo + frac * (self.hi - self.lo)))
        self.command(self.value)

    def set(self, value):
        self.value = min(self.hi, max(self.lo, int(round(float(value)))))
        if self.knob_item is not None:
            self.coords(self.knob_item, round(self._knob_x()), int(self.cget("height")) // 2)

    def _draw(self):
        c = self.colors
        if c is None:
            return
        w, h = max(8, self.winfo_width()), int(self.cget("height"))
        x0, x1 = self._span()
        if luminance(self, c.bg) > 0.4:
            light, dark = _mix(self, c.bg, "#FFFFFF", 0.55), _mix(self, c.bg, c.muted, 0.42)
        else:                               # (a dark note: one a step up toward its ink, one down toward black)
            light, dark = _mix(self, c.bg, c.fg, 0.2), _mix(self, c.bg, "#000000", 0.35)
        self.track_look = (w, self.app.px(5), self.paper or c.bg, light, dark,
                           _mix(self, c.border, c.fg, 0.15), x0, x1)
        self.knob_look = (_mix(self, c.muted, c.fg, 0.2),)
        self.track_photo = glass_track_photo(self.app, *self.track_look)
        self.knob_photo = ring_knob_photo(self.app, *self.knob_look)
        self.delete("all")                  # items first: Tk 9 dislikes images freed under them
        self.track_item = self.create_image(0, h // 2, anchor="w", image=self.track_photo)
        self.knob_item = self.create_image(round(self._knob_x()), h // 2, anchor="center", image=self.knob_photo)

    def recolor(self, colors, paper=None):
        """``colors``: the slider's surroundings; ``paper``: the note's colour, its glass (else colors.bg)."""
        self.colors, self.paper = colors, paper
        self.configure(bg=colors.bg)
        self._draw()


class Switch(tk.Label):
    """An on/off switch (Settings C: auto layout; "Apply to all notes"). A click calls
    ``command(not on)``; ``set`` shows a state. A new state slides there (2026-12-07): the knob goes
    across over SWITCH_MS, the track's and knob's colours going over with it; set again mid-way it
    turns back from where it is. ``u``: where the knob is now, 0 (off) to 1 (on). Hidden, or with
    Animations off, it is there at once."""

    def __init__(self, master, app, command, w=28, h=16):
        super().__init__(master, bd=0, cursor="hand2")
        self.app, self.command, self.on, self.u = app, command, False, 0.0
        self.size = (w, h)
        self.looks: dict = {}               # on -> (ink, pale) as last given for that state
        self._painted = False
        self.shown = None
        self.bind("<ButtonRelease-1>", lambda e: self.command(not self.on))

    def set(self, on, ink, pale, bg):
        """On: an ``ink`` track with a ``pale`` knob. Off: a ``pale`` track ringed in ``ink`` with an
        ``ink`` knob (an off switch never reads as on: Windows' own look)."""
        on = bool(on)
        self.looks[on] = (ink, pale)
        self.configure(bg=bg)
        clock, to = anim.clock_of(self), 1.0 if on else 0.0
        changed, self.on = on != self.on, on
        if changed and self._painted and self.winfo_viewable():
            clock.tween(self, "knob", to, SWITCH_MS, read=lambda: self.u, write=self._show)
        elif changed or not clock.active(self, "knob"):
            clock.stop(self, "knob")
            self._show(to)                  # (sliding to this state already: its next frame takes the colours)

    def _between(self, a, b, t):
        return a if t <= 0 else b if t >= 1 else _mix(self, a, b, t)

    def _show(self, u):
        self.u = u = min(1.0, max(0.0, float(u)))
        q = round(u * SWITCH_STEPS) / SWITCH_STEPS
        off = self.looks.get(False) or self.looks.get(True)
        on = self.looks.get(True) or off
        if off is None:
            return
        (off_ink, off_pale), (on_ink, on_pale) = off, on
        track = self._between(off_pale, on_ink, q)
        # the knob: never the track's tone half way (both fading at once, it melted into it). The darker
        # one deepens toward the on ink twice as fast as the track; the knob is whichever stands out more
        dark = self._between(off_ink, on_ink, min(1.0, 2 * q))
        if q <= 0 or q >= 1:                # (at rest: that state's own knob, as set() says)
            knob = off_ink if q <= 0 else on_pale
        else:
            knob = dark if contrast(self, track, dark) >= contrast(self, track, on_pale) else on_pale
        self.shown = (track, knob, self._between(off_ink, on_ink, q))       # (track, knob, ring) now
        photo = switch_photo(self.app, q, *self.shown[:2], *self.size, outline=self.shown[2])
        self.configure(image=photo)
        self._photo = photo                 # (its own hold: the shared cache may trim old switch pictures)
        self._painted = True


class ToggleRow(tk.Frame):
    """A Switch and its words (2026-12-07: "Apply to all notes", a check box before). A click on
    either calls ``command(not on)``; ``set`` shows a state."""

    def __init__(self, master, app, text, command):
        super().__init__(master, bd=0, cursor="hand2")
        self.app, self.command = app, command
        self.switch = Switch(self, app, command)
        self.switch.pack(side="left")
        self.words = tk.Label(self, text=text, bd=0, cursor="hand2", font=(UI_FONT, 9))
        self.words.pack(side="left", padx=(app.px(6), 0))
        for w in (self, self.words):
            w.bind("<ButtonRelease-1>", lambda e: self.command(not self.on))

    @property
    def on(self):
        return self.switch.on

    def set(self, on, ink, pale, bg, fg):
        self.configure(bg=bg)
        self.switch.set(on, ink, pale, bg)
        self.words.configure(bg=bg, fg=fg)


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


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
