# Sticky Note: whole-program analysis (v1.2.31, 2026-12-06)

Measured on a hidden desktop with scratch data. Tools: baseline, idle, render, interact, memory,
transition and frame_probe in `tools/`, plus two one-off scripts: a 30 s idle count after a long
settle, and a per-key profile. Two read-only code reviews covered startup, saving and background
work, and the per-event paths. Every finding below was checked against the code; the ones marked
*measured* also have numbers.

## Where things stand

| Area | Now | Last full check | Verdict |
|---|---|---|---|
| Drag (16 linked notes) | 4.6–7.6 ms a frame, 0 missed | 4.6 | good |
| Resize one note | 7.9 ms p50 | 6.1–6.6 | fine |
| Group resize (16) | 18.9 ms p50, every frame over the 13.9 ms budget | 17 (v1.2.29) | known: window sizing ~7 ms + group line ~3–4 ms |
| Typing, real key events | 0.1 ms p95 a key | 0.04 | good (see note 1) |
| Page changes once started | 13.9 ms frames, ~2 ms work | — | good |
| **Click to first frame** | Settings 78 ms, colour page 80, list 70, settings→memo 60 | — | **the most visible lag** |
| New note | one 167 ms hitch | explained in v1.2.27 | known |
| Opening 20 notes | 19 of 94 frames missed (`show` → `update_idletasks` 25 ms) | — | worth a look |
| Memory, 5 notes | 81 MB private at start, +~2 MB each use cycle (pictures and Python flat) | — | **worth a look** |
| Idle, settled | a garbage collection every 10 s, the screen poll every 15 s | 2 wakeups / 10 s | good |
| Save, no change | 0.003 ms | 0.001 | good |

Note 1: render_bench's "keystroke in a 3000-line memo" went 0.15 → 1.6 ms, but it inserts text without
key events, so the app goes idle after every key and takes the note's picture (1.2 ms) each time. With
real keys the caret keeps the app busy and the picture is taken once, after typing stops. Real per-key
work in a 3000-line memo: the checkbox drawing, ~0.8 ms (`note_text._draw_boxes`).

## Findings, ranked by what you would feel

### A. Click-to-first-frame lag on page changes (measured)
- `memo → settings` holds the click 78 ms before its first frame, `settings: list → color page` 80 ms,
  `memo → list` 70 ms and `settings → memo` 60 ms. That is 4–6 frames of nothing after the click.
- frame_probe puts it in `note_drill._drill_now → update_idletasks` (11.5 ms), `winapi.paint_now →
  update_idletasks` (12 ms), the snapshot (3.5 ms) and laying out the page at its size.
- Direction: have the page laid out and painted ahead (as the Settings list already is), so the click
  only starts the slide; and cut the two full `update_idletasks` passes to the one window that changes.

### B. Memory held by the side rail's text pictures (code + measured total)
- With the calm rail on, after each typing pause a note makes pictures of its text at 19 widths for
  the rail's slide (`rail_calm._warm_wrap`). The code's own note says 4–15 MB a note, kept for the note's
  lifetime. With 5 notes the app holds 81 MB private at start.
- Direction: capture only the widths where the line breaks change, and reuse a crop where they don't
  (most 2 px steps wrap the same); drop them for notes not touched in a while. Same look.
- The +~2 MB a cycle in memory_bench (Tk pictures and Python flat) should be re-checked once B is in.

### C. Things that pile up over a session (code)
1. **Settings' scrollbars add a pointer handler to the note every time Settings is rebuilt.**
   `ui_motion.OverlayScroll` binds `<Motion>` on the note window with `add="+"` and never removes it;
   Settings is freed 60 s after you leave it and rebuilt next time, so every visit after a minute adds
   two more handlers that run on every pointer move over the note.
2. **The update card's `<Configure>` binding is never removed** (`update_card.py`), and its 200 ms
   on-top check isn't cancelled on close. While the card is up, every drag frame of its note also runs
   `update_idletasks` and an immediate `geometry` for it.
3. **Dragging an undocked calendar isn't once per frame.** Every mouse event moves it and its linked
   notes at once (`ui_calendar._move_to`), not in the frame's one batch as note drags are.
4. **The resize outlines are cleared and redrawn every frame even when unchanged** (`motion.Outlines.show`).
5. **Calendar chip titles are fitted one character at a time** (`cal_draw._split_line`, `_fit`), on every
   draw, including every frame of a calendar grip resize. `ui_tokens.fit_text` already does it by halves.

### D. Saving on the UI thread (code + measured)
- After every typing pause (~650 ms) the whole notes file is serialised, written, fsynced and renamed
  on the Tk thread: 4–5 ms with 20 notes, 9 ms with 500 (baseline spans). It can cost a frame if
  something is moving.
- At startup the first save always writes and re-reads the file it just loaded (`store` `_written` is None).
- Direction: write on one background thread (latest payload wins, quit waits for it); skip the startup
  write when the payload equals what was loaded. Data safety stays as it is (same atomic replace).

### E. Startup (code)
- Imports needed later (updater with zipfile/bz2/lzma, webbrowser, colour/file dialogs, PIL ImageGrab and
  ImageFilter) are loaded before the first note; the font list is read twice; the icon is resized 5 times
  with LANCZOS. Estimated 20–50 ms together (to be measured with `-X importtime`).
- Opening 20 notes misses 19 of 94 frames, in `ui_note.show → update_idletasks`.

### Smaller (do alongside the others)
- `error.log` is never trimmed and is read whole at start.
- The format buttons are recomputed on every selection event (once a frame would do).
- A page change rebuilds a 768-entry colour table every frame (`note_drill.fade_to`).
- The group line is a Tk `smooth=True` polygon redrawn each group-resize frame (the look rule says
  anti-aliased pictures for curves).

## A, looked into (2026-12-06): no change
Timed without the profiler (`tools/slow_calls.py --wait 6`, and marks in the code, removed after):
- **memo → Settings** (66–80 ms to the drill's first frame): the grown card is painted on the screen
  at ~8 ms, so the click is answered at once; then the window's frames to its size 14–17 ms, Settings'
  sync and layout ~15–17, the page view 3, the drill's first frame 22–25. Each step is there for a past
  fix (black growing parts v1.2.7, layout at the old width v1.2.17).
- **Settings → memo**: Settings' picture is put up where the note will be before the window shrinks
  (`_hold_for_shrink`), so it too answers at once.
- **Other page changes**: the first moving frame comes 25–45 ms after the click; nearly all of it is
  Tk laying out and drawing the new page under the cover (`_drill_now`'s `update_idletasks`).
- **A setting's page, first opened**: ~40 ms more than later (82 vs 36 ms for colours), even with the
  page made ahead. Making every widget's window ahead (753 windows, 219 ms) took off ~13 ms; laying each
  page out once ahead took it all off, but costs 30–167 ms a page in one piece (keys: 167), which a
  click meanwhile would wait for: a worse trade than the 40 ms it saves once per Settings visit.
- Verdict: nothing safe to take off; left as it is.

## B, done (v1.2.34)
Of the 19 widths' pictures only those where the text's picture changes are kept, and the last width's
(1 of 19 for a short memo, 4-5 for long text). memory_bench, private bytes with 5 notes: 79.0 → 51.5 MB at
start, 90.3 → 61.1 MB after three cycles. The ~1 MB a cycle that remains is outside Tk's pictures and
Python's objects (both flat).

## D, done (v1.2.33)
Autosaves written on a save thread; autosave time on the UI thread 3.6 → 0.5 ms (20 notes), 7.3 → 3.0 ms
(500). The startup save no longer rewrites and re-reads an unchanged file.

## E and the smaller items, measured (v1.2.35)
- Imports, warm (`-X importtime`, with bytecode caching on, as the installed app runs): 128 ms in all;
  what could load later is ~17 ms (updater 12, which the app creates at the start anyway; file dialog 2,
  screen grab 1.4, web browser 0.9, colour chooser 0.8). Left as is.
- The font list: 0.3 ms (cached after). The icon at 5 sizes: 12.8 ms. The fade table per page-change
  frame: 0.05 ms. Left as is.
- error.log: capped at the start (over 1 MB: its newest 256 KB kept) and read only to that much (done).
- Note for measuring: this machine's shells set PYTHONDONTWRITEBYTECODE=1, which makes every import
  compile again (354 ms instead of 128); unset it for startup timings.

## Suggested order
1. C (small, clear, no look change), with tests for each.
2. A (the lag you feel most).
3. D (saving off the UI thread).
4. B (memory), then re-run memory_bench.
5. E and the smaller items.
