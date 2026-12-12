"""v1.2.38 (the user): a newer version found asks "Update now?" every time the app looks by itself (when
it opens, when the day changes), not once a version. Yes (Update) downloads, checks and installs it with
no trip to Settings, showing how it goes, and the installer opens the new version; Not now asks again at
the next check (before, it never asked again for that version: only the gear's red dot was left, and the
update could only be installed from Settings > Update)."""
import hashlib
import json
import threading
import time
import unittest
import zipfile
from datetime import date, timedelta

from _support import close_app, pump
import install
import test_update_notice
import updater
from texts import tr


class AskAgainTest(test_update_notice.Case):
    def test_not_now_asks_again_at_the_next_start(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.later_button)
        self.assertIsNone(nw.update_card)
        close_app(self.app)
        self.app = None
        nw = self.start()                               # (opened again: it looks again, same version)
        self.heard()
        self.assertIsNotNone(nw.update_card)
        self.assertIn("9.0.0", nw.update_card.title.cget("text"))
        self.assertFalse(nw.btn_settings.badge)         # (no dot while it asks)

    def test_not_now_asks_again_when_the_day_changes(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.later_button)
        self.assertTrue(nw.btn_settings.badge)
        calls = self.get.call_count
        self.app._today = date.today() - timedelta(days=1)
        self.app._day_event()                           # (the "day" ping: a check of its own again)
        self.assertTrue(pump(self.app, lambda: self.get.call_count > calls and not self.app.updater.busy,
                             timeout=5))
        self.settle()
        self.assertIsNotNone(nw.update_card)
        self.assertFalse(nw.btn_settings.badge)

    def test_a_card_still_asking_is_not_opened_twice(self):
        nw = self.start()
        self.heard()
        card = nw.update_card
        self.app._today = date.today() - timedelta(days=1)
        self.app._day_event()
        self.assertTrue(pump(self.app, lambda: self.get.call_count >= 2 and not self.app.updater.busy,
                             timeout=5))
        self.settle()
        self.assertIs(nw.update_card, card)             # (the same card, not closed and opened again)
        self.assertTrue(card.top.winfo_ismapped())

    def test_a_check_on_the_update_page_still_only_shows_the_dot(self):
        """(Asked on the Update page, the page shows the news itself: no card over it.)"""
        nw = self.start(at_open=False)
        self.settle()
        self.app.update_check()
        self.heard()
        self.assertIsNone(nw.update_card)
        self.assertTrue(nw.btn_settings.badge)


class YesEndToEndTest(test_update_notice.Case):
    """Yes against a fake release: a real zip of a "9.0.0" Sticky Note, downloaded (bit by bit), its
    size and sha256 checked, unpacked, and the new version's own installer started with --yes. The
    installer's result file then makes the next start say the update is in."""

    def fake_release(self):
        src = self.folder / "build"
        (src / "StickyNote" / "runtime").mkdir(parents=True)
        (src / "StickyNote" / "app").mkdir(parents=True)
        (src / "StickyNote" / "runtime" / "python.exe").write_bytes(b"MZ fake")
        (src / "StickyNote" / "app" / "install.py").write_text("# the new installer\n", encoding="utf-8")
        (src / "StickyNote" / "app" / "version.py").write_text('VERSION = "9.0.0"\n', encoding="utf-8")
        zpath = self.folder / "StickyNote.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            for p in sorted(src.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(src).as_posix())
        return zpath.read_bytes()

    def test_yes_downloads_verifies_unpacks_and_starts_the_new_installer(self):
        data = self.fake_release()
        nw = self.start()
        go = threading.Event()

        def get(url, headers):
            return json.dumps({"tag_name": "v9.0.0", "body": "* faster", "draft": False, "assets": [
                {"name": "StickyNote.zip", "browser_download_url": "https://example.test/z", "size": len(data),
                 "digest": "sha256:" + hashlib.sha256(data).hexdigest()}]}).encode()

        def download(url, path, headers, on_progress):
            go.wait(5)
            step = max(1, len(data) // 4)
            for done in range(step, len(data) + step, step):
                on_progress(min(done, len(data)), len(data))
                time.sleep(0.15)                        # (slow enough for the card to show each step)
            path.write_bytes(data)
            return len(data)

        launched = []

        class Proc:
            def wait(self):
                return 0                                # (the real one closes this app here)

        def popen(args, **kw):
            launched.append((args, kw))
            return Proc()

        u = self.app.updater
        u._get, u._download, u._popen = get, download, popen
        self.app.update_auto()
        self.assertTrue(pump(self.app, lambda: nw.update_card is not None, timeout=5))
        self.settle()
        card = nw.update_card
        seen = []
        self.click(card.update_button)                  # Yes
        u.listeners.append(lambda: seen.append(card.words.cget("text")))
        go.set()
        self.assertTrue(pump(self.app, lambda: u.state == "installing" and not u.busy, timeout=10))
        self.settle()
        self.assertEqual(nw.view, "home")               # (no Settings page)
        partway = {tr("upd_downloading", pct=p) for p in range(1, 100)}
        self.assertTrue(partway & set(seen), seen)      # (its progress showed part way)
        self.assertEqual(card.words.cget("text"), tr("upd_installing"))
        self.assertFalse(card.buttons.winfo_ismapped())  # (nothing to press while it installs)
        self.assertEqual(len(launched), 1)
        args, kw = launched[0]
        unpacked = self.folder / "temp" / (updater.TEMP_PREFIX + "9.0.0") / "StickyNote"
        self.assertEqual(args, [str(unpacked / "runtime" / "python.exe"), str(unpacked / "app" / "install.py"),
                                "--yes", "--dest", str(self.folder / "Programs" / "StickyNote")])
        self.assertEqual(kw["creationflags"], updater.LAUNCH_FLAGS)
        self.assertEqual(install.version_of(unpacked), "9.0.0")

        # the installer closes this app, puts the new version in, writes its result and opens it again
        close_app(self.app)
        self.app = None
        (self.folder / install.RESULT_FILE).write_text(json.dumps({"version": "9.0.0", "ok": True, "error": ""}),
                                                       encoding="utf-8")
        nw = self.start(tag="v9.0.0", at_open=False)
        self.assertTrue(pump(self.app, lambda: nw.toast_text.cget("text") == tr("upd_done", v="9.0.0"), timeout=3))


if __name__ == "__main__":
    unittest.main()
