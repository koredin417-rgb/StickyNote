# Changelog

## 1.2.41 — 2026-12-13

### Improved
- **Settings pages hand over.** Going into a setting's page and back, the page shown fades out first
  and the new one grows in after it, never one over the other. Before, the old page's rows and buttons
  showed through the new one for a moment.

### Fixed
- **No empty buttons in a Settings page change.** The switches, the 전체/줄임/끔 and 한국어/English
  choices and the − 2 + counter sometimes showed as empty spots or flat colour blocks while a page
  came in: its picture was taken before they had drawn.
- **No picture left behind after Settings and Esc pressed fast.** A still picture of the note could
  stay on the screen over it; a second page change began while the first was still putting its
  window up, and only one of them was closed.

## 1.2.40 — 2026-12-13

### Improved
- **"Update now?" asks again.** When the app finds a newer version by itself (when it opens, and when
  the day changes), its card beside the Settings button asks every time, not once a version. Update
  downloads, checks and installs it right there, showing how far it got, and Sticky Note opens again
  in the new version; Not now closes it until the next check. Before, after Not now (or a restart)
  only the red dot on the Settings button was left, and the update had to be installed from
  Settings > Update.

## 1.2.39 — 2026-12-13

### Fixed
- **An update no longer fails with "Couldn't start the installer".** Each time Sticky Note
  started, it deleted every earlier update download, including one that another Sticky Note
  (the developer preview, or the test suite's apps) was installing at that moment. Downloads
  from the last hour are now left alone, and the tests clean only a scratch folder of their own.

## 1.2.38 — 2026-12-13

### Improved
- **Settings rows answer the press.** From the moment the mouse goes down, a row deepens and its
  arrow nudges toward the page it opens, so the short wait before the page slides in is part of
  the press. Dragging off the row while holding lets it go, and dragging back presses it again.

### Fixed
- **Switches keep their picture.** In a long session a switch at rest could lose its picture and show
  as an empty gap until Settings refreshed: the shared picture cache threw out old switch pictures
  that a switch was still showing. Each switch now holds its own.
- **An off switch shows its off knob.** On some dark notes an off switch in Settings showed the on
  knob's colour (white); at rest a switch now always shows its own state's colours.

## 1.2.37 — 2026-12-07

### Improved
- **A new look for Transparency.** The slider under the memo colour palette, and the one on Settings'
  Transparency page, is a thin track tinted like glass: the note's own colour solid at 0 %, fading
  into a checkerboard at 90 %, with a white knob. The number is quiet text (no pill), the tick dots
  are gone, and "Apply to all notes" is an on/off switch, like those in Settings.
- **Switches slide.** Every on/off switch moves its knob across in 180 ms, its colours going over
  with it; clicked again half way, it turns back from where it is. With Animations off it jumps.
- **Choices in Settings fade.** In rows such as Animations (전체 / 줄임 / 끔), a choice under the
  mouse glows in slowly and fades back when the mouse leaves; a click fades the new choice in while
  the one before fades out, both at once. With Animations off they change at once.

### Fixed
- **Settings keeps its size when you minimize it.** Settings shows in a window bigger than a small
  note; after minimizing and opening it again, it came back at the note's size. Now the minimize
  button is off on Settings (dimmed, and a click does nothing). Minimized another way (the taskbar
  button, Win+M), it fades out and comes back at Settings' size the whole way.

## 1.2.36 — 2026-12-06

### Improved
- **The line around notes moving together has smooth corners.** When notes move or resize as a group,
  the line around them was Tk's own curve in a window with a see-through key colour, so its round
  corners were steps of whole pixels. It is now a picture with soft edge pixels, in a window that is
  see-through pixel by pixel, and clicks still pass through it. It costs no more than before: a drag
  only moves it, and a resize writes only the narrow bands where the line can be (a group resize with
  16 notes takes about 18 ms a frame, it was about 19).

## 1.2.35 — 2026-12-06

### Fixed
- **The error log no longer grows without end.** `error.log` was never trimmed, and the app read all of
  it at every start. An error that repeats can write a lot, so a log over 1 MB is now cut to its newest
  256 KB when the app starts, and only that part is read to find the newest errors for a report.

## 1.2.34 — 2026-12-06

### Improved
- **About a third less memory.** For the side rail's slide, each note kept a picture of its text at 19
  widths, about 7 MB a note, though most of them were the same picture (a short memo looks the same at
  all of them). It now keeps only the widths where a word moves to another line. With five notes the
  app starts at 51 MB instead of 79 MB. The slide looks the same.

## 1.2.33 — 2026-12-06

### Improved
- **Saving no longer holds up the app.** The save after a pause in typing (and after a note moves) was
  written to the disk while the app waited, 3-9 ms each time, enough to skip a frame of something
  moving. It is now written in the background; the app only takes a copy of what to save (under a
  millisecond with 20 memos). Saving when you quit, when Windows shuts down, or after an action like
  deleting a memo still happens at once, and a failed save still shows red on the note.
- **Starting the app no longer rewrites your memos' file.** The first save after starting wrote the
  file it had just read and read it back, even when nothing had changed.

## 1.2.32 — 2026-12-06

### Improved
- **Less work behind the scenes over a long session.** Each time Settings was opened again a minute or
  more after you left it, its scrollbars left two more handlers on the note that ran on every mouse
  move over it. They now go when Settings is freed.
- **The "Update now?" card leaves nothing behind when it closes.** It kept following its note's moves
  and kept checking that it was on top after it had gone.
- **Dragging a calendar on its own is smoother.** It and the notes linked to it now move once a screen
  frame, as notes do, not at every mouse event.
- **Resizing redraws less.** The dashed outlines showing where things will go are no longer drawn
  again on frames where they have not changed.
- **Long memo titles in the big calendar fit faster.** Cutting a title to its day's width now takes a
  few measurements instead of one for every character.

## 1.2.31 — 2026-12-06

### Fixed
- **The "Update now?" card stays above every note, also ones kept on top.** Since 1.2.30 it stayed above
  its own note, but another note set to stay on top could still go over it when you clicked it or it
  was brought forward (of two windows on top, the one brought forward last wins). The card now stays
  on top, and if one of your notes or calendars ends up above it, it comes forward again within a
  fifth of a second.

## 1.2.30 — 2026-12-06

### Fixed
- **The "Update now?" card no longer hides under a note.** When the app's own check found a new version
  while your notes were minimized, the card opened anyway, alone where the note had been, and the note
  came back over it. Now it waits until a note is on the screen and opens beside that note's gear. If
  you minimize the note while the card shows, the card goes with it and comes back with it. The card
  always stays above its note, also when the note is brought forward or kept on top (pinned).
- **Settings keeps its size when it slides back from past the screen's edge.** Let go of a note in
  Settings past an edge or a corner and the window went back to the note's size while it slid in, then
  grew again. Now the Settings window slides back in at its own size, its docked calendar beside it in
  the same frames.

## 1.2.29 — 2026-12-06

### Smoother
- **Resizing linked notes together is faster again.** Since 1.2.11 (which made each window exactly the
  note at every frame, to stop faint shadow boxes) a group of 16 took about 24 ms a frame, against a
  13.9 ms frame. Each note standing in as a picture kept a canvas as big as its window, so every frame
  resized it too and Tk drew all of it again. The picture now keeps its size while the window changes
  (it grows only in steps, never shrinks) and only what moved is drawn: 24 → 17 ms a frame (p50, three
  runs), the worst frames 29 → 20 ms, and no frame over twice the budget (was 5-22 of 60). Resizing one
  note alone: 8.2 → 6.4 ms. Nothing you see changes: captures before and after match pixel for pixel.

### Fixed
- **A note in Settings, dragged past the screen's edge, no longer loses its calendar.** With the
  calendar docked, letting go past an edge or a corner made the calendar jump back to where the drag
  began, come undocked and glide on alone (at the top left it ended on the note). Two causes: the
  Settings window's box was not kept in step with the drag, and as the note glided back in, its
  calendar was docked again against the note still off the screen, where no side fitted. Now the
  calendar stays docked and beside the window every frame, and ends beside it on its side.

### Looked into
- What is left of a group resize frame: Windows sizing the notes' windows (~7 ms for the 7 in line,
  the cost of each window being exactly the note) and the group line redrawn as it changes shape
  (~3-4 ms).

## 1.2.28 — 2026-12-05

A check-up after 1.2.27: memory, smoothness, idle cost and leftovers, each measured on a hidden desktop.

### Changed
- **No cursor at all once you stop.** The text cursor breathes while you type, and 5 seconds after the
  last key or click it is gone: ours and Windows' own alike. A key, a click in the text or coming back
  to the note brings it back. Before, it breathed forever while a note had the keys, which woke the app
  about 36 times a second and held Windows' 1 ms timer: 394 wakeups in 10 s of idle, now 9 (the 1 ms
  timer let go).

### Fixed
- **A note closed while the app runs leaves nothing behind.** Its rail's queued check, its text
  pictures' warm-up and a new note's lift after its slide could each still fire after it closed, on a
  window that was gone.
- **Quitting leaves nothing behind.** Every timer still waiting is cancelled and the wake channel's
  accepted connection is closed (they fired after quit; the test log held ~1800 such lines).

### Looked into, nothing to fix
- Memory: no leak over repeated page, note and calendar cycles (78.5 MB at start, ~88 MB steady).
- Smoothness: every page change and slide draws a frame every ~14 ms; the work in a frame stays under
  5 ms at the 95th percentile.

## 1.2.27 — 2026-12-01

### Faster
- **The memo list opens sooner the first time.** It is made ahead, unseen, once the app has been quiet
  a few seconds (as Settings is): its first opening from a memo took 69 ms to its first frame, now
  55 ms; later ones stay ~18 ms. (What is left the first time is Windows making the list's own
  windows as they first show.) It is also laid out and shown once out of sight then, so the first
  click costs about what a later one does: with the rail showing, as when you click, 42 → 34 ms
  (later clicks 28-30).
- **A rail button shows pressed the moment it is pressed.** It showed nothing until the release
  (a click is held ~100 ms). Pressing the list or Settings button also starts making its page, and
  the release shows it; let go off the button and nothing happens, as before.
- **Resting the pointer on the list button or the bin link makes that page ahead**, as resting on
  the gear already did for Settings.

### Looked into, nothing to fix
- The new note's "139 ms hitch" in the benchmarks is the pause between its opening blink and the
  caret starting to breathe: nothing moves then. Its frames come every ~14 ms while it slides in.

## 1.2.26 — 2026-12-01

A second look over the UI, its motion and its code (a review of the animation, note, calendar and
Settings, and Windows parts; each fix below found there or in your recording, and pinned by a test
that failed first).

### Fixed
- **No faint band under a note.** To make the rail's slide pictures ahead, an unseen copy of the
  text was laid out 19 times in one window, the note's width by 19 of its heights, reaching far
  below the note; 1/255 of its colour showed there for a quarter second (your recording, 8-10 s),
  and it took the clicks. One copy now, inside the note's own box, at one width at a time.
- **The holiday card goes with its calendar.** It stayed where it was shown, above every app, when
  the calendar was dragged, rode with its note, was resized or changed view; and it is above other
  apps only when the calendar is (its note pinned).
- **Undo of a period memo after the calendar closed** no longer shows an error.
- **The Update card goes with its note.** Closing that note while an update was downloading left the
  card listening; its next news raised an error and stopped the app's update polling.
- **Pinned count:** changed in one note's Settings, it shows the same in another's (stepping from the
  old number there unpinned memos).
- **Animations Reduced:** a minimize or restore whose fade was cut short (a calendar day clicked while
  the note came back) left the note stuck until the app restarted (no minimize, restore or fold, its
  moves not saved). It now ends a moment after its fade's time anyway.
- **A broken character never stops saving.** Half of an emoji (from a paste or the IME) cannot be
  written as UTF-8: every save failed from then on, quitting too, and the edits since were lost. That
  file is written with it escaped, and it reads back as it was.
- **notes.json is never missing.** A save moved it to the backup, then the new file in; when that last
  step failed (antivirus or the indexer holding the file), there was no notes.json until the next good
  save. The backup is now a second name for the old file, and the new one replaces it in one step.
- **An update cut short is put right when the app starts.** Killed half way (power, a crash), it left
  old and new files mixed until the next install; the app now puts the old ones back before it loads
  anything, and while an update is installing, a start from the shortcut leaves its files alone.
- **Right-click or the Menu key while dragging a note** no longer leaves the drag stuck (the whole app
  stayed "moving": moves not saved, page changes skipped, the rail never resting).
- **Animations Reduced:** switching the calendar between small and big no longer shows the new view
  squashed into the old size (or stretched over it) as it fades.
- **A minimized note's sticker stays on a screen:** dragged off it, or its monitor unplugged, it comes
  back onto the nearest screen (the note could not be reached).
- **A docked calendar changing sides** while it still glides no longer sweeps across its note.
- **A calendar day clicked while its note is minimized and folded** shows the note unfolded at that
  day (it came back folded, the day's list out of sight).
- **A note folding or unfolding while it glides** (the note above it folded too, and the column
  closed up) no longer jumps back to where it was, frame after frame and as it ends: the fold takes
  its spot from the glide.
- The rail's pictures of the text, made ahead for its slide, are taken once the text is laid out at
  each width (taken at once, a busy app could take one a little scrolled, and the slide's last frame
  then differed from the note).
- Closing the calendar during a month's slide shows no error.
- A closed note's border settings are forgotten (a new window given its handle could show Windows'
  default border).

### Faster, lighter
- The transparency preview in Settings keeps one picture, drawn again in place (it kept one for every
  value the slider passed, ~190 KB each at 150 %, for good).
- The Update card no longer lays itself out again for every widget of its note that changes size.
- An update no longer journals, moves and deletes every compiled `.pyc` of the installed runtime (an
  fsync a file); the first start after it need not compile the standard library again.
- Window pictures (`winapi.snapshot`) take the bitmap out of its DC before reading it, as Windows asks.
- The rail's slide draws its first frame once (it drew the whole note twice before it moved), and a
  closed note lets go of its 19 pictures of the text (4-15 MB).

## 1.2.25 — 2026-12-01

The list, bin and Settings views' code tidied (the clean-up's fourth area). Nothing you see changes.

### Code
- `ui_views.py` (2,100 lines) split by role: the memo cards' colours and lift (`list_cards.py`),
  Settings' view and its tables (`settings_view.py`) and the bin's view (`bin_view.py`); the list
  and the memo preview stay (1,170 lines).
- Gone: Settings' old page slide (the drill replaced it), an unused icon helper, an old table of
  key rows (the keys page reads shortcuts.py), two unused methods, and unused imports.

## 1.2.24 — 2026-12-01

### Fixed
- **No black boxes while the calendar's grip makes it bigger.** Each frame of the drag made the
  window bigger first and drew it a frame later, so the part just uncovered showed black; now it
  is drawn for the new size first, then sized and painted at once, as its grow and shrink are.

### Code
- The calendar (`ui_calendar.py`, 2,550 lines) split by role into mixins: its drawing
  (`cal_draw.py`), its size and place (`cal_dock.py`), its view change (`cal_morph.py`) and its
  days used (`cal_days.py`); 700 lines stay. An unused auto-layout fit and unused imports gone.

## 1.2.23 — 2026-12-01

The UI's shared code tidied (the clean-up's second area). Nothing you see changes.

### Code
- `ui_common.py` (2,800 lines) split by role into a chain of parts: `ui_tokens.py` (constants, text
  helpers), `ui_color.py`, `ui_pictures.py` (the smooth pictures), `ui_motion.py` (animation,
  menus in and out, scrolling) and `ui_widgets.py`; `ui_common.py` keeps the text and entry helpers
  and the menus (500 lines) and passes every name on as before.
- The 13 picture makers share one cache decorator (`@_kept`) instead of each repeating its steps;
  every picture checked byte for byte the same.
- Gone: imports nothing used, a + badge on icon buttons nothing asked for, a menu helper nothing
  called, a second copy of an easing.

## 1.2.22 — 2026-12-01

The note window's code tidied (the first area of the clean-up, one area a release).

### Fixed
- **Undo in the bottom bar after a memo went to the bin** brings that memo back. With another
  message's Undo still showing (a period memo made, say), it ran that one instead.

### Code
- `ui_note.py` (4,800 lines) split by role: the page change (`note_drill.py`), the text
  (`note_text.py`) and moving and resizing (`note_move.py`) are mixins of the note window; 2,490
  lines stay.
- Gone: 22 imports nothing used, an unused constant, attributes only ever written, guards for
  attributes always set, six hand-written copies of one helper; the bottom bar's messages share
  one setter; the memo text's margins are measured with kept fonts (no new font objects a look).

## 1.2.21 — 2026-12-01

### Changed
- **A newer version asks "Update now?"** in its popup beside the Settings button, with Update and
  Later. Update installs at once, no page opened, and the popup shows how it goes (downloading,
  installing, or what went wrong, with Update again). Later (or ×) closes it, and the red dot on
  the Settings button reminds until the update is in; no dot while the popup asks.

### Fixed
- **A calendar goes back to its own side.** A note made wide put its calendar below (no room on
  the right or the left), and it stayed below once the note was small again. It keeps the side it
  was put on, and comes back to it as soon as there is room; locked beside the note's other side,
  that side is its own.
- **Update now / Not now above the release notes** on the Update page: long notes pushed them
  down out of reach.

## 1.2.20 — 2026-12-01

### Fixed
- **A calendar locked beside another note takes that note's colour** (with "calendar in its
  memo's colour" on). Unlocked, then locked beside a note of another colour, it kept its old
  note's colour; so did a calendar handed to another note when its own closed.

## 1.2.19 — 2026-12-01

A newer version tells you itself, and transparency moves under the memo colour palette.

### New
- **A newer version tells you:** the app looks for one when it opens and again when the day
  changes. A red dot shows on every note's Settings button, and a popup beside it, once per
  version, says which version is out; its button opens Settings > Update. No news, or no network:
  nothing shows.
- **Transparency under the memo colour palette** (the colour dot): a slider with dots at
  0 · 25 · 50 · 75 · 90, the number in a pill, and "Apply to all notes": checked, every note;
  unchecked, only this one. The menu stays open while you slide.

### Changed
- **Settings, as before v1.2.18:** the memo colour page has no transparency card, and the
  Transparency page sets every note (one note on its own: under its palette).

## 1.2.18 — 2026-12-01

Keys you choose, transparency on the memo colour page, calendars in their memo's colour, and a
memo made by mistake taken back.

### New
- **Keys you choose** (Settings > Keys): click a function's name, press the keys and see them,
  Enter to keep them, Esc to stop. Keys a text box or Windows uses (copy, paste, undo ...) and keys
  another function has are refused, with the reason. A changed one has **Restore** beside it, and
  tooltips and menus name the keys in force.
- **One row a function** on the keys page (bold, italic, underline, strikethrough ... each with its
  own keys), and the keys go under the names when a small note has no room for both.
- **Transparency on the memo colour page**, with a check box: apply it to every note, or to this
  note only.
- **Calendars in their memo's colour** (Settings > Main theme colour, a switch): off, the main
  theme colour as before.
- **A memo made by mistake is taken back:** a period dragged across the calendar's days offers
  Undo in the bottom bar, and Esc during the drag makes nothing. Ctrl+Z in a memo just made
  (Ctrl+N, a day's new memo, a period), before anything is typed, takes it back and shows the memo
  before. Typed in once, Ctrl+Z is the text's own undo; a new note window is never closed by it.

## 1.2.17 — 2026-12-01

Page changes cost half as much a frame, Settings opens sooner, and making its pages ahead never
holds the app long.

### Smoother
- **Each frame of a page change costs about half** (~2 ms a frame, ~5 before): the old page is
  left out once it has faded, a page fades by a colour table, and the note's rail and top bar are
  one picture kept for the change, only the parts that change (the page's name) blended in it.
  The look is the same.
- **Settings' pages are made ahead a little at a time.** The keys page took ~35 ms in one go
  (~65 ms the first time after the app starts); now no piece is over ~12 ms (~24 ms the first
  time). A page clicked while it is half made is finished at once, never shown half made.

### Faster
- **Opening Settings on a small note:** Settings is laid out once, at its own size. It was laid
  out and drawn three times on the way, as the window's frames took the grown size one after
  another: some 70 ms of every opening, now 25-40 ms.

## 1.2.16 — 2026-11-30

Every page change moves, on every note, and starts at once.

### Smoother
- **The memo, list and bin pages change on a see-through note too** (they cut before: no frame
  reached the screen), and on a solid one the slide starts at once: 150-170 ms after the click
  before, 35-40 ms now. Clicks during a change are kept and done as it ends.
- **Leaving Settings on a small note drills back to the memo** (it was a cut), and **opening it**
  drills in from the note itself, at once (it faded after an idle moment: never while the mouse
  moved), on a see-through note inside the note's own window, never hidden under a second one.
- **No 0.1 s holds after a change:** the rail's pictures made ahead are made a little at a time
  (94-122 ms in one go before), and a Settings page made ahead colours only itself.

### Faster
- **Every picture a change takes is copied from the window's own drawing** (~1 ms; 10-16 ms
  before, the same picture): folding, minimizing, the calendar's grow and the page changes start
  sooner.
- **Less memory:** no pictures of Settings are kept for its next opening.

## 1.2.15 — 2026-11-30

A timer left by a closed window can no longer run something else.

### Fixed
- **A closed window's pending timer could run an unrelated action in its place.** tkinter gave the
  same internal name to one callback after another (2000 in a row, one name), and a timer outliving
  its window found whichever callback held that name now: in the tests, a button's hover handler ran
  with nothing to act on (the stray TypeError in their logs). Every name is unique now; such a timer
  finds nothing and does nothing.

## 1.2.14 — 2026-11-30

Settings at once, at any note size; Settings drills into its pages; the rail never blinks.

### Faster
- **Settings opens at once, the first time too, on a small note and a big one:** its list is drawn on
  one canvas instead of some 170 widgets Tk laid out at every opening, and a note's Settings is made
  ahead while the app is idle. Opening it: 313 → 76 ms the first time and 129 → ~65 ms after on a small
  note (under its stand-in picture); 209 → 39 ms and ~72 → ~42 ms on a big one. It looks exactly as
  before (compared pixel for pixel), and its list scrolls in under 1 ms a frame.

### Smoother
- **Settings drills into a page and back** (your pick among five previews): the page comes up from 94 %
  from the first frame while the list fades under it; back, the other way. Clicks during it are kept and
  done as it ends, so going in and out quickly, the same page too, never shows the list first.
- **Settings pages open sooner:** they are made ahead while the list shows, and the drill's pictures are
  copied from the note's own drawing (~2 ms, was 12-21). First frame 21-59 ms after the click, measured
  on the screen (was 39-95), and the top bar's title changes with the page, not before it.
- **No blank frames on a see-through note:** the drill is drawn inside the note's own window, never a
  second window over it, and the new page is never shown half painted before it.
- **The font list drops open inside the note:** it no longer stutters as it closes on a see-through note.
- **The rail coming back while it goes:** no blink, no second rail beside the first, and it no longer
  stands still while the mouse moves. A click or a key while it goes keeps it.
- **The caret breathes as long as the note has the keys** (it stopped after 5 s).

### Fixed
- **Ctrl+A** lights the written text only, not whole lines to the note's edge.
- **The app could close by itself** coming back to a note just as its rail went (two slides nested).

## 1.2.13 — 2026-11-30

The rail's slide, clean on the screen at every transparency.

### Smoother
- **The rail slides on see-through notes too**, at the note's own transparency, with no highlight
  (its picture was solid over a 10 % note) and no jagged corners: the slide is drawn in the note's
  own window now, one whole picture a frame, handed to Windows at once (GdiFlush) and composed anew
  each frame on a see-through note (its alpha set a byte apart: 0.001 apart was the same byte and
  nothing showed but the end).
- **No pops at the start or end of a slide:** the note is laid out and painted behind the slide's
  last frame before it goes (its new buttons showed white, and the old date, for a frame), and the
  slide's picture is painted the moment it shows.
- **No doubled date:** a picture taken right after a layout change could hold the old date; the next
  slide waits until the note has been painted again, and the late repaint paints for real.
- **Long text re-flows as the rail goes or comes back**, the way text does while a window is resized: its
  lines break anew as the width changes, a word moving to the next line fading across (it snapped to its
  new line breaks as the slide ended). Pictures of the text every 2 px of width are made ahead, unseen,
  while the rail waits to rest or just after a swap; not on notes with pictures or check boxes in their
  text (a copy of the text cannot show those).
- **The pointer back just after the rail rested** slides it back a moment later instead of popping
  it in.
- **Several notes resting in turn** no longer stall each other's slides: a note's picture is taken
  ahead, when idle (each start ~11 ms, was ~19).
- **A motion never waits for the text's pictures:** they are photographed once nothing moves.
- **Settings shows at once for a note of the same colour and size** the first time too: the picture of
  Settings that stands in is the app's, not each note's.

## 1.2.12 — 2026-11-29

The two places the frame probe found choppy, and Settings.

### Smoother
- **Resizing linked notes keeps up with the display.** Each frame sized every note's window on its
  own and painted it twice (12 ms of a 13.9 ms frame for three notes). Now the notes' pictures are
  laid out for their new size first, their windows sized together in one call, and painted once,
  all together: 7 ms (p50) and 9 ms at worst for three, about 3 ms for one.
- **No window regions while resizing:** the window is the note at every frame, so Windows keeps
  rounding its corners (smooth, anti-aliased) and drawing its border and shadow the whole time.
- **Opening a note while others move** no longer stalls them: its widgets are built in one frame
  and it is shown (its first layout and paint, its slide out) in the next, instead of both in one
  (opening 20 notes in a row: 1-3 frames missed of 108, was 7 of 112).

- **Note to Settings is smooth.** Settings' page (about 150 widgets) was made at the click, some
  100 ms before the note grew, and its first frames missed: it is now made while the pointer rests on
  the gear (0 frames missed, was 2-4). And a page change starts its slide once the new page is drawn
  under the old page's picture, not while Tk draws it.

- **Settings shows at once.** Tk takes some 150 ms to lay out and draw Settings' page (its own C code,
  for ~150 widgets), behind a blank card. The card now shows a picture of Settings kept from the
  last time it was open, so the click shows Settings in about 15 ms while the real page is drawn
  under it; on a see-through note the two swap at once (a cross-fade of two see-through layers
  thinned the note halfway). Going back, the pages swap before the window shrinks (Settings
  showed squeezed into the small note for a frame).

### Fixed
- **Settings no longer shows half-drawn** (empty grey row boxes for a moment): the picture standing in while
  the note grows faded out before the page under it was drawn; the page is now drawn first.
- **The font list no longer closes by itself** a moment after it opens: when one of the app's own windows
  takes the focus while the pointer is still on the list or its field, the list takes it back.
- **Settings on a see-through note no longer flashes it solid.** The card that stands in while the
  note grows for Settings was opaque; it is now as see-through as the note, the note hidden under it,
  and the two cross-fade (never denser than the note alone).
- **A calendar dragged or resized, let go at the very moment a frame was painting,** ended in the
  middle of that frame (as a note's resize did, v1.2.11): its release now waits for the frame too.

## 1.2.11 — 2026-11-29

Resizing and attaching, on the screen.

### Fixed
- **No faint larger copies of notes while resizing.** Windows 11 draws a window's shadow under its
  whole window, and a note resized through a window region kept a window bigger than the note: the
  shadow showed through as empty boxes beside the notes (most of all when a group shrank, its
  windows left at their biggest). Each window is now exactly the note shown, at every frame.
- **No note left as an empty box after a resize.** Let go of the mouse at the very moment a frame was
  being painted and the resize ended in the middle of that frame: the frame went on with the note's
  picture gone (an error), and the note stayed a big, mostly hidden window. The release now waits
  for the frame, and a note whose picture is gone mid-resize gets its widgets back.
- **The note being resized no longer gets a window as big as the screen** (v1.2.8), and it does not
  trail the pointer with white edges either: like the notes resized along with it, it is shown
  through a region that matches it.
- **The group line and the outlines cast no shadow.**

### Smoother
- **Attaching a note no longer bumps.** When a dragged note came near another, the magnet lined it
  up at full speed in its first frame (a 65 ms lag): sideways into the gap, or up 30 px into line
  while the hand moved sideways. It now glides there on a spring that starts from the note's own
  speed and settles in about 180 ms, without ever passing the line.
- **The magnet reaches less far:** a note is drawn beside another from 14 px (was 24), lines up with
  its top or bottom from at most 32 px (was a quarter of its height, about 80 px on a tall note),
  and lets go once pulled 24 px away (was 36).

## 1.2.10 — 2026-11-29

The rail, on the screen.

### Fixed
- **A resize grabbed while the rail slides** follows the pointer and ends. The press landed on the
  slide's picture, which went at once, and the rest of the drag went nowhere: the note stayed as a
  still picture. The picture now passes the drag on until the button is let go.
- **No freeze after it:** a note stuck mid-resize made the pictures kept for animations look again
  without a pause, and the app stopped answering. They now wait while anything moves.
- **No second rail sliding in:** coming back just after the rail went, it slid in from a picture
  of the note taken before the note was painted again, with the old rail still in it. A swap this
  soon after the last one now happens at once.
- **No doubled date or text on a see-through note:** after the rail goes or comes back at once, the
  whole note is painted again, now and once its layout has settled (the rail's strip kept the old
  text).

## 1.2.9 — 2026-11-29

Frame timing checked with a new probe. On a 72 Hz display, dragging, tidying, resizing, paging
the calendar and typing already run at the display's rate. A few pieces of work that cost more
than a frame now wait until nothing moves.

### Smoother
- **A closed note's window is taken down once nothing moves:** it is hidden at once (it has faded
  out already). Taking a note's widgets down costs about 17 ms, more than a frame, and it ran in
  the middle of the clock's frame, where anything else still moving waited for it.
- **Closing a note redrew every other note's rail and date row** (about 8 ms with 20 notes open);
  only a note whose calendar button changes is redrawn now.
- **Saving waits for the motion to end** (at most 1 s): an autosave, and the calendar redraw it can
  bring (about 15 ms), no longer land in the middle of a glide.
- **The Undo toast after a move or resize rises once the notes have landed**, instead of laying
  itself out (which flushes all of Tk's pending drawing) during the landing frames.

### Tools
- **`tools/frame_probe.py`** shows where missed frames go: it runs the perf scenarios with a loop
  like Tk's own, records every frame of the clock, and samples the main thread every 0.5 ms
  (with its CPU use, so waiting is told apart from Tk's own drawing). For each scenario: frames
  missed, frames left out on purpose (half rate), and what filled the worst ones. A pause between
  two motions is not counted as a long frame: the older numbers (`tools/baseline.py`) counted
  those, so calendar paging seemed to have 126 ms frames, and opening and closing notes 250 ms.

## 1.2.8 — 2026-11-29

Speed, from a measured diagnosis of every animation and page.

### Faster
- **The memo list scrolls 2.5× faster:** each memo card is drawn on one canvas instead of 15 small
  windows (Windows took about a millisecond to show each). Scrolling 500 memos takes about 4.7 s
  instead of 11, a scroll step about 120 ms instead of 320, and the list opens about a third faster.
  The cards look exactly as before; the bin's cards too.
- **Resizing a note on its own is smooth:** a picture of the note stands in while you drag (as for
  a group, and for the list and Settings), and the text re-flows once when you let go. A step of the
  drag costs 1–3 ms instead of about 28.
- **Opening Settings answers at once:** the note grows under its card first, and Settings is made
  under it (the click waited about 0.2 s before anything moved).
- **Less waking up while busy:** while a menu, the tour or Settings is up, each note looks at
  whether its rail may rest less and less often (it did every 0.6 s).

### Tools
- **The test suite runs in parallel:** `tools/hidden_tests.py` runs the test files on `-j N`
  hidden desktops at once (default 4). The files wait in a queue, the longest first by their times
  from the last run, and each desktop takes the next one when it is free; the results merge into
  one report (every per-test line, every traceback, the usual `Ran N tests` and `OK` / `FAILED`
  lines). The full suite takes about 3.5 minutes instead of 20. A failing file does not stop the
  others; `--rerun` runs a few failing files once more alone on one desktop, to tell a test that
  fails only beside others from a real failure; `-j 1` runs the suite the old way. The runner has
  tests of its own (`tests/test_hidden_tests.py`).

## 1.2.7 — 2026-11-29

The final UI/UX check and optimisation pass.

### New
- **Report a problem:** when something goes wrong, the note says so with a Report button
  ("Something went wrong. Tell the developer?"); after a crash it says so at the next start. Report
  opens a new GitHub issue in your browser, filled in with what went wrong (only the error's
  traceback, your user folder's name taken out, never your memos) and the version, Windows and
  display scale; you add a few words and submit it there. The same is in Settings › Help and app ›
  Report a problem, at any time, with "Show the log file" beside it: error.log picked in its
  folder, to send by mail or chat instead. A crash at the start is now written to error.log too.

### Faster
- **Opening a page the first time** in a session (the memo list, the bin) no longer builds Settings
  in the background: the bin opens in about 46 ms instead of 300, the list (60 memos) in about 150
  instead of 450. Settings is made only when it is opened, which also keeps each note lighter.
- **The memo list opens without a hitch:** it was made twice the first time (once more 150 ms
  later, mid-slide, when it learnt its width), and made again on every return from the bin even
  when nothing had changed (a 100 ms step). It is made once, and kept while its memos are the same.
- **The rail and Settings start sooner:** the picture they slide or grow over had its rounded corners
  filled by a mask the size of the whole note, 5 to 25 ms before the first frame; one small corner
  mask now does it in under 1 ms, with the same pixels.
- **The calendar draws less:** which memos fall on which day is kept until a memo changes (it was
  worked out again at every frame of a resize and every hovered day), and fonts are measured
  with kept ones instead of new ones each time.
- **Resizing a note with the memo list (or Settings) open is smooth:** a picture of the page stands in
  while you drag, and the page is laid out once when you let go (every card was laid out again at
  each step: half the frames were over 40 ms).

### Changed
- **The colour button is a bookmark tab** hanging from the note's top edge, in the note's colour,
  a little deeper. It slides down a touch under the mouse. When the rail hides, the tab draws up
  into the top edge as it fades, and comes down again with the rail, in step with it.
- **Switches and the scroll bar** take the note's own colour, a deeper tone of it (they were one
  fixed contrast colour on every note).
- **Settings no longer covers the notes beside it:** when a small note grows to Settings' size,
  the notes in the way glide aside, as they do for the calendar, and go back when Settings closes.
  The note's own size and place are kept.
- **A Settings row is highlighted to both edges** under the mouse (a strip on the left stayed plain).
- **"Default color for new memos" is "New memo color"** (it was cut in its row in English).
- **Icons are one size family:** each is drawn at the icon font's own proportions instead of being
  stretched to fill its box, so thin ones (‹ ›) are no longer tall and wide ones no longer big. The
  calendar head's buttons are spaced evenly; × keeps its wide hit area to the window's edge.

### Fixed
- **The colour tab no longer changes height** as the note gains or loses the focus: Windows drew
  the note's edge darker on the active window, across the tab's top. The edge of a note and its
  calendar is now in the note's own frame colour either way.
- **The calendar growing to its big view** no longer shows black at its corners: its pictures'
  corners (black on the screen outside the rounding) are the card's paper before they are scaled.
- **Typing while the rail hides:** the rail waits for a pause in your typing (1.5 s) before it hides,
  and a key during its slide ends the slide at once (the note lagged until it finished).
- **Animations that met** (the final review):
  - a click while the rail slides reaches the note (it was lost on the sliding picture);
  - shortcut keys (Ctrl+V, Ctrl+B, Shift+F10 and the rest) end the slide too, like typing;
  - the pointer coming back while the rail's picture fades starts a fresh slide (the picture froze);
  - Settings' shift to make room stops when Settings closes or the note is dragged (the note could
    end up in the shifted spot);
  - a page change while the note glides, and folding during a page change or a slide, no longer
    leave a picture behind;
  - Settings' growing card goes when the note closes, folds or moves, and fades with it;
  - fades stopped by name stop (some never did).
- **Changing the language** no longer blinks each note and calendar: a still picture of each stays
  over it while it is rebuilt, then fades.
- **Opening Settings the first time:** the note grows under a card of its own colour, which fades
  once Settings is drawn (the grown part showed black for a moment).
  The card is now up before the window grows (made after, its picture made Windows draw the grown
  window first: a fifth of a second of black).
- **Changing the language with auto layout on** no longer leaves an error in the log (a tidy due
  then met a window being rebuilt).
- **The room under Settings' last card** is the page's colour (it was white).
- **A one-time tip** (the calendar's) goes when you move to another page; it covered their rows.
- **Round buttons on a dark note** (e.g. Use on the colour page) no longer have white corners.

### Checked
- Every screen in Korean and English, on a light and a dark note, in zoomed captures.
- Every animation (pages, Settings, the calendar, folding, the rail, menus, a new note, a language
  change) holds its frames: no gap over 40 ms while one runs.
- Memory stays level over repeated use (rail, Settings, list, calendar, fold, new note): about
  52 MB, no pictures or windows left behind.
- The code was reviewed for anything unused or done twice: about 40 unused functions and settings
  left from earlier designs are gone, and the copies of shared steps are one each.

## 1.2.6 — 2026-11-28

Fewer menus, one place for each thing, and the rest of the app review (phase B).

### Changed
- **Settings has its own button:** a gear at the bottom of the rail, above ⋯, at every note size.
  The smallest note is a little taller (205 px) so every button still fits.
- **The note menu is shorter:** it has only what no button on screen does. New memo, Minimize,
  Keys and gestures and Settings are gone from it (each has a button or a key). New window,
  Calendar, Keep on top and Memo list show there only when the note is too short for their buttons.
  "Use this size for new notes" moved to the Tidy menu, next to the size it sets. Moving snapped
  notes together is a switch in Settings › Arrangement.
- **The calendar's ⋯ menu** has only Detach / Attach. "This month" and the big / small view are
  its head's own buttons.
- **Settings:** the text cursor's colour is on the main theme colour page. General is split into
  General and Help and app. Export is on the memo folder's page. The "move this memo to the bin"
  row is gone (the note menu and Ctrl+D have it).
- **Buttons are smooth rounded chips** everywhere (list, Settings, the tour), and a choice's chips
  no longer sit in a square well. The steppers' − and + are round chips. The tour's card has
  round corners.
- **Bin cards look like the list's cards:** the title first, a quiet "n days left · date", the paper
  lift, and restore and delete as icons under the mouse.
- **The big calendar has more room:** a last row that is all next month is left out (the other rows
  grow), a day's memos start right under its number unless a period crosses that day, and a single
  long title takes two lines.
- **Period lines in the small calendar are smooth** (round where they start and end).
- **Back to this month:** click the calendar's month number.
- **Menus from the keyboard:** Shift+F10 or the Menu key opens the text's menu at the caret, or the
  note's menu.
- **Keyboard focus:** Tab reaches the buttons; the one with the keys has a ring; Enter or Space
  presses it.
- **Easier to hit:** the colour dot is as wide as − and ×, and × reaches the window's edge.
- **The date is quieter than the memo's title** (title first).
- **The rail:** a thin line between "new" and the views, and the new-window button has its own icon.
- **The colour menu** is 5 × 2. On a dark note the colour dot has a light ring (it looked like a hole).
- **A colour by its code:** each colour page has a field for a hex code, "#FFF1DE" or "FFF1DE". It
  is used at once and kept among your colours when there is room.

### Fixed
- The to-do line's undo and remove buttons follow the text when the rail hides or comes back.
- **The resting rail on a nearly solid note** (up to 15 % see-through) slides like on a solid one.
  The see-through version from 1.2.5 showed black corners or an empty card on some screens; a
  clearly see-through note switches without the slide, as before.
- The rail no longer starts a slide while notes are being moved (its picture stayed behind), and a
  slide's picture has no black corners.

## 1.2.5 — 2026-11-28

Polish from the app review: the parts that looked unfinished.

### Changed
- The undo and tip bar is a rounded dark card (it was a hard-edged black bar).
- Menus have rounded corners and a soft shadow on Windows 11, like Windows' own menus.
- A folded note always shows its title; the first fold's hint follows it, quieter.
- On a small note, the ⋯ menu shows the hidden text formats as one row of icons, and
  shortcuts as key badges like the rest of the menu (it ran to about 28 rows).
- Empty fields say what goes there: "제목 / Title" and "메모 검색 / Search memos". The hint
  goes as soon as the caret is in the field.
- English top bar: "28 Nov · Saturday" (was "28 Sat, Nov").
- The bar under a picture memo's text is "글에 사진 넣기 / Insert picture in text", with a
  picture icon, apart from the + that adds a picture tab.
- To-do boxes are drawn smooth, ticked in the theme colour; folded titles show no boxes.
- × shows on the list, Settings and bin pages too, and there it closes the page (back to the
  memo), not the note.
- Settings opens faster, and moving between a setting and the list is smooth: the old page's
  picture slides away instead of every row moving each frame (frames of 70–270 ms before).

### Fixed
- On the list and bin pages, − no longer moves into the close button's place.
- On the list and bin pages, the resize grip shows only when the pointer is at the corner
  (it drew over buttons and cards).
- The undo bar left a small white spot at its corners over some pages.
- With auto layout on, the docked mini calendar took a whole note-sized tile and drew its small
  month in one corner. It now has its own size, against its note's edge.
- Expanding or shrinking the calendar is a zoom: the calendar scales with its card out from the
  note's edge, the small month crossfading into the big one, its corners rounded as the
  calendar's own on every frame. It was a stretched picture of the old view, then the new one
  (read as a redraw), with black boxes as its window was resized every frame; the card's window
  now never changes size, and the zoom starts where the calendar was.
- On a see-through note, the resting rail slides and fades like on a solid one (it only
  snapped). Its picture stands in for the note at the note's own see-through, and the two cross
  over at the end without a flash.

## 1.2.4 — 2026-11-28

Every Settings page redesigned, from the mockups: one shape, clearer controls, live previews.

### Changed
- **Settings pages.** Each page has its name in the top bar (with "설정" beside it), a round icon
  and a one-line description on top, its controls in a clear card, and a preview where the setting
  changes how something looks.
  - Colours: round swatches in a card, the chosen colour's name in the title, "내 색" on its own
    row, a preview note (theme colour: today's mark and the text cursor).
  - Transparency: marks at 0 · 25 · 50 · 75 · 90 and a note fading over a desktop as you drag.
  - Font: − size + and a sample in the chosen font and size.
  - Date format: one row per format with today in it and a ✓, and a list card showing it.
  - Snap: two notes drawn the chosen gap apart.
  - Minimize: three options, each with a small drawing and one line.
  - Memo folder: the path cut in the middle (full path on hover), Open folder and Copy path, and
    how many memos, pictures and days of backups it holds.
  - Keys and gestures: cards by purpose, each key drawn as a keycap.
  - Update: the version large, its state with an icon, when it was last checked.
- **Pinned count** is a − n + stepper in the Settings list (no page of its own).
- Settings opens faster and holds less: a page is made the first time it is opened.

## 1.2.3 — 2026-11-28

Typing fixes: the caret keeps up with held keys, open lists follow edits, Korean shows in
the search bar and title line.

### Fixed
- A memo being written in one note now shows in another note's open memo list after the typing
  pause (it said "no memos yet"), keeping where that list was scrolled.
- Holding Backspace (or typing fast): the caret follows the text at once instead of trailing
  behind it until the key was let go.
- Korean in the list's search bar and a memo's title line: the syllable being typed shows at the
  cursor (it was invisible until finished).

## 1.2.2 — 2026-11-28

Settings gets clearer cards, and the docked calendar makes room wherever it is. (1.2.1 was
published with the 1.2.0 file by mistake; the updater refused it. 1.2.2 replaces it.)

### Changed
- **Settings, clear cards.** Cards read on every note colour (a set lift off the page and a fine
  edge); section captions are semibold; colour rows show a smooth round dot (it was a hollow
  square that looked like a checkbox); the palette's swatches are round, the chosen one ticked;
  the choice in use is a raised chip; a switch that is on takes the theme's colour with a white
  knob, off is a quiet ring; Export and Move to the bin are rows on a Memos card.

### Fixed
- In Settings, a small note's bigger window no longer sits on its own docked calendar: the
  calendar moves beside the window (other notes stay put), expanding it makes room there, and it
  comes back when Settings closes.
- Expanding a docked calendar by a screen edge or in a corner did nothing (no room for the big
  view on its side). The note and its calendar now slide in just far enough, keeping the side,
  and slide back when it goes back to mini; in Settings its bigger window slides instead.
- A rail slide's picture removed mid-slide could raise an error (seen in error.log).
- Update check: with no published release yet (only pre-releases or drafts), it says you are up
  to date instead of "Couldn't read GitHub's reply".

## 1.2.0 — 2026-11-28

A UI/UX overhaul: calmer notes, smoother motion, a clearer Settings and list, a first-start
tour, and a lighter app. Notes and settings from 1.1 carry over as they are.

### New
- **Calm rail.** The left button rail rests when the pointer leaves a note: it slides out to
  the left and the memo takes its room, and slides back in when the pointer returns. On for new
  users; Settings → Hide the rail turns it off.
- **Colour dot.** A dot in the top bar opens the note's colours (smooth swatches, a ring on hover).
- **First-start tour.** Language choice, a welcome memo to tick off, then five short stops (home,
  top bar, rail, colour, more) with the rest of the screen dimmed. Skip any time; replay from
  Settings.
- **List: select many.** Select mode in the memo list ticks several memos (or all) and moves them
  to the bin together.
- **Saved dot.** After you stop typing and the memo is saved, a small dot lights up once.

### Changed
- **Settings, redesigned.** Grouped cards with icons; quick choices (switches, segments) right in
  the row; long names shortened with the full name in a tooltip; a Keys and gestures page.
  A small note opens Settings in a 320 × 420 window grown toward the side with fewer notes, and
  goes back to its own size afterwards. It is not resizable while in Settings, and it keeps its
  size while you drag it or expand its calendar.
- **List cards.** Card layout with a paper lift, the current memo in its own tone, hover lift and
  ring, and more room between the pin and bin icons. An empty memo's title shows greyed.
- **Wording.** "상단 바" (top bar) throughout.
- **Tips** show as a dark bar.

### Motion
- The caret glides to where you type and breathes instead of blinking (stops after a few seconds
  idle; follows Windows' blink setting).
- Scrolling glides per pixel, gives a little at the ends, and keeps its speed when you turn the
  wheel again (no kick on each notch). The scroll thumb is a smooth pill that widens under the
  pointer.
- Calendar: mini ↔ big morphs; a clicked day highlights at once.
- Tooltips fade out as well as in; a closing note's slide pictures fade out with it.
- Animations → Reduced: a moving window cross-fades over 180 ms instead of blinking.
- Every round shape (dots, swatches, checks, switches, the scroll thumb) is drawn anti-aliased.

### Fixed
- Korean IME: no white composition box; the note draws the syllable being typed.
- Settings with a docked calendar could lose its size and save it as the note's own; a drag in
  Settings shrank the window.
- The group outline could lag one frame behind at the start of a drag.
- Dragging linked notes left a neighbour's rail slide picture behind on screen.
- The resize grip no longer shows a second copy while the rail slides.
- A rail slide cut short (a drag, minimize, close) now leaves the note laid out correctly.

### Lighter
- About 26 % less memory with 20 notes (68 → 50 MB): screenshots used for slides are no longer
  kept per note, the rail keeps only its own strip, stale pictures are dropped as soon as a note
  changes, and closed notes are freed right away.
- A note's Settings page is freed a minute after you leave it (about 2–3 MB a note).
- The shared picture cache is capped at 16 MB (was 64 MB).

### For developers
- `tools/hidden_tests.py` runs tests and captures on a hidden desktop.
- `tools/memory_bench.py` measures memory per step and across repeated cycles.
