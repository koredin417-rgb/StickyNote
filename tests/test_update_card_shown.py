"""v1.2.30 (the user: "after app runs and while minimized and [brought] back, if there's update it shows
there's an update underneath the memo"): the app's own check found a newer version while the note was
minimized, and the "Update now?" card opened anyway, alone on the screen where the note had been; when
the note came back it went over the card. The card now waits until a note is on the screen, goes away
with its note when it is minimized (and comes back with it), and stays above its note (owned by it):
brought forward, clicked or pinned, the note never covers it."""
import ctypes
import unittest

import test_update_notice
import winapi

user32 = ctypes.windll.user32
user32.GetWindow.restype = ctypes.c_void_p
user32.GetWindow.argtypes = (ctypes.c_void_p, ctypes.c_uint)
user32.GetTopWindow.restype = ctypes.c_void_p
user32.GetTopWindow.argtypes = (ctypes.c_void_p,)
GW_HWNDNEXT, GW_OWNER = 2, 4


class CardShownTest(test_update_notice.Case):
    def above(self, top, win):
        """Whether ``top`` is above ``win`` on the screen (Windows' z-order, from the top)."""
        a, b = winapi.hwnd_of(top), winapi.hwnd_of(win)
        h = user32.GetTopWindow(None)
        while h:
            if h == a:
                return True
            if h == b:
                return False
            h = user32.GetWindow(h, GW_HWNDNEXT)
        self.fail("neither window in the z-order")

    def shown_card(self, nw):
        card = nw.update_card
        self.assertIsNotNone(card)
        self.assertTrue(card.top.winfo_ismapped())
        self.assertEqual(user32.GetWindow(winapi.hwnd_of(card.top), GW_OWNER), winapi.hwnd_of(nw.win))
        self.assertTrue(self.above(card.top, nw.win))
        return card

    def test_found_while_minimized_it_waits_for_the_note(self):
        nw = self.start(at_open=False)
        self.settle()
        nw.minimize(animate=False)
        self.settle()
        self.assertTrue(nw.minimized)
        self.app.update_auto()
        self.heard()
        self.assertEqual(self.app.updater.state, "available")
        self.assertIsNone(nw.update_card)                       # (before: open, alone where the note was)
        nw.restore(animate=False)
        self.settle(0.5)
        self.shown_card(nw)
        self.assertEqual(self.app.prefs.update_told, "9.0.0")

    def test_it_goes_with_its_note_and_comes_back(self):
        nw = self.start()
        self.heard()
        card = self.shown_card(nw)
        top = card.top
        nw.minimize(animate=False)
        self.settle()
        self.assertFalse(top.winfo_exists() and top.winfo_ismapped())
        nw.restore(animate=False)
        self.settle(0.5)
        self.shown_card(nw)

    def test_the_note_brought_forward_never_covers_it(self):
        nw = self.start()
        self.heard()
        card = self.shown_card(nw)
        nw.win.lift()
        nw.win.focus_force()
        self.settle()
        self.assertTrue(self.above(card.top, nw.win))
        nw.toggle_pin()                                         # (pinned: always on top)
        nw.win.lift()
        self.settle()
        self.assertTrue(self.above(card.top, nw.win))
        nw.toggle_pin()
        nw.win.lift()
        self.settle()
        self.assertTrue(self.above(card.top, nw.win))

    def test_on_a_pinned_note_it_shows_above_it(self):
        nw = self.start(at_open=False)
        self.settle()
        nw.toggle_pin()
        self.settle()
        self.app.update_auto()
        self.heard()
        card = self.shown_card(nw)
        nw.win.lift()
        self.settle()
        self.assertTrue(self.above(card.top, nw.win))

    def test_above_every_note_kept_on_top(self):
        """v1.2.31 (the user: "is it because of stay on top? i want the update pop up on top of that"): another
        note kept on top, over where the card is, never covers it."""
        nw = self.start()
        self.heard()
        card = self.shown_card(nw)
        other = self.app.new_window(from_window=nw)
        self.settle()
        other.toggle_pin()
        x, y = card.top.winfo_rootx(), card.top.winfo_rooty()
        other.win.geometry(f"+{x - 20}+{y - 20}")               # (right over the card)
        self.settle()
        other.win.lift()
        other.win.focus_force()
        self.settle()
        self.assertTrue(self.above(card.top, other.win))
        nw.toggle_pin()                                         # (its own note: on, then off again)
        nw.toggle_pin()
        other.win.lift()
        self.settle()
        self.assertTrue(self.above(card.top, other.win))


if __name__ == "__main__":
    unittest.main()
