"""Tcl command names are never given twice (v1.2.15): tkinter names a callback's command by the id of
an object freed with it plus the function's name, so every lambda's command could be the same
"<number><lambda>" again. A widget's pending `after` timer outlives the widget (its command is deleted,
the timer stays): when it fired, a later, unrelated callback given the same name ran in its place,
with no arguments (the suite's stray "IconButton.<lambda>() missing 'e'" TypeError; a callback taking
none would have run unseen)."""
import tkinter as tk
import unittest

import _support  # noqa: F401  (DPI setup, app path)
import app  # noqa: F401  (installs tk_names, as the app does before its Tk starts)


class TkNamesTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_names_never_repeat(self):
        names = []
        for _ in range(2000):
            n = self.root._register(lambda e: None)
            names.append(n)
            self.root.deletecommand(n)      # (freed: its memory free for the next one)
        self.assertEqual(len(set(names)), len(names))

    def test_a_dead_widgets_timer_never_reaches_a_new_callback(self):
        w = tk.Frame(self.root)
        w.after(20, lambda: None)
        stale = self.root.tk.call("after", "info", self.root.tk.call("after", "info")[0])[0]
        w.destroy()                         # (its command deleted, its timer still queued)
        calls = []
        new = [self.root._register(lambda *a: calls.append(a)) for _ in range(500)]
        self.assertNotIn(stale, new)
        end = self.root.tk.call("clock", "milliseconds") + 80
        while self.root.tk.call("clock", "milliseconds") < end:
            self.root.update()
        self.assertEqual(calls, [])         # (the timer found no command: nothing ran in its place)

    def test_variable_traces_named_alike(self):
        v = tk.StringVar(self.root)
        names = []
        for _ in range(500):
            n = v.trace_add("write", lambda *a: None)
            names.append(n)
            v.trace_remove("write", n)
        self.assertEqual(len(set(names)), len(names))


if __name__ == "__main__":
    unittest.main()
