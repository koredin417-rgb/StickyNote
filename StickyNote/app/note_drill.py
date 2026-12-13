"""A note's page change (drill in and out, the bigger window for Settings), part of NoteWindow
(split from ui_note.py, v1.2.22)."""
from __future__ import annotations

import tkinter as tk
import math

from PIL import Image, ImageChops, ImageDraw, ImageTk

import geom
import winapi
from shots import capture
from ui_picture import *  # noqa: F401,F403  (the parts before this one)

# --------------------------------------------------------------------------- a page change's frames
def fade_to(img, rgb, k):
    """``img`` faded ``k`` (0..1) of the way to the colour ``rgb``: one table, no picture of it (a blend
    with a page of the colour read twice as many pixels, v1.2.17)."""
    if k <= 0:
        return img
    if k >= 1:
        return Image.new("RGB", img.size, rgb)
    lut = []
    for c in rgb:
        lut.extend(round(v + (c - v) * k) for v in range(256))
    return img.point(lut)


def scaled_page(img, s, rgb):
    """``img`` scaled ``s`` about its middle, its own size, on the colour ``rgb`` (smaller): grown, only
    the part that shows is drawn (it was drawn whole and cut by pasting, v1.2.17)."""
    if abs(s - 1.0) < 1e-3:
        return img
    w, h = img.size
    sw, sh = max(1, round(w * s)), max(1, round(h * s))
    if s > 1:                               # (placed as the whole grown picture was: the same look)
        x, y = (sw - w) - (sw - w) // 2, (sh - h) - (sh - h) // 2
        kx, ky = w / sw, h / sh
        return img.resize((w, h), Image.BILINEAR, box=(x * kx, y * ky, (x + w) * kx, (y + h) * ky))
    out = Image.new("RGB", (w, h), rgb)
    out.paste(img.resize((sw, sh), Image.BILINEAR), ((w - sw) // 2, (h - sh) // 2))
    return out


class WholeFrame:
    """A page change's whole-note picture, kept for its drill: the page area pasted in a frame, its rail
    and top bar going from the old page's (``full``) to the new one's (``chrome``) in the parts that
    differ only (the title, a mark), the Undo bar (``holes``) as it showed. One picture for the drill:
    it copied and blended the whole note a frame, 5-7 MB at its peak (v1.2.17)."""

    def __init__(self, full, area, holes=()):
        self.full, self.area = full, area             # (area: the page area's box in it)
        self.pic = full.copy()
        self.holes = [(full.crop(b), b[:2]) for b in holes]
        self.chrome, self.parts, self.t = full, [], 0.0

    def _parts_of(self, chrome):
        """The boxes outside the page area where ``chrome`` differs from the old page's picture."""
        W, H = self.full.size
        a, b, a2, b2 = self.area
        out = []
        for band in ((0, 0, W, b), (0, b2, W, H), (0, b, a, b2), (a2, b, W, b2)):
            if band[2] <= band[0] or band[3] <= band[1]:
                continue
            box = ImageChops.difference(self.full.crop(band), chrome.crop(band)).getbbox()
            if box is not None:
                out.append((band[0] + box[0], band[1] + box[1], band[0] + box[2], band[1] + box[3]))
        return out

    def frame(self, img, t, chrome):
        if chrome is not None and chrome is not self.chrome and chrome.size == self.full.size:
            self.chrome, self.parts = chrome, self._parts_of(chrome)
        if self.chrome is not self.full and t != self.t:
            self.t = t
            for box in self.parts:
                part = Image.blend(self.full.crop(box), self.chrome.crop(box), t) if t < 1 else self.chrome.crop(box)
                self.pic.paste(part, box[:2])
        self.pic.paste(img, self.area[:2])
        for part, at in self.holes:
            self.pic.paste(part, at)
        return self.pic


class PageChangeMixin:
    # ---- moving between pages: the new one slides in 12 px and fades (picked option D) -------
    def _page_area_picture(self):
        """The page area as it shows now, (image, box in the window), when a page change may be
        animated: built, showing, not folded or frozen or rolling, Animations not Off. Else None."""
        clock = self.app.clock
        try:
            if (not getattr(self, "_built", False) or clock.mode == "off" or self.pad.collapsed
                    or self._cover is not None or getattr(self, "_rolling_cover", None) is not None
                    or self.app.moving or self.app.motion.drives(self.pad.id)     # (gliding: it would stay
                                                                                  # behind, v1.2.7 review)
                    or not self.win.winfo_ismapped() or self.win.state() != "normal"):
                return None
            v = self.views
            x, y = v.winfo_rootx() - self.win.winfo_rootx(), v.winfo_rooty() - self.win.winfo_rooty()
            box = (x, y, x + v.winfo_width(), y + v.winfo_height())
        except tk.TclError:
            return None
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return None
        run = getattr(self, "_page_cover", None)
        if getattr(run, "_last", None) is not None and getattr(run, "_box", None) == box:
            self._full_shot = run._last_full    # (a drill running: its frame showing now, where the next
            return run._last.copy(), box        # one starts; the note under it is already the new page)
        shot = (self.app.shots.peek(self) if self.view == "home" else None) or self.app.shots.fresh(self, keep=False, drawn=True)
        if shot is None:                    # (the memo's picture kept if still current: v1.2.14)
            return None
        self._full_shot = shot             # (the whole note: the drill's rail and top bar, v1.2.14)
        img = shot.crop(box).convert("RGB")
        bg = tuple(round(v * 255) for v in _rgb(self.win, self.colors.bg))
        draw = ImageDraw.Draw(img)
        for x0, y0, x1, y1 in self._page_overlays():  # (the Undo / tip bar stays live: not in the picture)
            draw.rectangle((x0 - box[0], y0 - box[1], x1 - box[0] - 1, y1 - box[1] - 1), fill=bg)
        self._paint_switches(img, box)
        return img, box

    def _paint_switches(self, img, box):
        """Each switch showing in the page area drawn in ``img`` from its own picture (2026-12-13, the
        user's recording: lime blocks where the switches were at a drill's start). A switch is a window
        of its own; on the user's screen the window's copy held other pixels there (the page shown just
        before), though the screen itself showed it right."""
        wx, wy = self.win.winfo_rootx(), self.win.winfo_rooty()
        stack = [self.views]
        while stack:
            w = stack.pop()
            try:
                kids = w.winfo_children()
            except tk.TclError:
                continue
            for k in kids:
                if isinstance(k, Switch):
                    self._paint_one(img, box, k, wx, wy)
                else:
                    stack.append(k)

    def _paint_one(self, img, box, sw, wx, wy):
        photo = getattr(sw, "_photo", None)
        pic = getattr(photo, "_pil", None)
        try:
            if pic is None or not sw.winfo_viewable():
                return
            x, y = sw.winfo_rootx() - wx - box[0], sw.winfo_rooty() - wy - box[1]
            w, h = sw.winfo_width(), sw.winfo_height()
            bg = tuple(v // 257 for v in sw.winfo_rgb(sw.cget("bg")))
        except tk.TclError:
            return
        if x >= img.width or y >= img.height or x + w <= 0 or y + h <= 0:
            return
        tile = Image.new("RGB", (w, h), bg)
        pic = pic.convert("RGBA")
        tile.paste(pic, ((w - pic.width) // 2, (h - pic.height) // 2), pic)
        img.paste(tile, (x, y))

    def _page_overlays(self):
        """Where (in the window) what floats over the pages shows: the Undo / notice / tip bar."""
        out = []
        try:
            wx, wy = self.win.winfo_rootx(), self.win.winfo_rooty()
            for w in (getattr(self, "toast", None),):
                if w is not None and w.winfo_exists() and w.winfo_ismapped():
                    x, y = w.winfo_rootx() - wx, w.winfo_rooty() - wy
                    out.append((x, y, x + w.winfo_width(), y + w.winfo_height()))
        except tk.TclError:
            pass
        return out

    def _drill(self, before, forward, style="drill"):
        """Settings' list <-> a setting's page, drilled (the user's pick C among five previews, v1.2.14):
        the page shown grows a little (shrinks, going back) and fades into the page's colour, then the
        new one comes up from 94 % (from 104 %, back) and grows to its place. One picture a frame in a
        window over the page area, handed to Windows in its own tick (an idle callback waited while the
        mouse moved). Not click-through: a click-through layered window's picture never reached the
        screen (the user's recording: the note vanished, then the page was just there); a press on it
        ends the drill and goes to the page under it. The new page's picture comes from the note itself once it is laid
        out under it; none in time (or not new yet): the live page shows as the drill ends. A see-through
        note draws it in its own window, on a canvas over its widgets (a second window blanked at each
        hand-over, the user's recordings), each frame shown by the note's alpha nudged under and back,
        as the rail's; the new page's picture is taken with that canvas lowered, the alpha unchanged
        (a layered window shows nothing new till then). A solid note: a window of its own over it."""
        old, box = before
        if style == "slide":                # (the memo, list and bin pages: the old one slides PAGE_SHIFT px
            shift = 0 if self.app.clock._instant("move") else self.app.px(PAGE_SHIFT)   # away and fades)
            self._page_move = shift if forward else -shift
        prev, self._page_cover = getattr(self, "_page_cover", None), None   # (one running: kept up till
        if prev is not None:                                                # this one shows, then gone)
            for key in ("page", "alpha", "drill"):
                stop_animation(prev, key)
        try:
            return self._drill_now(old, box, forward, prev, style)
        finally:
            if prev is not None and self._page_cover is not prev:
                if self._page_cover is None:
                    self._close_cover(prev)     # (none up instead: the note as it is, composed)
                else:
                    try:
                        prev.destroy()
                    except tk.TclError:
                        pass

    def _drill_now(self, old, box, forward, prev, style="drill"):
        c, clock = self.colors, self.app.clock
        moves = not clock._instant("move")
        w, h = old.size
        page = tuple(v // 257 for v in self.win.winfo_rgb(c.bg))
        corner = self.app.px(8) if self.edge == 0 else 0
        full, self._full_shot = getattr(self, "_full_shot", None), None
        try:                                # the whole note, its rail and top bar from its picture: hidden
            W, H = self.win.winfo_width(), self.win.winfo_height()      # under a page-sized one, they went
        except tk.TclError:                                             # for the drill (the user's recording)
            return
        whole = full is not None and full.size == (W, H)
        if whole:
            full = full.convert("RGB")
            if corner:
                fill_corners(full, corner + 1, page)
        ox, oy = (box[0], box[1]) if whole else (0, 0)     # (where the page area sits in the window's picture)
        if self.pad.alpha < 0.999:
            return self._drill_inside(old, box, forward, full if whole else None, page, moves, prev, style)
        try:
            x0, y0 = self.win.winfo_rootx(), self.win.winfo_rooty()
            if not whole:
                x0, y0 = x0 + box[0], y0 + box[1]
            cw, ch = (W, H) if whole else (w, h)
            top = tk.Toplevel(self.win)
            top.withdraw()
            top.overrideredirect(True)
            top.configure(bg=c.bg)
            cv = tk.Canvas(top, bd=0, highlightthickness=0, bg=c.bg, width=cw, height=ch)
            cv.pack(fill="both", expand=True)
            first = full.copy() if whole else old
            if whole:
                first.paste(old, (ox, oy))
            photo = ImageTk.PhotoImage(first, master=top)
            cv.create_image(0, 0, anchor="nw", image=photo)
            top._photo, top._kind, top._before, top._after, top._box = photo, "drill", old, None, box
            top._style = style
            top._chrome = full if whole else None   # (the rail and top bar: the new page's once taken)
            top._last, top._last_full = old, first      # (the frame showing: where a next drill starts)
            top.geometry(f"{cw}x{ch}+{x0}+{y0}")
            top._see, top._alpha = None, 0.999      # (layered: shown anew by its alpha)
            top.attributes("-alpha", top._alpha)
            top.attributes("-topmost", bool(self.pad.pinned))
            top.deiconify()
            cv.bind("<ButtonPress>", lambda e: self._drill_press(e))
            cv.bind("<ButtonRelease>", lambda e: self._drill_release(e))
            self.win.update_idletasks()
            dx, dy = (0, 0) if whole else (box[0], box[1])
            holes = [(a - dx, b - dy, a2 - dx, b2 - dy) for a, b, a2, b2 in self._page_overlays()]
            if corner or holes:                         # its corners rounded as the note's, the Undo bar through
                winapi.clip_box(top, cw, ch, corner, holes=holes)
            top.lift(self.win)
            top.update_idletasks()
            winapi.paint_now(top)
            winapi.flush_drawing()
            own0 = round(top._alpha * 255)              # shown anew now: Windows shows a layered window's
            top.attributes("-alpha", max(0.0, (own0 - DRILL_NUDGE + 0.25) / 255))  # picture only when its
            top.attributes("-alpha", top._alpha)        # alpha changes
        except tk.TclError:
            try:
                top.destroy()
            except (tk.TclError, UnboundLocalError):
                pass
            return
        if self._newer_up(top):
            return
        self._page_cover = top
        blank = Image.new("RGB", (w, h), page)
        own = round(top._alpha * 255)
        state = {"nudge": False, "tries": 0, "frame": 0}
        whole_frame = WholeFrame(full, (ox, oy, ox + w, oy + h)) if whole else None

        def take():                         # the new page's picture, from the note (laid out under the cover)
            if top._after is not None:
                return
            state["tries"] += 1
            try:
                self.win.update_idletasks()
                for _ in range(2):          # every window in it drawn first (2026-12-13, the user's drill
                    self._expose_all(None)  # dump: switches, chip rows and - 2 + not drawn yet, empty spots
                    self.win.update_idletasks()     # in the picture; twice: a page mapped again has its
                winapi.flush_drawing()              # widgets mapped in the first pass, drawn in the second)
                shot = capture(self.win, drawn=True)    # (its own drawing: ~2 ms, PrintWindow 14, v1.2.16)
            except tk.TclError:
                return
            if shot is None:
                return
            pic = shot.convert("RGB").crop((box[0], box[1], box[0] + w, box[1] + h))
            if pic.size != (w, h) or ImageChops.difference(pic, old).getbbox() is None:
                return                      # (not drawn anew yet: the old page still)
            if max(hi for _lo, hi in pic.getextrema()) < 16:
                return                      # (black: no picture of it here; the live page at the end)
            self._paint_switches(pic, box)          # (the window's copy: no knobs there on the user's screen)
            top._after = pic
            if whole and shot.size == (W, H):           # (its rail and top bar: the new page's name now)
                chrome = shot.convert("RGB")
                if corner:
                    fill_corners(chrome, corner + 1, page)
                top._chrome = chrome

        total = PAGE_MS if style == "slide" else DRILL_MS
        state["started"] = False

        def step(k):
            if self._page_cover is not top:
                return
            if not state["started"]:        # (its first frame: the new page laid out and painted under it,
                state["started"] = True     # its picture taken; in a frame of the clock's, which so stays
                try:                        # busy: quiet-time work never runs before the first frame)
                    self.win.update_idletasks()
                    winapi.paint_now(self.win)
                except tk.TclError:
                    return
                if self._page_cover is not top:
                    return
                take()
            ms = min(total, k * total + DRILL_LEAD_MS)      # (drawn where it is as it lands: a frame on)
            state["frame"] += 1
            if top._after is None and state["tries"] < 6 and state["frame"] % 2 == 0:
                take()
            img, t = self._page_frame(style, forward, moves, ms, total, old, top._after, blank)
            top._t = t                       # (how far the new page has come in)
            top._last, top._last_full = img, None
            if whole_frame is not None:     # (the whole note: its rail and top bar round the page area; the
                img = top._last_full = whole_frame.frame(img, t, top._chrome)  # list's title till the page
            photo.paste(img)                # comes, then the page's with it, v1.2.14)
            try:                            # (on the screen in this tick: drawn, handed over, composed anew)
                cv.update_idletasks()
                winapi.flush_drawing()
                state["nudge"] = not state["nudge"]
                top.attributes("-alpha", max(0.0, (own - (DRILL_NUDGE if state["nudge"] else 0) + 0.25) / 255))
            except tk.TclError:
                pass
        animate(top, "drill", total, step, lambda: self._drill_done(top), ease=lambda t: t, kind="fade")

    def _drill_inside(self, old, box, forward, full, page, moves, prev=None, style="drill"):
        """The drill on a see-through note, in its own window (see _drill): a canvas over its widgets,
        the whole note's picture on it (``full``; None: the page area's only), shown a frame at a time
        by the note's alpha nudged DRILL_NUDGE under and back. The note never hides, no second window
        is composed: nothing to blank at a hand-over, at any transparency."""
        w, h = old.size
        try:
            W, H = (self.win.winfo_width(), self.win.winfo_height()) if full is not None else (w, h)
            ox, oy = (box[0], box[1]) if full is not None else (0, 0)
            if getattr(prev, "_inside", False) and prev.winfo_exists():
                cv = prev                   # (the running drill's canvas: no frame without one over the note)
                cv.delete("all")
                cv.configure(bg=self.colors.bg, width=W, height=H)
            else:
                cv = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg, width=W, height=H)
            first = full.copy() if full is not None else old.copy()
            if full is not None:
                first.paste(old, (ox, oy))
            photo = ImageTk.PhotoImage(first, master=cv)
            cv.create_image(0, 0, anchor="nw", image=photo)
            cv.place(x=box[0] - ox, y=box[1] - oy, width=W, height=H)
            tk.Misc.tkraise(cv)
        except tk.TclError:
            return
        cv._photo, cv._kind, cv._before, cv._after, cv._box = photo, "drill", old, None, box
        cv._chrome, cv._see, cv._inside, cv._style = full, None, True, style
        cv._last, cv._last_full = old, (first if full is not None else None)
        run = cv._run = object()
        holes = [(a - (box[0] - ox), b - (box[1] - oy), a2 - (box[0] - ox), b2 - (box[1] - oy))
                 for a, b, a2, b2 in self._page_overlays()]      # (the Undo bar: as it showed, over it)
        stop_animation(self.win, "fade")
        own = round(self.pad.alpha * 255)
        state = {"nudge": False, "tries": 0, "frame": 0}
        if self._newer_up(cv):
            return
        self._page_cover = cv
        cv.bind("<ButtonPress>", lambda e: self._drill_press(e))
        cv.bind("<ButtonRelease>", lambda e: self._drill_release(e))
        blank = Image.new("RGB", (w, h), page)
        whole_frame = WholeFrame(full, (ox, oy, ox + w, oy + h), holes) if full is not None else None

        def present():                      # (drawn, handed over, composed anew: in this tick)
            try:
                cv.update_idletasks()
                winapi.flush_drawing()
                state["nudge"] = not state["nudge"]
                self.win.attributes("-alpha", max(0.0, (own - (DRILL_NUDGE if state["nudge"] else 0) + 0.25) / 255))
            except tk.TclError:
                pass
        present()

        def take():                         # the new page, under the canvas lowered a moment: the alpha
            if cv._after is not None or cv._run is not run:     # unchanged meanwhile, the screen never
                return                                          # shows it
            state["tries"] += 1
            try:                            # drawn by Tk alone (its widgets told they show): a Windows
                tk.Misc.lower(cv)           # repaint reached the screen as it finished, the page half
                self.win.update_idletasks() # painted over the list (the user's screenshot, v1.2.14)
                for _ in range(2):          # (twice: a page only mapped again has its widgets mapped in
                    self._expose_all(cv)    # the first pass, by its canvas: drawn in the second; once, the
                    self.win.update_idletasks()     # picture was the list, the same page again, v1.2.14)
                winapi.flush_drawing()
                shot = capture(self.win, drawn=True)   # (its own drawing: the composed copy still the old)
            except tk.TclError:
                shot = None
            finally:
                try:                        # (back up and redrawn at once: Windows' own repaints, handled
                    if cv.winfo_exists():   # later, find the canvas over the page)
                        tk.Misc.tkraise(cv)
                        cv.event_generate("<Expose>", x=0, y=0, width=cv.winfo_width(), height=cv.winfo_height())
                        cv.update_idletasks()
                        winapi.flush_drawing()
                except tk.TclError:
                    pass
            if shot is None or self._page_cover is not cv or cv._run is not run:
                return
            pic = shot.convert("RGB").crop((box[0], box[1], box[0] + w, box[1] + h))
            if pic.size != (w, h) or ImageChops.difference(pic, old).getbbox() is None:
                return                      # (not drawn anew yet: the old page still)
            if max(hi for _lo, hi in pic.getextrema()) < 16:
                return                      # (black: no picture of it here; the live page at the end)
            self._paint_switches(pic, box)          # (the window's copy: no knobs there on the user's screen)
            cv._after = pic
            if full is not None and shot.size == (W, H):    # (its rail and top bar: the new page's name now)
                chrome = shot.convert("RGB")
                for a, b, a2, b2 in holes:                  # (the Undo bar as it was, not the canvas's)
                    chrome.paste(full.crop((a, b, a2, b2)), (a, b))
                cv._chrome = chrome

        total = PAGE_MS if style == "slide" else DRILL_MS
        state["started"] = False

        def step(k):
            if self._page_cover is not cv or cv._run is not run:
                return
            if not state["started"]:        # (its first frame: the new page's picture taken, in a frame of
                state["started"] = True     # the clock's: it stays busy, quiet-time work waits)
                take()
                if self._page_cover is not cv or cv._run is not run:
                    return
            ms = min(total, k * total + DRILL_LEAD_MS)      # (drawn where it is as it lands: a frame on)
            state["frame"] += 1
            if cv._after is None and state["tries"] < 6 and state["frame"] % 2 == 0:
                take()
            img, t = self._page_frame(style, forward, moves, ms, total, old, cv._after, blank)
            cv._t = t                       # (how far the new page has come in)
            cv._last, cv._last_full = img, None
            if whole_frame is not None:     # (the list's title till the page comes, then the page's with it:
                img = cv._last_full = whole_frame.frame(img, t, cv._chrome)    # the list under the new title
                                            # read as Settings again, v1.2.14)
            try:
                photo.paste(img)
            except tk.TclError:
                return
            present()
        animate(cv, "drill", total, step, lambda: self._drill_done(cv), ease=lambda t: t, kind="fade")

    def _page_frame(self, style, forward, moves, ms, total, old, after, blank):
        """One frame of a page change's page area at ``ms`` of ``total``, and how far the new page is
        in (0..1). "drill": the old page grows a little (shrinks, going back) and fades into the page's
        colour while the new one comes up from 94 % (from 104 %, back). "slide": the old page slides
        _page_move px away and fades over the new one (the memo, list and bin pages, option D)."""
        if style == "slide":
            s = min(1.0, ms / total)
            fade = anim.smoothstep(s)
            base = after if after is not None else blank
            dx = -round(self._page_move * anim.ease_out(s))
            moved = base.copy()
            moved.paste(old, (dx, 0))
            return Image.blend(moved, base, fade), (fade if after is not None else 0.0)
        page = blank.getpixel((0, 0))
        out = anim.ease_out(min(1.0, ms / DRILL_OUT_MS))
        t = 0.0
        if after is not None and ms >= DRILL_IN_AT_MS:
            t = anim.ease_out((ms - DRILL_IN_AT_MS) / (total - DRILL_IN_AT_MS))
        if out < 1:                         # (the old page: only while it shows, a third of the drill)
            g = (1 + DRILL_GROW * out if forward else 1 - (1 - DRILL_FROM) * out) if moves else 1.0
            img = fade_to(scaled_page(old, g, page), page, out)
        else:
            img = None
        if t > 0:
            z = (DRILL_FROM + (1 - DRILL_FROM) * t if forward else 1 + DRILL_GROW * (1 - t)) if moves else 1.0
            new = scaled_page(after, z, page)
            img = Image.blend(img, new, t) if img is not None else fade_to(new, page, 1 - t)
        return (img if img is not None else blank), t

    def _expose_all(self, skip):
        """Every widget showing in the note (but ``skip``) told it shows: Tk draws it at its next idle
        pass, itself, with no Windows repaint (which reaches a see-through window's screen at once)."""
        todo = [self.win]
        while todo:
            w = todo.pop()
            for c in w.winfo_children():
                if c is skip or isinstance(c, (tk.Toplevel, tk.Menu)):
                    continue
                try:
                    if not c.winfo_ismapped():
                        continue
                    c.event_generate("<Expose>", x=0, y=0, width=c.winfo_width(), height=c.winfo_height())
                except tk.TclError:
                    continue
                todo.append(c)

    def _drill_press(self, e):
        """A press on the drill's picture: held while the drill runs, done on what is under it as it ends
        (the user's interlock, v1.2.14: ending the drill at the press showed the list at once, then the
        next drill, "the same again"; dropped, a click would be lost)."""
        cover = getattr(self, "_page_cover", None)
        if cover is not None:
            cover._held = [e.x_root, e.y_root, e.num, None]
        return "break"

    def _drill_release(self, e):
        held = getattr(getattr(self, "_page_cover", None), "_held", None)
        if held is not None and held[2] == e.num:
            held[3] = (e.x_root, e.y_root)
        return "break"

    def _newer_up(self, own) -> bool:
        """Another page change began while this one put its window up (events handled in its set-up:
        Settings and Esc pressed fast, the user, 2026-12-13): that one is the page now; this one's window
        goes. It was kept instead, the other's left on the screen for good, a still picture of the note."""
        if getattr(self, "_page_cover", None) is None:
            return False
        try:
            own.destroy()
        except tk.TclError:
            pass
        return True

    def _drill_done(self, cover):
        """The drill over: the note as it is, then a press held meanwhile done (and its release)."""
        held = getattr(cover, "_held", None)
        if self._page_cover is cover:
            self._end_page_change()
        if held is not None:
            self.win.after(1, lambda: self._replay_press(*held))

    def _replay_press(self, x, y, num, release):
        try:
            self.win.update_idletasks()
            under = self.win.winfo_containing(x, y)
            if under is None or under.winfo_toplevel() is not self.win:
                return
            ux, uy = under.winfo_rootx(), under.winfo_rooty()
            under.event_generate(f"<ButtonPress-{num}>", x=x - ux, y=y - uy, rootx=x, rooty=y)
            if release is not None:             # (to the widget pressed, as Tk sends a release)
                rx, ry = release
                under.event_generate(f"<ButtonRelease-{num}>", x=rx - ux, y=ry - uy, rootx=rx, rooty=ry)
        except tk.TclError:
            pass

    def _end_page_change(self):
        cover, self._page_cover = getattr(self, "_page_cover", None), None
        self._close_cover(cover)

    def _close_cover(self, cover):
        """A page change's picture gone, the note as it is shown (composed anew, in the note)."""
        if cover is not None:
            stop_animation(cover, "page")
            stop_animation(cover, "alpha")
            stop_animation(cover, "drill")
            if getattr(cover, "_inside", False):  # (in the note: gone, the live page painted, then composed
                try:                                # anew by its alpha nudged under and back)
                    cover.destroy()
                    self.win.update_idletasks()
                    winapi.paint_now(self.win)
                    winapi.flush_drawing()
                    own = round(self.pad.alpha * 255)
                    self.win.attributes("-alpha", max(0.0, (own - DRILL_NUDGE + 0.25) / 255))
                    self._apply_alpha()
                except tk.TclError:
                    pass
                return
            try:
                cover.destroy()
            except tk.TclError:
                pass

    def show_home(self):
        self._show_view("home")
        self.body.focus_set()

    def show_list(self, day=None):
        self.sync_from_widgets()
        self.list_view.day = day
        self.list_view.refresh()
        self._show_view("list")
        self.list_view.search_entry.focus_set()

    def show_bin(self):
        self.sync_from_widgets()
        self.bin_view.refresh()
        self._show_view("bin")

    def go_back(self):
        """Back arrow / Esc: the bin returns to the list, an open setting to the settings
        list, everything else to the memo."""
        if self.view == "settings" and self.settings_view.close():
            return
        if self.view == "bin":
            self.show_list()
        else:
            self.show_home()

    def show_settings(self):
        if self.update_card is not None:    # (gone to Settings: the popup has said it)
            self.update_card.close()
        self.sync_from_widgets()
        folded = self.pad.collapsed
        grow = not self._wide and (folded or self._settings_box() is not None)
        early = grow and not folded and not self.rolling and not self.app.motion.drives(self.pad.id)
        cover = None
        if early:                           # the bigger window first: the page is laid out once, at its own
            old = (self.win.winfo_rootx(), self.win.winfo_rooty())     # size, not at the note's and then again
            box = self._settings_box()      # (measured: most of the open), under a card of its new size. The
            self._end_grow_cover()          # card first, the note's picture taken at its own size: made after,
            see = self.pad.alpha < 0.999    # its picture laid the grown window out first, ~190 ms of black
            grower = self._grow_hold if see else self._grow_cover       # (the user, v1.2.7). See-through: in
            cover = self._grow_top = grower(box, old) if box is not None else None   # the note's own window
            self._widen_for_settings()      # (a card window over a hidden note was a hand-over: v1.2.16)
            if cover is not None and (not self._wide or tuple(self._wide_box) != tuple(box)):
                self._end_grow_cover()      # (it grew elsewhere after all: no card in the wrong place)
                cover = None
            if cover is not None and not see:
                try:
                    cover.lift(self.win)    # (growing lifted the note: the card over it again, at once)
                    x, y, w, h = self._wide_box
                    self.win.update_idletasks()     # (its pending layout run under the card: the size takes
                    self.win.geometry(f"{w}x{h}+{x}+{y}")   # there, not the place; the place asked again)
                except tk.TclError:
                    cover = None
            if cover is not None:
                self._frames_to_size()
        self.settings_view.sync()           # (made now, the first time: ~200 ms; growing, under the card, which is
                                            # up first: the note answers the click at once, v1.2.8)
        self._show_view("settings", animate=not grow)      # (growing: no slide over the old size)
        self.settings_view.reset()
        if cover is not None:               # the drill into Settings from the card, at once (it faded after an
            self._drill_from_card(cover)    # idle pass: 193 ms to its first frame, none while the mouse moved)
        if grow and not early:
            self._widen_when_still()

    def _frames_to_size(self):
        """The grown window's frames at its new size before Settings goes in, the memo out first (under
        the card: nothing of it shows). Tk hands a window's new size to its frames only as it handles
        the window's own <Configure>, later: Settings put in meanwhile was laid out and drawn at the old
        width, then the rail's, then its own (260, 222, 282 px: some 70 ms of every opening, v1.2.17)."""
        try:
            self.home.pack_forget()         # (not laid out at the grown size for nothing)
            calm = self.rail_calm
            if calm is not None and calm.hidden:
                calm.show(cover=False)      # (the rail, as on every page but the memo: its room taken now)
            self.win.update_idletasks()     # (the window's size taken; its frames still the old one's)
            W, H = self.win.winfo_width(), self.win.winfo_height()
            if (W, H) == tuple(self._wide_box[2:]):     # (handed on now: _on_configure reads the window)
                self.win.event_generate("<Configure>", width=W, height=H, when="now")
                self.win.update_idletasks()     # (the frames, empty, to that size: Settings put in after)
        except tk.TclError:
            pass

    def _grow_cover(self, box, old):
        """The note grows for Settings: a card of the new size in the note's colour, the note's picture
        where it is, in a window over it, while the window grows and Settings is laid out under it (the
        grown part showed black until then, ~0.2 s the first time: the user). None: nothing to show."""
        if box is None or self.app.clock.mode == "off":
            return None
        try:
            if not self.win.winfo_ismapped() or self.win.state() != "normal":
                return None
            x, y, w, h = box
            card = self._card_picture(box, old, self.app.shots.fresh(self, keep=False, drawn=True))
            if card is None:
                return None
            px, page = self.app.px, self.colors.bg
            top = tk.Toplevel(self.win)
            top.withdraw()
            top.overrideredirect(True)
            cv = tk.Canvas(top, bd=0, highlightthickness=0, width=w, height=h, bg=page)
            cv.pack(fill="both", expand=True)
            top._photo = ImageTk.PhotoImage(card, master=top)
            cv.create_image(0, 0, anchor="nw", image=top._photo)
            top._img, top._see = card, None
            top.geometry(f"{w}x{h}+{x}+{y}")
            top.attributes("-topmost", bool(self.pad.pinned))
            top.deiconify()
            if self.edge == 0:
                winapi.clip_box(top, w, h, px(8))
            top.lift(self.win)
            top.update_idletasks()
            winapi.paint_now(top)
            winapi.flush_drawing()
            return top
        except (tk.TclError, ValueError, OSError):
            return None

    def _card_picture(self, box, old, shot):
        """The note grown to ``box``: its picture where it is (``old``: its top left now) on a card of the
        page's colour, the size of the grown window. None without a picture."""
        if shot is None:
            return None
        x, y, w, h = box
        page = tuple(c // 257 for c in self.win.winfo_rgb(self.colors.bg))
        shot = shot.convert("RGB")
        fill_corners(shot, self.app.px(8) + 1, page)    # (outside DWM's rounding: black; the page's there)
        card = Image.new("RGB", (w, h), page)
        card.paste(shot, (old[0] - x, old[1] - y))
        return card

    def _grow_hold(self, box, old):
        """A see-through note grows for Settings: the card's picture on a canvas in the note's own window
        (no window over a hidden note: a hand-over between two windows blanked, v1.2.14), placed so its
        note part lies where the note is now; the drill into Settings takes it over (_drill_from_card) as
        the window has grown. None: nothing to show."""
        if box is None or self.app.clock.mode == "off":
            return None
        try:
            if not self.win.winfo_ismapped() or self.win.state() != "normal":
                return None
            card = self._card_picture(box, old, capture(self.win, drawn=True))
            if card is None:
                return None
            x, y, w, h = box
            hold = tk.Canvas(self.win, bd=0, highlightthickness=0, bg=self.colors.bg, width=w, height=h)
            hold._photo = ImageTk.PhotoImage(card, master=hold)
            hold.create_image(0, 0, anchor="nw", image=hold._photo)
            hold.place(x=x - old[0], y=y - old[1], width=w, height=h)
            tk.Misc.tkraise(hold)
        except (tk.TclError, ValueError, OSError):
            return None
        hold._img, hold._see, hold._inside, hold._kind = card, None, True, "hold"
        return hold

    def _drill_from_card(self, card):
        """The grown window laid out under the card: the drill into Settings from the card's picture
        (the card window, or the see-through note's own canvas, taken over by the drill's cover)."""
        if getattr(self, "_grow_top", None) is not card:
            return
        self._grow_top = None
        self._end_page_change()
        try:
            self.win.update_idletasks()     # (the grown size and Settings laid out: under the card)
            W, H = self.win.winfo_width(), self.win.winfo_height()
        except tk.TclError:
            W = H = 0
        img = card._img
        if img.size != (W, H):              # (not the size it grew to: Settings as it is)
            try:
                card.destroy()
            except tk.TclError:
                pass
            self._apply_alpha()
            return
        self._page_cover = card
        self._full_shot = None
        self._drill((img, (0, 0, W, H)), True, style="drill")

    def show_update_card(self, new_version):
        """A newer version: the popup beside the gear (at each check of the app's own; App._update_heard)."""
        if self.update_card is not None:
            self.update_card.close()
        from update_card import UpdateCard
        self.update_card = UpdateCard(self, new_version)

    def show_update(self):
        """Settings, with the Update page open (the popup's button)."""
        self.show_settings()
        self.settings_view.open("set_update", animated=False)

    def show_keys(self):
        """Keys and gestures (U1): Settings, with that page open."""
        self.show_settings()
        self.settings_view.open("set_keys", animated=False)

    def _settings_box(self):
        """Where a small note shows Settings: at least SETTINGS_MIN_W x SETTINGS_MIN_H, inside its
        screen's work area. It grows right and down from where it is; at a right or bottom edge (a
        corner) it grows left or up instead, its far edges staying put; with its calendar docked on
        the right, it grows left. None when the note is big enough (or folded, or not shown)."""
        p, px = self.pad, self.app.px
        if p.collapsed or self.minimized or self.rolling or self.win.state() != "normal":
            return None
        x0, y0, x1, y1 = _pad_box(p)
        w, h = max(x1 - x0, px(SETTINGS_MIN_W)), max(y1 - y0, px(SETTINGS_MIN_H))
        if (w, h) == (x1 - x0, y1 - y0):
            return None
        ax0, ay0, ax1, ay1 = self.app.area_of((x0, y0, x1, y1))
        w, h = min(w, ax1 - ax0), min(h, ay1 - ay0)
        cal = self.calendar
        y = max(ay0, min(y0, ay1 - h))
        others = [_pad_box(o.pad) for o in self.app.windows.values()     # (what it would cover: the other
                  if o is not self and not o._closing and not o.minimized]  # notes; its own docked calendar
        if cal is not None and cal.target_box is not None and not cal.docked:   # moves aside: _redock_calendar)
            others.append(tuple(cal.target_box))
        gap = self.app._gap()

        def covered(x):                     # how much of the others it covers, a snap gap round each
            box = (x, y, x + w, y + h)
            return sum(max(0, min(box[2], b[2] + gap) - max(box[0], b[0] - gap))
                       * max(0, min(box[3], b[3] + gap) - max(box[1], b[1] - gap)) for b in others)
        # right from where it is, or left from its right edge: the side with room (the user: it ran
        # into the next note), inside the work area; a tie: right (left when its calendar is there)
        right, left = max(ax0, min(x0, ax1 - w)), max(ax0, min(x1 - w, ax1 - w))
        first, second = (left, right) if cal is not None and cal.docked and cal.side == "right" else (right, left)
        x = second if covered(second) < covered(first) else first
        return x, y, w, h

    def _widen_when_still(self):
        """Widen for Settings once the note is still (a folded one unfolds first). Left Settings
        meanwhile: the notes it had moved aside go home."""
        if self._closing:
            return
        if self.view != "settings":
            if not self.rolling and not self.app.motion.drives(self.pad.id):
                self.app.give_back(toward=_pad_box(self.pad))
            return
        if self.rolling or self.app.motion.drives(self.pad.id):
            self._later("widen", 40, self._widen_when_still)
            return
        self._widen_for_settings()

    def _widen_for_settings(self):
        """Show Settings in the bigger window (_settings_box): only the window grows, so the pad
        (its saved size, its place among the others, its links) stays as it is; it shows over its
        neighbours until Settings closes (_end_wide)."""
        box = self._settings_box()
        if box is None or self._wide:
            return
        self._wide, self._wide_box = True, box
        x, y, w, h = box
        self._wide_pending = True           # a <Configure> before this size takes (its docked calendar
        self.win.geometry(f"{w}x{h}+{x}+{y}")   # placed) must not end wide (the user: it froze after a
        self.win.lift()                     # drag). Not update_idletasks: that laid out and drew the
                                            # whole window at once, 170 ms of the Settings open (measured)
        self.bump_look()
        self._redock_calendar()             # its docked calendar beside the window seen, not under it
        self._room_for_wide()

    def _room_for_wide(self):
        """The notes the bigger window would cover move aside (the user: Settings at its size must not
        cover them); they go back when it closes (_end_wide)."""
        x, y, w, h = self._wide_box
        box = (x, y, x + w, y + h)
        cal = self.calendar
        if cal is not None and cal.docked and cal.target_box is not None:
            box = geom.union([box, tuple(cal.target_box)])   # (the pair: its calendar beside the window)
        self.app.make_room_for(self.pad.id, box)

    def dock_box(self):
        """The box its docked calendar sits beside: Settings' bigger window while it shows, else the
        pad's own box."""
        if self._wide and getattr(self, "_wide_box", None):
            x, y, w, h = self._wide_box
            return x, y, x + w, y + h
        return _pad_box(self.pad)

    def _shift_wide(self, dx, dy, ride=None):
        """Settings' bigger window glides by (dx, dy) (its calendar expanding by a screen edge needs the
        room); the pad stays where it is. ``ride``: its docked calendar, which comes along beside it in
        the same frames (_wide_back_in)."""
        if not self._wide:
            return
        x, y, w, h = self._wide_box
        self._wide_box = (x + dx, y + dy, w, h)
        win, clock = self.win, anim.clock_of(self.win)
        try:
            x0, y0 = win.winfo_rootx(), win.winfo_rooty()
        except tk.TclError:
            return
        ox = oy = 0
        if ride is not None:
            ox, oy = ride.target_box[0] - x0, ride.target_box[1] - y0

        def write(v):
            if not win.winfo_exists():
                return
            vx, vy = round(v[0]), round(v[1])
            clock.move(win, vx, vy)
            if ride is not None and ride.docked and ride.nw is self:
                ride.ride(vx + ox, vy + oy)
        clock.tween(win, "wide_shift", (x + dx, y + dy), anim.glide_ms(math.hypot(dx, dy)),
                    read=lambda: (float(x0), float(y0)), frm=(x0, y0), write=write)

    def _wide_back_in(self):
        """Let go in Settings with the bigger window (and its docked calendar) past the screen's edge: it
        glides back in at its size, the pad along under it, its calendar beside it (v1.2.30, the user: it
        went back to the note's size for a few frames). True when it glides; False: on the screen already."""
        if not self._wide or self._closing:
            return False
        x, y, w, h = self._wide_box
        pair = (x, y, x + w, y + h)
        cal = self.calendar
        ride = cal if cal is not None and cal.docked and cal.target_box is not None else None
        if ride is not None:
            pair = geom.union([pair, tuple(ride.target_box)])
        ax0, ay0, ax1, ay1 = self.app.area_of(pair)
        dx = ax0 - pair[0] if pair[0] < ax0 else min(0, ax1 - pair[2])
        dy = ay0 - pair[1] if pair[1] < ay0 else min(0, ay1 - pair[3])
        if not dx and not dy:
            return False
        p = self.pad
        p.x, p.y = p.x + dx, p.y + dy       # (the pad where it lands: the window shows over it till then)
        self._shift_wide(dx, dy, ride=ride)
        self.app.space_changed()
        self._room_for_wide()               # (the notes it would cover move aside, as when it opened)
        return True

    def _redock_calendar(self):
        """Its docked calendar glides to its side of dock_box (Settings opened or closed, the window
        moved): it moves; other notes stay where they are (the user's call)."""
        cal = self.calendar
        if cal is None or not cal.docked or cal.target_box is None or getattr(cal, "_closing", False):
            return
        # the rule of a view click: its side kept, big only as far as the room there, else mini (in
        # Settings it alone moves). A freer plan hopped above, or stood off, back in a bottom corner.
        p, was_big = self.pad, cal.expanded
        flags = (p.calendar_hold, p.calendar_auto_big)
        try:
            cal._click_view_now("big" if was_big else "mini")
        except tk.TclError:
            return
        if cal.expanded == was_big:         # (not a click of the user's: their choice flags stay as they were)
            p.calendar_hold, p.calendar_auto_big = flags

    def _settle_wide(self, off):
        """Settings' bigger window let go after a drag: it stays as it is, beside the pad as it was
        held, inside the pad's work area; if the drop glided the pad (so it shrank), it grows again."""
        if self.view != "settings" or self._closing:
            return
        if not self._wide:
            self._widen_when_still()
            return
        _x, _y, w, h = self._wide_box
        box = _pad_box(self.pad)
        ax0, ay0, ax1, ay1 = self.app.area_of(box)
        x = max(ax0, min(box[0] + off[0], ax1 - w))
        y = max(ay0, min(box[1] + off[1], ay1 - h))
        self._wide_box = (x, y, w, h)
        try:
            if (self.win.winfo_rootx(), self.win.winfo_rooty()) != (x, y):
                self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass
        self._redock_calendar()

    def _end_wide(self, back=True, redock=True):
        """Settings closes (or the note folds, goes away, is dragged): the window is the pad again.
        ``back``: the notes it moved aside go home now (Motion.run: not inside its plan; they go once
        it is still and not wide again, _widen_when_still). ``redock``: its docked calendar to the
        pad's side now; Motion.run, about to glide the pad, takes it along in that plan instead (the
        pad not yet where it goes: past a screen edge no side fitted, and it came undocked)."""
        if not self._wide:
            return
        self._wide = False
        stop_animation(self.win, "wide_shift")      # (its shift glide would put the window back out)
        x0, y0, x1, y1 = _pad_box(self.pad)
        try:
            self.win.geometry(f"{x1 - x0}x{y1 - y0}+{x0}+{y0}")
        except tk.TclError:
            return
        self._sized(x1 - x0, y1 - y0)       # (the date row, the rail, a picture: for its own size again)
        self.bump_look()
        if redock and self.app.motion.busy():   # (inside a plan that moves it: once it is still)
            self.app.motion.when_still(self._redock_calendar)
        elif redock:
            self._redock_calendar()
        if back and not self._closing:      # the notes it moved aside go home (where free)
            self.app.give_back(toward=(x0, y0, x1, y1))

    def toggle_settings(self):
        if self.view == "settings":
            self.show_home()
        else:
            self.show_settings()

    def _wheel(self, event):
        if self.view == "list":
            self.list_view.wheel(event)
        elif self.view == "settings":
            self.settings_view.wheel(event)
        elif self.view == "bin":
            self.bin_view.area.wheel(event)


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
