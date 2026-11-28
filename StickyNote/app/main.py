"""Start Sticky Note.

Notes are stored in %APPDATA%\\StickyNote (notes.json + images\\).
Starting the app a second time just brings the running one to the front.
"""
import os
import sys
from pathlib import Path

import winapi

APP_ID = "KMH.StickyNote"
MUTEX_NAME = "KMH_StickyNote_SingleInstance"


def data_folder() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "StickyNote"


def main() -> None:
    folder = data_folder()
    signal = folder / "show.signal"
    instance = winapi.acquire_single_instance(MUTEX_NAME)
    if instance is None:                       # already running: ask it to come forward
        import waker
        if not waker.send(folder / "wake.port", "show"):    # (an older app: it checks the file)
            folder.mkdir(parents=True, exist_ok=True)
            signal.touch()
        return

    winapi.set_dpi_aware()
    winapi.set_app_id(APP_ID)
    try:
        from app import App                    # import after DPI setup
        app = App(folder, signal_file=signal)
        app.root.mainloop()
    except Exception:                          # a crash: in error.log as any error (the next start offers
        import traceback                       # to report it: report.py), then as before
        from datetime import datetime
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with open(folder / "error.log", "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {traceback.format_exc()}\n")
        except OSError:
            pass
        raise
    del instance


if __name__ == "__main__":
    sys.exit(main())
