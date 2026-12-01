"""A note's text: pictures in it, edits and their sync, formats and to-do lines, part of
NoteWindow (split from ui_note.py, v1.2.22)."""
from __future__ import annotations

import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox

import perf
from store import MARK_KINDS
from texts import tr
from ui_picture import *  # noqa: F401,F403  (the parts before this one)

TYPING_SYNC_MS = 250            # the stored memo catches up with the typing after this pause


class TextMixin:
    # ---- images -----------------------------------------------------------------------------
    def add_image(self, image):
        """Store a PIL image as one more picture of this memo and show it. The first
        picture keeps the memo's text; every later one is a new tab with its own text."""
        name = self.app.store.add_image(image)
        self.sync_from_widgets()
        old = self.tab
        self.viewer.index = self.note.add_image(name)
        self.note.style = "image"
        if self.tab != old:
            self._fill_body(*self.note.tab_text(self.tab))
        self._layout()
        self._touch()

    def remove_image(self, index=None):
        """Remove one picture (the shown one by default) and delete its file. Its text
        moves to the tab next to it, so nothing typed is lost."""
        index = self.viewer.index if index is None else index
        if not 0 <= index < len(self.note.images):
            return
        self.sync_from_widgets()
        name = self.note.remove_image(index)
        self.viewer.forget(name)
        self.app.store.remove_image(name)
        if index < self.viewer.index or self.viewer.index >= len(self.note.images):
            self.viewer.index = max(0, self.viewer.index - 1)
        self._fill_body(*self.note.tab_text(self.tab))
        self._layout()
        self._touch()

    def pick_images(self):
        """Add pictures as new tabs (the + tile, the picture button)."""
        self._choose_pictures(self.add_image)

    def _choose_pictures(self, add):
        """Ask for picture files and hand each to ``add`` as a Pillow image."""
        paths = filedialog.askopenfilenames(parent=self.win, title=tr("choose_pictures"),
                                            filetypes=((tr("files_images"), IMAGE_PATTERNS), (tr("files_all"), "*.*")))
        failed = []
        for path in paths:
            try:
                add(_open_image(path))
            except Exception:
                failed.append(os.path.basename(path))
        if failed:
            messagebox.showerror(tr("app_title"), tr("could_not_open") + "\n" + "\n".join(failed), parent=self.win)

    def _image_menu(self, event, index=None):
        menu = PopupMenu(self.app, self.win, self.colors)
        menu.add(tr("menu_add_pictures"), self.pick_images, icon=GLYPH["picture"])
        menu.add(tr("menu_paste_picture"), self._paste, icon=GLYPH["paste"], key="Ctrl+V")
        if index is not None:
            menu.add(tr("menu_open_picture"), lambda: self._open_image_file(index), icon=GLYPH["open_window"])
            menu.separator().add(tr("menu_remove_picture"), lambda: self.remove_image(index), danger=True,
                                 icon=GLYPH["remove"])
        menu.popup(event.x_root, event.y_root)

    def _open_image_file(self, index):
        if 0 <= index < len(self.note.images):
            path = self.app.store.image_path(self.note.images[index])
            if path.exists() and hasattr(os, "startfile"):
                os.startfile(path)

    def _paste(self, _event=None):
        if self.note.style != "image" or self.view != "home":
            return None
        image = _clipboard_image()
        if image is None:
            return None
        self.add_image(image)
        return "break"

    # ---- edits ----------------------------------------------------------------------------------
    def _body_wheel(self, e):
        """Phase 10: a notch scrolls the memo text three lines, gliding (Reduced and Off: at once); a
        notch meanwhile goes on from where the glide was going. The text never bounces."""
        b = self.body
        line = int(b.tk.call("font", "metrics", b.cget("font"), "-linespace"))
        glide = getattr(self, "_wheel_glide", None)
        if glide is None:
            glide = self._wheel_glide = WheelGlide(b, lambda n: b.yview_scroll(n, "pixels"))
        glide.add((-1 if e.delta > 0 else 1) * 3 * line)
        return "break"

    @perf.timed("body_modified")
    def _on_body_modified(self, _event=None):
        if not self.body.edit_modified():
            return
        self.body.edit_modified(False)
        if not self._loading:   # typed: a saved dot is due after the next save and a pause
            self._dot_due = True
            self._drop_job("saved_dot")
        b = self.body
        count = int(b.index("end-1c").split(".")[0])
        row = int(b.index("insert").split(".")[0])
        lo, hi = row - 1, row + 1                   # the lines around the cursor, and those typed into
        t, self._touched = getattr(self, "_touched", None), None
        if t:
            lo, hi = min(lo, t[0] - 1), max(hi, t[1] + 1)
        before, self._line_count = getattr(self, "_line_count", None), count
        if before is None or abs(count - before) > hi - lo:
            self._refresh_bullets()                 # (more lines came or went than those: an undo, say)
            self._refresh_combined()
        else:
            self._refresh_bullets(max(1, lo), min(count, hi))
        self._sync_soon()

    def _sync_soon(self):
        """While typing, the stored memo catches up once the typing pauses: reading a long
        memo back (some 5 ms for 3000 lines) twice at every key made typing heavy. Whatever
        needs it at once (saving, switching memos, the list, closing) calls sync_from_widgets."""
        self.bump_look()                    # (typed: what it shows changed)
        self._later("sync", TYPING_SYNC_MS, self.sync_from_widgets)

    def sync_from_widgets(self):
        self._drop_job("sync")          # caught up now: no need to wait
        if self._loading:
            return
        (body, inline), header = self._content(), self.header_var.get()
        changed = self.note.set_tab_text(self.tab, body, self._read_marks(len(body)), inline)
        if header != self.note.header:
            self.note.header, changed = header, True
        if changed:
            self._touch()

    # ---- text formats ---------------------------------------------------------------------------
    def _text_event(self, what, *args):
        if what == "inserted":
            self._typed(*args)
        elif what == "deleted":             # the line it joined at is re-tagged (_on_body_modified)
            row = int(str(args[0]).split(".")[0])
            t = getattr(self, "_touched", None)
            self._touched = (min(row, t[0]), max(row, t[1])) if t else (row, row)
        elif what == "moved" and not self._raw:
            self._pending = None
            self._update_format_buttons()

    def _typed(self, start, end):
        """New text gets the format picked for typing, or the one of the text before it."""
        if self._raw or self._loading:
            return
        fmt = self._pending if self._pending is not None else self._formats_before(start, end)
        for kind in MARK_KINDS:
            (self.body.tag_add if kind in fmt else self.body.tag_remove)(kind, start, end)
        first, last = int(str(start).split(".")[0]), int(str(self.body.index(end)).split(".")[0])
        t = getattr(self, "_touched", None)         # (the lines <<Modified>> re-tags: _on_body_modified)
        self._touched = (min(first, t[0]), max(last, t[1])) if t else (first, last)
        self._refresh_combined(first, last)
        self._update_format_buttons()
        self._sync_soon()

    def _formats_before(self, index, after=None):
        b = self.body
        if b.compare(index, ">", "1.0"):
            names = b.tag_names(f"{index} -1c")
        else:                                       # at the very start: take the text that follows
            names = b.tag_names(after or index)
        return {k for k in MARK_KINDS if k in names}

    def _formats_at_cursor(self):
        if self.body.tag_ranges("sel"):
            return {k for k in MARK_KINDS if self._covered(k, "sel.first", "sel.last")}
        if self._pending is not None:
            return set(self._pending)
        return self._formats_before("insert")

    def _covered(self, kind, start, end):
        """Is every character from ``start`` to ``end`` in ``kind``?"""
        b = self.body
        pos, r = b.index(start), b.tag_ranges(kind)
        if not b.compare(pos, "<", end):
            return False
        for s, e in zip(r[0::2], r[1::2]):
            if b.compare(s, "<=", pos) and b.compare(e, ">", pos):
                pos = b.index(e)
                if b.compare(pos, ">=", end):
                    return True
        return False

    def toggle_format(self, kind):
        """Bold / italic / underline / strikethrough: the selection, or what is typed next."""
        b = self.body
        if self.view != "home":
            return "break"
        span = None
        if b.tag_ranges("sel"):
            on = not self._covered(kind, "sel.first", "sel.last")
            (b.tag_add if on else b.tag_remove)(kind, "sel.first", "sel.last")
            self._refresh_combined()
            self.sync_from_widgets()
            span = (b.index("sel.first"), b.index("sel.last"))
        else:
            self._pending = self._formats_at_cursor() ^ {kind}
        self._update_format_buttons()
        self._confirm(dict(zip(MARK_KINDS, self.format_buttons))[kind], *(span or ()))
        b.focus_set()
        return "break"

    def _tag_spans(self, tag, start, end):
        """``tag``'s ranges cut to start..end (a range that begins before start included)."""
        b, out = self.body, []
        prev = b.tag_prevrange(tag, start)
        if prev and b.compare(prev[1], ">", start):
            out.append((start, prev[1]))
        at = start
        while True:
            r = b.tag_nextrange(tag, at, end)
            if not r:
                break
            out.append(r)
            at = r[1]
        return [(s_, e_ if b.compare(e_, "<", end) else end) for s_, e_ in out]

    def _refresh_combined(self, first=None, last=None):
        """Text that is both bold and italic needs its own font: tag "bi". ``first``..``last``:
        only those lines (typing), else the whole text."""
        b = self.body
        start, end = ("1.0", "end") if first is None else (f"{first}.0", f"{last}.end")
        b.tag_remove("bi", start, end)
        if first is None:
            bold, ital = b.tag_ranges("b"), b.tag_ranges("i")
            bold, ital = list(zip(bold[0::2], bold[1::2])), list(zip(ital[0::2], ital[1::2]))
        else:
            bold, ital = self._tag_spans("b", start, end), self._tag_spans("i", start, end)
        for s1, e1 in bold:
            for s2, e2 in ital:
                s = s1 if b.compare(s1, ">", s2) else s2
                e = e1 if b.compare(e1, "<", e2) else e2
                if b.compare(s, "<", e):
                    b.tag_add("bi", s, e)

    def _refresh_bullets(self, first=None, last=None):
        """Bulleted and to-do lines wrap under their text, not under the mark; a to-do's box
        is drawn in the box font, and a done to-do is crossed out in a faint color.
        ``first``..``last``: only those lines (typing), else every line."""
        b = self.body
        start, end, row0 = ("1.0", "end", 1) if first is None else (f"{first}.0", f"{last}.end", first)
        for tag in ("bullet", "todo", "todo_box", "todo_done"):
            b.tag_remove(tag, start, end)
        text = b.get("1.0", "end-1c") if first is None else b.get(start, end)
        for row, line in enumerate(text.split("\n"), start=row0):
            if line.startswith(BULLET):
                b.tag_add("bullet", f"{row}.0", f"{row}.end")
            elif line.startswith((TODO, DONE)):
                b.tag_add("todo", f"{row}.0", f"{row}.end")
                b.tag_add("todo_box", f"{row}.0", f"{row}.1")
                if line.startswith(DONE):
                    b.tag_add("todo_done", f"{row}.2", f"{row}.end")
        self._boxes_soon()                  # (the smooth boxes over them follow)

    def _boxes_soon(self):
        if "boxes" not in self._jobs:
            self._jobs["boxes"] = self.win.after_idle(self._draw_boxes)

    def _draw_boxes(self):
        """Each to-do on show gets a smooth box over its box character, which stays in the text (the
        editing reads it) but in the page's colour. A press on a box goes on to the text at that spot,
        so ticking, its cursor and its hover work as they did."""
        self._jobs.pop("boxes", None)
        b, px, c = self.body, self.app.px, self.colors
        used = 0
        try:
            shown = b.winfo_ismapped()
            first = int(b.index("@0,0").split(".")[0]) if shown else 1
            last = int(b.index(f"@0,{b.winfo_height()}").split(".")[0]) if shown else 0
        except tk.TclError:
            return
        if shown:
            linespace = font_of(b, (BOX_FONT, self.note.font_size + 1)).metrics("linespace")
            ascent = font_of(b, (self.note.font_family, self.note.font_size)).metrics("ascent")
            pad_x, pad_y = int(b.cget("padx")), int(b.cget("pady"))
            size = max(px(9), round(linespace * 0.62))
            accent = readable(b, accent_color(b, self.app.theme_colors().color, c.bg), c.bg, MARK_CONTRAST)
            tick = "#FFFFFF" if contrast(b, accent, "#FFFFFF") >= MARK_CONTRAST else "#202020"
            for row in range(first, last + 1):
                mark = b.get(f"{row}.0", f"{row}.2")
                if mark not in (TODO, DONE):
                    continue
                box, line = b.bbox(f"{row}.0"), b.dlineinfo(f"{row}.0")
                if not box or not line:
                    continue
                x, _y, w, _h = box
                side = min(size, max(px(7), round(w * 0.85)))   # (inside the box character's width: the text
                middle = line[1] + line[4] - round(ascent * 0.38)   # starts right after it), centred on
                top = middle - side // 2                            # the letters' middle, not the baseline
                if used == len(self._box_pool):
                    lbl = tk.Label(b, bd=0, padx=0, pady=0, cursor="hand2")
                    for seq in ("<ButtonPress-1>", "<ButtonRelease-1>", "<Motion>"):
                        lbl.bind(seq, lambda e, s=seq, l=lbl: self._box_forward(e, s, l))
                    self._box_pool.append(lbl)
                lbl = self._box_pool[used]
                used += 1
                done = mark == DONE
                lbl._photo = todo_box_photo(self.app, side, done, c.muted, accent, tick, c.bg)
                lbl.configure(image=lbl._photo, bg=c.bg)
                lbl.place(x=x + max(0, (w - side) // 2) - pad_x, y=top - pad_y)    # (place counts inside
                                                                                    # the text's padding, bbox not)
        for lbl in self._box_pool[used:]:
            lbl.place_forget()

    def _box_forward(self, e, seq, lbl):
        """A press, release or move on a drawn box: the text's own, at the same spot."""
        try:
            x, y = e.x + lbl.winfo_x(), e.y + lbl.winfo_y()
            self.body.event_generate(seq, x=x, y=y, rootx=e.x_root, rooty=e.y_root, state=e.state)
        except tk.TclError:
            pass
        return "break"

    def _line_mark(self, row):
        """The mark a line starts with (BULLET, TODO or DONE), or None."""
        start = self.body.get(f"{row}.0", f"{row}.2")
        return start if start in LINE_MARKS else None

    def _edit(self, change):
        self._raw += 1
        try:
            change()
        finally:
            self._raw -= 1

    def _after_edit(self):
        self._refresh_bullets()
        self._refresh_combined()
        self.sync_from_widgets()
        self._update_format_buttons()
        self.caret.follow_soon()            # (a code edit moves the insert point without a key)

    def _line_rows(self):
        b = self.body
        if not b.tag_ranges("sel"):
            row = int(b.index("insert").split(".")[0])
            return range(row, row + 1)
        first, last = (b.index(i).split(".") for i in ("sel.first", "sel.last"))
        end = int(last[0]) - (last[1] == "0" and int(last[0]) > int(first[0]))
        return range(int(first[0]), end + 1)

    def toggle_bullets(self):
        """Bullets on the cursor's line or the selected lines; off if they all have one."""
        return self._toggle_line_mark(BULLET, (BULLET,))

    def toggle_todo(self):
        """To-do boxes on the cursor's line or the selected lines; off if they all are to-dos."""
        return self._toggle_line_mark(TODO, (TODO, DONE))

    def _confirm(self, button, start=None, end=None):
        """Phase 10 I: a format, bullets or a to-do switched: its rail button pulses once (only when
        the rail shows it: in ⋯ or with the rail hidden, the tint alone tells), and the changed text
        (start..end) is tinted a moment, fading into the selection or the page. Off: neither."""
        if self.app.clock.mode == "off":
            return
        if button in self.rail_shown() and not self.rail_calm.hidden:
            button.pulse()
        if start is None:
            return
        b, c = self.body, self.colors
        b.tag_remove("confirm", "1.0", "end")
        b.tag_add("confirm", start, end)
        b.tag_raise("confirm")
        strong = _mix(b, c.select, c.fg, 0.22)

        def step(k):
            under = c.select if b.tag_ranges("sel") else c.bg
            b.tag_configure("confirm", background=_mix(b, strong, under, k))
        animate(b, "confirm", 2 * FORMAT_CONFIRM_MS, step, lambda: b.tag_remove("confirm", "1.0", "end"), kind="fade")

    def _toggle_line_mark(self, mark, kind):
        b = self.body
        if self.view != "home":
            return "break"
        rows = self._line_rows()
        has = {r: self._line_mark(r) for r in rows}
        on = not all(has[r] in kind for r in rows)

        def change():
            for r in rows:
                if on and has[r] in kind:
                    continue
                if has[r]:                                   # a bullet becomes a to-do and back
                    b.delete(f"{r}.0", f"{r}.2")
                if on:
                    b.insert(f"{r}.0", mark, ())            # () = no tags: plain, whatever is around it
        self._edit(change)
        self._after_edit()
        self._update_format_buttons()
        self._confirm(self.btn_bullets if mark == BULLET else self.btn_todo,
                      f"{min(rows)}.0", f"{max(rows)}.end")
        b.focus_set()
        return "break"

    # ---- to-do lines ------------------------------------------------------------------------
    def _todo_text(self, row):
        """What a to-do line says, without its box."""
        return self.body.get(f"{row}.2", f"{row}.end").strip()

    def set_done(self, row, done):
        """Tick (or untick) the to-do on line ``row``. An empty to-do cannot be ticked."""
        mark = self._line_mark(row)
        if mark not in (TODO, DONE) or (mark == DONE) == done:
            return
        if done and not self._todo_text(row):
            return
        b = self.body
        self._edit(lambda: (b.delete(f"{row}.0", f"{row}.1"), b.insert(f"{row}.0", (DONE if done else TODO)[0], ())))
        self._after_edit()
        self._show_todo_icons(row)
        tour = getattr(self.app, "tour", None)
        if done and tour is not None:       # the welcome memo's to-do starts the tour (backlog 5)
            self.win.after_idle(lambda: tour.ticked(self))
        if done:                            # dark for a moment, then fading to the done gray
            c = self.colors
            b.tag_remove("done_fade", "1.0", "end")
            b.tag_add("done_fade", f"{row}.2", f"{row}.end")
            b.tag_raise("done_fade")
            animate(b, "done_fade", DONE_FADE_MS,
                    lambda k: b.tag_configure("done_fade", foreground=_mix(b, c.fg, c.muted, k)),
                    lambda: b.tag_remove("done_fade", "1.0", "end"), kind="fade")
        else:                               # unticked: from the done gray back to the ink (phase 10 D)
            c = self.colors
            b.tag_remove("done_fade", "1.0", "end")
            b.tag_configure("done_fade", foreground=c.muted)
            b.tag_add("done_fade", f"{row}.2", f"{row}.end")
            b.tag_raise("done_fade")
            animate(b, "done_fade", DONE_FADE_MS,
                    lambda k: b.tag_configure("done_fade", foreground=_mix(b, c.muted, c.fg, k)),
                    lambda: b.tag_remove("done_fade", "1.0", "end"), kind="fade")

    def remove_todo(self, row):
        """Take the to-do line ``row`` out; Undo in the bottom bar puts it back."""
        b = self.body
        if self._line_mark(row) not in (TODO, DONE):
            return
        text = b.get(f"{row}.0", f"{row}.end")
        marks = [[k, s, e] for k, s, e in self._read_marks(10 ** 9)
                 if self._offset(f"{row}.0") <= s < self._offset(f"{row}.end")]
        start = self._offset(f"{row}.0")
        last = b.compare(f"{row}.end", "==", "end-1c")
        first, end = (f"{row}.0 -1c", f"{row}.end") if last and row > 1 else (f"{row}.0", f"{row + 1}.0")
        self._edit(lambda: b.delete(first, end))
        self._hide_todo_icons()
        self._after_edit()
        note, tab = self.note, self.tab

        def put_back():
            if self.note is not note or self.tab != tab:
                return
            at = f"{min(row, int(b.index('end-1c').split('.')[0]) + 1)}.0"
            if b.compare(at, ">", "end-1c"):
                self._edit(lambda: b.insert("end-1c", "\n" + text, ()))
            else:
                self._edit(lambda: b.insert(at, text + "\n", ()))
            base = self._offset(f"{row}.0")
            for kind, s, e in marks:
                b.tag_add(kind, f"1.0+{base + s - start} indices", f"1.0+{base + e - start} indices")
            self._after_edit()
        self.show_undo_action(tr("toast_todo_removed"), put_back)

    def _todo_row_at(self, x, y):
        row = int(self.body.index(f"@{x},{y}").split(".")[0])
        info = self.body.dlineinfo(f"{row}.0")
        last = self.body.bbox(f"{row}.end")
        bottom = (last[1] + last[3]) if last else (info[1] + info[3] if info else 0)
        if info is None or not info[1] <= y < bottom:
            return None
        return row if self._line_mark(row) in (TODO, DONE) else None

    def _on_box(self, row, x):
        box = self.body.bbox(f"{row}.0") if row else None
        return bool(box) and box[0] - 2 <= x <= box[0] + box[2] + 4

    def _todo_click(self, event):
        """A click on a to-do's box ticks or unticks it (and does not move the cursor).
        An empty to-do's box puts the cursor on the line instead, ready to type."""
        row = self._todo_row_at(event.x, event.y)
        if not self._on_box(row, event.x):
            return None
        if self._line_mark(row) == TODO and not self._todo_text(row):
            self.body.mark_set("insert", f"{row}.end")
            self.body.focus_set()
            self._update_format_buttons()
            return "break"
        self.set_done(row, self._line_mark(row) == TODO)
        return "break"

    def _todo_hover(self, event):
        row = self._todo_row_at(event.x, event.y)
        clickable = self._on_box(row, event.x) and (self._line_mark(row) == DONE or bool(self._todo_text(row)))
        cursor = "hand2" if clickable else "xterm"
        if cursor != self._body_cursor:                 # only on a change: setting it again flickers
            self._body_cursor = cursor
            self.body.configure(cursor=cursor)
        if row is None:
            self._hide_todo_icons()
        elif row != self._todo_row:
            self._show_todo_icons(row)

    def _todo_hover_check(self):
        """The mouse left the text: keep the icons only while it is on them."""
        x, y = self.win.winfo_pointerxy()
        under = self.win.winfo_containing(x, y)
        if under not in (self.body, self.todo_undo, self.todo_remove):
            self._hide_todo_icons()

    def _show_todo_icons(self, row):
        """Remove (and, when done, undo) at the right end of the to-do line ``row``."""
        self.bump_look()
        info = self.body.dlineinfo(f"{row}.0")
        if info is None or self._line_mark(row) not in (TODO, DONE):
            self._hide_todo_icons()
            return
        px = self.app.px
        size = px(22)
        y = info[1] + (info[3] - size) // 2
        right = -(px(6) + size)             # from the text's right edge: they follow it (item 15: they
        self.todo_remove.place(relx=1.0, x=right, y=y, width=size, height=size, bordermode="ignore")   # stayed
        if self._line_mark(row) == DONE:                                   # at the old width when the rail hid)
            self.todo_undo.place(relx=1.0, x=right - size, y=y, width=size, height=size, bordermode="ignore")
        else:
            self.todo_undo.place_forget()
        self._todo_row = row

    def _hide_todo_icons(self):
        self.bump_look()
        self.todo_undo.place_forget()
        self.todo_remove.place_forget()
        self._todo_row = None

    def newline(self, _event=None):
        """Enter on a bulleted (or to-do) line starts the next one; on an empty one it ends the list."""
        b = self.body
        row = b.index("insert").split(".")[0]
        line = b.get(f"{row}.0", f"{row}.end")
        mark = self._line_mark(row)
        if b.tag_ranges("sel") or not mark or b.compare("insert", "<", f"{row}.2"):
            return None
        if not line[2:].strip() and b.compare("insert", "==", f"{row}.end"):
            self._edit(lambda: b.delete(f"{row}.0", f"{row}.2"))
        else:
            fmt = self._formats_at_cursor()
            nxt = TODO if mark == DONE else mark                # a new to-do starts not done
            self._edit(lambda: b.insert("insert", "\n" + nxt, ()))
            self._pending = fmt
        b.see("insert")
        self._after_edit()
        return "break"

    def backspace(self, _event=None):
        """Backspace right after a bullet (or a to-do box) takes it away."""
        b = self.body
        if b.tag_ranges("sel"):
            return None
        row, col = b.index("insert").split(".")
        if col != "2" or not self._line_mark(row):
            return None
        self._edit(lambda: b.delete(f"{row}.0", f"{row}.2"))
        self._after_edit()
        return "break"

    def _light_selection(self):
        """The selection lit under the written text only (v1.2.14, the user: Ctrl+A lit whole lines to
        the note's edge): Tk paints a selected line break to the right margin, so its own selection is
        in the page's colour and "selshow" lights the selected characters, line by line, not the breaks."""
        b = self.body
        try:
            b.tag_remove("selshow", "1.0", "end")
            r = [str(i) for i in b.tag_ranges("sel")]
            if r:                           # (all of it lit, then its line breaks not: a few calls, not
                b.tk.call(b._w, "tag", "add", "selshow", *r)        # a few a line, v1.2.14 review)
                breaks = []
                for first, last in zip(r[::2], r[1::2]):
                    for i in b.tk.splitlist(b.tk.call(b._w, "search", "-all", "--", chr(10), first, last)):
                        breaks += [str(i), f"{i} + 1 chars"]
                if breaks:
                    b.tk.call(b._w, "tag", "remove", "selshow", *breaks)
            b.tag_raise("selshow")
        except tk.TclError:
            pass

    def _update_format_buttons(self):
        self.caret.follow_soon()            # (the insert point moved: a key, a click, code)
        was = tuple(b.active for b in self.format_buttons)
        fmt = self._formats_at_cursor()
        for kind, button in zip(MARK_KINDS, self.format_buttons):
            button.set_active(kind in fmt)
        mark = self._line_mark(self.body.index("insert").split(".")[0])
        self.btn_bullets.set_active(mark == BULLET)
        self.btn_todo.set_active(mark in (TODO, DONE))
        if tuple(b.active for b in self.format_buttons) != was:    # (a caret move alone: the same look)
            self.bump_look()

    def _read_marks(self, length):
        """The formats in the text, as [kind, start, end] character offsets."""
        b, out = self.body, []
        for kind in MARK_KINDS:
            r = b.tag_ranges(kind)
            for s, e in zip(r[0::2], r[1::2]):
                start, end = self._offset(s), min(length, self._offset(e))
                if start < end:
                    out.append([kind, start, end])
        return out

    def _offset(self, index):
        """Position in the stored text: a picture in the text counts as one (INLINE)."""
        return int(self.body.tk.call(self.body._w, "count", "-indices", "1.0", index) or 0)

    def _touch(self):
        self.note.modified = datetime.now().isoformat(timespec="seconds")
        self.win.title(memo_title(self.note))
        self.app.request_save()


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
