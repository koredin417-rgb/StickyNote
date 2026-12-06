"""v1.2.33 (the whole-program analysis of 2026-12-06, part D): the save after a pause in typing (and
after a motion) was written on the UI thread: the file written, flushed to the disk and put in place,
3-9 ms, a frame if something moved. It is written on a thread of its own now: the app takes what to
save (a copy) and goes on. The newest save wins; one asked for at once (quitting, Windows ending the
session, an explicit save) waits for a write under way and is never overwritten by an older one. A
write that fails is said on the note as before. And the first save after starting no longer writes
the file it has just read again when nothing changed."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

import store
from _support import Spy, close_app, make_app, patched, pump


class Case(unittest.TestCase):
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

    def saved_body(self):
        try:
            data = json.loads((self.folder / "notes.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return next(n["body"] for n in data["notes"] if n["id"] == self.nw.note.id)

    def type_text(self, text):
        self.nw.body.insert("end-1c", text)
        self.nw.sync_from_widgets()


class BackgroundSaveTest(Case):
    def test_a_pause_in_typing_is_written_off_the_ui_thread(self):
        threads = []
        real = os.fsync

        def fsync(fd):
            threads.append(threading.current_thread() is threading.main_thread())
            return real(fd)
        with patched(store.os, "fsync", fsync):
            self.type_text("written while you go on")
            self.app.request_save()                     # (the pause after typing)
            pump(self.app, lambda: "written while you go on" in (self.saved_body() or ""), timeout=4)
        self.assertIn("written while you go on", self.saved_body())
        self.assertTrue(threads)
        self.assertNotIn(True, threads, "written on the UI thread")

    def test_the_app_does_not_wait_for_the_disk(self):
        gate = threading.Event()
        real = os.fsync

        def slow_fsync(fd):
            gate.wait(2)                                # (a slow disk)
            return real(fd)
        with patched(store.os, "fsync", slow_fsync):
            self.type_text(" slow disk")
            t = time.perf_counter()
            self.app._autosave_now()
            ms = (time.perf_counter() - t) * 1000
            gate.set()
            pump(self.app, lambda: "slow disk" in (self.saved_body() or ""), timeout=4)
        self.assertLess(ms, 100, ms)
        self.assertIn("slow disk", self.saved_body())

    def test_the_newest_wins_and_quitting_waits(self):
        gate = threading.Event()
        real = os.fsync
        writes = []

        def slow_fsync(fd):
            writes.append(1)
            gate.wait(2)
            return real(fd)
        with patched(store.os, "fsync", slow_fsync):
            self.type_text(" one")
            self.app._autosave_now()                    # (under way, held by the disk)
            self.type_text(" two")
            self.app._autosave_now()                    # (waits; the next one takes its place)
            self.type_text(" three")
            self.app._autosave_now()
            threading.Timer(0.3, gate.set).start()
            self.app.quit()                             # (waits for the one under way, then writes)
        body = self.saved_body()
        self.assertTrue(body.endswith(" one two three"), body)
        self.assertLessEqual(len(writes), 3, len(writes))      # (one, three at most once more, the quit's)

    def test_a_failed_write_says_so_on_the_note(self):
        def no_room(*a, **k):
            raise OSError(28, "No space left on device")
        with patched(store.os, "replace", no_room):
            self.type_text(" no room")
            self.app._autosave_now()
            pump(self.app, lambda: getattr(self.app, "_save_fails", 0) >= 1, timeout=3)
        self.assertEqual(self.app._save_fails, 1)
        self.assertTrue(self.app._dirty)                # (the next save tries again)
        self.app.save_now()
        self.assertIn("no room", self.saved_body())
        self.assertEqual(self.app._save_fails, 0)


class OrderTest(unittest.TestCase):
    def test_an_older_snapshot_never_replaces_a_newer_one(self):
        """The writer took a snapshot and waited for the file while a save at once wrote a newer one."""
        with tempfile.TemporaryDirectory() as tmp:
            st = store.NoteStore(Path(tmp))
            note = store.Note(body="old")
            pads = [store.Pad(note_id=note.id)]
            old_seq, old = st.next_seq(), st.snapshot([note], pads)
            note.body = "new"
            st.write(st.snapshot([note], pads), st.next_seq())
            st.write(old, old_seq)                      # (the writer's, late)
            data = json.loads((Path(tmp) / "notes.json").read_text(encoding="utf-8"))
            self.assertEqual(data["notes"][0]["body"], "new")


class StartupSaveTest(unittest.TestCase):
    def test_the_file_just_read_is_not_written_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = store.NoteStore(Path(tmp))
            notes = [store.Note(body="kept as it is")]
            pads = [store.Pad(note_id=notes[0].id)]
            first.save(notes, pads, store.Prefs())
            again = store.NoteStore(Path(tmp))
            data = again.load()
            with patched(store.os, "replace", Spy(wraps=os.replace)) as replaced, \
                    patched(store.NoteStore, "_read", Spy(wraps=store.NoteStore._read)) as read:
                again.save(data.notes, data.pads, data.prefs)
            self.assertEqual(replaced.call_count, 0)    # (nothing changed: not written)
            self.assertEqual(read.call_count, 0)        # (nor read back to check it)
            data.notes[0].body += " and one change"
            with patched(store.os, "replace", Spy(wraps=os.replace)) as replaced:
                again.save(data.notes, data.pads, data.prefs)
            self.assertGreaterEqual(replaced.call_count, 1)
            self.assertIn("one change", (Path(tmp) / "notes.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
