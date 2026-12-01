"""v1.2.19 (the user): the app looks for an update when it opens, and again when the day changes while
it runs. A newer version shows as a dot on every note's Settings (gear) button, and a popup beside it
once per version; its button opens Settings > Update. No news, or no network: nothing shows."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from _support import Spy, close_app, make_app, patched, pump
from app import App
import updater
import version
import webget
from texts import tr


def reply(tag):
    import json
    return json.dumps({"tag_name": tag, "body": "## New\n* faster", "draft": False,
                       "assets": [{"name": "StickyNote.zip", "browser_download_url": "https://example.test/z",
                                   "size": 10, "digest": None}]}).encode()


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.app = None

    def tearDown(self):
        if self.app is not None:
            close_app(self.app)
        self._tmp.cleanup()

    def start(self, tag="v9.0.0", at_open=True, fail=False, installed=True):
        """The app with a fake GitHub (``tag`` its latest, or no network: ``fail``); its own check at
        start-up soon (``at_open``) or far off."""
        def get(url, headers):
            if fail:
                raise webget.WebError("no network")
            return reply(tag)
        self.get = Spy(wraps=get)
        with patched(App, "AUTO_UPDATE", True), patched(App, "AUTO_UPDATE_MS", 200 if at_open else 10 ** 8):
            self.app = make_app(self.folder)
        self.download = Spy()                   # (it writes nothing: the install ends in an error)
        app_dir = self.folder / ("Programs" if installed else "repo") / "StickyNote" / "app"
        self.app.updater = updater.Updater(app_dir, get=self.get, download=self.download, popen=Spy(),
                                           temp_dir=self.folder / "temp",
                                           install_dir=self.folder / "Programs" / "StickyNote")
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        return self.nw

    def settle(self, t=0.3):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def heard(self):
        self.assertTrue(pump(self.app, lambda: self.get.call_count >= 1 and not self.app.updater.busy, timeout=5))
        self.settle()

    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle()


class CheckTest(Case):
    def test_it_checks_by_itself_after_opening(self):
        self.start()
        self.heard()
        self.assertEqual(self.get.call_count, 1)
        self.assertEqual(self.app.updater.state, "available")

    def test_and_again_when_the_day_changes(self):
        self.start(at_open=False)
        self.settle(0.5)
        self.assertEqual(self.get.call_count, 0)
        self.app._today = date.today() - timedelta(days=1)
        self.app._day_event()                       # (the "day" ping: midnight, a clock change, waking up)
        self.heard()
        self.assertEqual(self.get.call_count, 1)

    def test_tests_never_ask_github(self):
        """(Every other test's app: no check of its own.)"""
        self.assertFalse(App.AUTO_UPDATE)


class NoticeTest(Case):
    """v1.2.21 (the user): the popup asks "Update now?" with Update and Later. Update installs at once,
    no page opened; Later (or x) puts the red dot on the gear until the update is in. No dot while
    the popup asks."""

    def test_a_popup_asks_and_no_dot_while_it_does(self):
        nw = self.start()
        self.heard()
        card = nw.update_card
        self.assertIsNotNone(card)
        self.assertTrue(card.top.winfo_ismapped())
        self.assertIn("9.0.0", card.title.cget("text"))
        self.assertEqual(card.words.cget("text"), tr("upd_card_ask", v=version.VERSION))
        self.assertEqual(card.update_button.cget("text"), tr("upd_card_update"))
        self.assertEqual(card.later_button.cget("text"), tr("upd_later"))
        self.assertFalse(nw.btn_settings.badge)
        gear = nw.btn_settings
        self.assertLess(abs(card.top.winfo_rooty() + card.top.winfo_height()
                            - (gear.winfo_rooty() + gear.winfo_height())), self.app.px(40))   # (by the gear)

    def test_update_installs_at_once_without_a_page(self):
        nw = self.start()
        self.heard()
        card = nw.update_card
        self.click(card.update_button)
        self.assertTrue(pump(self.app, lambda: self.download.call_count == 1, timeout=3))
        self.assertEqual(nw.view, "home")               # (no Settings page opened)
        self.assertIs(nw.update_card, card)             # (it stays, saying how it goes)

    def test_an_install_error_shows_in_it_and_update_again(self):
        nw = self.start()
        self.heard()
        card = nw.update_card
        self.click(card.update_button)
        self.assertTrue(pump(self.app, lambda: self.app.updater.state == "error", timeout=3))
        self.settle()
        u = self.app.updater
        self.assertEqual(card.words.cget("text"), tr(u.error, e=u.error_detail))
        self.assertTrue(card.update_button.winfo_ismapped())

    def test_its_note_closed_the_update_still_reports(self):
        """v1.2.26 (review): Update clicked, then the card's note closed: the card left listening wrote to
        its gone labels at the next news, the error stopped the app's polling, and later news never
        showed. The card goes with its note."""
        nw = self.start()
        self.heard()
        other = self.app.new_window(from_window=nw)
        self.settle()
        card = nw.update_card
        self.click(card.update_button)
        self.assertTrue(pump(self.app, lambda: self.app.updater.state == "error", timeout=3))
        self.settle()
        errors = []
        self.app.root.report_callback_exception = lambda *e: errors.append(e[1])
        nw.close()
        self.settle(0.5)
        self.assertNotIn(card._sync, self.app.updater.listeners)
        calls = self.download.call_count
        self.app.updater._apply({"state": "available"})   # (more news: a check found it again,
        self.app.update_install()                        # downloading, then the error again)
        self.assertTrue(pump(self.app, lambda: self.download.call_count > calls
                             and self.app.updater.state == "error", timeout=3))
        self.settle()
        self.assertEqual(errors, [])
        self.assertIn(other.win, [w.win for w in self.app.windows.values()])

    def test_later_closes_it_and_the_dot_shows(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.later_button)
        self.assertIsNone(nw.update_card)
        self.assertTrue(nw.btn_settings.badge)
        other = self.app.new_window(from_window=nw)
        self.settle()
        self.assertTrue(other.btn_settings.badge)       # (a note opened since: the dot too)

    def test_x_is_later_too(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.close_button)
        self.assertIsNone(nw.update_card)
        self.assertTrue(nw.btn_settings.badge)

    def test_not_asked_again_for_that_version_the_dot_reminds(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.later_button)
        close_app(self.app)
        self.app = None
        nw = self.start()                               # (opened again: checked again)
        self.heard()
        self.assertIsNone(nw.update_card)
        self.assertTrue(nw.btn_settings.badge)

    def test_a_newer_one_asks_again(self):
        nw = self.start()
        self.heard()
        self.click(nw.update_card.later_button)
        close_app(self.app)
        self.app = None
        nw = self.start(tag="v9.1.0")
        self.heard()
        self.assertIsNotNone(nw.update_card)
        self.assertIn("9.1.0", nw.update_card.title.cget("text"))

    def test_where_it_cannot_update_itself_update_opens_the_page(self):
        """(A run from the repo or an unzipped folder never overwrites itself: the page says so.)"""
        nw = self.start(installed=False)
        self.heard()
        self.click(nw.update_card.update_button)
        self.assertEqual(self.download.call_count, 0)
        self.assertIsNone(nw.update_card)
        self.assertEqual(nw.settings_view.opened, "set_update")

    def test_no_news_nothing_shows(self):
        nw = self.start(tag="v0.0.1")
        self.heard()
        self.assertEqual(self.app.updater.state, "latest")
        self.assertFalse(nw.btn_settings.badge)
        self.assertIsNone(nw.update_card)

    def test_no_network_nothing_shows(self):
        nw = self.start(fail=True)
        self.heard()
        self.assertFalse(nw.btn_settings.badge)
        self.assertIsNone(nw.update_card)
        self.assertFalse(nw.toast.place_info())

    def test_the_popup_never_takes_the_keys(self):
        nw = self.start()
        nw.body.focus_force()
        self.settle()
        self.heard()
        self.assertIsNotNone(nw.update_card)
        self.assertEqual(str(self.app.root.focus_get()), str(nw.body))


if __name__ == "__main__":
    unittest.main()
