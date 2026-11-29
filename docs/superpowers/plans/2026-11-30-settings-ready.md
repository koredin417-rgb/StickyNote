# Settings ready at once — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings' list opens fully drawn within about two frames at any note size. It is drawn on
one canvas instead of ~170 widgets, and made ahead while the app is idle.

**Architecture:**
- `ScrollArea` gains an items mode: no inner Frame, and the content's height is set by its owner.
- A new `SettingsList` (in `settings_list.py`) draws the groups, cards and rows as canvas items. It
  places about 10 quick controls with `create_window`, and handles hover, click, cut names and
  tooltips.
- `SettingsView` uses it in place of its widget rows.
- The note makes its view ahead on `clock.idle`.

**Tech Stack:** Python 3.15, Tkinter, PIL (icons and dots stay `app.icons.photo` / `dot_photo` pictures).

**Spec:** `docs/superpowers/specs/2026-11-30-settings-ready-design.md`

## Global Constraints

- **Look:** it looks the same as v1.2.13. Captures before and after are compared, zoomed, in light,
  dark, ko and en, narrow (320) and wide (600).
- **Round shapes:** they stay anti-aliased PIL pictures. No `create_oval` or `create_arc`.
- **Tests:** they run on the hidden desktop only (`tools/hidden_tests.py`). Input tests send real
  events through Tk's queue (`event_generate(..., when="tail")`).
- **No work in a motion's frames:** making ahead runs via `clock.idle`.
- **Real notes:** never touch `%APPDATA%\StickyNote`.

## Review Focus

1. A language switch rebuilds the window. The list must come back in the new language, and the
   names must be cut anew (English is longer). Test: `test_settings_list_follows_language`.
2. Resizing while Settings is open changes the rows' width. The quick controls go to a second line
   when narrow, and back when wide. Test: `test_quick_control_stacks_when_narrow`.
3. A dark note gets dark cards with readable ink, and the hover tint stays readable. Test:
   `test_settings_list_dark_note_colors`.
4. The pointer leaves through an embedded control, so the hover must end. Test:
   `test_hover_ends_when_pointer_leaves`.
5. Wheel scrolling at the ends gives the bounce, and the items come back exactly. Test:
   `test_bounce_returns_items`.

---

### Task 1: ScrollArea items mode

**Files:** Modify `StickyNote/app/ui_common.py` (`ScrollArea`). Test: `tests/test_settings_list.py`.

**Interfaces — produces:**
- `ScrollArea(master, app, items=False)`.
- With `items=True`: no `inner` (it is `None`), and `set_height(h: int)` sets the scrollregion to
  `(0, 0, width, h)`.
- `_bounce` moves the tagged items by tag `"content"` instead of `inner`'s window. They are back at
  their own place at the end.

- [ ] Test `test_bounce_returns_items`: an items area with a rectangle tagged `"content"`, a set
  height taller than the view, scrolled to the end. A real wheel event past the end (`<MouseWheel>`
  via `event_generate`, `when="tail"`). Pump 1 s. Assert the rect's `coords` equal those before.
- [ ] Implement it. Then run `tools/hidden_tests.py -p test_settings_list.py`: PASS.

### Task 2: SettingsList on one canvas

**Files:**
- Create `StickyNote/app/settings_list.py`.
- Modify `StickyNote/app/ui_views.py` (`SettingsView.__init__`, `_list_row`, `_fit_name`,
  `_fit_quick`, `_sync_rows`, `recolor`, `sync`).
- Modify the tests that read the old widgets: `test_anim_channels`, `test_first_start`,
  `test_phase11_rail`, `test_phase9a`, `test_phase9b`, `test_phase9b3`, `test_phase9d`,
  `test_report`, `test_update_settings`.

**Interfaces — produces:**
- `SettingsList(sv: SettingsView, area: ScrollArea)` with these members:
  - `.rows: dict[str, Row]`, where `Row` has `key`, `top`, `bottom` (canvas y), `bg`, `icon`,
    `name`, `value`, `dot`, `chev`, `line` (item ids or None), `full: str` (the uncut name),
    `control` (widget or None) and `stacked: bool`.
  - `.layout(width: int) -> int`: returns the content height.
  - `.recolor()`.
  - `.sync_values()`.
  - `.text(item) -> str`.
  - `.tip_text: str`: the tooltip that shows now, or "".
- `SettingsView.list_rows[key]` returns that `Row`.
- `row_icons[key]` returns its icon item id.
- `quick[key]` returns the control widget, as now.
- `cards` returns a list of `(card rect id, strip ids)`.

- [ ] Tests (new, in `tests/test_settings_list.py`), all at 320 px and at 600 px wide:
  - `test_rows_do_not_overlap`: each row's `top` is at or below the previous row's `bottom`.
  - `test_name_cut_and_tip`: at 320 in English, at least one name ends in "…". Hovering it (real
    `<Motion>` at the name's bbox) gives `tip_text == row.full`.
  - `test_hover_tints_row` and `test_hover_ends_when_pointer_leaves`.
  - `test_click_opens_page`: real `<ButtonPress-1>`/`<ButtonRelease-1>` on the `set_font` row, then
    `sv.opened == "set_font"`.
  - `test_quick_control_stacks_when_narrow`.
  - `test_settings_list_dark_note_colors`.
  - `test_settings_list_follows_language`.
- [ ] Update the old tests to read items through `sv.list.text(row.value)` and the rest.
- [ ] Implement it. Match the v1.2.13 geometry exactly: measure it first from the widget version
  (each row's height, the x of each part, the caption pad, the card pad and the strips) with a
  scratch script, and use those numbers.
- [ ] `-p "test_settings*.py"`, then the files above: PASS.

### Task 3: Made ahead, kept

**Files:** Modify `StickyNote/app/ui_note.py` (`_prefetch_settings`, `_free_settings`, the note's open).

**Interfaces — produces:**
- `NoteWindow._ready_settings()`: called via `clock.idle` after the note is shown. It makes the view
  if the note is shown (not minimized, folded or closing).
- `_free_settings` frees only a view whose detail pages were made (`sv.pages` not empty).

- [ ] Tests:
  - `test_settings_made_ahead_when_idle`: a fresh app, pump until `not clock.busy` plus 1.5 s, then
    `nw._settings_view is not None`.
  - `test_list_only_view_is_kept`: with `SETTINGS_KEEP_MS` patched small, open and close Settings
    without a page. The view is still there.
- [ ] `test_lean_motion.py`'s `SettingsFreedTest`: it opens a page first, then expects the view freed.
- [ ] Implement it. Run those tests: PASS.

### Task 4: Measure, look, preview

- [ ] **Timing:** a scratch timing script on the hidden desktop: `show_settings()` call time and the
  time to the first full `update()`, cold and warm, at 320 x 420 and at 600 x 700. Do it before
  (the v1.2.13 worktree at `main`) and after.
- [ ] **Frames:** `tools/frame_probe.py settings_open`, before and after.
- [ ] **Captures:** zoomed hidden-desktop captures, before and after, side by side (the list in
  light and dark, ko and en, 320 and 600, one row hovered).
- [ ] **Preview:** the preview from the worktree, for the user.

### Task 5: Ship

- [ ] **Suite:** the full suite green, with the progress bar.
- [ ] **Version:** VERSION 1.2.14, CHANGELOG, and the pins.
- [ ] **PR and release:** a PR. Merge it and release when the user asks.
