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
INSTALL_MUTEX = "KMH_StickyNote_Installing"     # held by install.py while it swaps the program's files
BACKUP_DIR = ".update-backup"                   # (install.py) the old files while an install runs


def data_folder() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "StickyNote"


def repair_install(app_dir: Path) -> bool:
    """An update killed half way (power, a crash) leaves old and new files mixed, and their backup: put
    the old ones back before anything is imported from them (v1.2.26). False while an install runs now
    (a double-click on the shortcut meanwhile): this start leaves its files alone and does not start;
    the installer starts the app when it is done."""
    folder = Path(app_dir).parent
    if not (folder / BACKUP_DIR).exists():
        return True
    if winapi.instance_running(INSTALL_MUTEX):
        return False
    import install
    install.recover(folder)
    return True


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
    if not repair_install(Path(__file__).resolve().parent):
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
