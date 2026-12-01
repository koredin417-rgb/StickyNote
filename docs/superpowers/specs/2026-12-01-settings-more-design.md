# Settings: transparency per note, calendar colour, period undo, custom keys — design

Approved in chat on 2026-12-01 (the proposals sent in Korean, the one open question answered:
"체크박스로 선택할 수 있게"). Branch `settings-more`, on `smooth-frames-2` (PR #28, the keys page's
make-ahead steps).

## Why
The user tested v1.2.17's preview and asked for four things in the Settings and the calendar they
use every day: transparency where the colours are, a calendar that matches its memo, a way back
from a period made by mistake, and keys they can choose. Smooth look first (CLAUDE.md): round
things are anti-aliased pictures; no step may hold the app longer than today's pages do.

## 1. Transparency on the memo colour page, all notes or this one
- The memo colour page (`set_color`) gets a card under the swatches: the transparency slider
  (0–90 %, the number box and its marks, as the Transparency page has) and a checkbox
  "모든 노트에 적용" / "Apply to all notes".
- The Transparency page (`set_transparency`) keeps its slider and gets the same checkbox. The two
  pages move together (a change on one shows on the other, in every open Settings).
- Checked (the default, today's behaviour): the slider sets every note's transparency
  (`prefs.transparency`, every `pad.transparency`).
- Unchecked: the slider sets this note window's transparency only (`pad.transparency`); the
  others keep theirs. Saved per window as today's `Pad.transparency` already is.
- Checking it again: every note takes this note's value.
- New pref `transparency_all: bool = True`. On load with it True, every pad takes
  `prefs.transparency` (as now); False, each pad keeps its own.
- The checkbox is a picture (rounded box with a tick, `todo_box_photo`-style, cached), not a Tk
  checkbutton.

## 2. Calendar in its memo's colour
- The main theme colour page (`set_theme_color`) gets a switch row (the list's `Switch`):
  "캘린더에 메모 색 쓰기" / "Calendar in its memo's colour". Default off (today's look).
- On: each calendar is painted in its own note's colours (the note window's `colors`), docked or
  not (one calendar per note). Changing the memo's colour (or the memo shown) repaints its
  calendar at once. Off: the main theme colour, as now.
- New pref `calendar_memo_color: bool = False`. One place decides a calendar's colours
  (`App.calendar_colors(nw)`); every `calendar.recolor(self.app.theme_colors())` goes through it.

## 3. A period memo made by mistake can be undone
- Dragging across days makes a period memo (`Calendar.new_period`). It now shows, in the note's
  bottom bar, as moving a memo does: "12/1 ~ 12/3 기간 메모를 만들었어요" + Undo.
- Undo: the new memo goes and the memo shown before comes back. If text was typed in it since,
  Undo moves it to the bin instead (restorable), never loses words.
- Esc while dragging across days: the drag stops, nothing is made, the ghost band goes.

## 4. Keys page: the look, and keys the user chooses
### Look
- Keycaps with `+` between keys of one combo and `/` between alternatives, muted:
  `[Ctrl] + [B] / [I] / [U] / [T]`, `[Ctrl] + [Shift] + [L]`, `[Ctrl] + [PgUp] / [PgDn]`.
- A row of several functions (format, pictures) is one row while their keys share the same
  modifiers (`Ctrl + B / I / U / T`); when one is changed to other modifiers, each is written in
  full: `[Ctrl] + [Shift] + [K] / [Ctrl] + [I] / …`.

### Choosing a key
- Changeable (13): bold, italic, underline, strikethrough, bullets, to-do, previous picture,
  next picture, new memo, new note window, close note, reopen closed note, memo to bin.
  Fixed (shown, not changeable): paste (Ctrl+V), the list's Esc and ↑↓ · Enter.
- In a row, each function's name is clickable (hand cursor, underline on hover; in the format
  row each word on its own). Click: the keys show "키를 누르세요…" / "Press keys…".
- Pressing keys: the combo shows as keycaps as it is held (`Ctrl + …` with only a modifier).
  A combo is taken when a non-modifier key is pressed with Ctrl or Alt (F1–F12 alone allowed).
- Enter applies the shown combo. Esc, a click elsewhere, or leaving the page cancels.
- Refused, with the reason in the row, Enter doing nothing:
  - used by another function: "'노트 닫기'와 겹쳐요" / "Used by 'Close note'";
  - a text editing key: Ctrl+C, X, A, Z, Y, V and Ctrl+Shift+Z: "복사에 쓰는 키예요" style;
  - no Ctrl or Alt (letters, Enter, Esc, Tab, arrows alone), Alt+F4, Alt+Tab: "Ctrl이나 Alt와 함께 눌러 주세요".
- A changed function shows "복원" / "Restore" beside its keys; it puts the default back (if the
  default is now used by another function, that one is refused the same way: Restore shows the
  conflict instead).
- Keys are read by the key's code, not its character, so they work with the Korean input on and
  with Caps Lock (as the fixed bindings do today).
- New pref `shortcuts: dict[str, str]` — only the changed ones, `{"bold": "Ctrl+Shift+K"}`;
  bad entries dropped on load.
- Every open note re-binds at once. The tooltips and menus that name a key (`tip_bold`,
  `tip_close`, the text menu's Ctrl+Shift+L, …) show the chosen key.

## Approaches (the keys)
- **A registry (chosen):** one module lists the 13 actions with their default combos and where
  they are bound; each note binds from it and re-binds on change; Settings and the tooltips read
  it. One source for bindings, the page and the texts.
- Re-binding by editing each `bind` call site with a lookup: no table to check conflicts against,
  the texts stay hard-coded.
- A global key hook (Windows): reaches other apps' keys, unrelated to the ask; rejected.

## Not in this
- Mouse gestures stay fixed. No import/export of keys. No per-note keys.

## Left to the builder
- Exact wording of the English texts; the row's layout widths; how the recording row looks
  while waiting (a soft pill like the hex row's is fine).
