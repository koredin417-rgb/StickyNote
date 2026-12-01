"""The calendar's days used: picked, clicked and double-clicked, their menu, memos dragged to another
day, periods dragged across days, and the peek at a day's memos (split from ui_calendar.py,
v1.2.24)."""
from __future__ import annotations

import tkinter as tk
from datetime import date, timedelta
import calgeom
from texts import tr
from ui_views import *  # noqa: F401,F403  (the parts before this one)
from ui_common import _span_label


class CalendarDaysMixin:
    def pick_day(self, iso):
        old, self.selected = self.selected, iso
        self._note().show_list(day=iso)
        if self._drawn_now():
            self._show_selected(old, iso)       # only the two days change, not the month
        else:
            self.draw()
        self.show_details(iso)

    def show_details(self, iso):
        """A card under the picked day: what its holiday is (nothing for an ordinary day). It
        takes no space and never moves the calendar or a note (#17A)."""
        if iso:
            self.holiday_card.show(iso)
        else:
            self.holiday_card.hide()

    def new_memo_on(self, iso):
        self.selected = iso
        self._note().new_memo(date=iso)
        self.draw()

    def _date_at(self, x, y):
        for x0, y0, x1, y1, d in self._cells:
            if x0 <= x < x1 and y0 <= y < y1:
                return d
        return None

    def _chip_at(self, x, y):
        return next((note for x0, y0, x1, y1, note in self._chips if x0 <= x < x1 and y0 <= y < y1), None)

    # -- dragging a memo title (big view) onto another day
    def _press(self, event):
        """Press on a memo title (big view): it can be dragged to other days. Press on a day:
        dragging across days makes a period memo."""
        self.hide_peek()
        self._drag_cancelled = False
        note = self._chip_at(event.x, event.y) if self.expanded else None
        day = self._date_at(event.x, event.y)
        if note is None and day is None:
            self._chip_drag = None
            return
        self._chip_drag = {"note": note, "day": day, "x": event.x, "y": event.y, "moving": False}

    def _chip_move(self, event):
        d, px = self._chip_drag, self.app.px
        if not d:
            return
        if d["note"] is None:               # across days: the period it would make
            self._range_move(event)
            return
        if not d["moving"]:
            if abs(event.x - d["x"]) + abs(event.y - d["y"]) < px(6):
                return
            d["moving"] = True
            self.grid.configure(cursor="fleur")
        g, c, note = self.grid, self.colors, d["note"]
        g.delete("ghost")
        day = self._date_at(event.x, event.y)
        for x0, y0, x1, y1, dd in self._cells:          # the day it would land on: outlined
            if dd == day:
                self._ring(x0 + 2, y0 + 2, x1 - 2, y1 - 2, "ghost")
        w, h = self.cell_w - px(8), px(MEMO_CHIP_H)
        x, y = event.x - w // 2, event.y - h // 2
        nc = Colors.of(self.top, note.color)
        g.create_rectangle(x, y, x + w, y + h, fill=nc.bg, outline=shade(self.top, note.color, 3),
                           tags=("ghost",))
        g.create_text(x + px(4), y + h / 2, anchor="w", text=memo_title(note), font=(UI_FONT, 9),
                      fill=nc.fg, tags=("ghost",))

    def _range_move(self, event):
        d, g, c, px = self._chip_drag, self.grid, self.colors, self.app.px
        day = self._date_at(event.x, event.y)
        if day is None:
            return
        if not d["moving"]:
            if day == d["day"]:
                return
            d["moving"] = True
        d["end"] = day
        a, b = sorted((d["day"], day))
        if d.get("drawn") == (a, b):           # the same days: only the card follows the mouse
            self._count_card(event, a, b)
            return
        d["drawn"] = (a, b)
        g.delete("ghost")
        color = self.app.prefs.default_color or self.nw.note.color
        line = self._mark(color)
        days = [cell for cell in self._cells if a <= cell[4] <= b]
        rows: dict = {}
        for x0, y0, x1, y1, dd in days:
            r = rows.setdefault(y0, [x0, x1, y1])
            r[0], r[1] = min(r[0], x0), max(r[1], x1)
        for y0, (x0, x1, y1) in rows.items():       # the days outlined, a band across them
            self._ring(x0 + 2, y0 + 2, x1 - 2, y1 - 2, "ghost")
            by = y0 + (self._big_slot()[2] if self.expanded else round(px(22) * self.cell_h / px(SMALL_CELL[1])))
            if self.expanded:
                g.create_rectangle(x0 + px(4), by, x1 - px(4), by + px(PERIOD_BAND_H),
                                   fill=Colors.of(self.top, color).bg, outline=line, tags=("ghost",))
            else:
                lh = px(3)
                g.create_image(x0 + px(5), by - lh // 2, anchor="nw", tags=("ghost",),
                               image=bar_photo(self.app, max(1, x1 - x0 - 2 * px(5)), lh, line))
        self._count_card(event, a, b)               # how long: a card by the mouse

    def cancel_drag(self, _event=None):
        """Esc while dragging (across days, or a memo title): the drag stops, nothing is made or
        moved (v1.2.18). "break" when there was one."""
        d = self._chip_drag
        if not d or not d["moving"]:
            return None
        self._chip_drag, self._drag_cancelled = None, True
        self.grid.delete("ghost")
        self._hide_count()
        self.grid.configure(cursor="hand2")
        return "break"

    def new_period(self, start: date, end: date):
        """A new plain memo from ``start`` to ``end`` (dragged across the days). The note's bottom bar
        offers Undo (v1.2.18: a period made by mistake)."""
        nw = self.nw
        nw.sync_from_widgets()
        before, before_date = nw.note, nw.note.date
        note = nw.new_memo(date=start.isoformat())
        note.end_date = end.isoformat() if end > start else None
        if note.style != "plain":           # a period memo starts as a plain one
            note.style = "plain"
            nw._layout()
        self.selected = start.isoformat()
        self._picked = note                 # just made: Delete bins it again (typing here unpicks it)
        nw._touch()
        self.app.refresh_lists()
        nw.body.focus_force()
        nw.offer_unmake(note, lambda: self._undo_period(note, before, before_date),       # (Ctrl+Z too)
                        tr("period_made", span=_span_label(note)))
        return note

    def _undo_period(self, note, before, before_date):
        """Undo of a period memo just made: it goes, the memo shown before comes back. Words typed in it
        since go to the bin with it (restorable), never lost."""
        app = self.app
        nw = app.window_for(note.id)
        if nw is not None:
            nw.sync_from_widgets()
        if note.deleted or note.id not in app.notes:
            return
        alive = before is not note and not before.deleted and before.id in app.notes
        end, note.end_date = note.end_date, None
        if not note.is_empty:               # typed in: to the bin (its window shows another memo)
            note.end_date = end
            app.trash_note(note.id)
            if nw is not None and alive:
                nw.open_note(before)
        elif before is note:                # (a blank memo was reused for it: its own day back)
            note.date = before_date
        elif nw is not None and alive:
            nw.open_note(before)            # (the blank memo it leaves is forgotten: open_note)
        else:
            app.discard_note(note)
        app.request_save()
        app.refresh_lists()                 # (every open calendar drawn again: this one may be closed by now,
                                            # its canvas gone, v1.2.26)

    def _drop_chip(self, event):
        d, self._chip_drag = self._chip_drag, None
        g = self.grid
        g.configure(cursor="hand2")
        g.delete("ghost")
        if d["note"] is None:               # dragged across days: a new period memo
            self._hide_count()
            a, b = sorted((d["day"], d.get("end") or d["day"]))
            if a != b:
                self.new_period(a, b)
            return
        day = self._date_at(event.x, event.y)
        note = d["note"]
        # moved by as many days as the mouse went (a period keeps its length)
        shift = (day - d["day"]).days if day is not None and d["day"] is not None else 0
        if not shift:
            return
        old = note.date
        new = (date.fromisoformat(note.date) + timedelta(days=shift)).isoformat()
        stop_animation(g, "settle")
        self._end_settle()                      # (an earlier drop still settling: it lands now)
        self._settling = note.id                # drawn hidden in its new day until the copy lands there
        self.app.move_note_date(note, new)      # redraws: the title is in its new day
        self._note().show_undo_action(tr("moved_day", day=_date_label(new)),
                                 lambda: self.app.move_note_date(note, old))
        # the title as it was dropped slides into its place in the day (CHIP_SETTLE_MS)
        px = self.app.px
        w, h = self.cell_w - px(8), px(MEMO_CHIP_H)
        x0, y0 = event.x - w // 2, event.y - h // 2
        spot = next(((a, b, r - a, s - b) for a, b, r, s, n in self._chips if n is note), None)
        if spot is None:                    # the day is full ("+ n more"): into the day's top
            spot = next(((a + px(3), b + px(3), w, h) for a, b, _r, _s, dd in self._cells if dd == day),
                        (x0, y0, w, h))
        c = Colors.of(self.top, note.color)
        box = g.create_rectangle(x0, y0, x0 + w, y0 + h, fill=c.bg, outline=shade(self.top, note.color, 3),
                                 tags=("settle",))
        text = g.create_text(x0 + px(4), y0 + h / 2, anchor="w", text=memo_title(note), font=(UI_FONT, 9),
                             fill=c.fg, tags=("settle",))

        def step(k):
            x, y = x0 + (spot[0] - x0) * k, y0 + (spot[1] - y0) * k
            bw, bh = w + (spot[2] - w) * k, h + (spot[3] - h) * k
            g.coords(box, x, y, x + bw, y + bh)
            g.coords(text, x + px(4), y + bh / 2)
        animate(g, "settle", CHIP_SETTLE_MS, step, self._end_settle)

    def _click(self, event):
        if self._drag_cancelled:            # (the release after Esc stopped a drag)
            self._drag_cancelled = False
            return
        if self._chip_drag and self._chip_drag["moving"]:
            self._drop_chip(event)
            return
        self._chip_drag = None
        if self._after_double:          # the release that ends a double-click
            self._after_double = False
            return
        note = self._chip_at(event.x, event.y)
        if note is not None:            # a memo title in the big view: open it in the note, and keep
            old_day, old_pick = self.selected, self._picked     # the keys here (outlined: Delete bins it,
            self.selected = note.date                           # not the memo's text)
            self._picked = note
            self._note().open_note(note)
            if self._drawn_now():                   # (another memo opened: refresh_lists drew it all)
                self._show_selected(old_day, note.date)
                self._show_picked(old_pick, note)
            else:
                self.draw()
            self.top.after_idle(self.top.focus_force)
            return
        self._picked = None
        d = self._date_at(event.x, event.y)
        if d is None:
            return
        if self._click_job:
            self.grid.after_cancel(self._click_job)
        if (d.year, d.month) == self.month and self._drawn_now():    # the day lights up at once (the user:
            old, self.selected = self.selected, d.isoformat()          # "just slow"); its list waits, as a
            self._show_selected(old, self.selected)                     # double-click makes a memo there
        self._click_job = self.grid.after(DOUBLE_CLICK_MS, lambda: self._single(d))

    def _single(self, d):
        self._click_job = None
        if (d.year, d.month) != self.month:
            self.month = (d.year, d.month)
        self.pick_day(d.isoformat())

    def _double(self, event):
        d = self._date_at(event.x, event.y)
        if d is None or self._chip_at(event.x, event.y) is not None:
            return
        if self._click_job:
            self.grid.after_cancel(self._click_job)
            self._click_job = None
        self._after_double = True
        self.month = (d.year, d.month)
        self.new_memo_on(d.isoformat())

    def _motion(self, event):
        self._set_hover(self._date_at(event.x, event.y))
        self._peek_at(event.x, event.y)

    def _context_menu(self, event):
        """Right-click a day (a memo title in the big view): a new memo on that day, open a
        memo, or move it to the bin (Undo in the note's bottom bar; restored, it is back on
        the calendar)."""
        d = self._date_at(event.x, event.y)
        if d is None:
            return
        chip = self._chip_at(event.x, event.y) if self.expanded else None
        notes = self._memos_by_day().get(d.isoformat(), []) if d.month == self.month[1] else []
        if chip is not None:                # one memo: the title clicked, else the one in the preview
            note = chip
        elif self._peek and self._peek[0] == d:
            note = self._peek[1][self._peek[2]]
        else:
            note = notes[0] if notes else None
        self.hide_peek()
        iso = d.isoformat()
        menu = PopupMenu(self.app, self.grid).add(tr("cal_new_memo"), lambda: self.new_memo_on(iso),
                                                  icon=GLYPH["add"])
        if note is not None:
            title = self._fit(memo_title(note), self.app.px(200), self._menu_font.measure)
            menu.separator()
            menu.add(tr("cal_open", title=title), lambda: self._open_memo(note), icon=GLYPH["open_window"])
            if note.end_date:
                menu.add(tr("cal_one_day"), lambda: self._one_day(note), icon=GLYPH["one_day"])
            menu.add(tr("cal_trash", title=title), lambda: self.trash_memo(note), danger=True,
                     icon=GLYPH["trash"], key="Del")
        menu.popup(event.x_root, event.y_root)

    def unpick(self):
        """The memo title clicked last is not "picked" any more (the note's text was clicked or typed in)."""
        if self._picked is not None:
            old, self._picked = self._picked, None
            if self._drawn_now():
                self._show_picked(old, None)
            else:
                self.draw()

    def _delete_key(self, _event=None):
        """Delete: the memo title clicked last (big view), else the memo in the preview, to the bin."""
        picked = self._picked               # (a period in the small view has no title to outline)
        note = picked if picked is not None and not picked.deleted and (
            any(c[4] is picked for c in self._chips) or (not self.expanded and picked.end_date)) else None
        if note is None and self.preview is not None:
            note = self.preview.note
        if note is None:
            return "break"
        self._picked = None
        self.hide_peek()
        self.trash_memo(note)
        self.draw()
        return "break"

    def _one_day(self, note):
        """A period memo back to its first day only (Undo puts the period back)."""
        end, note.end_date = note.end_date, None
        self.app.request_save()
        self.app.refresh_lists()
        self._note().show_undo_action(tr("one_day_done"),
                                 lambda: (setattr(note, "end_date", end), self.app.refresh_lists()))

    def _open_memo(self, note):
        self.selected = note.date
        self._note().open_note(note)
        self.draw()

    def trash_memo(self, note):
        """To the bin; the note's bottom bar offers Undo (back on the calendar, the note stays
        on what it shows)."""
        if self.app.trash_note(note.id):
            self._note().show_undo_action(tr("toast_moved"), lambda: self.app.restore_note(note.id))

    # -- resting on a day: its memo beside the calendar; the wheel goes through the day's memos
    def _peek_at(self, x, y):
        if self._chip_drag and self._chip_drag["moving"]:
            return
        d = self._date_at(x, y)
        chip = self._chip_at(x, y) if self.expanded else None
        key = (d, chip.id if chip else None)
        if key == self._peek_key:
            return
        self._pointer = None
        self._peek_key = key
        notes = self._memos_by_day().get(d.isoformat(), []) if d and d.month == self.month[1] else []
        if not notes:
            self.hide_peek()
            return
        self._peek = (d, notes, notes.index(chip) if chip in notes else 0)
        if self.preview is not None:        # already showing one: the new day at once
            self._show_peek()
            return
        self._cancel_peek()
        self._peek_job = self.top.after(PREVIEW_DELAY_MS, self._show_peek)

    def _cancel_peek(self):
        if self._peek_job is not None:
            try:
                self.top.after_cancel(self._peek_job)
            except tk.TclError:
                pass
            self._peek_job = None

    def _show_peek(self):
        self._peek_job = None
        if self._peek is None or self._closing:
            return
        d, notes, i = self._peek
        counter = _span_label(notes[i]) if notes[i].end_date else _date_label(d.isoformat())
        if len(notes) > 1:
            counter = tr("peek_count", day=counter, i=i + 1, n=len(notes))
        if self.preview is None:
            self.preview = MemoPreview(self.nw, notes[i], self._peek_place, wheel=self._peek_step,
                                       counter=counter, alpha=1.0,     # solid, like the calendar under the mouse
                                       click_through=True)            # the pointer's own card never blocks it
        else:
            self.preview.show_note(notes[i], counter)
        if self._peek_dropped != d:         # a new day: it drops into place (the same day: just moves)
            self._peek_dropped = d
            self._drop_peek()

    def _drop_peek(self):
        pv, spot = self.preview, self._peek_spot
        if pv is None or spot is None:
            return
        x, y, w, h = spot
        drop = self.app.px(PEEK_DROP)

        def step(k):
            pv.top.geometry(f"{w}x{h}+{x}+{y - round(drop * (1 - k))}")
        animate(pv.top, "drop", PEEK_DROP_MS, step)

    def _peek_wheel(self, event):
        self._peek_step(event.delta)
        return "break"

    def _peek_step(self, delta):
        """Wheel up: the day's previous memo; down: the next one (it stops at the first / last)."""
        if self._peek is None or not delta:
            return
        d, notes, i = self._peek
        j = i - 1 if delta > 0 else i + 1
        if 0 <= j < len(notes):
            self._peek = (d, notes, j)
            self._cancel_peek()
            self._show_peek()

    def _peek_place(self, w, h):
        """By the pointer, down and right of it (flipped near the screen's edges), on the
        screen it is on and taking no space."""
        px = self.app.px
        pointer = self._pointer or self.top.winfo_pointerxy()
        area = self.app.area_of((pointer[0], pointer[1], pointer[0] + 1, pointer[1] + 1))
        off = (px(PEEK_OFFSET[0]), px(PEEK_OFFSET[1]))
        x, y = calgeom.peek_spot(pointer, w, h, area, off)
        self._peek_spot = (x, y, w, h)
        return x, y

    def hide_peek(self):
        self._cancel_peek()
        self._peek = self._peek_key = self._peek_dropped = None
        if self.preview is not None:
            self.preview.destroy()
            self.preview = None


# every name (underscored ones too) goes on to the next part: see app.py
__all__ = [_n for _n in list(globals()) if not _n.startswith("__")]
