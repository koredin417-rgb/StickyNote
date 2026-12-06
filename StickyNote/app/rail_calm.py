"""Phase 11 (2026-11-28): the calm rail. A note's rail shows while the note has the keyboard focus or
the pointer, and goes RAIL_REST_MS after it has neither (a pass of the mouse does not flicker it).
Settings > 배치 > 레일 숨기기.

Resting, the rail gives its room to the memo (the user's call, after seeing an empty strip: a
resting note is one clean sheet). The swap happens under a picture of the note as it was, in a
click-through window over it, fading out over RAIL_FADE_MS: one picture (the note's cached shot)
and one fade per swap, nothing at all in between. The text re-wraps for the new width under that
fade, so it is never seen jumping."""
from __future__ import annotations

import os
import time
import tkinter as tk

from PIL import Image, ImageChops, ImageDraw, ImageTk

import winapi
import anim
from shots import capture
from ui_common import (RAIL_FADE_MS, RAIL_REST_MS, RAIL_W, PopupMenu, animate, animating, fade, fill_corners,
                       stop_animation)


RAIL_SHOW_MS = 280               # the rail draws in from the left this long (asked for: quick, not a snap)
RAIL_HIDE_MS = 420               # ... and goes, out to the left fading into the page, this long (calm)
RAIL_STEPS = 16                  # ... fading into the page through this many cached pictures
RAIL_STAGGER_S = 0.05            # notes resting at once (start, the setting turned on) swap this far apart
RAIL_FRESH_S = 0.3               # a swap this soon after the last one takes no picture: the note is not
                                 # painted again yet, and a picture of it showed the old rail too (v1.2.10)
RAIL_BUSY_MAX_MS = 4800          # while a menu, the tour or Settings is up, the rest is looked at again
                                 # less and less often, up to this (v1.2.8: every 0.6 s for every note)
# (v1.2.6-v1.2.13: a see-through note swapped at once, or slid under a solid picture in a window of its own
# over the note: a highlight, black jagged corners, or nothing drawn; a window of its own at the note's alpha
# and the note hidden under it showed both on the screen at the hand-off, the text twice. The slide is drawn
# in the note's own window now: one window, its own alpha, corners and shadow, every note.)
                                 # (v1.2.6: the user's 5 % note only snapped; every see-through cover tried
                                 # failed on screen: black cut corners, an empty card, or nothing drawn)
RAIL_TYPING_S = 1.5              # keys this recent: the rail swaps without its slide (typing shows at once)
RAIL_NUDGE = 2                   # a see-through note's alpha set this many bytes UNDER its own and back, to have
                                 # Windows show it anew (it keeps alpha as a byte: 0.001 off was the same byte,
                                 # v1.2.13; a byte OVER showed nothing on the user's screen, v1.2.14)
RAIL_REFLOW_STEP = 2             # the text re-flows as the rail goes or comes: a picture of it every this many px
                                 # (at 100 %) of width, made ahead; a word moving to the next line fades across
RAIL_HOP_PX = 10                 # ... over this much width (the user's pick among four ways, v1.2.13)
RAIL_WRAP_PAINT_MS = 250         # a cloaked copy of the text this long to be painted before its picture
RAIL_WRAP_TYPED_MS = 700         # ... made again this long after the last key
RAIL_ARM_S = 0.25                # back on a hover: its buttons take clicks only after this (they came under
                                 # a pointer on its way to the text)


_LOG = os.environ.get("STICKY_RAIL_LOG")     # (a developer's file: each swap's path and frame times)


def _log(*parts):
    if _LOG:
        try:
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(f"{time.perf_counter():.4f} " + " ".join(str(p) for p in parts) + chr(10))
        except OSError:
            pass


class CalmRail:
    def __init__(self, nw):
        self.nw, self.app = nw, nw.app
        self.hidden = False
        self._job = None
        self._shown_at = 0.0
        self._cover = None
        w = nw.win
        for seq in ("<FocusIn>", "<FocusOut>", "<Enter>", "<Leave>"):
            w.bind(seq, lambda e: self.check_soon(), add="+")
        self._typed_at = 0.0
        # every key, on a binding tag of its own ahead of the widgets' (as caret.py does): a key the text
        # or the window binds itself (Ctrl+V, Ctrl+D, Shift+F10...) never reached <KeyPress> here, and
        # what it did stayed under a sliding picture (v1.2.7 review)
        tag = self._key_tag = f"railkeys{id(self)}"
        w.bind_class(tag, "<KeyPress>", lambda e: self._typing())
        for wid in (w, getattr(nw, "body", None), getattr(nw, "header_entry", None)):
            if wid is not None:
                wid.bindtags((tag,) + tuple(t for t in wid.bindtags() if t != tag))

    def _typing(self):
        """A key in the note: what is typed must show at once. A slide's picture over the note hid it
        till the slide ended (the user: typing lagged while the rail faded): it goes now, the note laid
        out as the rail ends; and while keys come, the rail swaps without a slide."""
        self._typed_at = time.monotonic()
        if self._cover is not None:
            self._give_up_rest(self._cover)
            self._end_cover()
        self._wrap_soon(RAIL_WRAP_TYPED_MS)     # (the text changed: its other width's picture again)

    def _give_up_rest(self, cover):
        """A click or a key on the note while the rail goes: the note is in use again, so the rest is
        given up (its layout was not done yet: the rail is still in it). Laid out as the rest wanted,
        the rail vanished and slid back 0.3 s later, gone then back (the user's blink, v1.2.14)."""
        if getattr(cover, "relayout", None) is True:
            cover.relayout = None
            self._relayout(False)           # (laid out with the rail: a layout pass meanwhile, a key's,
                                            # already took the resting state, the rail out)

    # -- what the note is doing
    def _mine(self, top) -> bool:
        """``top`` is this note's window or its own calendar (using the calendar is using the note)."""
        cal = self.nw.calendar
        return (top is self.nw.win or (self._cover is not None and top is self._cover)
                or (cal is not None and top is cal.top))

    def _focused(self) -> bool:
        try:
            f = self.nw.win.focus_get()
        except (KeyError, tk.TclError):
            return False
        return f is not None and self._mine(f.winfo_toplevel())

    def _hovered(self) -> bool:
        w = self.nw.win
        try:
            x, y = w.winfo_pointerxy()
            under = w.winfo_containing(x, y)
        except (KeyError, tk.TclError):
            return False
        return under is not None and self._mine(under.winfo_toplevel())

    def _busy(self) -> bool:
        """Something of this note is up or moving: it never hides then."""
        nw, app = self.nw, self.app
        menu = PopupMenu.current
        try:
            return (app.moving or nw.rolling or nw._cover is not None or nw.toast.winfo_ismapped()
                    or app.motion.drives(nw.pad.id) or getattr(app, "tour", None) is not None
                    or nw._wide or (menu is not None and menu.owner.winfo_toplevel() is nw.win))
        except tk.TclError:
            return True

    def _quiet(self) -> bool:
        """The note is left alone: the setting on, the memo shown, the pointer elsewhere. (The pointer
        alone decides, the user's call after trying it: typing on with the mouse away, the rail rests
        too; the keys still do everything.)"""
        nw = self.nw
        if not self.app.prefs.rail_hide or nw.view != "home" or nw.pad.collapsed or nw._closing:
            return False
        return not self._hovered()

    def wanted(self) -> bool:
        """True: it should rest (left alone, and nothing of it up or moving)."""
        return self._quiet() and not self._busy()

    # -- deciding
    def _after(self, key, ms, fn):
        """A timer of the rail's own on its note's window (``ms`` None: when idle), the earlier one of
        ``key`` dropped. close() cancels them all: one left behind failed in the background on the
        destroyed window ("invalid command name", v1.2.28). None: none set (closed: the window going
        sends its own focus and leave events, which asked a check after close() had run)."""
        if getattr(self, "_closed", False):
            return None
        jobs = self.__dict__.setdefault("_timers", {})
        old = jobs.pop(key, None)
        if old is not None:
            try:
                self.nw.win.after_cancel(old)
            except tk.TclError:
                pass

        def run():
            jobs.pop(key, None)
            fn()
        try:
            jobs[key] = self.nw.win.after_idle(run) if ms is None else self.nw.win.after(ms, run)
        except tk.TclError:
            return None
        return jobs[key]

    def _cancel_timers(self):
        jobs = self.__dict__.get("_timers", {})
        for job in jobs.values():
            try:
                self.nw.win.after_cancel(job)
            except tk.TclError:
                pass
        jobs.clear()
        self._check_queued = False

    def check_soon(self):
        if getattr(self, "_check_queued", False):
            return                          # (one check for every crossing until it runs: v1.2.7 review)
        if self._after("check", None, self._queued_check) is not None:
            self._check_queued = True

    def _queued_check(self):
        self._check_queued = False
        self.check()

    def check(self):
        """Back at once when wanted; resting RAIL_REST_MS after nothing wants it (checked again then).
        Closing or folded: left as it is (no rail coming back as the note fades out)."""
        nw = self.nw
        if getattr(self, "_in_swap", 0) or winapi.painting():
            self._check_later()             # (inside a swap being set up or a frame: putting up a picture
            return                          # handles waiting events, and the pointer back ran a whole slide in
                                            # there, then the first ran over it: two rails; nested again and
                                            # again, the stack ran out, the user, v1.2.14). Just after instead.
        if nw._closing or nw.pad.collapsed or nw.rolling or nw.minimized:
            self._cancel()
            return
        if self.wanted():
            if not self.hidden and (self._job is None or getattr(self, "_busy_wait", 0) > RAIL_REST_MS):
                self._cancel()              # (a long wait while busy: something happened, the usual rest)
                self._busy_wait = RAIL_REST_MS
                self._job = self.nw.win.after(RAIL_REST_MS, self._rested)
                self._wrap_soon()           # (its text at the resting width, made while it waits to rest)
            return
        self._cancel()
        if self.hidden:
            self.show()

    def _check_later(self):
        if getattr(self, "_later_check", None) is None:
            try:
                self._later_check = self.nw.win.after(1, self._run_later_check)
            except tk.TclError:
                pass

    def _run_later_check(self):
        self._later_check = None
        self.check()

    def _rested(self):
        self._job = None
        if self.hidden or not self._quiet():
            return
        if self._busy():                    # a notice, a menu, a drag still up: looked at again later
            self._busy_wait = min(RAIL_BUSY_MAX_MS, 2 * getattr(self, "_busy_wait", RAIL_REST_MS))
            self._job = self.nw.win.after(self._busy_wait, self._rested)    # (it ends without an event:
            return                                                       # each time a little later)
        self._busy_wait = RAIL_REST_MS
        typing = time.monotonic() - self._typed_at
        if typing < RAIL_TYPING_S:          # keys still coming: it waits for a pause (the user: a lag as it
            wait = round((RAIL_TYPING_S - typing) * 1000) + 50              # went mid-typing, the text
            self._job = self.nw.win.after(wait, self._rested)                # re-wrapping under the keys)
            return
        last = getattr(self.app, "_rail_swapped", 0.0)    # 5: many notes at once (start, the setting):
        now = time.monotonic()                              # one swap per STAGGER, not all in a tick
        if now - last < RAIL_STAGGER_S:
            self._job = self.nw.win.after(round(RAIL_STAGGER_S * 1000), self._rested)
            return
        self.app._rail_swapped = now
        self.hide()

    def _cancel(self):
        if self._job is not None:
            try:
                self.nw.win.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    # -- the swap
    def hide(self):
        self._swap(True)

    def show(self, cover=True):
        self._cancel()
        self._shown_at = time.monotonic()
        self._swap(False, cover)

    def armed(self) -> bool:
        """A rail button may act: not in the first RAIL_ARM_S after coming back (1: the click was
        meant for the text where the rail now is)."""
        return time.monotonic() - self._shown_at >= RAIL_ARM_S

    def _swap(self, hidden, cover=True):
        self._in_swap = getattr(self, "_in_swap", 0) + 1     # (a check meanwhile: just after, never inside)
        try:
            self._swap_now(hidden, cover)
        finally:
            self._in_swap -= 1

    def _swap_now(self, hidden, cover=True):
        """The rail out of the layout (the memo takes its room) or back. Smooth first (the user's
        call): the rail slides out to the side fading into the page (or in from it) while the date
        row and the text glide over by its width; the dot, - and x and the grip stay where they are.
        All of it is pictures moved on a canvas in a click-through window over the note (no layout
        a frame); then that window fades off the live note (RAIL_FADE_MS), which has re-wrapped under
        it. Reduced: at once too. Off: at once. Every note, see-through ones too (the slide is in the note's own window).
        (Below: what a picture in a window of its own did. A picture at its alpha over it would
        read more solid): at once."""
        nw = self.nw
        mode = self.app.clock.mode
        old = self._cover
        if (old is not None and getattr(old, "step", None) is not None and mode == "full"
                and animating(old.cv, "slide")):   # (fading: a layered window is not drawn again, the turn
                                                    # back froze its picture; a new swap instead, v1.2.7)
            self._reverse(old, hidden)      # turned back mid-slide: the same slide runs back, no jump
            return
        self._end_cover()
        wait = RAIL_FRESH_S - (time.monotonic() - getattr(self, "laid_at", 0.0))
        if (cover and mode != "off" and wait > 0 and not self.app.moving
                and not self.app.motion.drives(nw.pad.id) and time.monotonic() - self._typed_at > RAIL_TYPING_S):
            self._fresh_wait(wait, hidden)  # (just laid out: a picture now would show the old rail; at once
            return                          # instead, the rail popped in and out, the user's recording, v1.2.13:
                                            # the slide a moment later, when the note is painted again)
        use = (cover and mode != "off" and not self.app.moving
               and not self.app.motion.drives(nw.pad.id)    # (moving: its picture would stay behind, the user)
               and time.monotonic() - self._typed_at > RAIL_TYPING_S   # (typing: its picture hid the words)
               and time.monotonic() - getattr(self, "laid_at", 0.0) > RAIL_FRESH_S)   # (just laid out: its
                                                    # picture held the old rail, two rails sliding: the user)
        _log("swap start", "rest" if hidden else "back")
        before = self._shot() if use else None
        _log("shot taken")
        if before is not None and nw.edge == 0:     # the shot's corners outside the note's rounding are
            before = self._page_corners(before)     # black: its pieces slide, and carried them along
        geo = self._geometry() if before is not None else None
        rail_pic = None
        if before is not None and mode == "full" and geo is not None:
            if hidden:                      # (only the rail's strip is kept, for coming back: not the
                e, rw = geo[0], geo[1]      # whole note's picture, held per note for as long as it lives)
                rail_pic = before.crop((e, e, e + rw, before.size[1] - e))
                self._rail_cache = (rail_pic, (nw._rail_state, nw.colors.bg), before.size)
            else:
                cache = getattr(self, "_rail_cache", None)
                if (cache is not None and cache[1] == (nw._rail_state, nw.colors.bg)
                        and cache[2] == before.size):
                    rail_pic = cache[0]
        laid = False                        # (coming back without a kept picture of the rail: the fade
        self.hidden = hidden                # alone; one taken right after laying it out can show the old
                                            # layout, not painted yet: a strip of text sliding in)
        top = self._cover_window(before) if before is not None else None
        _log("cover up")
        _log("swap", "rest" if hidden else "back", "alpha", round(nw.pad.alpha, 3), "use", use,
             "shot", before is not None, "geo", geo is not None, "rail_pic", rail_pic is not None,
             "typed_ago", round(time.monotonic() - self._typed_at, 2),
             "laid_ago", round(time.monotonic() - getattr(self, "laid_at", 0.0), 2))
        if top is None:
            if not laid:
                self._relayout(hidden)
            return
        self._cover = top
        if rail_pic is None:                # Reduced (or no picture of the rail): the fade alone
            if not laid:
                self._relayout(hidden)
            self._fade_off(top)
            return
        top.relayout = None if laid else hidden  # (done once the slide is over, under the still cover)
        self._slide(top, before, rail_pic, geo, hidden)
        _log("slide begun")

    def _fresh_wait(self, wait, hidden):
        """Once the note has been painted since its last layout (RAIL_FRESH_S), the swap asked for:
        back, always (were the pointer gone again, it rests again as usual); a rest, if the note is
        still left alone."""
        job = getattr(self, "_fresh_job", None)
        if job is not None:
            try:
                self.nw.win.after_cancel(job)
            except tk.TclError:
                pass

        def again():
            self._fresh_job = None
            if self.nw._closing or hidden == self.hidden:
                return
            if hidden and not self.wanted():
                return
            self._swap(hidden)
            if not hidden:
                self.check()                # (the pointer gone again meanwhile: its rest is timed from now)
        try:
            self._fresh_job = self.nw.win.after(max(1, round(wait * 1000)), again)
        except tk.TclError:
            self._fresh_job = None

    def _relayout(self, hidden):
        """The note laid out for the rail in or out: packs or unpacks it, the date row and the pictures
        for the new width (pictures now, not 120 ms later)."""
        nw = self.nw
        self.hidden = hidden
        self.laid_at = time.monotonic()     # (a resize starting now takes no picture: not painted yet)
        try:
            nw.btn_color.rest(hidden)           # (the colour tab rests with the rail: the user's pick)
            nw._sized(nw.win.winfo_width(), nw.win.winfo_height())
        except tk.TclError:
            return False
        nw.bump_look()                      # (its cached shot shows the other rail now)
        if self._cover is None:             # no picture over it (a see-through note swaps at once): all of it
            winapi.invalidate(nw.win)       # painted again (now, and once its layout has settled: on the screen
            nw.win.after(40, self._repaint_late)    # the rail's strip kept the old text, v1.2.10). Its date row
                                            # moved by the rail's width and Windows
                                            # kept the old pixels, Tk redrawing only what it changed: the day
                                            # showed twice (the user, v1.2.10). Marked only: this runs inside
                                            # input handlers too (a resize's press ends a slide)
        for key, redo in (("image", nw.viewer.render), ("inline", getattr(nw, "_rescale_inline", None))):
            job = nw._jobs.pop(key, None)
            if job is not None and redo is not None:
                nw.win.after_cancel(job)
                redo()
        return True

    def _repaint_late(self):
        """After an instant swap, once laid out: the whole note painted again, and its see-through
        level set again so Windows composes it anew (a timer: never inside an input handler)."""
        nw = self.nw
        if nw._closing:
            return
        if self._cover is not None:         # (a slide over it since: it repaints when it ends)
            return
        try:                                # painted now, every child window (the rail's new ones too:
            winapi.paint_now(nw.win)        # only marked, the old date stayed where the rail came back on
            winapi.flush_drawing()          # a see-through note, the user's screenshot, v1.2.13); a timer,
            a = nw.pad.alpha                # never an input handler, so handling paint events here is safe
            if a < 0.999:                   # (a byte off, then its own: the same value again composes
                nw.win.attributes("-alpha", max(0.0, (round(a * 255) - RAIL_NUDGE + 0.25) / 255))  # nothing;
                                                                                        # a changed one does)
                nw.win.attributes("-alpha", a)
        except (tk.TclError, ValueError):
            pass

    # -- the text at the other width, made ahead (its new line breaks blend in during the slide)
    def _wrap_soon(self, ms=0):
        self._after("wrap", ms, lambda: self.app.clock.quiet(self._warm_wrap))

    def _wrap_target(self, hidden=None):
        """(key, its width): the memo text as it shows, and the width the next swap gives it (wider by
        the rail as it rests, narrower as it comes back); None where no picture is made: the setting
        off, a page or folded, or embedded widgets (a copy of the text cannot show them)."""
        nw = self.nw
        hidden = self.hidden if hidden is None else hidden     # (the rail as it is before the swap)
        try:
            if (not self.app.prefs.rail_hide or nw.view != "home" or nw.pad.collapsed or nw._closing
                    or not nw.body.winfo_ismapped() or nw.body.window_names() or nw.body.image_names()):
                return None
            w, h = nw.body.winfo_width(), nw.body.winfo_height()
            rw = self.app.px(RAIL_W)
            target = w + rw if not hidden else w - rw
            if w < 20 or h < 20 or target < 20:
                return None
            b = nw.body                     # (what its picture shows: the text, its look, size and scroll;
            text = b.get("1.0", "end-1c")   # not the note's look version, which a hover's light bumps too:
            return ((hash(text), str(b.cget("font")), str(b.cget("fg")), str(b.cget("bg")), w, h, target,
                     b.index("@0,0"), hidden), target)   # it missed 7 slides of 8, the user's log, v1.2.13)
        except tk.TclError:
            return None

    def _warm_wrap(self):
        """An unseen copy of the memo text (a peer: the same text and tags) at the other widths, under the
        note at 1/255 opacity; its picture at each width kept for the next slide (if it is of this text:
        _wrap_pic_matches), and the copy gone. v1.2.26: one copy, inside the note's own box, laid out at
        one width a quiet moment and captured there (the 19 copies stacked made a window 19 note heights
        tall below the note: the user's recording showed it there, faintly, and it took the clicks)."""
        got = self._wrap_target()
        if got is None or self._cover is not None or self.app.moving:
            return
        key, target = got
        if (getattr(self, "_wrap_pics", None) or (None,))[0] == key or getattr(self, "_wrap_top", None) is not None:
            return
        nw, b = self.nw, self.nw.body
        w0 = b.winfo_width()
        step = max(1, self.app.px(RAIL_REFLOW_STEP))   # (every few px from the old width to the new, the new last)
        sign = 1 if target > w0 else -1
        widths = list(range(w0 + sign * step, target, sign * step)) + [target]
        try:
            h, wide = b.winfo_height(), max(widths)
            win = nw.win
            x = max(win.winfo_rootx(), b.winfo_rootx() + w0 - wide)    # (right-aligned with the text: a wider
            y = b.winfo_rooty()                                         # one takes the rail's place, in the note)
            top = tk.Toplevel(win)
            top.withdraw()
            top.overrideredirect(True)
            top.geometry(f"{wide}x{h}+{x}+{y}")
            top.attributes("-alpha", 1 / 255)   # (drawn as any window, never seen: 0.4 %, under the note; a
            top.deiconify()                     # cloaked copy gave a picture of the screen there on the
            top.lower(win)                      # user's, a second rail, v1.2.13)
            path = top._w + ".wrap"
            b.peer_create(path)
            for opt in ("font", "padx", "pady", "spacing1", "spacing2", "spacing3", "wrap", "bg", "fg",
                        "borderwidth", "highlightthickness", "relief", "tabs"):
                top.tk.call(path, "configure", f"-{opt}", b.cget(opt))
            top.tk.call(path, "configure", "-insertwidth", 0)
        except tk.TclError:
            return
        self._wrap_top = top
        pics = []
        try:                                # (the text's own background: a narrower picture is the same
            bg = tuple(c // 257 for c in win.winfo_rgb(b.cget("bg")))     # as a wider one there)
        except tk.TclError:
            bg = (255, 255, 255)
        seen = {"n": 0, "last": None}       # (widths taken; the last kept, at the widest's size)

        def gone():
            if self._wrap_top is top:
                self._wrap_top = None
            try:
                top.destroy()
            except tk.TclError:
                pass

        def take_next():                    # one width laid out and captured a quiet moment (v1.2.16: all 19
            if self._wrap_top is not top:   # at once held the app 94-122 ms, traced); input runs between them
                return
            if self._cover is not None or self.app.moving or (self._wrap_target() or (None,))[0] != key:
                gone()
                return
            i = seen["n"]                   # (the widths taken so far: fewer are kept)
            try:
                top.tk.call("place", path, "-x", 0, "-y", 0, "-width", widths[i], "-height", h)
                top.update_idletasks()
                top.tk.call(path, "sync")       # (its line heights at this width now: Tk updates them on a
                top.tk.call(path, "yview", key[7])  # timer, which idle tasks do not run; taken at once,
                                                    # a busy app scrolled it a little off, v1.2.26)
                top.update_idletasks()
                winapi.paint_now(top)
                img = capture(top, drawn=True)          # (its own drawing: ~4x quicker than PrintWindow)
            except tk.TclError:
                gone()
                return
            if img is None or img.size != (wide, h):
                gone()
                return
            pic = img.crop((0, 0, widths[i], h))
            seen["n"] += 1
            whole = Image.new("RGB", (wide, h), bg)
            whole.paste(pic, (0, 0))
            final = seen["n"] == len(widths)
            if seen["last"] is None or final or ImageChops.difference(seen["last"], whole).getbbox() is not None:
                pics.append((widths[i], pic))   # (only where a word moves to another line, and the last width:
                seen["last"] = whole            # the slide uses no other; all 19 were 7 MB a note, v1.2.34)
            if final:
                self._wrap_pics = (key, pics)
                gone()
                return
            self.app.clock.quiet(take_next)
        if self._after("wrap_paint", RAIL_WRAP_PAINT_MS,      # (its first paint once it is on the screen, then
                       lambda: self.app.clock.quiet(take_next)) is None:   # a width at a time; never in a motion's frames)
            gone()

    def _reflowed(self, reflow, k):
        """Live re-flow: the text as it breaks at this frame's width (pictures made ahead). A word moving to
        the next line fades across over RAIL_HOP_PX of travel, centred on where it no longer fits."""
        w0, hops, w1 = reflow
        sign = 1 if w1 >= w0 else -1
        w_now = w0 + (w1 - w0) * k
        i = 0                               # (the last hop reached)
        for j, (width, _f) in enumerate(hops):
            if (width - w_now) * sign <= 0:
                i = j
        current = hops[i][1]
        half = self.app.px(RAIL_HOP_PX) / 2
        if i + 1 < len(hops):               # the next hop close ahead: fading towards it already
            ahead = (hops[i + 1][0] - w_now) * sign
            if ahead < half:
                t = 0.5 * (1 - ahead / half)
                return Image.blend(current, hops[i + 1][1], t * t * (3 - 2 * t))
        if i > 0:                           # the last hop just passed: still finishing its fade
            past = (w_now - hops[i][0]) * sign
            if past < half:
                t = 0.5 + 0.5 * past / half
                return Image.blend(hops[i - 1][1], current, t * t * (3 - 2 * t))
        return current

    @staticmethod
    def _wrap_pic_matches(pic, body_img, bx, by) -> bool:
        """The picture made ahead is of this text: its first line starts as the live text's does (the
        same characters at any width). A picture of anything else (a second rail beside the first, the
        user's screenshot, v1.2.13) is never blended in."""
        cw = min(60, pic.width, body_img.width - bx)
        lh = min(18, pic.height, body_img.height - by)
        if cw < 10 or lh < 8 or bx < 0 or by < 0:
            return False
        from PIL import ImageChops, ImageStat
        a = pic.crop((0, 0, cw, lh)).convert("L")
        b = body_img.crop((bx, by, bx + cw, by + lh)).convert("L")
        if ImageStat.Stat(a).stddev[0] < 3:         # (blank: nothing drawn in it)
            return False
        return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 6

    def _present(self):
        """A slide's frame drawn by Tk: handed to Windows now (GdiFlush), and a see-through note
        composed anew (_recompose). Unflushed, frames came every ~70 ms, in pieces (the user's
        recording, v1.2.13)."""
        _log("present")
        winapi.flush_drawing()
        if self.nw.pad.alpha < 0.999:
            self._recompose()

    def _recompose(self):
        """A see-through note's window shown anew on the screen: Windows composes a layered window
        again only when its alpha is set, not when what is drawn in it changes, so a slide drawn in it
        showed one frame and then the end (the user's recording, v1.2.13). Its alpha set again, the
        same, after each frame is drawn."""
        nw = self.nw
        if nw._closing:
            return
        self._nudge = not getattr(self, "_nudge", False)    # (a byte apart each time: the same value again
        own = round(nw.pad.alpha * 255)                     # composes nothing)
        try:
            nw.win.attributes("-alpha", max(0.0, (own - (RAIL_NUDGE if self._nudge else 0) + 0.25) / 255))
        except tk.TclError:                                 # (bytes UNDER, then its own: on the user's screen
            pass                                            # a byte over showed nothing, and the rail's going
                                                            # never showed, v1.2.14 recordings)

    def _slid(self, top):
        """The slide is over: the note is laid out under the cover (holding still at its last frame,
        so nothing that moves waits on it), then the cover fades off it."""
        if self._cover is not top:
            return
        if getattr(top, "relayout", None) is not None:
            hidden, top.relayout = top.relayout, None
            self._relayout(hidden)
        self._fade_off(top)

    def _reverse(self, top, hidden):
        """A swap the other way while the slide (or its fade) still shows: the layout goes back under
        the cover, and the slide runs back from where it is to where it started."""
        stop_animation(top.cv, "slide")
        if getattr(top, "relayout", None) is not None:
            top.relayout = None             # (the slide had not laid it out yet: laid out as it was, under the
            self._relayout(hidden)          # picture; a layout pass meanwhile took the state it was going to,
                                            # and the slide back ended with the rail missing, v1.2.14)
        elif not self._relayout(hidden):
            return
        k0 = top.k
        ms = RAIL_SHOW_MS if hidden else RAIL_HIDE_MS   # (back the way it came: that direction's pace)
        animate(top.cv, "slide", max(1, round(ms * k0)), lambda t: top.step and top.step(k0 * (1 - t)),
                lambda: self._fade_off(top), ease=lambda t: t, kind="move")

    def _tab_fade(self, before, page):
        """The colour tab's spot, fading from the tab to the page (indexed like the rail's ramp: 0
        shown, last gone): ((x, y), [RGB pictures]), or (None, None) where the note has no tab."""
        nw, top = self.nw, self._cover
        b = getattr(self, "_tab_box", None)
        if b is None or top is None:
            return None, None
        from ui_common import TAB_H, TAB_W, tab_image
        x0, y0, x1, y1 = b
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            return None, None
        px = self.app.px
        bg = tuple(c // 257 for c in nw.win.winfo_rgb(page))
        off = Image.new("RGBA", (w, h), bg + (255,))
        tw, th = px(TAB_W), min(px(TAB_H), h)
        tab = tab_image(tw, th, nw.btn_color._fill)
        alpha = tab.getchannel("A")
        # it draws up into the note's top edge as it fades (and down from it, fading in): in step with the
        # rail, from the same progress (the user's call). A picture a pixel of travel, so it never jumps
        steps = max(RAIL_STEPS, th + 1)
        ramp = []
        for i in range(steps):
            k = i / (steps - 1)
            frame = off.copy()
            shift = round(th * k)
            if shift < th:
                piece = tab.crop((0, shift, tw, th))
                piece.putalpha(alpha.crop((0, shift, tw, th)).point(lambda a, f=1 - k: round(a * f)))
                frame.alpha_composite(piece, ((w - tw) // 2, 0))
            ramp.append(frame.convert("RGB"))
        return (x0, y0), ramp

    def _page_corners(self, shot):
        """``shot`` with its four corners outside the note's rounding (DWM's, black in a capture) in
        the page colour: the pieces cut from it slide, and their black corners showed inside the note
        (the user: black edges while the rail moved)."""
        page = tuple(c // 257 for c in self.nw.win.winfo_rgb(self.nw.colors.bg))
        return fill_corners(shot.copy(), self.app.px(8) + 1, page)

    def _shot(self):
        """The note as it shows: the shot cache's picture when it is current (taken ahead, when idle,
        with the pointer away), else one taken now (~13 ms in the swap's first frame: with several
        notes resting one after another their slides missed frames, the user, v1.2.13)."""
        nw = self.nw
        try:
            if not nw.win.winfo_ismapped() or nw.win.state() != "normal":
                return None
            shot = self.app.shots.peek(nw) if not self._hovered() else None
            if shot is None:
                shot = self.app.shots.fresh(nw, keep=bool(self.app.prefs.rail_hide))
        except (tk.TclError, ValueError, OSError):
            return None
        if shot is None:
            return None
        return shot if shot.mode == "RGB" else shot.convert("RGB")     # (only crops are taken from it: shared)

    def _geometry(self):
        """Where things are now, in the window's pixels: (edge, rail width, the top bar's bottom, the
        left of the right-hand piece (the dot, -, x), the grip's box or None)."""
        nw, px = self.nw, self.app.px
        try:
            wx, wy = nw.win.winfo_rootx(), nw.win.winfo_rooty()

            def box(w):
                x, y = w.winfo_rootx() - wx, w.winfo_rooty() - wy
                return x, y, x + w.winfo_width(), y + w.winfo_height()
            right = next((box(b)[0] for b in (nw.btn_color, nw.btn_min, nw.btn_close) if b.winfo_ismapped()),
                         nw.win.winfo_width() - nw.edge)
            grip = box(nw.grip) if nw.grip.winfo_ismapped() else None
            self._tab_box = box(nw.btn_color) if nw.btn_color.winfo_ismapped() else None
            return nw.edge, px(RAIL_W), box(nw.bar)[3], right, grip
        except tk.TclError:
            return None

    def _cover_window(self, shot):
        """A canvas over the whole note, in the note's own window, showing ``shot`` (the note as it is:
        nothing changes on the screen as it comes). Drawn in the note's window it is as see-through as
        the note, its corners and shadow the note's own (DWM's), and there is no second window to hand
        over to and back (v1.2.13: a window of its own showed both at the hand-off on the screen)."""
        nw = self.nw
        try:
            w, h = shot.size
            cv = tk.Canvas(nw.win, bd=0, highlightthickness=0, width=w, height=h, bg=nw.colors.bg)
            cv.cv = cv                      # (the slide's owner, as before)
            cv.photos = [ImageTk.PhotoImage(shot, master=cv)]
            cv.create_image(0, 0, anchor="nw", image=cv.photos[0])
            cv.place(x=0, y=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(cv)
            cv.bind("<ButtonPress>", self._cover_press)     # (a press on it ends the slide: v1.2.7)
            cv.update_idletasks()
            winapi.paint_now(nw.win)        # (painted now: a window just shown is white until it is, a pop at
            winapi.flush_drawing()          # the slide's start; swaps start in timers, never in a handler)
            return cv
        except (tk.TclError, ValueError, OSError):
            return None

    def _cover_press(self, event):
        """A press on the sliding picture (it is not click-through while it slides): the slide ends, the
        note laid out as the rail now is, and the press goes to what is under it. The picture's window
        stays, unseen, till the button is let go: Windows sends the rest of the gesture (its moves and
        its release) to the window pressed, and with it gone a resize or a drag begun here never ended,
        the note left as its picture (the user, v1.2.10). It passes them on."""
        x, y, num = event.x_root, event.y_root, event.num
        cover = self._cover
        cv = getattr(cover, "cv", None) if cover is not None else None   # (before _end_cover lets go of it)
        self._cover = None                  # (ended below, its window kept to carry the gesture)
        nw = self.nw
        if cover is not None:
            self._cover = cover
            try:
                tk.Misc.lower(cover)                # (under the note's widgets: unseen; it still has the pointer)
            except tk.TclError:
                pass
            keep, cover.destroy = cover.destroy, (lambda: None)     # (_end_cover: not its window yet)
            self._give_up_rest(cover)
            self._end_cover()
            cover.destroy = keep
        under = None
        try:
            nw.win.update_idletasks()
            under = nw.win.winfo_containing(x, y)
            if under is not None and not self._mine(under.winfo_toplevel()):
                under = None
            if under is not None:
                under.event_generate(f"<ButtonPress-{num}>", x=x - under.winfo_rootx(),
                                     y=y - under.winfo_rooty(), rootx=x, rooty=y, when="now")
        except tk.TclError:
            under = None
        if cover is None or cv is None:
            return

        def send(seq, e):
            try:
                if under is not None and under.winfo_exists():
                    under.event_generate(seq, x=e.x_root - under.winfo_rootx(), y=e.y_root - under.winfo_rooty(),
                                         rootx=e.x_root, rooty=e.y_root, state=e.state, when="now")
            except tk.TclError:
                pass

        def release(e):
            send(f"<ButtonRelease-{num}>", e)
            try:
                cover.destroy()
            except tk.TclError:
                pass
        try:
            cv.bind(f"<B{num}-Motion>", lambda e: send(f"<B{num}-Motion>", e))
            cv.bind(f"<ButtonRelease-{num}>", release)
        except tk.TclError:
            pass

    @staticmethod
    def _moving_text(before, box, grip, page):
        """The text's part of ``before`` (``box``), which slides by the rail's width. The grip stays
        put (its own piece, on top): its spot here is the page, or a second grip slides along with
        the text and stays on through the fade (the user saw it)."""
        img = before.crop(box)
        if grip is not None:
            gw, gh = grip[2] - grip[0], grip[3] - grip[1]
            if gw > 0 and gh > 0:
                img.paste(Image.new("RGB", (gw, gh), page), (grip[0] - box[0], grip[1] - box[1]))
        return img

    def _slide(self, top, before, rail_pic, geo, hidden):
        """The pieces of ``before`` on the cover, moved over RAIL_HIDE_MS or RAIL_SHOW_MS: the rail (``rail_pic``)
        out to the left fading into the page, or in from it; the date row and the text by the rail's
        width; the right-hand piece and the grip still. Each frame is one picture, composed whole and
        pasted into the canvas's one image (pieces moved one by one left parts of old frames on a
        see-through note's screen: the date twice, the user, v1.2.13). Then the canvas goes."""
        nw, cv = self.nw, top.cv
        e, rw, row, right, grip = geo
        w, h = before.size
        page_rgb = tuple(c // 257 for c in nw.win.winfo_rgb(nw.colors.bg))
        left = e + rw if hidden else e          # where the moving pieces start, in ``before``
        rail = rail_pic                         # (the rail's strip: e, e to e + rw, h - e)
        solid = Image.new("RGB", rail.size, page_rgb)
        ramp = {}                               # (blended as the slide reaches each step: none up front)

        def faded(i):
            if i not in ramp:
                ramp[i] = Image.blend(rail, solid, i / (RAIL_STEPS - 1))
            return ramp[i]
        bar_img = before.crop((left, e, right, row))
        body_img = self._moving_text(before, (left, row, w - e, h - e), grip, page_rgb)
        still = [(before.crop((right, e, w - e, row)), (right, e))]     # the tab, -, x stay
        if grip is not None:
            still.append((before.crop(grip), (grip[0], grip[1])))       # the grip stays
        tab_at, tab_ramp = self._tab_fade(before, nw.colors.bg)         # (the tab fades with the rail)
        frame_rgb = tuple(c // 257 for c in nw.win.winfo_rgb(nw.colors.frame)) if e else None
        sign = -1 if hidden else 1
        reflow = None                           # (the text re-flowing as its width changes: (w0, hops, w1))
        got, pics = self._wrap_target(not hidden), getattr(self, "_wrap_pics", None)  # (self.hidden is the new
        if got is not None and pics is not None and pics[0] == got[0]:              # state by now: the old one)
            try:
                bx = nw.body.winfo_rootx() - nw.win.winfo_rootx() - left    # (the text's box in body_img)
                by = nw.body.winfo_rooty() - nw.win.winfo_rooty() - row
                bw, bh = nw.body.winfo_width(), nw.body.winfo_height()
                last = pics[1][-1][1]
                if not self._wrap_pic_matches(last, body_img, bx, by):
                    raise ValueError("not a picture of this text")     # (never used: the slide as before)
                size = (max(body_img.width, bx + max(im.width for _w, im in pics[1])), body_img.height)
                old = Image.new("RGB", size, page_rgb)
                old.paste(body_img, (0, 0))
                blank = old.copy()                  # (the text's box empty, each width's text put in it)
                ImageDraw.Draw(blank).rectangle((bx, by, size[0] - 1, by + bh - 1), fill=page_rgb)
                hops = [(bw, old)]                  # (where the text's picture changes: a word hops lines)
                for width, im in pics[1]:
                    f = blank.copy()
                    f.paste(im, (bx, by))
                    if ImageChops.difference(hops[-1][1], f).getbbox() is not None:
                        hops.append((width, f))
                reflow = (bw, hops, pics[1][-1][0])
            except (tk.TclError, ValueError) as err:
                _log("reflow refused", err)
                reflow = None
        _log("reflow", "used" if reflow is not None else "not used")
        photo = ImageTk.PhotoImage(before, master=cv)   # (one picture, painted anew whole each frame)
        top.photos.append(photo)
        cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=photo)

        def step(k):
            top.k = k                                              # (where it is: a turn back runs from here)
            top.frames = getattr(top, "frames", 0) + 1
            d = round(sign * rw * k)
            out = k if hidden else 1 - k                           # 0: the rail as it is, 1: gone
            img = Image.new("RGB", (w, h), page_rgb)
            img.paste(faded(min(RAIL_STEPS - 1, round(out * (RAIL_STEPS - 1)))), (e - round(rw * out), e))
            img.paste(bar_img, (left + d, e))                      # in from the left, out to the left (the
            if reflow is None:                                     # user's call): beside the text, never over it
                img.paste(body_img, (left + d, row))
            else:                                                  # its lines as they break at this frame's width
                body = self._reflowed(reflow, k)
                img.paste(body.crop((0, 0, min(body.width, w - e - (left + d)), body.height)), (left + d, row))
            for piece, at in still:
                img.paste(piece, at)
            if tab_at is not None:
                last = len(tab_ramp) - 1           # (up into the top edge with the rail's going, down with it)
                img.paste(tab_ramp[min(last, round(out * last))], tab_at)
            if frame_rgb is not None:                              # the window's own edge, kept on top
                ImageDraw.Draw(img).rectangle((0, 0, w - 1, h - 1), outline=frame_rgb, width=e)
            photo.paste(img)
            self._in_swap = getattr(self, "_in_swap", 0) + 1     # (a check in the idle work below: just after)
            try:                                    # drawn and on the screen in this tick: an idle callback
                cv.update_idletasks()               # waited while the mouse moved (events all the time), and
            except tk.TclError:                     # coming back mid-fade the slide stood still, then the rail
                return                              # was just there (the user, v1.2.14)
            finally:
                self._in_swap -= 1
            self._present()
            _log("step", round(k, 3))
        top.step = step
        top.frames = 0                      # (its first frame is the clock's, at once: v1.2.26, one more here
                                            # drew the whole note twice before it moved)
        animate(cv, "slide", RAIL_HIDE_MS if hidden else RAIL_SHOW_MS, step, lambda: self._slid(top),
                ease=anim.smoothstep, kind="move")

    def _fade_off(self, top):
        """The slide is over and the note laid out under it: the canvas goes, the live note shows (in
        one window, one paint: nothing in between)."""
        _log("end")
        if self._cover is not top or self.nw._closing:      # (closing: it fades with the note)
            return
        self._end_cover(paint=True)         # (the slide's own end: a timer, painting now is safe)

    def _end_cover(self, paint=False):
        """The slide's canvas goes and the live note shows, laid out as the rail now is. ``paint``
        (a slide's own end, a timer): painted at once, every child window, as the canvas goes: the
        rail's buttons cannot paint under it, and for a frame the old date showed where the + is (the
        user, v1.2.13). Else (inside a key or a press: no window events handled there) marked to be
        painted, and painted for real 40 ms later (_repaint_late)."""
        cover, self._cover = self._cover, None
        if cover is not None:
            stop_animation(cover, "alpha")
            cv = getattr(cover, "cv", None)
            if cv is not None:              # its slide (or a turn back) stops too: it would call a step
                stop_animation(cv, "slide")     # let go of below (error.log, 12:52)
            pending = getattr(cover, "relayout", None)
            if pending is not None and not self.nw._closing:    # cut short mid-slide (a drag, a minimize):
                cover.relayout = None                           # the note laid out as the rail now is
                self._relayout(pending)
            for name in ("photos", "step", "cv"):   # (they point back at it: a cycle the idle collect
                if hasattr(cover, name):            # frees late; its pictures go now)
                    setattr(cover, name, None)
            nw = self.nw
            if paint and not nw._closing:   # (its own end, a timer) the note laid out while the canvas still
                try:                        # covers it, the canvas put behind it (what is not painted yet
                    nw.win.update_idletasks()       # still shows the slide's last frame, the note's look:
                    tk.Misc.lower(cover)            # taken away first, the rail's new buttons showed white
                    winapi.paint_now(nw.win)        # and the old date for a frame, the user, v1.2.13), the
                except tk.TclError:                 # note painted, and only then the canvas goes
                    pass
            try:
                cover.destroy()
            except tk.TclError:
                pass
            if not nw._closing:             # the whole note painted again, now and once laid out, and
                try:                        # composed anew (its alpha set again, exactly its own): with
                    if nw.pad.alpha < 0.999:        # the canvas gone, Windows kept the old rail's and
                        nw.win.attributes("-alpha", max(0.0, (round(nw.pad.alpha * 255) - RAIL_NUDGE + 0.25) / 255))
                        nw.win.attributes("-alpha", nw.pad.alpha)   # date's pixels on a see-through note:
                                                    # (bytes under, then its own: shown at once, whatever the
                                                    # last frame left; its own again showed nothing new
                                                    # till the late repaint, 40 ms: the user's "refresh")
                    if not paint:                   # the next slide's picture had the date twice (the
                        nw.win.update_idletasks()   # user, v1.2.13; v1.2.10's instant swap does the same)
                        winapi.invalidate(nw.win)   # (inside a key or a press: marked only)
                    winapi.flush_drawing()
                    nw.win.after(40, self._repaint_late)
                except tk.TclError:
                    pass
                self.laid_at = time.monotonic()     # (the next picture waits for that paint: RAIL_FRESH_S)
                self._wrap_soon(RAIL_WRAP_PAINT_MS)  # (the text at the next swap's width, made ahead)

    def recolor(self):
        """(The note's colours changed: nothing kept here depends on them any more.)"""

    def close(self):
        self._closed = True
        self._cancel()
        self._cancel_timers()
        self._end_cover()
        self._rail_cache = None
        self._wrap_pics = None              # (19 pictures of the text, 4-15 MB: v1.2.26)
        try:                                # (a class binding is the app's: it kept the closed note alive)
            self.nw.win.unbind_class(self._key_tag, "<KeyPress>")
        except (AttributeError, tk.TclError):
            pass
