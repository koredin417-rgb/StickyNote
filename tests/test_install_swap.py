"""The installer swaps files with a backup: a failed or killed install puts the old version back."""
import os
import tempfile
import unittest
from pathlib import Path

from _support import Spy, patched
import install


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def tree(root: Path, files: dict) -> None:
    for rel, data in files.items():
        write(root / rel, data)


BASE = {"runtime/python.exe": b"py", "app/main.py": b"main", "licenses/LICENSE.txt": b"lic"}


class InstallSwapTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.src, self.dest = root / "src" / "StickyNote", root / "Programs" / "StickyNote"
        import main
        import uuid
        name = f"KMH_StickyNote_Installing_test_{uuid.uuid4().hex}"     # (its own: the mutex is the session's,
        self._patches = [patched(install, "_icons_changed", lambda: None),  # one for every hidden desktop
                         patched(install, "INSTALL_MUTEX", name),          # and the real app: v1.2.26)
                         patched(main, "INSTALL_MUTEX", name)]
        for p in self._patches:
            p.__enter__()

    def tearDown(self):
        for p in reversed(self._patches):
            p.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_fresh_install_and_update(self):
        tree(self.src, {**BASE, "app/a.py": b"one", "app/old.py": b"x"})
        install.install(self.src, self.dest, [])
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"one")
        self.assertEqual((self.dest / "runtime/python.exe").read_bytes(), b"py")
        (self.src / "app/old.py").unlink()
        write(self.src / "app/a.py", b"two")
        install.install(self.src, self.dest, [])
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"two")
        self.assertFalse((self.dest / "app/old.py").exists())
        self.assertFalse((self.dest / install.BACKUP_DIR).exists())
        self.assertEqual(list(self.dest.rglob("*.new")), [])

    def test_failure_restores_old_files(self):
        tree(self.dest, {**BASE, "app/a.py": b"old", "app/gone.py": b"gone"})
        tree(self.src, {**BASE, "app/a.py": b"new", "app/b.py": b"add"})
        real, calls = os.replace, []

        def flaky(a, b):
            calls.append((a, b))
            if len(calls) == 2:
                raise OSError("disk")
            return real(a, b)
        with patched(install.os, "replace", flaky):
            with self.assertRaises(OSError):
                install.install(self.src, self.dest, [])
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"old")
        self.assertTrue((self.dest / "app/gone.py").exists())
        self.assertFalse((self.dest / "app/b.py").exists())
        self.assertFalse((self.dest / install.BACKUP_DIR).exists())
        self.assertEqual(sorted(p.name for p in (self.dest / "app").glob("*.new")), [])

    def test_interrupted_install_is_recovered(self):
        # as a killed install leaves it: a.py replaced (new in place, old in the backup), b.py added
        backup = self.dest / install.BACKUP_DIR
        tree(self.dest, {**BASE, "app/a.py": b"new", "app/b.py": b"add"})
        write(backup / "app/a.py", b"old")
        (backup / install.JOURNAL).write_text("replaced\tapp/a.py\nadded\tapp/b.py\n", encoding="utf-8")
        self.assertTrue(install.recover(self.dest))
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"old")
        self.assertFalse((self.dest / "app/b.py").exists())
        self.assertFalse(backup.exists())
        self.assertFalse(install.recover(self.dest))

    def killed_install(self):
        """The install folder as a killed update leaves it (a.py new, its old one in the backup, b.py added)."""
        backup = self.dest / install.BACKUP_DIR
        tree(self.dest, {**BASE, "app/a.py": b"new", "app/b.py": b"add"})
        write(backup / "app/a.py", b"old")
        (backup / install.JOURNAL).write_text("replaced\tapp/a.py\nadded\tapp/b.py\n", encoding="utf-8")
        return backup

    def test_the_app_repairs_a_killed_install_when_it_starts(self):
        """v1.2.26 (review): an update killed half way (power, a crash) left old and new files mixed, and
        only the next install put them back: the app started from that mix. Now the app does, first."""
        import main
        backup = self.killed_install()
        self.assertTrue(main.repair_install(self.dest / "app"))
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"old")
        self.assertFalse((self.dest / "app/b.py").exists())
        self.assertFalse(backup.exists())
        self.assertTrue(main.repair_install(self.dest / "app"))     # (nothing to do: it starts)

    def test_while_an_install_runs_the_app_does_not_start_or_repair(self):
        """Started (a double-click on the shortcut) while an update swaps the files: it leaves them alone
        and does not start from them; the installer starts the app when it is done."""
        import main
        import winapi
        backup = self.killed_install()
        held = winapi.acquire_single_instance(main.INSTALL_MUTEX)
        try:
            self.assertFalse(main.repair_install(self.dest / "app"))
        finally:
            winapi.release_mutex(held)
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"new")
        self.assertTrue(backup.exists())

    def test_the_installer_holds_its_mutex_while_it_swaps(self):
        import main
        import winapi
        tree(self.src, {**BASE, "app/a.py": b"one"})
        seen = []
        real = install._sync_tree

        def sync(*a, **k):
            seen.append(winapi.instance_running(main.INSTALL_MUTEX))
            return real(*a, **k)
        with patched(install, "_sync_tree", sync):
            install.install(self.src, self.dest, [])
        self.assertTrue(seen and all(seen))
        self.assertFalse(winapi.instance_running(main.INSTALL_MUTEX))   # (let go once done)

    def test_main_does_not_start_while_an_install_runs(self):
        """(Never a real app from here: the data folder is this test's, and the first start-up step
        stops the run, so a main() that went on fails this test instead of starting the app.)"""
        import main
        import winapi

        class Started(Exception):
            pass

        def set_up():
            raise Started("main() went on to start the app")
        with patched(main, "repair_install", lambda app_dir: False), \
                patched(main, "data_folder", lambda: self.dest / "data"), \
                patched(winapi, "acquire_single_instance", lambda name: object()), \
                patched(winapi, "set_dpi_aware", set_up):
            main.main()                             # (raises Started if it would start)

    def test_removed_file_in_removed_folder_comes_back(self):
        backup = self.dest / install.BACKUP_DIR
        tree(self.dest, BASE)
        write(backup / "app/sub/x.py", b"x")            # its folder was removed too
        (backup / install.JOURNAL).write_text("removed\tapp/sub/x.py\n", encoding="utf-8")
        self.assertTrue(install.recover(self.dest))
        self.assertEqual((self.dest / "app/sub/x.py").read_bytes(), b"x")

    def test_install_recovers_first(self):
        tree(self.src, {**BASE, "app/a.py": b"a"})
        with patched(install, "recover", Spy(wraps=install.recover)) as spy:
            install.install(self.src, self.dest, [])
        self.assertEqual(spy.calls[0][0], (self.dest,))

    def test_unchanged_files_not_touched(self):
        tree(self.src, {**BASE, "app/a.py": b"one"})
        install.install(self.src, self.dest, [])
        main = self.dest / "app/main.py"
        os.utime(main, (1_000_000_000, 1_000_000_000))
        write(self.src / "app/a.py", b"two")
        real, moved = os.replace, []
        with patched(install.os, "replace", lambda a, b: (moved.append(Path(b)), real(a, b))[1]):
            install.install(self.src, self.dest, [])
        self.assertEqual(main.stat().st_mtime, 1_000_000_000)
        self.assertNotIn("main.py", {p.name for p in moved})
        self.assertIn("a.py", {p.name for p in moved})

    def test_compiled_files_are_left_alone(self):
        """v1.2.26: the installed __pycache__ folders (hundreds of .pyc under runtime\\Lib) are not the
        zip's business: an update no longer journals, moves and deletes each one (an fsync a file),
        and the next start need not compile the standard library again."""
        tree(self.src, {**BASE, "app/a.py": b"one"})
        install.install(self.src, self.dest, [])
        pyc = [self.dest / "app/__pycache__/a.cpython-315.pyc",
               self.dest / "runtime/Lib/__pycache__/os.cpython-315.pyc"]
        for p in pyc:
            write(p, b"compiled")
        write(self.src / "app/a.py", b"two")
        removed = []
        real_remove = install._Swap.remove
        with patched(install._Swap, "remove", lambda s, rel: (removed.append(str(rel)), real_remove(s, rel))[1]):
            install.install(self.src, self.dest, [])
        self.assertEqual([r for r in removed if "__pycache__" in r], [])
        for p in pyc:
            self.assertEqual(p.read_bytes(), b"compiled")
        self.assertEqual((self.dest / "app/a.py").read_bytes(), b"two")


if __name__ == "__main__":
    unittest.main()
