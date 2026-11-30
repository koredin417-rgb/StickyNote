"""Every page transition and window animation, measured one by one: what the click itself blocks,
how long until its first frame, its frames (how even, how much work each), how long in all, and
what memory it takes (the process's private bytes before, at its peak and a second after; the Tk
pictures left alive). A scratch data folder (never %APPDATA%), on the hidden desktop:

    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py --script tools\\transition_bench.py [out.json] [--see 15]

``--see N``: the note N % see-through (its own drawing path). Prints one table, worst first.
"""
import gc
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "StickyNote" / "app")]
from _support import close_app, make_app, pump  # noqa: E402
import anim  # noqa: E402
import winapi  # noqa: E402

MB = 1024 * 1024


class Bench:
    def __init__(self, see: int):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = make_app(Path(self.tmp.name), rail=True)
        pump(self.app, lambda: len(self.app.windows) == 1)
        self.nw = next(iter(self.app.windows.values()))
        px = self.app.px
        self.nw.win.geometry(f"{px(300)}x{px(380)}+200+150")
        self.nw.body.insert("1.0", "\n".join(f"Line {i}: the quick brown fox jumps over the lazy dog" for i in range(40)))
        if see:
            self.nw.set_transparency(see)
        self.ticks = []                     # (start, end, keys)
        clock = self.app.clock
        real = clock._tick

        def tick():
            t0 = time.perf_counter()
            keys = sorted({a.key for a in clock._anims.values()})
            real()
            self.ticks.append((t0, time.perf_counter(), keys))
        clock._tick = tick
        self.settle(2.5)
        self.rows = []

    def quiet(self):
        c = self.app.clock
        return not c.busy and not c._anims and not self.app.motion.busy()

    def settle(self, s=0.8):
        pump(self.app, self.quiet, timeout=4)
        pump(self.app, timeout=s)
        gc.collect()

    def images(self):
        return len(self.app.root.tk.call("image", "names"))

    def measure(self, name, action, until=None):
        self.settle()
        mem0, img0 = winapi.process_memory(), self.images()
        self.ticks.clear()
        peak = mem0
        t0 = time.perf_counter()
        try:
            action()
        except Exception as e:                  # (one scenario failing never stops the rest)
            self.rows.append({"name": name, "error": repr(e)})
            return
        blocked = (time.perf_counter() - t0) * 1000
        quiet_since, end = None, t0 + 4.0
        while time.perf_counter() < end:
            self.app.root.dooneevent(2)
            peak = max(peak, winapi.process_memory())
            done = self.quiet() and (until is None or until())
            if done:
                quiet_since = quiet_since or time.perf_counter()
                if time.perf_counter() - quiet_since > 0.15:
                    break
            else:
                quiet_since = None
        ticks = [t for t in self.ticks if t[2]]
        first = (ticks[0][0] - t0) * 1000 if ticks else None
        last = ((ticks[-1][1] if ticks else t0 + blocked / 1000) - t0) * 1000
        gaps = [(b[0] - a[0]) * 1000 for a, b in zip(ticks, ticks[1:])]
        work = [(t[1] - t[0]) * 1000 for t in ticks[1:]]
        keys = sorted({k for t in ticks for k in t[2]})
        pump(self.app, timeout=1.0)
        gc.collect()
        mem1, img1 = winapi.process_memory(), self.images()

        def pct(v, p):
            if not v:
                return 0.0
            s = sorted(v)
            return s[min(len(s) - 1, int(round((len(s) - 1) * p)))]
        self.rows.append({
            "name": name, "keys": keys, "blocked_ms": round(blocked, 1),
            "first_frame_ms": None if first is None else round(first, 1), "total_ms": round(last, 1),
            "frames": len(ticks), "gap_p50": round(pct(gaps, .5), 1), "gap_max": round(max(gaps or [0]), 1),
            "work_p50": round(pct(work, .5), 2), "work_p95": round(pct(work, .95), 2),
            "work_max": round(max(work or [0]), 2),
            "peak_mb": round((peak - mem0) / MB, 1), "kept_mb": round((mem1 - mem0) / MB, 1),
            "images_kept": img1 - img0})

    def run(self):
        nw, app = self.nw, self.app
        m = self.measure
        m("memo -> list", nw.show_list)
        m("list -> memo", nw.show_home)
        m("memo -> bin", nw.show_bin)
        m("bin -> memo", nw.show_home)
        m("memo -> settings", nw.show_settings)
        sv = nw.settings_view
        self.settle(2.0)                        # (its pages made ahead)
        m("settings: list -> color page", lambda: sv.open("set_color"))
        m("settings: color page -> list", lambda: sv.close())
        m("settings: list -> font page", lambda: sv.open("set_font"))
        m("settings: font page -> list", lambda: sv.close())
        m("settings -> memo", nw.show_home)
        m("calendar open", nw.toggle_calendar, until=lambda: nw.calendar is not None)
        if nw.calendar is not None:
            m("calendar next month", nw.calendar.next_month)
            m("calendar expand", nw.calendar.toggle_expand)
            m("calendar shrink", nw.calendar.toggle_expand)
        m("calendar close", nw.toggle_calendar)
        m("fold", lambda: nw.toggle_collapse())
        m("unfold", lambda: nw.toggle_collapse())
        m("minimize", lambda: nw.minimize())
        m("restore", lambda: nw.restore())
        calm = nw.rail_calm
        m("rail hides", calm.hide)
        m("rail shows", lambda: calm.show())
        made = []
        m("new note", lambda: made.append(app.new_window(from_window=nw)))
        if made:
            m("close note", lambda: app.close_window(made[0]))
        return self.rows


def main():
    see = int(sys.argv[sys.argv.index("--see") + 1]) if "--see" in sys.argv else 0
    b = Bench(see)
    rows = b.run()
    close_app(b.app)
    b.tmp.cleanup()
    out = next((a for a in sys.argv[1:] if a.endswith(".json")), None)
    if out:
        Path(out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    hdr = (f"{'transition':30} {'block':>6} {'1st':>6} {'total':>6} {'frm':>4} {'gap50':>6} {'gapmax':>7} "
           f"{'work50':>7} {'work95':>7} {'workmax':>8} {'peakMB':>7} {'keptMB':>7} {'img':>4}  keys")
    print(f"see-through {see}%")
    print(hdr)
    for r in sorted(rows, key=lambda r: -(r.get("total_ms") or 0)):
        if "error" in r:
            print(f"{r['name']:30} ERROR {r['error']}")
            continue
        print(f"{r['name']:30} {r['blocked_ms']:6.1f} {str(r['first_frame_ms']):>6} {r['total_ms']:6.0f} "
              f"{r['frames']:4d} {r['gap_p50']:6.1f} {r['gap_max']:7.1f} {r['work_p50']:7.2f} {r['work_p95']:7.2f} "
              f"{r['work_max']:8.2f} {r['peak_mb']:7.1f} {r['kept_mb']:7.1f} {r['images_kept']:4d}  {','.join(r['keys'])}")


main()
