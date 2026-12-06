"""v1.2.35 (the whole-program analysis of 2026-12-06, part E): error.log was never trimmed, and the app read
it whole at every start (and for each error report). An error that repeats, a frame at a time, can
write megabytes. At the start a log over ERROR_LOG_MAX is cut to its newest ERROR_LOG_KEEP, from the
start of an entry; the newest errors are still found and reported."""
import tempfile
import unittest
from pathlib import Path

import app as app_mod
from _support import close_app, make_app, pump


def entry(i, day="2026-12-01"):
    return (f"[{day}T10:{i // 60 % 60:02d}:{i % 60:02d}] Traceback (most recent call last):\n"
            f'  File "x.py", line {i}, in f\nValueError: old error number {i}\n')


class ErrorLogCapTest(unittest.TestCase):
    def test_a_big_log_is_cut_to_its_newest_part_at_the_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log = folder / "error.log"
            parts, size, i = [], 0, 0
            while size < 3 * 1024 * 1024:               # (3 MB of an error that repeated)
                parts.append(entry(i))
                size += len(parts[-1])
                i += 1
            parts.append("[2026-12-05T09:00:00] Traceback (most recent call last):\n"
                         '  File "y.py", line 7, in g\nKeyError: the newest one\n')
            log.write_text("".join(parts), encoding="utf-8")
            app = make_app(folder)
            try:
                pump(app, lambda: len(app.windows) == 1)
                pump(app, timeout=0.3)
                kept = log.read_text(encoding="utf-8")
                self.assertLessEqual(len(kept.encode("utf-8")), app_mod.ERROR_LOG_KEEP)
                self.assertTrue(kept.startswith("[2026-12-01T"), kept[:40])    # (from an entry's start)
                self.assertIn("KeyError: the newest one", kept)
                self.assertNotIn(b"\r\r", log.read_bytes())   # (its line ends as written: one each)
                self.assertNotIn("\r", app._error_log_text())
                when, line = app.last_error()
                self.assertIn("KeyError", line)
            finally:
                close_app(app)

    def test_a_small_log_stays_as_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log = folder / "error.log"
            text = "".join(entry(i) for i in range(20))
            log.write_text(text, encoding="utf-8")
            app = make_app(folder)
            try:
                pump(app, lambda: len(app.windows) == 1)
                pump(app, timeout=0.3)
                self.assertEqual(log.read_text(encoding="utf-8"), text)
            finally:
                close_app(app)


if __name__ == "__main__":
    unittest.main()
