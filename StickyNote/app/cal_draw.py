"""The calendar drawn: its head, its days and their memos (mini and big), hover, the look's
colours (split from ui_calendar.py, v1.2.24)."""
from __future__ import annotations

import calendar as _calendar
import colorsys
from datetime import date, timedelta
from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageTk
import holidays
import texts
import perf
from texts import tr
from ui_views import *  # noqa: F401,F403  (the parts before this one)


def _page_tag(month) -> str:
    """The canvas tag of one month's page while pages slide (_page_to)."""
    return "pg%d_%d" % month
import store as _store


def pill_image(w, h, fill, scale=16, text="", ink="#FFFFFF", font_file=None, size_px=0):
    """A filled pill (fully rounded ends), ``w`` x ``h`` px, as RGBA: drawn ``scale`` times bigger and
    box-averaged down, so each edge pixel's alpha is exactly the share of it the pill covers (256
    levels, no ringing); the colour is the fill's own everywhere (no dark fringe on any cell).
    ``text`` (with ``font_file`` at ``size_px``): drawn on it in ``ink`` with greyscale smoothing (no
    ClearType colour fringes), centred on its own ink, not on the line box."""
    r, g, b = ImageColor.getrgb(fill)[:3]
    big = Image.new("RGBA", (w * scale, h * scale), (r, g, b, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), radius=h * scale // 2,
                                          fill=(r, g, b, 255))
    pill = big.reduce(scale)
    if text and font_file and size_px:
        font = ImageFont.truetype(str(font_file), size_px)
        x0, y0, x1, y1 = font.getbbox(text)
        ImageDraw.Draw(pill).text(((w - (x1 - x0)) / 2 - x0, (h - (y1 - y0)) / 2 - y0), text, font=font, fill=ink)
    return pill


def circle_image(d, fill, scale=4):
    """A filled circle, ``d`` px across, as RGBA: drawn ``scale`` times bigger and shrunk with LANCZOS,
    so its edge is anti-aliased (partial alpha); the corners are transparent and sit on any cell."""
    r, g, b = ImageColor.getrgb(fill)[:3]
    big = Image.new("RGBA", (d * scale, d * scale), (r, g, b, 0))      # (the fill's own colour: no dark fringe)
    ImageDraw.Draw(big).ellipse((0, 0, d * scale - 1, d * scale - 1), fill=(r, g, b, 255))
    return big.resize((d, d), Image.LANCZOS)


WARM_HUES = (40 / 360, 75 / 360)   # yellows: deep, they turn olive ...
WARM_DEEP_HUE = 36 / 360            # ... so they lean amber instead ("warm deep", picked 2026-11-28)


def deep_color(widget, c) -> str:
    """The theme colour ``c`` (Colors), deep and readable on it: today's pill and the day count.
    A yellow leans amber; other hues keep their own."""
    r, g, b = _rgb(widget, c.bg)
    h, _l, s = colorsys.rgb_to_hls(r, g, b)
    grey = s < 0.08 or max(r, g, b) - min(r, g, b) < 0.04
    s = 0.0 if grey else max(s, 0.55)
    if not grey and WARM_HUES[0] <= h <= WARM_HUES[1]:
        h = WARM_DEEP_HUE
    deep = "#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, 0.75 if c.dark else 0.33, s))
    return readable(widget, deep, c.bg, TEXT_CONTRAST)


class CalendarDrawMixin:
    def _head_h(self):
        """As tall as the note's date row: docked side by side, the two rows line up."""
        return self.app.px(DATE_ROW_H) - 2 * self.edge

    def _draw_head(self, animated=True):
        """The month's number, big, and the year beside it on its baseline (as the note's date
        row: its day, then the month and weekday); the this-month icon fades in while another
        month shows, and out on this one (anim.FAST)."""
        cv, c, px = self.head_cv, self.colors, self.app.px
        y, m = self.month
        num, year = texts.month_head(y, m)
        h = self._head_h()
        cv.delete("all")
        nf, yf = self._num_font, self._year_font
        x = px(6)
        base = round(h / 2 + 0.36 * px(CAL_NUM_PX))         # the digits' ink centred in the row
        cv.create_text(x, base - nf.metrics("ascent"), anchor="nw", text=num, font=nf, fill=c.fg,
                       tags=("text", "monthnum"))
        x += nf.measure(num) + px(6)
        cv.create_text(x, base - yf.metrics("ascent"), anchor="nw", text=year, font=yf, fill=c.muted_text, tags=("text",))
        today = date.today()
        away = self.month != (today.year, today.month)
        b = self.btn_today
        b.tooltip.text = tr("tip_today_month") if away else ""
        b._hover = c.hover if away else c.bg
        target = c.muted if away else c.bg
        if b.ink_color.upper() == target.upper():
            return
        if not animated or not self.top.winfo_ismapped():
            stop_animation(b, "ink")
            b.set_ink(target)
            return
        # through a fixed ramp of HEAD_INK_STEPS colours (page to muted): each colour is a cached
        # picture, so in-between colours must repeat, not be new every time (Q5)
        n = HEAD_INK_STEPS
        ramp = [_mix(self.top, c.bg, c.muted, i / n) for i in range(n + 1)]
        start = min(range(n + 1), key=lambda i: contrast(self.top, ramp[i], b.ink_color))
        end = n if away else 0
        animate(b, "ink", anim.FAST, lambda k: b.set_ink(ramp[round(start + (end - start) * k)]),
                lambda: b.set_ink(target), kind="fade")

    def head_texts(self) -> list[str]:
        """What the head says, left to right (tests)."""
        return [self.head_cv.itemcget(i, "text") for i in self.head_cv.find_withtag("text")]

    def this_month(self):
        self.hide_peek()
        self.holiday_card.hide()
        today = date.today()
        self._page_to((today.year, today.month))

    def _page_to(self, month):
        """Show ``month``: the shown one slides out the way the arrow points and the new one slides
        in beside it (option 1, "밀어내기", MONTH_SLIDE_MS); the weekday row stays. A click while a
        page slides draws the next month beside the one coming in and the slide turns toward it
        from where it is (one tween), never jumping. The same month, at rest: just a redraw."""
        g = self.grid
        old = self.month
        paging = getattr(self, "_paging", False)
        self.month = month
        if not g.winfo_ismapped() or (month == old and not paging):
            anim.clock_of(g).stop(g, "canvas:paging")
            self._end_paging()
            self.draw()
            return
        width = max(g.winfo_width(), self.cell_w * 7)
        if not paging:                              # the month shown now becomes the first page
            self._pages, self._page_shift = {old: 0}, 0
            g.addtag_all(_page_tag(old))
            g.addtag_all("paging")
        pages = self._pages
        if month in pages:                          # back to a page already there: drawn again in place
            base = pages.pop(month)
            g.delete(_page_tag(month))
        else:
            base = pages.get(old, 0) + (1 if month > old else -1) * width
            for mo, b in list(pages.items()):       # (a page already at that place goes)
                if b == base:
                    g.delete(_page_tag(mo))
                    del pages[mo]
        g.delete("paging&&wk")                      # (the weekday row is drawn again, and does not move)
        self.draw(keep="paging")
        g.addtag_all("fresh")
        g.dtag("paging", "fresh")
        g.dtag("wk", "fresh")
        g.addtag_withtag(_page_tag(month), "fresh")
        g.addtag_withtag("paging", "fresh")
        g.move("fresh", base + self._page_shift, 0)
        g.dtag("fresh")
        pages[month] = base
        self._paging = True

        def write(v):
            to = round(v)
            if to != self._page_shift:
                g.move("paging", to - self._page_shift, 0)
                self._page_shift = to

        def done():
            try:
                for mo in list(self._pages):
                    if mo != self.month:
                        g.delete(_page_tag(mo))
                g.dtag("paging")
                g.dtag(_page_tag(self.month))
            except tk.TclError:             # (the calendar closed in its last frames: v1.2.26)
                pass
            self._end_paging()
        anim.clock_of(g).tween(g, "canvas:paging", -base, MONTH_SLIDE_MS,
                               read=lambda: float(self._page_shift), write=write, done=done)

    def _end_paging(self):
        self._paging = False
        self._pages, self._page_shift = {}, 0

    # -- days
    def marked_days(self):
        prefix = "%04d-%02d" % self.month
        return {iso for iso in self._memos_by_day() if iso.startswith(prefix)}

    def _drawn_now(self) -> bool:
        """The grid shows the month it was last drawn for (not paging): a part of it can change alone."""
        return getattr(self, "_drawn", None) == self.month and not getattr(self, "_paging", False)

    def _show_selected(self, old, new):
        """The picked day ``new`` (and ``old``, no longer picked) repainted as a full draw would."""
        g = self.grid
        if self.expanded:
            for iso in (old, new):
                if iso and g.find_withtag(f"cell{iso}"):
                    d = date.fromisoformat(iso)
                    g.itemconfigure(f"cell{iso}", fill=self._big_fill(d, d == self._hover))
            return
        g.delete("selected")
        spot = self._spots.get(new) if new else None
        if spot is not None:
            cx, cy, tw, th = spot
            g.create_image(cx, cy, image=self._tile(self.colors.select, tw, th), tags=("selected",))
            g.tag_lower("selected")
        hover, self._hover = self._hover, None      # (its tile is not drawn under the picked day)
        self._set_hover(hover, fade=False)

    def _show_picked(self, old, new):
        """The memo titles of ``old`` and ``new`` repainted for who is picked now (big view)."""
        g, fonts = self.grid, getattr(self, "_chip_fonts", None)
        if not self.expanded or fonts is None:
            return
        font, bold, band_font, band_bold = fonts
        for note in (old, new):
            if note is None:
                continue
            on = note is self._picked
            nc = Colors.of(self.top, note.color)
            for i in g.find_withtag(f"chip{note.id}"):
                if g.type(i) == "rectangle":
                    g.itemconfigure(i, fill=shade(self.top, nc.bg, 1) if on else nc.bg,
                                    outline=shade(self.top, note.color, 3 if on else 2))
                elif "period" in g.gettags(i):
                    g.itemconfigure(i, font=band_bold if on else band_font)
                else:
                    g.itemconfigure(i, font=bold if on else font)

    def _accent(self):
        """Selection lines in the calendar: the main theme color, a soft step stronger than the
        calendar itself (not the vivid outline color), and never fainter than MARK_CONTRAST. On a
        pale page (a strong theme color) the theme color itself."""
        c = self.colors
        line = c.color if c.tinted else _mix(self.top, accent_color(self.top, c.bg, c.bg), c.bg, 0.4)
        return readable(self.top, line, c.bg, MARK_CONTRAST)

    def _deep(self):
        """The theme color, deep: today's pill and the day count (text: TEXT_CONTRAST)."""
        return deep_color(self.top, self.colors)

    def _mark(self, color):
        """A memo's mark on the calendar (bars under a day, period lines): its color, deep,
        and at least MARK_CONTRAST against the calendar."""
        return readable(self.top, shade(self.top, color, 3), self.colors.bg, MARK_CONTRAST)

    def _ring(self, x0, y0, x1, y1, tag, r=None):
        """A thin rounded selection line in the theme color (the shape of the moving-group line)."""
        px = self.app.px
        r = px(6) if r is None else r
        return self.grid.create_polygon(_round_rect(x0, y0, x1, y1, r), smooth=True, fill="",
                                        outline=self._accent(), width=max(1, px(1)), tags=(tag,))

    def _set_hover(self, d, fade=True):
        """Only the two days change (the old one and the new one), not the whole month: a
        month of many memos took ~20 ms to redraw at every day the mouse crossed. The day under
        the mouse fades in (CAL_HOVER_IN_MS) and the one left fades out (CAL_HOVER_OUT_MS), through
        a fixed ramp of CAL_HOVER_STEPS colours (picked option B, 2026-11-27). ``fade`` False: at once."""
        if d == self._hover or getattr(self, "_paging", False):
            return
        old, self._hover = self._hover, d
        g, c = self.grid, self.colors
        clock = anim.clock_of(g)
        n = CAL_HOVER_STEPS
        if self.expanded:
            keys = self.__dict__.setdefault("_hover_keys", set())
            for day in (old, d):
                tag = f"cell{day.isoformat()}" if day is not None else None
                if tag is None or not g.find_withtag(tag):
                    continue
                on, key = day == d, f"hover:{day.isoformat()}"
                end = self._big_fill(day, on)
                if not fade:
                    clock.stop(g, key)
                    g.itemconfigure(tag, fill=end)
                    continue
                ramp = [_mix(self.top, g.itemcget(tag, "fill"), end, i / n) for i in range(1, n + 1)]

                def step(k, tag=tag, ramp=ramp):
                    i = round(k * n)
                    if i:
                        g.itemconfigure(tag, fill=ramp[i - 1])
                keys.add(key)
                animate(g, key, CAL_HOVER_IN_MS if on else CAL_HOVER_OUT_MS, step,
                        lambda tag=tag, end=end, key=key: (keys.discard(key), g.itemconfigure(tag, fill=end)),
                        ease=anim.ease_out if on else anim.ease_in, kind="fade")
            return
        ramp, shown = self._hover_ramp(), getattr(self, "_hover_shown", None)
        keys = self.__dict__.setdefault("_hover_keys", set())
        if shown is not None and g.find_withtag("hover"):
            clock.stop(g, "hover_in")
            if fade and shown[2] > 0:               # the day left fades out from where it got (each its
                self._hover_n = getattr(self, "_hover_n", 0) + 1        # own: a quick sweep fades them all)
                tag = f"hover_out{self._hover_n}"
                g.itemconfigure("hover", tags=("hover_out", tag))
                tw, th, i0 = shown
                keys.add(tag)

                def out(k, tw=tw, th=th, i0=i0, tag=tag):
                    i = round(i0 * (1 - k))
                    if i:
                        g.itemconfigure(tag, image=self._tile(ramp[i - 1], tw, th))
                    else:
                        g.delete(tag)
                animate(g, tag, CAL_HOVER_OUT_MS, out, lambda tag=tag: (g.delete(tag), keys.discard(tag)),
                        ease=anim.ease_in, kind="fade")
        g.delete("hover")
        self._hover_shown = None
        spot = self._spots.get(d.isoformat()) if d is not None else None
        if spot is not None and d != date.today() and d.isoformat() != self.selected:
            cx, cy, tw, th = spot
            g.create_image(cx, cy, image=self._tile(ramp[0 if fade else n - 1], tw, th), tags=("hover",))
            g.tag_lower("hover", f"d{d.isoformat()}")
            self._hover_shown = (tw, th, 1 if fade else n)
            if fade:
                def step_in(k, tw=tw, th=th):
                    i = max(1, round(k * n))
                    if self._hover_shown is not None and i != self._hover_shown[2]:
                        self._hover_shown = (tw, th, i)
                        g.itemconfigure("hover", image=self._tile(ramp[i - 1], tw, th))
                animate(g, "hover_in", CAL_HOVER_IN_MS, step_in, ease=anim.ease_out, kind="fade")

    def _hover_ramp(self):
        """The mini view's hover colours, from the grid's own to the full hover colour."""
        n, c = CAL_HOVER_STEPS, self.colors
        return [_mix(self.top, self.grid.cget("bg"), c.hover, i / n) for i in range(1, n + 1)]

    def _stop_hover_fades(self):
        """A full draw: any hover fading in or out ends (the draw shows the day under the mouse as is)."""
        g, clock = self.grid, anim.clock_of(self.grid)
        for key in ("hover_in", "hover_out", *self.__dict__.get("_hover_keys", ())):
            clock.stop(g, key)
        self.__dict__.get("_hover_keys", set()).clear()
        g.delete("hover_out")
        self._hover_shown = None

    # -- drawing
    @perf.timed("calendar_draw")
    def draw(self, keep=None):
        """Draw the month. ``keep``: a tag whose items stay (a page sliding out: _page_to)."""
        c, g, px = self.colors, self.grid, self.app.px
        y, m = self.month
        self._drawn = self.month
        self._draw_head()
        self._stop_hover_fades()
        g.delete(f"!{keep}" if keep else "all")
        if self.fit_size:                   # filling a given size: the cells for six weeks (C2)
            self._fit_cells(6)
        cw, ch, hh = self.cell_w, self.cell_h, self.head_h
        for i, letter in enumerate(texts.week_letters()):
            color = c.sunday if i == 0 else c.saturday if i == 6 else c.muted
            g.create_text(i * cw + cw / 2, hh / 2, text=letter, fill=color, font=(UI_BOLD, 8, "bold"), tags=("wk",))
        today = date.today()
        red = {d for d in holidays.in_year(y)} | {d for d in holidays.in_year(y - 1 if m == 1 else y + 1)}
        self._cells, self._chips, self._spots = [], [], {}
        weeks = _calendar.Calendar(firstweekday=6).monthdatescalendar(y, m)
        while len(weeks) < 6:               # always six week rows: paging months never changes its size (#17A)
            last = weeks[-1][-1]
            weeks.append([last + timedelta(days=i) for i in range(1, 8)])
        self._rows = 6
        g.configure(width=cw * 7)
        if self.expanded:                   # (item 13: a last row all of next month gives its room to the
            while len(weeks) > 4 and all(d.month != m for d in weeks[-1]):     # others: the window keeps its size)
                weeks = weeks[:-1]
            self._draw_big(weeks, today, red)
            return
        by_day = self._memos_by_day(periods=False)
        k = min(cw / px(SMALL_CELL[0]), ch / px(SMALL_CELL[1]))       # a resized small view: all of it bigger
        ky = ch / px(SMALL_CELL[1])
        tw, th = round(px(26) * k), round(px(22) * k)
        size = max(9, round(9 * k))
        period_rows = self._period_rows(weeks)
        for row, week in enumerate(weeks):
            for col, d in enumerate(week):
                x0, y0 = col * cw, hh + row * ch
                cx, cy = x0 + cw // 2, y0 + round(px(13) * ky)
                self._cells.append((x0, y0, x0 + cw, y0 + ch, d))
                in_month = d.month == m
                iso = d.isoformat()
                self._spots[iso] = (cx, cy, tw, th)         # where the hover tile goes (_set_hover)
                if iso == self.selected:
                    g.create_image(cx, cy, image=self._tile(c.select, tw, th), tags=("selected",))
                elif d == self._hover:
                    g.create_image(cx, cy, image=self._tile(c.hover, tw, th), tags=("hover",))
                    self._hover_shown = (tw, th, CAL_HOVER_STEPS)
                if d == today:                      # today: a circle in the theme's opposite colour, a bold number
                    fg = self._today_circle(cx, cy, (UI_BOLD, size, "bold"), k, str(d.day))
                elif not in_month:
                    fg = c.border
                elif col == 0 or d in red:
                    fg = c.sunday
                else:
                    fg = c.saturday if col == 6 else c.fg
                g.create_text(cx, cy, text=str(d.day), fill=fg, tags=(f"d{iso}",), font=ui_font(size, d == today),
                              state="hidden" if d == today and self._today_baked else "normal")
                notes = by_day.get(iso, [])[-3:] if in_month else []
                if notes:                           # a dot under the number per memo (up to 3), in its color
                    dot, step, by = max(4, round(px(5) * k)), round(px(7) * k), y0 + round(px(27) * ky)
                    x = cx - step * (len(notes) - 1) // 2
                    for note in reversed(notes):
                        g.create_image(x, by, image=self._dot(self._mark(note.color), dot), tags=("mark",))
                        x += step
            # period memos: a thin line across their days, between the numbers and the dots
            y0 = hh + row * ch
            for note, c0, c1, starts, ends, lane in period_rows[row]:
                if lane > 1:                        # two lines at most in the small view
                    continue
                by = y0 + round(px(22) * ky) + lane * px(3)
                xa = c0 * cw + (px(5) if starts else 0)
                xb = (c1 + 1) * cw - (px(5) if ends else 0)
                lh = max(2, px(2))                  # (item 16: a smooth picture, round where it starts / ends)
                g.create_image(xa, by - lh // 2, anchor="nw", tags=("period",),
                               image=bar_photo(self.app, max(1, xb - xa), lh, self._mark(note.color), starts, ends))
        g.configure(height=hh + ch * len(weeks))

    def _memos_by_day(self, periods=True):
        """Day -> its memos: the period memos covering it first (``periods``), then that day's own.
        Kept while nothing changed (any memo edit, a note window coming or going): it was made again at
        every frame of a grip drag and every hovered day (v1.2.7 review). Not to be changed by callers."""
        app = self.app
        key = (_store.edits, len(app.notes), app._space_epoch, periods)
        kept = self.__dict__.setdefault("_by_day", {})
        if kept.get(periods, (None,))[0] == key:
            return kept[periods][1]
        by_day = self._make_memos_by_day(periods)
        kept[periods] = (key, by_day)
        return by_day

    def _make_memos_by_day(self, periods):
        by_day: dict = {}
        if periods:
            for n in self._periods():
                d, end = date.fromisoformat(n.date), date.fromisoformat(n.end_date)
                for _ in range(min((end - d).days + 1, 800)):
                    by_day.setdefault(d.isoformat(), []).append(n)
                    d += timedelta(days=1)
        for n in sorted(self.app.notes.values(), key=lambda n: n.modified):
            if not n.is_empty and not n.deleted and n.date and not n.end_date:
                by_day.setdefault(n.date, []).append(n)
        return by_day

    def _periods(self):
        """Period memos; a new one shows (empty) while it is open, before anything is typed."""
        app = self.app
        return sorted((n for n in app.notes.values() if n.end_date and not n.deleted
                       and (not n.is_empty or app.window_for(n.id) is not None)),
                      key=lambda n: (n.date, n.created))

    def _period_rows(self, weeks):
        """Per week row: [(note, first col, last col, starts here, ends here, lane)]. A memo
        keeps one lane (height) through the month so its band lines up across the days."""
        first, last = weeks[0][0].isoformat(), weeks[-1][-1].isoformat()
        lanes, ends = {}, []
        shown = [n for n in self._periods() if not (n.end_date < first or n.date > last)]
        for n in shown:
            for i, e in enumerate(ends):
                if e < n.date:
                    ends[i], lanes[n.id] = n.end_date, i
                    break
            else:
                lanes[n.id] = len(ends)
                ends.append(n.end_date)
        rows = []
        for week in weeks:
            a, b = week[0].isoformat(), week[-1].isoformat()
            segs = []
            for n in shown:
                if n.end_date < a or n.date > b:
                    continue
                c0 = next(i for i, d in enumerate(week) if d.isoformat() >= n.date)
                c1 = max(i for i, d in enumerate(week) if d.isoformat() <= n.end_date)
                segs.append((n, c0, c1, n.date >= a, n.end_date <= b, lanes[n.id]))
            rows.append(segs)
        return rows

    def today_circle_color(self):
        """Today's pill: the theme colour's deep shade (A, "테마 진녹 알약"); white or near-black number on it."""
        return self._deep()

    def _big_fill(self, day, hovered):
        """A big-view day's fill: the picked day a dark tint of the theme (no outline), else the hover
        tint under the mouse, else today's faint wash of the pill's colour (option 3), else the page."""
        c = self.colors
        if day is not None and day.isoformat() == self.selected:
            return _mix(self.top, c.bg, self._deep(), 0.2)
        if hovered:
            return c.hover
        return _mix(self.top, c.bg, self._deep(), 0.09) if day == date.today() else c.bg

    def _dot(self, color, d):
        """A small anti-aliased dot ``d`` px across: a memo's mark under a day in the mini view."""
        key = ("dot", color, d)
        if key not in self._tiles:
            self._tiles[key] = ImageTk.PhotoImage(circle_image(d, color, scale=16), master=self.grid)
        return self._tiles[key]

    def _big_slot(self):
        """The big view's number slot (today's pill size) and where a day's memos start under it:
        (slot w, slot h, top) with 4 px around the slot (option 1, "슬롯 정렬")."""
        px = self.app.px
        w, h = self._today_size((UI_BOLD, 9, "bold"))
        return w, h, px(4) + h + px(4)

    def _today_size(self, font, k=1.0):
        """(w, h) of today's pill: as wide for 1 as for 28, a little taller than the number."""
        px = self.app.px
        h = round(px(16) * k)
        w = max(round(px(26) * k), font_of(self.top, font).measure("88") + px(10))
        return w + w % 2, h + h % 2

    def _today_circle(self, cx, cy, font, k=1.0, text=""):
        """Draw today's smooth pill (an image tagged "todaycircle") centred on (cx, cy); returns the
        number's colour: the white or near-black that reads on it. With the bundled Bold face the
        number ``text`` is drawn into the pill itself (self._today_baked: its Tk text stays hidden,
        kept for its place and colour); otherwise Tk draws it on top."""
        fill = self.today_circle_color()
        ink = ink_for(self.top, fill)
        w, h = self._today_size(font, k)
        face = FONT_DIR / "Pretendard-Bold.ttf"
        baked = bool(text) and font[0] == texts.UI_BOLD_NAME and face.is_file()
        size_px = round(self.top.winfo_fpixels(f"{font[1]}p")) if baked else 0
        number = text if baked else ""
        key = (w, h, fill, number, ink, size_px)
        dots = self.__dict__.setdefault("_dots", {})        # (kept here: Tk's image is not collected)
        if key not in dots:
            try:
                img = pill_image(w, h, fill, text=number, ink=ink, font_file=face if baked else None, size_px=size_px)
            except Exception:                               # (the face can't be read: Tk draws the number)
                img, baked = pill_image(w, h, fill), False
            dots[key] = ImageTk.PhotoImage(img, master=self.grid)
        self.grid.create_image(cx, cy, image=dots[key], tags=("today", "todaycircle"))
        self._today_baked = baked
        return ink

    def _tile(self, color, w, h):
        """A smooth rounded tile (Tk's own shapes have jagged corners)."""
        key = (color, w, h)
        if key not in self._tiles:
            s, r = 4, self.app.px(5)
            img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
            ImageDraw.Draw(img).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r * s, fill=color)
            self._tiles[key] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS), master=self.grid)
        return self._tiles[key]

    def _draw_big(self, weeks, today, red):
        """The big month: a grid with each day's number, holiday name and memo titles. Fewer than six
        week rows (one all of next month dropped): each row as much taller, the grid as tall. A day
        with one memo whose title does not fit on a line, and room under it: the chip takes two."""
        c, g, px = self.colors, self.grid, self.app.px
        cw, hh = self.cell_w, self.head_h
        total = self.cell_h * 6
        rows_y = [hh + round(total * r / len(weeks)) for r in range(len(weeks) + 1)]
        m = self.month[1]
        by_day = self._memos_by_day(periods=False)
        font = (UI_FONT, 9)
        measure = font_of(self.top, font).measure
        band_font = (UI_FONT, 8)
        band_measure = font_of(self.top, band_font).measure
        chip_h, gap, band_h = px(MEMO_CHIP_H), px(2), px(PERIOD_BAND_H)
        period_rows = self._period_rows(weeks)
        bold_font, band_bold = (UI_BOLD, 9, "bold"), (UI_BOLD, 8, "bold")
        self._chip_fonts = (font, bold_font, band_font, band_bold)      # (_show_picked)
        sw, sh, head = self._big_slot()
        for row, week in enumerate(weeks):
            segs = period_rows[row]
            ch = rows_y[row + 1] - rows_y[row]
            for col, d in enumerate(week):
                x0, y0 = col * cw, rows_y[row]
                iso, in_month = d.isoformat(), d.month == m
                self._cells.append((x0, y0, x0 + cw, y0 + ch, d))
                is_today = d == today
                g.create_rectangle(x0, y0, x0 + cw, y0 + ch, fill=self._big_fill(d, d == self._hover),
                                   outline=c.line, tags=("cell", f"cell{iso}"))
                nx, ny = x0 + px(4) + sw // 2, y0 + px(4) + sh // 2     # every number: centred in the slot
                name_x = x0 + px(4) + sw + px(4)    # where a holiday name starts
                if is_today:                        # today: the pill fills the slot, a bold number on it
                    fg = self._today_circle(nx, ny, (UI_BOLD, 9, "bold"), 1.0, str(d.day))
                    g.create_text(nx, ny, text=str(d.day), anchor="center", fill=fg, tags=(f"d{iso}",),
                                  font=(UI_BOLD, 9, "bold"), state="hidden" if self._today_baked else "normal")
                else:
                    fg = c.border if not in_month else \
                        c.sunday if col == 0 or d in red else c.saturday if col == 6 else c.fg
                    g.create_text(nx, ny, text=str(d.day), anchor="center", fill=fg, tags=(f"d{iso}",),
                                  font=(UI_FONT, 9, "normal"))
                here = [s[5] for s in segs if s[1] <= col <= s[2]]  # under the bands across this day only
                top = y0 + head + ((max(here) + 1) * (band_h + gap) if here else 0)   # (item 13: not under
                                                                     # a band of another day of the week)
                notes = by_day.get(iso, []) if in_month else []
                room = max(0, (ch - (top - y0) - px(2)) // (chip_h + gap))
                more_w = 0
                if len(notes) > room:           # "+N" in the number row, so every chip slot keeps a title (Q2)
                    more = f"+{len(notes) - room}"
                    g.create_text(x0 + cw - px(4), ny, text=more, anchor="e", fill=c.muted_text, font=font,
                                  tags=("more", f"more{iso}"))
                    more_w = measure(more) + px(4)
                names = " · ".join(map(texts.holiday_name, holidays.on(d))) if in_month else ""
                if names:
                    g.create_text(name_x, ny, text=self._fit(names, x0 + cw - name_x - px(4) - more_w, measure),
                                  anchor="w", fill=c.sunday, font=font)
                two = (len(notes) == 1 and room >= 2 and measure(memo_title(notes[0])) > cw - px(14))
                for i, note in enumerate(notes):
                    if i >= room:
                        break
                    nc = Colors.of(self.top, note.color)
                    hgt = 2 * chip_h + gap if two else chip_h                   # (item 13: two lines)
                    box = (x0 + px(4), top, x0 + cw - px(4), top + hgt)        # its left edge under the slot's
                    on = note is self._picked           # clicked (Delete bins it): a shade deeper, bold
                    tags, state = ("chip", f"chip{note.id}"), self._chip_state(note)
                    g.create_rectangle(*box, fill=shade(self.top, nc.bg, 1) if on else nc.bg,
                                       outline=shade(self.top, note.color, 3 if on else 2), tags=tags, state=state)
                    if two:
                        first, rest = self._split_line(memo_title(note), cw - px(14), measure)
                        g.create_text(box[0] + px(4), top + chip_h / 2, anchor="w", fill=nc.fg,
                                      font=bold_font if on else font, tags=tags, state=state, text=first)
                        g.create_text(box[0] + px(4), top + chip_h + gap + chip_h / 2, anchor="w", fill=nc.fg,
                                      font=bold_font if on else font, tags=tags, state=state,
                                      text=self._fit(rest, cw - px(14), measure))
                    else:
                        g.create_text(box[0] + px(4), top + chip_h / 2, anchor="w", fill=nc.fg,
                                      font=bold_font if on else font, tags=tags, state=state,
                                      text=self._fit(memo_title(note), cw - px(14), measure))
                    self._chips.append((*box, note))
                    top += hgt + gap
            y0 = rows_y[row]
            for note, c0, c1, starts, ends, lane in segs:       # one band per week row it spans
                yb = y0 + head + lane * (band_h + gap)
                if yb + band_h > y0 + ch - px(2):
                    continue
                xa = c0 * cw + (px(4) if starts else 0)
                xb = (c1 + 1) * cw - (px(4) if ends else 0)
                nc = Colors.of(self.top, note.color)
                on = note is self._picked               # clicked (Delete bins it): a shade deeper, bold
                tags, state = ("chip", "period", f"chip{note.id}"), self._chip_state(note)
                g.create_rectangle(xa, yb, xb, yb + band_h, fill=shade(self.top, nc.bg, 1) if on else nc.bg,
                                   outline=shade(self.top, note.color, 3 if on else 2), tags=tags, state=state)
                g.create_text(xa + px(4), yb + band_h / 2, anchor="w", fill=nc.fg,
                              font=band_bold if on else band_font, tags=tags, state=state,
                              text=self._fit(memo_title(note), xb - xa - px(8), band_measure))
                self._chips.append((xa, yb, xb, yb + band_h, note))
        g.configure(height=rows_y[-1])

    @staticmethod
    def _split_line(text, width, measure):
        """(the first line of ``text`` that fits ``width``, the rest): at a space when there is one."""
        text = " ".join(str(text).split())
        cut = len(text)                     # the longest start that fits (at least 1), found by halves
        if cut > 1 and measure(text) > width:   # (was one character at a time, on every draw: v1.2.32)
            lo, hi = 1, cut - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if measure(text[:mid]) <= width:
                    lo = mid
                else:
                    hi = mid - 1
            cut = lo
        space = text.rfind(" ", 0, cut + 1)
        if 0 < space and cut < len(text):
            cut = space
        return text[:cut].rstrip(), text[cut:].lstrip()

    def _chip_state(self, note):
        """A dropped memo's title is hidden in its new day while its flying copy settles there."""
        return "hidden" if note.id == getattr(self, "_settling", None) else "normal"

    def _end_settle(self):
        """The flying copy has landed (or another drop takes over): the title shows in its day."""
        nid, self._settling = getattr(self, "_settling", None), None
        g = self.grid
        g.delete("settle")
        if nid is not None:
            g.itemconfigure(f"chip{nid}", state="normal")

    @staticmethod
    def _fit(text, width, measure):
        """``text`` cut short with "…" so it fits ``width`` pixels."""
        if measure(text) <= width:
            return text
        lo, hi = 0, len(text) - 1           # the longest start that fits with "…" after it, by halves
        while lo < hi:                      # (was one character at a time: v1.2.32)
            mid = (lo + hi + 1) // 2
            if measure(text[:mid] + "…") <= width:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + "…"


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
