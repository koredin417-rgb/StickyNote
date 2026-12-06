"""Shared pieces of the Sticky Note UI: text and entry helpers, menus; and, through its parts
(ui_tokens, ui_color, ui_pictures, ui_motion, ui_widgets), constants, colours, pictures, motion
and small widgets."""
from __future__ import annotations

from ui_widgets import *  # noqa: F401,F403  (its parts: ui_tokens, ui_color, ui_pictures, ui_motion, ui_widgets; v1.2.23)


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

    def alpha(self, value, all_on, on_move, on_all, paper=None) -> PopupMenu:
        """Under the swatches (v1.2.19, the user's place for it): the transparency slider at ``value``
        and "Apply to all notes" (``all_on``). A move calls ``on_move(percent)``, a click on the switch
        ``on_all(on)``; neither closes the menu. ``paper``: the note's own colour, its glass tint (the
        menu is in the theme's)."""
        self._alpha = (value, all_on, on_move, on_all, paper)
        return self

    def _alpha_row(self, body, c):
        px = self.app.px
        value, all_on, on_move, on_all, paper = self._alpha
        tk.Frame(body, bg=c.border, height=1).pack(fill="x", padx=px(8), pady=(0, px(4)))
        box = tk.Frame(body, bg=c.bg, bd=0)
        box.pack(fill="x", padx=px(10), pady=(0, px(4)))
        head = tk.Frame(box, bg=c.bg, bd=0)
        head.pack(fill="x")
        tk.Label(head, text=tr("set_transparency"), bg=c.bg, fg=c.fg, font=(UI_FONT, 9), bd=0).pack(side="left")
        shown = self.alpha_value = tk.Label(head, bg=c.bg, bd=0, font=(UI_FONT, 9),    # (C1, 2026-12-07: quiet
                                            fg=_mix(head, c.muted, c.fg, 0.45))        # text, no pill)
        shown.pack(side="right")

        def moved(v):
            shown.configure(text=f"{v}%")
            on_move(v)
        shown.configure(text=f"{value}%")
        slider = self.alpha_slider = Slider(box, self.app, 0, 90, moved)
        slider.configure(width=px(100))     # (the menu as wide as its colours; a Canvas asks 378 px)
        slider.recolor(c, paper)
        slider.set(value)
        slider.pack(fill="x", pady=(px(2), 0))
        ink = readable(box, c.fg, c.bg, TEXT_CONTRAST)
        off = readable(box, c.muted, c.bg, MARK_CONTRAST)

        def paint(on):                      # (as Settings' switches: on an ink track, off a ring)
            check.set(on, ink if on else off, c.bg, c.bg, ink)

        def toggled(on):
            on_all(on)
            paint(on)
        check = self.alpha_check = ToggleRow(box, self.app, tr("alpha_all"), toggled)
        paint(all_on)
        check.pack(anchor="w", pady=(px(6), 0))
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
