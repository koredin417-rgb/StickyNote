"""The full test suite's progress, as   [ ■■□□□□□□□□ ] | 20% | 00:02:31 left

tools/hidden_tests.py runs the suite from a work folder %TEMP%\\sticky-results-*: one queue entry
per bundle of test files, a mark in ``claimed`` when a desktop takes one (its time is when that
bundle started), and ``group<i>.json`` when a desktop is done. Each bundle's expected time is the
last run's (tools/.test_times.json), so the share of the work done is known while it runs.

    suite_progress.py            the bar now (nothing when no suite runs)
    suite_progress.py --watch    a bar every WATCH_S until the suite ends (for Monitor)
    suite_progress.py --hook     Claude Code hook: reads the hook's JSON on stdin
                                 (PreToolUse: a suite starting -> how to watch it;
                                  PostToolUse: a suite running -> the bar, to the user and to Claude)
"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOTS = [Path(__file__).resolve().parents[2], Path(__file__).resolve().parents[3] / "StickyNote-release"]
WATCH_S = 15
STALE_S = 30 * 60               # a work folder older than this is a run that died, not this one
CELLS = 10

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _times() -> dict[str, float]:
    """The last run's seconds per test file (the newest times file of the checkouts)."""
    found = [p for p in (r / "tools" / ".test_times.json" for r in ROOTS) if p.exists()]
    for p in sorted(found, key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def _work() -> Path | None:
    """The running suite's work folder, if one is running."""
    now = time.time()
    best = None
    for d in Path(tempfile.gettempdir()).glob("sticky-results-*"):
        try:
            age = now - d.stat().st_ctime
        except OSError:
            continue
        if age < STALE_S and (d / "queue").is_dir() and (best is None or d.stat().st_ctime > best.stat().st_ctime):
            best = d
    return best


def _mods(name: str) -> list[str]:
    return name.split("_", 1)[1].rsplit(".", 1)[0].split("+")


def progress() -> tuple[float, float, int] | None:
    """(share done 0..1, seconds left, bundles) of the running suite, or None."""
    work = _work()
    if work is None:
        return None
    try:
        todo = [p.name for p in (work / "queue").iterdir()]
        claims = [(p.name, p.stat().st_mtime, (p.read_text() or "-1").strip()) for p in (work / "claimed").iterdir()]
        started = (work / "queue").stat().st_ctime
    except OSError:
        return None
    times = _times()
    mean = (sum(times.values()) / len(times)) if times else 5.0
    cost = {n: max(0.05, sum(times.get(f"{m}.py", mean) for m in _mods(n))) for n in todo}
    total = sum(cost.values()) or 1.0
    now = time.time()
    groups: dict[str, list] = {}
    for name, at, g in claims:
        groups.setdefault(g, []).append((at, name))
    done, running_left = 0.0, []
    for g, taken in groups.items():
        taken.sort()
        finished = (work / f"group{g}.json").exists()
        for k, (at, name) in enumerate(taken):
            c = cost.get(name, mean)
            if finished or k < len(taken) - 1:
                done += c
            else:                               # (this desktop's file now: part done, by the clock)
                part = min(now - at, 0.95 * c)
                done += part
                running_left.append(c - part)
    share = min(1.0, done / total)
    lanes = max(1, len(groups))
    waiting = total - done - sum(running_left)
    left = max(max(running_left, default=0.0), (waiting + sum(running_left)) / lanes)
    elapsed = now - started
    if share > 0.15:                            # (as fast as it has gone so far, once it is under way)
        left = 0.5 * left + 0.5 * elapsed * (1 - share) / share
    return share, max(0.0, left), len(todo)


def bar(share: float, left: float) -> str:
    k = min(CELLS, int(share * CELLS))          # (never ahead of the number)
    s = int(left + 0.5)
    return f"[ {'■' * k}{'□' * (CELLS - k)} ] | {int(share * 100)}% | {s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d} left"


def _full_suite(command: str) -> bool:
    """A command that starts the whole suite (not one file, a filter or a script)."""
    if "hidden_tests.py" not in command:
        return False
    after = command.split("hidden_tests.py", 1)[1]
    return not re.search(r"(^|\s)(-p|-k|--script|--pattern)(\s|$)", after)


def hook() -> int:
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
    except ValueError:
        data = {}
    event = data.get("hook_event_name", "")
    if event == "PreToolUse":
        cmd = str((data.get("tool_input") or {}).get("command", ""))
        if _full_suite(cmd):
            me = Path(__file__).resolve()
            py = ROOTS[0] / "StickyNote" / "runtime" / "python.exe"
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
                  "The full suite is starting. Run it in the background, then start Monitor on "
                  f'"{py}" "{me}" --watch and post each line it gives in the chat, exactly in this '
                  "format: [ ■■□□□□□□□□ ] | n% | 00:00:00 left"}}))
        return 0
    p = progress()
    if p is not None:
        line = bar(p[0], p[1])
        print(json.dumps({"systemMessage": f"Suite {line}", "hookSpecificOutput": {
            "hookEventName": event or "PostToolUse",
            "additionalContext": f"Suite progress (post it in the chat as is): {line}"}}))
    return 0


def watch() -> int:
    seen, waited, last = False, 0.0, None
    while True:
        p = progress()
        if p is None:
            if seen:
                print("[ ■■■■■■■■■■ ] | 100% | 00:00:00 left  (suite finished)", flush=True)
                return 0
            if waited > 90:
                print("no suite running", flush=True)
                return 1
            waited += 2
            time.sleep(2)
            continue
        seen = True
        line = bar(*p[:2])
        if line != last:
            print(line, flush=True)
            last = line
        time.sleep(WATCH_S)


def main(argv: list[str]) -> int:
    if "--hook" in argv:
        try:
            return hook()
        except Exception:                       # (a hook never gets in the way)
            return 0
    if "--watch" in argv:
        return watch()
    p = progress()
    print(bar(*p[:2]) if p else "no suite running")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
