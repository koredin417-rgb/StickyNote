"""Phase 6, Task 3: a save with nothing changed returns at once; any change is still written; a
kill during a save leaves a loadable file."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

import store
from _support import Spy, close_app, make_app, patched, pump


class SavingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.app = make_app(self.folder)
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        pump(self.app, timeout=0.5)
        self.app.save_now()

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def saved(self):
        return json.loads((self.folder / "notes.json").read_text(encoding="utf-8"))

    def test_save_without_change_skips(self):
        with patched(store.json, "dumps", Spy(wraps=store.json.dumps)) as spy:
            t = time.perf_counter()
            self.app.save_now()
            ms = (time.perf_counter() - t) * 1000
        self.assertEqual(spy.call_count, 0)
        self.assertLess(ms, 1.0)

    def test_any_attribute_change_saves(self):
        self.nw.note.color = "#CFE6FF"
        self.app.save_now()
        self.assertEqual(self.saved()["notes"][0]["color"], "#CFE6FF")
        self.nw.pad.x = self.nw.pad.x + 7
        self.app.save_now()
        self.assertEqual(self.saved()["pads"][0]["x"], self.nw.pad.x)
        self.app.prefs.snap_gap = 9
        self.app.save_now()
        self.assertEqual(self.saved()["prefs"]["snap_gap"], 9)

    def test_quit_writes_in_place_list_change(self):
        self.app.prefs.custom_colors.append("#123456")
        self.app.quit()
        self.assertIn("#123456", self.saved()["prefs"]["custom_colors"])

    def test_kill_during_save_leaves_loadable_file(self):
        before = self.saved()
        self.nw.note.color = "#FFD6E7"

        def killed(*a, **k):
            raise KeyboardInterrupt("killed mid-save")
        with patched(store.os, "replace", killed):
            with self.assertRaises(KeyboardInterrupt):
                self.app.store.save(list(self.app.notes.values()), [self.nw.pad], self.app.prefs)
        self.assertEqual(self.saved(), before)
        self.assertIsNotNone(self.app.store._read(self.app.store.path))


class SaveSoonTest(unittest.TestCase):
    """B4: the save after an action that starts an animation (new note, reopen, close, trash) waits
    for the motion to end (at most SAVE_SOON_MS); quitting still writes everything."""
    setUp, tearDown, saved = SavingTest.setUp, SavingTest.tearDown, SavingTest.saved

    def record_saves(self):
        """When the app saves: when it takes what to save (v1.2.33: the autosaves are written after, on
        the save thread; a save at once, right then)."""
        saves, real = [], self.app.store.snapshot

        def snapshot(*a, **k):
            saves.append((time.perf_counter(), self.app.clock.busy))
            return real(*a, **k)
        return saves, patched(self.app.store, "snapshot", snapshot)

    def test_new_note_saves_after_motion(self):
        saves, patch = self.record_saves()
        with patch:
            self.app.new_window(from_window=self.nw)
            self.assertEqual(saves, [])                     # not inside the call that starts the motion
            self.assertTrue(pump(self.app, lambda: saves, timeout=2.0))
        self.assertFalse(saves[0][1])                       # ... but once it is still

    def test_save_soon_bounded_by_one_second(self):
        self.app.clock.animate(self.app.root, "hold", 3000, lambda k: None)
        self.nw.note.color = "#CFE6FF"
        saves, patch = self.record_saves()
        with patch:
            t0 = time.perf_counter()
            self.app.save_soon()
            self.assertTrue(pump(self.app, lambda: saves, timeout=2.0))
        self.assertGreaterEqual(saves[0][0] - t0, 0.9)
        self.assertLess(saves[0][0] - t0, 1.6)

    def two_notes(self):
        saves, patch = self.record_saves()
        b = self.app.new_window(from_window=self.nw)
        pump(self.app, lambda: not self.app.clock.busy and not self.app.motion.busy(), timeout=2.0)
        pump(self.app, timeout=1.2)                         # (its own save is done)
        return b

    def test_close_saves_after_fade(self):                  # (review: the save ran before the fade's first frame)
        b = self.two_notes()
        b.body.insert("1.0", "closing")
        b.sync_from_widgets()
        saves, patch = self.record_saves()
        with patch:
            self.app.close_window(b)
            self.assertTrue(pump(self.app, lambda: saves, timeout=2.0))
        self.assertFalse(saves[0][1])

    def test_trash_saves_after_flight(self):
        nw = self.nw
        nw.body.insert("1.0", "to the bin")
        nw.sync_from_widgets()
        pump(self.app, timeout=0.6)
        self.app.save_now()
        saves, patch = self.record_saves()
        with patch:
            nw.trash_note(nw.note)
            self.assertTrue(pump(self.app, lambda: saves, timeout=2.0))
        self.assertFalse(saves[0][1])

    def test_quit_right_after_new_note_keeps_it(self):
        nw = self.app.new_window(from_window=self.nw)
        nw.body.insert("1.0", "keep me")
        nw.sync_from_widgets()
        pid = nw.pad.id
        self.app.quit()
        data = self.saved()
        self.assertIn("keep me", json.dumps(data["notes"], ensure_ascii=False))
        self.assertIn(pid, [p["id"] for p in data["pads"]])

    def test_a_broken_character_never_stops_saving(self):
        """v1.2.26 (review): a lone half of an emoji (a surrogate, from a paste or an IME) cannot be written
        as UTF-8: every save failed from then on, quit too, and all edits since were lost. The file keeps
        it escaped, and it comes back as it was."""
        body = self.nw.body
        body.insert("1.0", "앞 \ud83d 뒤")
        self.nw.sync_from_widgets()
        held = self.nw.note.body                        # (Tk gives it back as escaped bytes: \udced\udca0\udcbd)
        self.assertTrue(held.startswith("앞 ") and held.endswith(" 뒤"))
        with self.assertRaises(UnicodeEncodeError):
            held.encode("utf-8")
        self.app.save_now()
        self.assertFalse(self.app._dirty)
        data = self.saved()
        self.assertIn(held, [n["body"] for n in data["notes"]])
        loaded = store.NoteStore(self.folder).load()
        self.assertIn(held, [n.body for n in loaded.notes])
        body.delete("1.0", "end")                        # (and the next save is the usual file)
        body.insert("1.0", "다음 글")
        self.nw.sync_from_widgets()
        self.app.save_now()
        self.assertIn("다음 글", (self.folder / "notes.json").read_text(encoding="utf-8"))

    def test_notes_file_is_never_missing_when_the_last_step_fails(self):
        """v1.2.26 (review): the save moved notes.json to the backup, then the new file in; when that last
        move failed (antivirus or the indexer holding the file: a sharing violation), notes.json was gone
        until the next good save. It stays, as it was, and the backup is kept too."""
        st = self.app.store
        before = self.saved()
        self.nw.note.color = "#FFD6E7"
        real = os.replace

        def replace(src, dst):
            if Path(dst) == st.path:
                raise PermissionError(32, "being used by another process")
            return real(src, dst)
        with patched(store.os, "replace", replace):
            with self.assertRaises(OSError):
                st.save(list(self.app.notes.values()), [self.nw.pad], self.app.prefs)
        self.assertTrue(st.path.exists())
        self.assertEqual(self.saved(), before)
        self.assertIsNotNone(st._read(st.backup))
        st.save(list(self.app.notes.values()), [self.nw.pad], self.app.prefs)   # (then a good save)
        self.assertIn("#FFD6E7", json.dumps(self.saved()))


if __name__ == "__main__":
    unittest.main()
