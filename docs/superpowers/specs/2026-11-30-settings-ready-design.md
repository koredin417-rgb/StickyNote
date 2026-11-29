# Settings that opens at once, at any note size — design

2026-11-30. Follows v1.2.13. Branch `settings-ready`.

## Intent

The user still sees Settings stutter when it opens: "I just want it to load fast and smoothly,
regardless of the size of the note." Their first idea was a page made ahead, already laid out,
so opening it only shows it. They left the how to us.

## What happens today

- **One page per note.** Each note makes its own `SettingsView` (`ui_views.py:1423`): the list of 20
  settings in 5 groups.
- **About 170 widgets.** Each row is a Frame plus icon, name, value, dot and chevron Labels, with
  Frames for the separator lines and the card "lift" strips. It is all packed into a
  `ScrollArea.inner`.
- **When it is made.** The page is made when the pointer rests on the gear (`_prefetch_settings`) or
  at the click. It is freed again after `SETTINGS_KEEP_MS`.
- **Window size.** A small note grows to `SETTINGS_MIN_W x SETTINGS_MIN_H` (320 x 420) for
  Settings. A bigger note shows Settings at its own size.
- **The stand-in picture.** A picture of Settings from last time (v1.2.12–13) shows at the click.
  The real page is then laid out under it, which takes about 130–210 ms of Tk geometry work and
  drawing on the main thread. During that time the app is frozen: that is the stutter still felt.
- **Making the windows ahead** saved only about 45 ms. The cost is the number of widgets to lay out
  and draw, not their creation.

## Goals

- **The click:** Settings shows, fully drawn, within about two frames of the click. No main-thread
  stretch over 30 ms while it opens.
- **At any size:** the same at 320 x 420 and on a big note (for example 600 x 700). A resize while it
  is open stays smooth.
- **The same look and behaviour:** groups, cards with their lift, rows, icons, values, colour dots,
  chevrons, separator lines, the hover tint across the whole row, the cut names with the full name
  on hover, the tooltips, the click that opens a page, the quick controls in their rows (beside the
  name, or on a second line when narrow), wheel scrolling with the glide and the bounce, and the
  light and dark cards.

## Non-goals

- The pages opened from the list (colour, font, transparency and so on) stay as they are. They are
  made on first open and slide in. They can be done the same way later if they are felt to lag.
- No new Settings size or placement rules. The growing card and the stand-in picture stay.

## Anti-goals

These would make it a failure even if it is faster:

- Any visible change in how the list looks. Captures before and after must match, apart from
  anti-aliasing noise.
- Jagged round shapes. Dots and icons stay anti-aliased PIL pictures (CLAUDE.md "Look").
- A second window floating over the note.

## Approaches

- **A. One fixed size for all notes.** Settings is always 320 x 420, and one page is ready at that
  size. It is fast, but a big note would show a small Settings panel, so the look changes. Not chosen.
- **B. A list that is cheap to lay out at any size (chosen).** The list is drawn on the scroll
  canvas as items (text, pictures, rectangles) instead of ~170 widgets. Only the quick controls stay
  real widgets, about 10, placed with `create_window`. Fitting the list to a size is a redraw of a
  few dozen items. The page is made ahead while the app is idle. The user handed us the how, and
  this is our pick.
- **C. One shared Settings window that moves to whichever note opens it.** Tk widgets cannot move
  between windows, so it would be a separate window over the note. That brings back the
  window-over-window troubles fixed on the rail in v1.2.10–13. Not chosen.

## The design

1. **The list on one canvas.** `ScrollArea.canvas` holds the list's items directly, with no inner
   Frame of rows:
   - each group: its caption, its card (rectangle with a 1 px edge), and the lift strips;
   - each row: its separator line, icon picture, name text, value text, dot picture and chevron;
   - the end space.
   A layout function places everything for a given width. It runs on `<Configure>` of the canvas
   and after `sync` and `recolor`. It moves items and changes their text, and only makes new items
   the first time. The scrollregion is set from the content's height.
2. **The rows' behaviour on the canvas:**
   - **Hover:** a row's background is a rectangle item, tinted on enter. The pointer is tracked by
     row bounds on `<Motion>`/`<Leave>` of the canvas.
   - **Click:** opens the row's page.
   - **Cursor:** a hand over a row that opens a page.
   - **Cut names:** the name is cut with … to the room left, as `_fit_name` does now, measured with
     the font.
   - **Tooltips:** a tooltip on a canvas item (the cut name's full text, and the quick rows' help).
     This needs a small item-tooltip helper beside the `Tooltip` in `ui_common`.
3. **The quick controls stay widgets.** These are `Switch`, `Stepper` and the choice chips
   (`FlatButton`s in a frame). Each is placed with `create_window` in its row: beside the name, or on
   a second line when the row is too narrow (the same rule as `_fit_quick`). The row's height follows.
4. **Made ahead.** A note's Settings page is made once the app has been quiet a while after the note
   opens (`clock.idle`, one note per idle run), not only on gear hover.
   - With about 10 widgets it is cheap to keep, so `_free_settings` no longer frees it after
     `SETTINGS_KEEP_MS`. It goes with the note.
   - Gear hover still makes it if it is not made yet.
5. **Shown at once.** On open, the list is already laid out for the note's current width, so showing
   it costs a redraw at most. Opening a small note still grows the window under the stand-in card as
   now. The page's layout for the grown width is done before the card fades.
6. **Names for tests.** The attributes that tests and other code use stay available with the same
   meaning where they still make sense. `list_rows`, `row_icons`, `quick` and `cards` become
   item-id records, for example `list_rows[key]` → an object with the row's bounds and its name,
   value, dot and chevron item ids. Tests that read widget options (`cget("text")`, `.tooltip.text`,
   `cget("image")`) change to read the canvas items. A small helper in the tests reads an item's text.

## Measuring "done"

- **`tools/frame_probe.py settings_open`:**
  - the longest main-thread stretch while opening, before and after;
  - the time from the click to the first frame that shows Settings fully drawn;
  - at 320 x 420 and at about 600 x 700.
- **Captures:** zoomed hidden-desktop captures of the list before and after, in light and dark, Korean
  and English, a narrow note (quick controls on a second line) and a wide one, and a row hovered.
  They are compared side by side.
- **Tests:** the full suite green on the hidden desktop, with the Settings tests updated to read
  canvas items.

## Calls made after the builder check (ours, not the user's)

- **What "done" means.** The click must feel instant at any size. If the list alone does not bring
  every stretch under 30 ms, the rest of the open path may be reworked (the stand-in card,
  `update_idletasks`, `sync`), as long as nothing visible changes.
- **The real page under the stand-in card.** On a small note, the real page must be laid out and
  drawn under the card within about two frames, so the card can go at once. The stand-in picture
  alone does not count as "drawn".
- **What is kept.**
  - Only the list is kept for the note's life.
  - A view whose detail pages were opened is freed after `SETTINGS_KEEP_MS` as today. It is made
    again (list only) at the next idle.
  - `SettingsFreedTest` keeps its meaning for opened pages.
- **Made ahead for which notes.** Shown notes only: not minimized, not folded, not closing. One note
  per idle run. If one build is over 30 ms, it is split across idle runs. A click before the build is
  a cold build, which must also stay small. Measure it.

## Left to the builder

- The exact item structure, the item-tooltip helper, and how row bounds are kept.
- The idle timing for making pages ahead, as long as it never runs during a motion's frames.
- Whether the lift strips and the edge are drawn as rectangles or as one picture per card.
