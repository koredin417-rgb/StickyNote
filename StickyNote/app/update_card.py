"""A newer version is out: a small card beside the note's Settings (gear) button, once per version. It asks
"Update now?" (v1.2.21, the user's ask): Update installs at once, no page opened, and the card says how it
goes (downloading, installing, or what went wrong, with Update again); Later (or x) closes it and puts the
red dot on the gear until the update is in. It never takes the keys (it comes on its own, maybe while
the user types), and it follows the note when the note moves."""
from __future__ import annotations

import tkinter as tk

import version
import winapi
from texts import tr
from ui_common import (GLYPH, MENU_DROP, UI_FONT, FlatButton, IconButton, menu_in, menu_out, ui_font)

CARD_W = 210                    # px at 100 %
KEEP_ON_TOP_MS = 200            # how often it looks whether a note went over it (v1.2.31)


class UpdateCard:
    def __init__(self, nw, new_version: str):
        self.nw, self.app, self.version = nw, nw.app, new_version
        px, c = self.app.px, self.app.theme_colors()      # (the main theme colour, as the menus)
        self.colors = c
        top = self.top = tk.Toplevel(nw.win)
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg=c.border)
        body = self.body = tk.Frame(top, bg=c.bg, bd=0)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(body, bg=c.bg, bd=0)
        head.pack(fill="x", padx=(px(12), px(4)), pady=(px(8), 0))
        self.close_button = IconButton(head, self.app, GLYPH["close"], self.later, tr("upd_card_close"),
                                       width=22, height=22, box=10)
        self.close_button.recolor(c)
        self.close_button.pack(side="right", anchor="n")
        self.title = tk.Label(head, text=tr("upd_card_title", v=new_version), bg=c.bg, fg=c.fg, anchor="w",
                              justify="left", font=ui_font(10, True), wraplength=px(CARD_W - 50))
        self.title.pack(side="left", fill="x", expand=True)
        self.words = tk.Label(body, text=tr("upd_card_ask", v=version.VERSION), bg=c.bg, fg=c.muted_text,
                              anchor="w", justify="left", font=(UI_FONT, 9), wraplength=px(CARD_W - 24))
        self.words.pack(fill="x", padx=px(12), pady=(px(2), px(8)))
        self.buttons = tk.Frame(body, bg=c.bg, bd=0)
        self.buttons.pack(fill="x", padx=px(12), pady=(0, px(10)))
        self.update_button = FlatButton(self.buttons, tr("upd_card_update"), self.update)
        self.later_button = FlatButton(self.buttons, tr("upd_later"), self.later)
        for b in (self.update_button, self.later_button):
            b.recolor(c)
            b.pack(side="left", padx=(0, px(6)))
        top.update_idletasks()
        self.w, self.h = max(px(CARD_W), top.winfo_reqwidth()), top.winfo_reqheight()
        x, y = self._spot()
        menu_in(top, x, y, self.w, self.h, px(MENU_DROP))
        winapi.set_owner(top, nw.win)   # above its note always (v1.2.30: brought back, the note went over
        top.attributes("-topmost", True)    # it), and above every note kept on top too (v1.2.31, the user)
        try:                            # Windows 11: rounded, with the menus' soft shadow
            if winapi.round_corners(top, small=True):
                top.configure(bg=c.bg)
                body.pack_configure(padx=0, pady=0)
        except tk.TclError:
            pass
        self._follow_id = nw.win.bind("<Configure>", lambda e: e.widget is nw.win and self._follow(), add="+")
        self._on_top_job = top.after(KEEP_ON_TOP_MS, self._keep_on_top)
                                        # (the note moved: it comes along; its widgets' own Configure reach
                                        # this binding too, and each laid out the card again: v1.2.26)

    def _spot(self):
        """Beside the gear, their bottoms in line (the side with room); the note's lower corner when
        the rail rests (the gear is hidden); inside the screen."""
        nw, px = self.nw, self.app.px
        gear = nw.btn_settings
        if gear.winfo_ismapped():
            gx, gy, gw, gh = gear.winfo_rootx(), gear.winfo_rooty(), gear.winfo_width(), gear.winfo_height()
            x, y = gx + gw + px(6), gy + gh - self.h
        else:
            x = nw.win.winfo_rootx() + px(8)
            y = nw.win.winfo_rooty() + nw.win.winfo_height() - self.h - px(8)
            gx = x
        area = self.app.area_of((x, y, x, y))
        if x + self.w > area[2]:
            x = max(area[0], gx - self.w - px(6))
        return int(x), int(max(area[1], min(y, area[3] - self.h)))

    def _keep_on_top(self):
        """Above every note, kept-on-top ones too (v1.2.31, the user): two windows on top, the one
        brought forward last is above, so a pinned note clicked or brought back went over the card. A
        few times a second it looks, and comes forward if one of the app's windows is above it."""
        top = self.top
        if top is None:
            return
        try:
            mine = []
            for w in self.app.windows.values():
                mine.append(w.win)
                if w.calendar is not None:
                    mine.append(w.calendar.top)
            if top.winfo_ismapped() and winapi.under_any(top, mine):
                top.lift()
            self._on_top_job = top.after(KEEP_ON_TOP_MS, self._keep_on_top)
        except tk.TclError:
            pass

    def _follow(self):
        if self.top is None:
            return
        try:
            self.top.update_idletasks()     # (its words may have grown: a longer error)
            self.h = self.top.winfo_reqheight()
            x, y = self._spot()
            self.top.geometry(f"{self.w}x{self.h}+{x}+{y}")
        except tk.TclError:
            pass

    def update(self):
        """Update: installs at once (the installer closes the app and opens the new version). A copy that
        cannot update itself (run from the repo or an unzipped folder) opens the Update page, which
        says so."""
        u = self.app.updater
        if not u.can_install:
            self.close()
            self.nw.show_update()
            return
        if self._sync not in u.listeners:
            u.listeners.append(self._sync)
        self.app.update_install()
        self._sync()

    def _sync(self):
        """How the install goes: downloading n %, installing, or what went wrong (Update again)."""
        if self.top is None:
            return
        u = self.app.updater
        text = {"downloading": lambda: tr("upd_downloading", pct=round(u.progress * 100)),
                "installing": lambda: tr("upd_installing"),
                "error": lambda: tr(u.error, e=u.error_detail) if u.error else ""}.get(u.state, lambda: None)()
        if text is None:
            return
        busy = u.state in ("downloading", "installing")
        try:
            self.words.configure(text=text, fg=self.colors.danger if u.state == "error" else self.colors.muted_text)
            if busy and self.buttons.winfo_manager():
                self.buttons.pack_forget()
            elif not busy and not self.buttons.winfo_manager():
                self.buttons.pack(fill="x", padx=self.app.px(12), pady=(0, self.app.px(10)))
        except tk.TclError:                 # (gone with its note: it stops listening; an error here stopped
            self.close()                    # the app's update polling, v1.2.26)
            return
        self._follow()

    def later(self):
        """Later (or x): it goes, and the gear's red dot reminds until the update is in."""
        self.close()
        self.app.update_later()

    def close(self):
        top, self.top = self.top, None
        if self.nw.update_card is self:
            self.nw.update_card = None
        try:
            self.app.updater.listeners.remove(self._sync)
        except ValueError:
            pass
        if top is not None:                 # (v1.2.32: its note's <Configure> handler and the on-top
            try:                            # check went on after it closed)
                top.after_cancel(self._on_top_job)
                self.nw.win.unbind("<Configure>", self._follow_id)
            except (tk.TclError, AttributeError):
                pass
            menu_out(top)
