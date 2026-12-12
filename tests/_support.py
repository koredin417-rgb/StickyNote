"""Shared test helpers: a real App on a temp folder with one fake screen.

Run the suite with the bundled runtime from the project root:
    .\\StickyNote\\runtime\\python.exe -m unittest discover -s tests -v
"""
import time
import tkinter as tk
from pathlib import Path
from typing import Callable

import winapi

winapi.set_dpi_aware()

from app import App  # noqa: E402  (after DPI setup, like main.py)

App.AUTO_UPDATE = False     # (v1.2.19: no test's app asks GitHub by itself; test_update_notice turns it on)
from geom import Screen  # noqa: E402
from store import TIPS  # noqa: E402
import tempfile as _tempfile  # noqa: E402
import updater as _updater  # noqa: E402

# every app clears old update downloads at its start: under test, in a scratch folder of its own,
# never the user's %TEMP% (2026-12-13: a suite's apps deleted the user's download mid-update)
_updater.TEMP_DIR = Path(_tempfile.mkdtemp(prefix="sticky-upd-"))

SCREEN = Screen(monitor=(0, 0, 1920, 1080), work=(0, 0, 1920, 1040))


def make_app(folder: Path, tips: bool = False, rail: bool = False, tour: bool = False) -> App:
    """``tips``: the one-time tips may show (else they count as shown: out of the way). ``rail``: the
    calm rail as the app chose it (else it always shows, as tests not about it expect)."""
    app = App(folder, screens=[SCREEN])
    if not tips:
        app.prefs.tips_seen = list(TIPS)
    if not rail:
        app.prefs.rail_hide = False
    if not tour:                                # (the first start's tour: only where a test asks)
        app.prefs.tour_done = True
    return app


def pump(app: App, until: Callable[[], bool] = lambda: False, timeout: float = 2.0) -> bool:
    """Run Tk's event loop until ``until()`` is true (True) or ``timeout`` seconds pass (False)."""
    end = time.perf_counter() + timeout
    while True:
        try:
            if until():
                return True
        except tk.TclError:
            return False
        if time.perf_counter() >= end:
            return False
        try:
            app.root.update()
        except tk.TclError:                     # the root is gone (the app quit)
            try:
                return bool(until())
            except tk.TclError:
                return False
        time.sleep(0.01)


def close_app(app: App) -> None:
    if not app.closed:
        try:
            app.quit()
        except tk.TclError:
            pass


# ---- patching (the bundled runtime has no asyncio, so unittest.mock cannot be imported) ----
from contextlib import contextmanager  # noqa: E402


@contextmanager
def patched(obj, attr: str, value):
    """Set ``obj.attr`` to ``value`` for the duration of the block, then put the original back."""
    had = attr in vars(obj) if isinstance(obj, type) else hasattr(obj, attr)
    old = vars(obj)[attr] if isinstance(obj, type) and had else getattr(obj, attr, None)
    setattr(obj, attr, value)
    try:
        yield value
    finally:
        if had:
            setattr(obj, attr, old)
        else:
            delattr(obj, attr)


class Spy:
    """A stand-in callable that records its calls and optionally passes them to ``wraps``.
    Set on a class it is not a method: calls arrive without ``self``."""

    def __init__(self, wraps=None, raises: BaseException | None = None):
        self.wraps, self.raises, self.calls = wraps, raises, []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.raises is not None:
            raise self.raises
        return self.wraps(*args, **kwargs) if self.wraps is not None else None

    @property
    def call_count(self) -> int:
        return len(self.calls)
