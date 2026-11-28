"""Error reports (v1.2.7): error.log's tracebacks, scrubbed, as a ready-filled GitHub issue (report.py), and
the app's side: a notice after an error, a Settings page, the errors since the last start told once."""
import sys
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

from _support import Spy, close_app, make_app, patched, pump
import report

HOME = r"C:\Users\Alice"
TB = (r'''Traceback (most recent call last):
  File "C:\Users\Alice\AppData\Local\StickyNote\app\tiles.py", line 178, in arrange
    self._arrange_screen(i)
  File "C:\Users\Alice\AppData\Local\StickyNote\runtime\Lib\tkinter\__init__.py", line 2526, in wm_state
    return self.tk.call('wm', 'state', self._w, newstate)
_tkinter.TclError: bad window path name ".!toplevel2" in C:\Users\Alice\Desktop for Alice''')


def log(*items):
    return "".join(f"[{when}] {text}\n" for when, text in items)


def query(url):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    return q["title"][0], q["body"][0]


class ReportTest(unittest.TestCase):
    def test_entries_and_the_traceback_format_only(self):
        text = log(("2026-11-28T10:00:00", TB), ("2026-11-28T11:00:00", "saving failed: disk full"),
                   ("2026-11-28T12:00:00", "Traceback (most recent call last):\n  no exception line"))
        got = report.entries(text)
        self.assertEqual([w.hour for w, _t in got], [10, 11, 12])
        self.assertEqual([report.is_error(t) for _w, t in got], [True, False, False])

    def test_scrubbed(self):
        clean = report.scrub(TB, HOME)
        self.assertNotIn("Alice", clean)
        self.assertNotIn("Users", clean)
        self.assertIn('File "app/tiles.py", line 178, in arrange', clean)
        self.assertIn('File "Lib/tkinter/__init__.py", line 2526, in wm_state', clean)
        self.assertIn("~", clean)
        self.assertEqual(report.summary(clean).split(":")[0], "TclError")
        self.assertEqual(report.where(clean), "arrange (app/tiles.py:178)")

    def test_a_long_message_is_cut(self):
        tb = "Traceback (most recent call last):\n  File \"x.py\", line 1, in f\nValueError: " + "y" * 900
        last = report.scrub(tb, HOME).splitlines()[-1]
        self.assertLessEqual(len(last), report.MESSAGE_CHARS + 1)

    def test_alike_errors_are_one_counted_and_the_newest_kept(self):
        other = TB.replace("line 178", "line 179").replace("TclError", "KeyError")
        text = log(("2026-11-20T09:00:00", TB), ("2026-11-28T10:00:00", TB), ("2026-11-28T11:00:00", other))
        errs = report.recent(text, home=HOME)
        self.assertEqual([(w.day, n) for w, _t, n in errs], [(28, 2), (28, 1)])
        self.assertEqual(len(report.recent(text, since=datetime(2026, 11, 28, 10, 30), home=HOME)), 1)

    def test_the_issue_fits_and_says_what_it_is(self):
        big = TB.replace("    self._arrange_screen(i)\n",
                         "".join(f'  File "C:\\\\x\\\\app\\\\m{i}.py", line {i}, in f{i}\n    pass\n' for i in range(400)))
        text = log(*((f"2026-11-28T1{i}:00:00", big.replace("TclError", f"E{i}Error")) for i in range(4)))
        url = report.issue_url(report.recent(text, home=HOME), "1.2.7", report.system_info("1.2.7", 1.5, "en"),
                               "**What happened?**")
        self.assertLessEqual(len(url), report.MAX_URL)
        self.assertTrue(url.startswith(report.ISSUES_URL + "?"))
        title, body = query(url)
        self.assertTrue(title.startswith("[v1.2.7] E3Error"))     # (the newest)
        self.assertIn("**What happened?**", body)
        self.assertIn("StickyNote: v1.2.7", body)
        self.assertNotIn("Alice", url)

    def test_no_errors_still_a_report(self):
        title, body = query(report.issue_url([], "1.2.7", "- StickyNote: v1.2.7", "**What happened?**"))
        self.assertEqual(title, "[v1.2.7] Problem report")
        self.assertNotIn("```", body)


class AppReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        pump(self.app, timeout=0.3)

    def tearDown(self):
        close_app(self.app)
        self.tmp.cleanup()

    def _error(self):
        try:
            raise ValueError("boom")
        except ValueError:
            self.app.root.report_callback_exception(*sys.exc_info())

    def test_an_error_offers_a_report(self):
        import app as app_module
        with patched(sys, "stderr", None):
            self._error()
        pump(self.app, timeout=0.3)
        nw = self.nw
        self.assertTrue(nw.toast.winfo_ismapped())
        self.assertEqual(nw.toast_text.cget("text"), report and __import__("texts").tr("err_notice"))
        opened = Spy()
        with patched(app_module.webbrowser, "open", opened):
            nw._toast_undo()                    # its button
        self.assertEqual(len(opened.calls), 1)
        title, body = query(opened.calls[0][0][0])
        self.assertIn("ValueError: boom", title)
        self.assertIn("ValueError: boom", body)
        with patched(sys, "stderr", None):       # (a second one within the minute: no second notice)
            nw.hide_undo()
            self._error()
        pump(self.app, timeout=0.3)
        self.assertFalse(nw.toast.winfo_ismapped())

    def test_errors_since_the_last_start_are_told_once(self):
        app = self.app
        path = Path(self.tmp.name) / "error.log"
        old = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
        path.write_text(log((old, TB)), encoding="utf-8")
        app.prefs.errors_seen = None
        app._errors_since_last()                # the first time: the ones from before are not news
        self.assertEqual(app.prefs.errors_seen, old)
        self.assertFalse(self.nw.toast.winfo_ismapped())
        new = datetime.now().isoformat(timespec="seconds")
        with open(path, "a", encoding="utf-8") as f:
            f.write(log((new, TB.replace("TclError", "KeyError"))))
        app._errors_since_last()                # a crash since: told
        pump(self.app, timeout=0.3)
        self.assertTrue(self.nw.toast.winfo_ismapped())
        self.assertEqual(app.prefs.errors_seen, new)

    def test_settings_page(self):
        import app as app_module
        nw = self.nw
        nw.show_settings()
        pump(self.app, timeout=0.6)
        sv = nw.settings_view
        self.assertIn("set_report", sv.list_rows)
        sv.open("set_report", animated=False)
        pump(self.app, timeout=0.3)
        self.assertEqual(sv.report_status.cget("text"), __import__("texts").tr("rep_none"))
        opened = Spy()
        with patched(app_module.webbrowser, "open", opened):
            sv.report_send._command()
        self.assertEqual(len(opened.calls), 1)
        self.assertEqual(query(opened.calls[0][0][0])[0], "[v%s] Problem report" % app_module.VERSION)
        import persist                          # or the file itself: shown, picked, in Explorer
        (Path(self.tmp.name) / "error.log").write_text("[2026-11-28T10:00:00] x\n", encoding="utf-8")
        shown = Spy()
        with patched(persist.subprocess, "Popen", shown):
            sv.report_log._command()
        self.assertEqual(len(shown.calls), 1)
        args = shown.calls[0][0][0]
        self.assertEqual(args[0], "explorer.exe")
        self.assertTrue(args[1].startswith("/select,") and args[1].endswith("error.log"))


if __name__ == "__main__":
    unittest.main()
