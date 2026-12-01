"""Keys the user chooses (v1.2.18): the keys page shows "Ctrl + B / I / U / T"; a function's name is
clicked, the keys pressed are shown, Enter changes it (refused when another function, a text editing
key or no Ctrl / Alt), Esc cancels, Restore puts the default back; every note binds the new key, the
tooltips and menus name it (design: docs/superpowers/specs/2026-12-01-settings-more-design.md)."""
import tempfile
import unittest
from pathlib import Path

from _support import Spy, close_app, make_app, patched, pump
import shortcuts
from store import Prefs
from texts import tr
from ui_common import PopupMenu

CTRL, SHIFT, CAPS, ALT = 0x4, 0x1, 0x2, 0x20000
VK = {"b": 66, "c": 67, "k": 75, "w": 87, "t": 84, "j": 74}


class ModelTest(unittest.TestCase):
    def tearDown(self):
        shortcuts.use({})

    def test_a_combo_from_the_keys_pressed(self):
        self.assertEqual(shortcuts.combo_of(CTRL, 75), "Ctrl+K")
        self.assertEqual(shortcuts.combo_of(CTRL | SHIFT, 75), "Ctrl+Shift+K")
        self.assertEqual(shortcuts.combo_of(CTRL | CAPS, 75), "Ctrl+K")             # (Caps Lock: the same)
        self.assertEqual(shortcuts.combo_of(CTRL | ALT, 33), "Ctrl+Alt+PgUp")
        self.assertEqual(shortcuts.combo_of(ALT, 112), "Alt+F1")
        self.assertEqual(shortcuts.combo_of(CTRL, 17), None)                       # (Ctrl alone: not yet)

    def test_what_is_refused(self):
        p = {}
        self.assertEqual(shortcuts.problem(p, "bold", "Ctrl+W"), ("taken", "close"))
        self.assertEqual(shortcuts.problem(p, "bold", "Ctrl+C")[0], "editing")
        self.assertEqual(shortcuts.problem(p, "bold", "Ctrl+V")[0], "editing")
        self.assertEqual(shortcuts.problem(p, "bold", "K")[0], "modifier")
        self.assertEqual(shortcuts.problem(p, "bold", "Shift+K")[0], "modifier")
        self.assertEqual(shortcuts.problem(p, "bold", "Alt+F4")[0], "editing")
        self.assertIsNone(shortcuts.problem(p, "bold", "Ctrl+B"))                  # (its own)
        self.assertIsNone(shortcuts.problem(p, "bold", "Ctrl+Shift+K"))
        self.assertIsNone(shortcuts.problem(p, "bold", "F5"))                       # (F keys alone: fine)
        self.assertEqual(shortcuts.problem({"close": "Ctrl+K"}, "bold", "Ctrl+W"), None)   # (freed)

    def test_saved_only_good_changed_ones(self):
        prefs = Prefs.from_dict({"shortcuts": {"bold": "Ctrl+Shift+K", "nope": "Ctrl+J", "italic": "junk",
                                               "underline": "Ctrl+C", "strike": "Ctrl+Shift+K",
                                               "todo": "Ctrl+Shift+C"}})
        self.assertEqual(prefs.shortcuts, {"bold": "Ctrl+Shift+K"})
        self.assertEqual(Prefs.from_dict({"shortcuts": "x"}).shortcuts, {})

    def test_texts_name_the_chosen_key(self):
        shortcuts.use({"strike": "Ctrl+J", "bold": "Ctrl+Shift+K"})
        self.assertEqual(shortcuts.keyed("Strikethrough (Ctrl+T)"), "Strikethrough (Ctrl+J)")
        self.assertEqual(shortcuts.keyed("Reopen (Ctrl+Shift+T)"), "Reopen (Ctrl+Shift+T)")
        self.assertEqual(shortcuts.keyed("Bold (Ctrl+B)"), "Bold (Ctrl+Shift+K)")

    def test_each_function_its_own_row(self):
        """(The user, v1.2.18: bold, italic, underline, strikethrough ... each on a row of its own.)"""
        rows = [r for _head, rs in shortcuts.GROUPS for r in rs]
        for action in shortcuts.ACTIONS:
            self.assertIn(action, rows)
            self.assertEqual(shortcuts.ROWS[action], (action,))
        self.assertEqual(shortcuts.row_tokens({}, "bold"), ["Ctrl", "+", "B"])
        self.assertEqual(shortcuts.row_tokens({}, "strike"), ["Ctrl", "+", "T"])
        self.assertEqual(shortcuts.row_tokens({}, "bullets"), ["Ctrl", "+", "Shift", "+", "L"])
        self.assertEqual(shortcuts.row_tokens({}, "next_picture"), ["Ctrl", "+", "PgDn"])
        self.assertEqual(shortcuts.row_tokens({"bold": "Ctrl+Shift+K"}, "bold"), ["Ctrl", "+", "Shift", "+", "K"])


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()

    def tearDown(self):
        PopupMenu.close_current()
        close_app(self.app)
        shortcuts.use({})
        self.tmp.cleanup()

    def settle(self, t=0.2):
        pump(self.app, lambda: not self.app.motion.busy() and not self.app.clock.busy, timeout=3)
        pump(self.app, timeout=t)

    def keys_page(self):
        self.nw.show_keys()
        self.settle()
        return self.nw.settings_view

    def texts(self, row):
        return [w.cget("text") for w in self.nw.settings_view.key_rows[row]]

    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2, when="tail")
        self.settle(0.1)

    def press(self, w, key, state=0):
        """A key through Tk's queue: a letter with its key code, as Windows sends it."""
        if key in ("Return", "Escape", "Control_L", "Shift_L"):
            w.event_generate("<KeyPress>", keysym=key, state=state, when="tail")
        else:
            upper = bool(state & SHIFT) != bool(state & CAPS)
            w.event_generate("<KeyPress>", keysym=key.upper() if upper else key, keycode=VK[key], state=state,
                             when="tail")
        self.settle(0.05)

    def bold_spy(self, nw=None):
        nw = nw or self.nw
        spy = Spy()
        return spy, patched(nw, "toggle_format", spy)

    def at_home(self):
        self.nw.show_home()
        self.settle()
        self.nw.body.focus_force()
        self.settle(0.05)


class KeysLookTest(Case):
    def test_rows_read_ctrl_plus_a_key(self):
        sv = self.keys_page()
        for row, keys in (("bold", "B"), ("italic", "I"), ("underline", "U"), ("strike", "T")):
            self.assertEqual(self.texts(row), ["Ctrl", "+", keys])
            for w in sv.key_rows[row]:
                drawn = bool(str(w.cget("image")))
                self.assertEqual(drawn, w.cget("text") != "+", w.cget("text"))     # keycaps drawn smooth
        self.assertEqual(self.texts("reopen"), ["Ctrl", "+", "Shift", "+", "T"])
        self.assertEqual(self.texts("paste"), ["Ctrl", "+", "V"])

    def test_no_name_hidden_under_the_keys_in_a_small_note(self):
        """Every name and every key shows in a small note, a changed key too (the format row's names
        and keys did not fit side by side: the keys hid "취소선")."""
        self.nw.set_size(self.app.px(380), self.app.px(560))
        self.settle()
        sv = self.keys_page()
        for changed in (None, "Ctrl+Shift+K"):
            if changed:
                self.app.set_shortcut("bold", changed)
                self.settle()
            for row_id, w in sv.key_words.items():
                keys = sv.key_rows[sv._row_of(row_id)]
                right = w.winfo_rootx() + w.winfo_width()
                top, bottom = w.winfo_rooty(), w.winfo_rooty() + w.winfo_height()
                for k in keys:
                    self.assertTrue(k.winfo_ismapped() and k.winfo_width() > 1, (row_id, changed, k.cget("text")))
                    beside = k.winfo_rooty() < bottom and k.winfo_rooty() + k.winfo_height() > top
                    self.assertFalse(beside and k.winfo_rootx() < right, (row_id, changed, k.cget("text")))
                    self.assertLessEqual(k.winfo_rootx() + k.winfo_width(),
                                         sv.frame.winfo_rootx() + sv.frame.winfo_width(), (row_id, changed))


class RecordTest(Case):
    def record(self, action):
        sv = self.keys_page()
        self.click(sv.key_words[action])
        self.assertEqual(sv.recording, action)
        return sv, sv.key_listener

    def test_clicking_a_name_asks_for_keys(self):
        sv, _ = self.record("bold")
        self.assertIn(tr("keys_press"), [w.cget("text") for w in sv.key_rows["bold"]])

    def test_the_keys_pressed_show_and_enter_changes_it(self):
        sv, lis = self.record("bold")
        self.press(lis, "Control_L", CTRL)
        self.assertIn("Ctrl", self.texts("bold"))
        self.press(lis, "k", CTRL)
        self.assertEqual(self.texts("bold"), ["Ctrl", "+", "K"])
        self.assertEqual(self.app.prefs.shortcuts, {})                  # (not yet: Enter changes it)
        self.press(lis, "Return")
        self.assertEqual(self.app.prefs.shortcuts, {"bold": "Ctrl+K"})
        self.assertIsNone(sv.recording)
        self.assertEqual(self.texts("bold"), ["Ctrl", "+", "K"])
        self.assertTrue(sv.key_restore["bold"].winfo_manager())

    def test_another_functions_key_is_refused(self):
        sv, lis = self.record("bold")
        self.press(lis, "w", CTRL)                                      # (Ctrl+W: close the note)
        self.assertIn(tr("keys_close"), sv.key_note.cget("text"))
        self.press(lis, "Return")
        self.assertEqual(self.app.prefs.shortcuts, {})
        self.assertIn(self.nw.pad.id, self.app.windows)                 # (and the note was not closed)

    def test_a_text_editing_key_is_refused(self):
        sv, lis = self.record("bold")
        self.press(lis, "c", CTRL)
        self.press(lis, "Return")
        self.assertEqual(self.app.prefs.shortcuts, {})

    def test_esc_cancels(self):
        sv, lis = self.record("bold")
        self.press(lis, "k", CTRL)
        self.press(lis, "Escape")
        self.assertIsNone(sv.recording)
        self.assertEqual(self.app.prefs.shortcuts, {})
        self.assertEqual(self.texts("bold"), ["Ctrl", "+", "B"])
        self.assertEqual(self.nw.view, "settings")                      # (Esc did not leave Settings)


class BindTest(Case):
    def test_the_new_key_works_and_the_old_one_does_not(self):
        self.app.set_shortcut("bold", "Ctrl+K")
        self.at_home()
        spy, patch = self.bold_spy()
        with patch:
            self.press(self.nw.body, "k", CTRL)
            self.assertEqual(spy.call_count, 1)
            self.press(self.nw.body, "b", CTRL)
            self.assertEqual(spy.call_count, 1)
            self.press(self.nw.body, "k", CTRL | CAPS)                  # (Caps Lock on: the same key)
            self.assertEqual(spy.call_count, 2)

    def test_a_window_key_moves_too(self):
        self.app.set_shortcut("close", "Ctrl+Shift+K")
        self.at_home()
        closed = Spy()
        with patched(self.nw, "close", closed):
            self.press(self.nw.body, "w", CTRL)
            self.assertEqual(closed.call_count, 0)
            self.press(self.nw.body, "k", CTRL | SHIFT)
            self.assertEqual(closed.call_count, 1)

    def test_every_note_binds_it(self):
        other = self.app.new_window(from_window=self.nw)
        self.settle()
        self.app.set_shortcut("bold", "Ctrl+K")
        other.show_home()
        other.body.focus_force()
        self.settle()
        spy, patch = self.bold_spy(other)
        with patch:
            self.press(other.body, "k", CTRL)
        self.assertEqual(spy.call_count, 1)

    def test_restore_puts_the_default_back(self):
        self.app.set_shortcut("bold", "Ctrl+K")
        sv = self.keys_page()
        self.click(sv.key_restore["bold"])
        self.assertEqual(self.app.prefs.shortcuts, {})
        self.assertFalse(sv.key_restore["bold"].winfo_manager())
        self.assertEqual(self.texts("bold"), ["Ctrl", "+", "B"])

    def test_kept_after_a_restart(self):
        self.app.set_shortcut("bold", "Ctrl+K")
        close_app(self.app)
        self.app = make_app(Path(self.tmp.name))
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        self.settle()
        self.assertEqual(self.app.prefs.shortcuts, {"bold": "Ctrl+K"})
        self.assertEqual(shortcuts.keyed("Bold (Ctrl+B)"), "Bold (Ctrl+K)")


if __name__ == "__main__":
    unittest.main()
