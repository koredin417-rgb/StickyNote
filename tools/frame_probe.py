"""Where the missed frames go. Runs tools/baseline.py's scenarios with a loop like Tk's own
mainloop (it waits in Tcl, not in time.sleep), records every frame-clock tick, and samples the
main thread's Python stack every half millisecond from a second thread. For each scenario it
prints how many display frames were missed and what the main thread was doing in them.

    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py --script tools\\frame_probe.py [scenario ...] [--json out.json]

STICKY_PERF is set by the probe itself. Scratch data folder only (never %APPDATA%\\StickyNote).
"""
from __future__ import annotations

import os

os.environ["STICKY_PERF"] = "1"

import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import tkinter as tk  # noqa: E402
from collections import Counter  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline  # noqa: E402  (sets DPI awareness and the app id)
import anim  # noqa: E402
import winapi  # noqa: E402
import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402

_k32 = ctypes.WinDLL("kernel32")
_k32.OpenThread.restype = wintypes.HANDLE
_k32.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_k32.QueryThreadCycleTime.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_ulonglong))


def _cycles(handle) -> int:
    c = ctypes.c_ulonglong()
    _k32.QueryThreadCycleTime(handle, ctypes.byref(c))
    return c.value

APP_DIR = str(Path(anim.__file__).resolve().parent).lower()
SAMPLE_S = 0.0005
SCENARIOS = ("open_20", "tidy", "group_drag", "resize", "calendar_paging", "typing", "open_close_50",
             "settings_open")


class Recorder:
    def __init__(self):
        self.ticks: list[tuple] = []        # (start, end, keys, due, every)
        self.idles: list[float] = []        # when the clock went still (the next tick starts a new run)
        self.samples: list[tuple] = []      # (t, stack: outermost .. innermost, busy: the main thread used the CPU)
        self._thread = _k32.OpenThread(0x0800, False, threading.main_thread().native_id)
        t0, c0 = time.perf_counter(), _cycles(self._thread)
        while time.perf_counter() - t0 < 0.05:
            pass
        self.hz = (_cycles(self._thread) - c0) / (time.perf_counter() - t0)    # cycles per busy second
        self.on = False
        self._main = threading.main_thread().ident
        self._stop = False
        orig, orig_after = anim.FrameClock._tick, anim.FrameClock._schedule
        rec = self

        def _tick(clock):
            t0 = time.perf_counter()
            keys = tuple(sorted({a.key for a in clock._anims.values()}))
            due, every = getattr(clock, "_probe_due", (t0, 1))
            orig(clock)
            if rec.on:
                rec.ticks.append((t0, time.perf_counter(), keys, due, every))

        def _schedule(clock):
            now = time.perf_counter()
            timing = clock._display(now)
            vblank, period = (clock._grid0, anim.GRID) if timing is None else timing
            every = clock._every(period)
            clock._probe_due = (anim.next_deadline(now, vblank, period, every), every)
            orig_after(clock)
        orig_idle = anim.FrameClock._went_idle

        def _went_idle(clock):
            if rec.on:
                rec.idles.append(time.perf_counter())
            orig_idle(clock)
        anim.FrameClock._tick = _tick
        anim.FrameClock._schedule = _schedule
        anim.FrameClock._went_idle = _went_idle
        threading.Thread(target=self._sample, daemon=True).start()

    def _sample(self):
        last_t, last_c = time.perf_counter(), _cycles(self._thread)
        while not self._stop:
            time.sleep(SAMPLE_S)
            t, c = time.perf_counter(), _cycles(self._thread)
            busy = (c - last_c) / max(1e-6, t - last_t) > 0.5 * self.hz
            last_t, last_c = t, c
            if not self.on:
                continue
            f = sys._current_frames().get(self._main)
            stack = []
            while f is not None:
                co = f.f_code
                stack.append((co.co_filename, co.co_name, f.f_lineno))
                f = f.f_back
            self.samples.append((t, tuple(reversed(stack)), busy))

    def reset(self):
        self.ticks.clear()
        self.samples.clear()
        self.idles.clear()


def where(stack: tuple) -> str:
    """The innermost app frame (file:function:line) and what it was calling outside the app."""
    inner = None
    below = ""
    for i, (fn, name, line) in enumerate(stack):
        if fn.lower().startswith(APP_DIR):
            inner = i
    if inner is None:
        return "(outside the app)"
    fn, name, line = stack[inner]
    if inner + 1 < len(stack):
        below = " -> " + stack[inner + 1][1]
    return f"{Path(fn).stem}.{name}:{line}{below}"


def caller(stack: tuple, depth: int = 3) -> str:
    app = [f"{Path(fn).stem}.{name}" for fn, name, _l in stack if fn.lower().startswith(APP_DIR)]
    return " < ".join(reversed(app[-depth:])) if app else "-"


def analyse(rec: Recorder, period: float) -> dict:
    ticks = rec.ticks
    missed, half, windows = 0, 0, []
    intervals, late = [], []
    import bisect
    idles = rec.idles
    for (a0, a1, _k, _d, _e), (b0, _b1, keys, due, every) in zip(ticks, ticks[1:]):
        gap = b0 - a0
        i = bisect.bisect_left(idles, a0)
        if i < len(idles) and idles[i] < b0:    # the clock went still in between: two motions, not a frame
            continue
        intervals.append(gap * 1000)
        late.append((b0 - due) * 1000)
        lost = round(gap / period) - 1
        if lost >= 1:
            if every > 1 and b0 - due < 0.5 * period and lost <= every - 1:
                half += lost                    # the clock chose every second vblank (B2)
                continue
            missed += lost
            windows.append((a0, a1, b0, keys))
    in_tick, between, callers = Counter(), Counter(), Counter()
    worst = []
    s = rec.samples
    j = 0
    for a0, a1, b0, _keys in windows:
        mine = Counter()
        while j < len(s) and s[j][0] < a0:
            j += 1
        k = j
        while k < len(s) and s[k][0] < b0:
            t, st, busy = s[k]
            w = where(st)
            if st and st[-1][1] == "probe_pump":
                if not busy:
                    k += 1                      # waiting for the next event: nobody's work
                    continue
                w = "(Tcl/Tk's own work: drawing, geometry, window messages)"
            elif not busy:
                w += " [waiting on Windows]"
            (in_tick if t < a1 else between)[w] += SAMPLE_S * 1000
            callers[caller(st)] += SAMPLE_S * 1000
            mine[caller(st, 4) + " | " + w] += SAMPLE_S * 1000
            k += 1
        worst.append((round((b0 - a0) * 1000, 1), mine.most_common(3)))
    iv = sorted(intervals)
    pct = (lambda p: round(iv[min(len(iv) - 1, int(len(iv) * p))], 1)) if iv else (lambda p: 0)
    lv = sorted(late)
    return {"frames": len(iv), "missed": missed, "half_rate": half,
            "late_p95": round(lv[min(len(lv) - 1, int(len(lv) * 0.95))], 1) if lv else 0, "p50": pct(0.5), "p95": pct(0.95),
            "max": round(iv[-1], 1) if iv else 0,
            "in_tick": in_tick.most_common(12), "between": between.most_common(12),
            "callers": callers.most_common(12),
            "worst": sorted(worst, key=lambda w: -w[0])[:6]}


class Probe(baseline.Driver):
    def __init__(self, folder, rec):
        super().__init__(folder)
        self.rec = rec

    def pump(self, seconds, until=None):
        """Like mainloop: block in Tcl until the next event or timer (a sentinel timer ends it)."""
        end = time.perf_counter() + seconds
        dooneevent = self.root.tk.dooneevent
        while time.perf_counter() < end:
            if until is not None and until():
                return
            job = self.root.after(max(1, int((end - time.perf_counter()) * 1000)) if until is None else 5,
                                  lambda: None)
            probe_pump(dooneevent)
            self.root.after_cancel(job)

    def scenario(self, name, fn):
        self.settle()
        self.rec.reset()
        self.rec.on = True
        try:
            super().scenario(name, fn)
        finally:
            self.rec.on = False


def probe_pump(dooneevent):
    dooneevent(0)


def main(argv):
    out = None
    if "--json" in argv:
        i = argv.index("--json")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    names = argv or list(SCENARIOS)
    timing = winapi.composition_timing()
    period = timing[1] if timing else 1 / 60
    sys.setswitchinterval(0.0002)
    rec = Recorder()
    folder = Path(tempfile.mkdtemp(prefix="sticky-probe-"))
    report = {"period_ms": round(period * 1000, 2)}
    try:
        d = Probe(folder, rec)
        d.settle()
        for name in names:
            d.scenario(name, getattr(d, name))
            report[name] = analyse(rec, period)
        try:
            d.app.quit()
        except tk.TclError:
            pass
    finally:
        rec._stop = True
        shutil.rmtree(folder, ignore_errors=True)
    print(f"display period {report['period_ms']} ms")
    for name in names:
        r = report[name]
        print(f"\n== {name}: {r['frames']} frames, {r['missed']} missed, {r['half_rate']} skipped by half rate | late p95 {r['late_p95']} | p50 {r['p50']} p95 {r['p95']} max {r['max']} ms")
        for label in ("in_tick", "between"):
            if r[label]:
                print(f"  {label}:")
                for w, ms in r[label][:8]:
                    print(f"    {ms:7.1f} ms  {w}")
        if r["callers"]:
            print("  callers:")
            for w, ms in r["callers"][:8]:
                print(f"    {ms:7.1f} ms  {w}")
        if r["worst"]:
            print("  worst frames:")
            for gap, parts in r["worst"]:
                print(f"    {gap:6.1f} ms: " + "; ".join(f"{w} {ms:.1f}" for w, ms in parts))
    if out:
        Path(out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
