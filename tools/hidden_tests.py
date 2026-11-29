"""Run the tests (or any of this project's Python scripts) on a hidden Windows desktop.

The tests open real Tk windows, take the focus and flash notes on screen. Here they run on a
desktop of their own that is never shown, so the user's desktop stays as it is.

    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py                    (the whole suite)
    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py -p test_list_cards.py
    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py --script tools\\look_capture.py OUT ko

With no ``--script``, the arguments go to ``unittest`` (``-v``, ``-k``, ``-p``, ``-f``, ``-b``,
``--locals``, ``--durations``). The test files that ``-p`` picks (all of them by default) are
run on ``-j N`` hidden desktops at once (default 4). They wait in a queue, the longest first by
how long each took last time (``tools/.test_times.json``, git-ignored; file size where there is
no history), and each desktop takes the next file whenever it is free. The results are merged
into one report: the per-test lines, every failure's traceback, and the usual ``Ran N tests`` and
``OK`` / ``FAILED (...)`` lines. A failing group never stops the others. ``-j 1``, a single
file, or arguments the split does not know (``-s``, ``-t``, test names) run as one
``unittest discover -s tests`` the way it always has. The output is printed when the run ends,
and the exit code is non-zero when any group failed. While it runs, each group's live log is a
``%TEMP%\\sticky-hidden-*\\out.txt``.
"""
import ctypes
import fnmatch
import json
import msvcrt
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERIC_ALL = 0x10000000
STARTF_USESTDHANDLES = 0x00000100
CREATE_NO_WINDOW = 0x08000000
INFINITE = 0xFFFFFFFF

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


user32.CreateDesktopW.restype = wintypes.HANDLE
user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
                                  wintypes.DWORD, ctypes.c_void_p]
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                    wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                    ctypes.POINTER(STARTUPINFOW), ctypes.POINTER(PROCESS_INFORMATION)]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def run_hidden(args: list[str]) -> tuple[int, str]:
    """Run ``args`` (a command line) on a new hidden desktop; (exit code, output)."""
    name = f"StickyNoteTests-{uuid.uuid4().hex[:8]}"
    desk = user32.CreateDesktopW(name, None, None, 0, GENERIC_ALL, None)
    if not desk:
        raise ctypes.WinError(ctypes.get_last_error())
    log_path = Path(tempfile.mkdtemp(prefix="sticky-hidden-")) / "out.txt"
    try:
        with open(log_path, "wb") as log, open(os.devnull, "rb") as nul:
            out, inp = msvcrt.get_osfhandle(log.fileno()), msvcrt.get_osfhandle(nul.fileno())
            os.set_handle_inheritable(out, True)
            os.set_handle_inheritable(inp, True)
            si = STARTUPINFOW()
            si.cb = ctypes.sizeof(si)
            si.lpDesktop = f"WinSta0\\{name}"
            si.dwFlags = STARTF_USESTDHANDLES
            si.hStdInput, si.hStdOutput, si.hStdError = inp, out, out
            pi = PROCESS_INFORMATION()
            line = ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0")
            if not kernel32.CreateProcessW(None, line, None, None, True, CREATE_NO_WINDOW | 0x00000400,
                                           block, str(ROOT), ctypes.byref(si), ctypes.byref(pi)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                kernel32.WaitForSingleObject(pi.hProcess, INFINITE)
                code = wintypes.DWORD()
                kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
            finally:
                kernel32.CloseHandle(pi.hThread)
                kernel32.CloseHandle(pi.hProcess)
        return code.value, log_path.read_text(encoding="utf-8", errors="replace")
    finally:
        user32.CloseDesktop(desk)
        try:
            log_path.unlink()
            log_path.parent.rmdir()
        except OSError:
            pass


TESTS = ROOT / "tests"
TIMES = Path(__file__).resolve().with_name(".test_times.json")   # {file name: seconds}, last run
DEFAULT_JOBS = 4
# Files that must share a group: they use something one per window station (not per desktop),
# so two desktops running them at once would race. The Windows clipboard is one of those.
TOGETHER = [{"test_phase9a.py", "test_phase9_review.py"}]
_FLAGS = {"-v", "--verbose", "-q", "--quiet", "-f", "--failfast", "-c", "--catch", "-b", "--buffer",
          "--locals"}
_VALUED = {"-k", "--durations"}
SEP1, SEP2 = "=" * 70, "-" * 70


def _write(text: str) -> None:
    sys.stdout.buffer.write(text.encode("utf-8", "replace"))
    sys.stdout.flush()


def _split_args(argv: list[str]):
    """(jobs, pattern, unittest args for a group, plain, every): ``every`` is ``argv`` without
    ``-j``, for one ``discover`` run; ``plain`` is the same when only that run can take them (an
    argument the split does not know), else ``None``."""
    jobs, pattern, rest, plain, unknown = DEFAULT_JOBS, "test*.py", [], [], False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-j", "--jobs") and i + 1 < len(argv):
            jobs, i = int(argv[i + 1]), i + 2
            continue
        if a.startswith("--jobs=") or (a.startswith("-j") and a[2:].isdigit()):
            jobs, i = int(a.split("=", 1)[1] if "=" in a else a[2:]), i + 1
            continue
        plain.append(a)
        if a in ("-p", "--pattern") and i + 1 < len(argv):
            pattern = argv[i + 1]
            plain.append(argv[i + 1])
            i += 2
            continue
        if a.startswith("--pattern="):
            pattern = a.split("=", 1)[1]
        elif a in _VALUED and i + 1 < len(argv):
            rest += [a, argv[i + 1]]
            plain.append(argv[i + 1])
            i += 2
            continue
        elif a in _FLAGS or a.startswith("--durations=") or (a.startswith("-k") and len(a) > 2):
            rest.append(a)
        else:
            unknown = True
        i += 1
    return jobs, pattern, rest, (plain if unknown else None), plain


def _load_times() -> dict[str, float]:
    try:
        data = json.loads(TIMES.read_text(encoding="utf-8"))
        return {k: float(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def _save_times(new: dict[str, float]) -> None:
    times = _load_times()
    times.update({k: round(v, 2) for k, v in new.items()})
    tmp = TIMES.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(dict(sorted(times.items())), indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, TIMES)
    except OSError:
        pass


def plan_queue(files: list[str], times: dict[str, float], sizes: dict[str, int]) -> list[list[str]]:
    """The work queue: ``files`` in bundles (one file, or the files of a ``TOGETHER`` set), the
    longest first by last run's times. A file with no past time is guessed from its size."""
    known = [f for f in files if f in times]
    per_byte = (sum(times[f] for f in known) / max(1, sum(sizes[f] for f in known))) if known else 1.0
    weight = {f: times[f] if f in times else sizes[f] * per_byte for f in files}
    items, seen = [], set()
    for f in files:
        if f in seen:
            continue
        bundle = next(([g for g in files if g in s] for s in TOGETHER if f in s), [f])
        seen.update(bundle)
        items.append((sum(weight[g] for g in bundle), bundle))
    items.sort(key=lambda it: (-it[0], it[1]))
    return [bundle for _, bundle in items]


def _claim(queue: Path, group: int) -> list[str] | None:
    """Take the next bundle from the queue: its modules. A bundle is taken by making its mark in
    ``claimed`` with O_EXCL, which only one group can do (a rename is not enough: on Windows two
    processes renaming the same file can both succeed)."""
    claimed = queue.parent / "claimed"
    for name in sorted(os.listdir(queue)):
        if (claimed / name).exists():
            continue
        try:
            fd = os.open(claimed / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except OSError:                         # (another group was first)
            continue
        os.write(fd, str(group).encode())
        os.close(fd)
        return name.split("_", 1)[1][:-5].split("+")
    return None


def _claims(work: Path) -> dict[str, int]:
    """{bundle as "a, b": the group that took it}."""
    out = {}
    for p in (work / "claimed").iterdir():
        try:
            out[p.name.split("_", 1)[1][:-5].replace("+", ", ")] = int(p.read_text() or -1)
        except (OSError, ValueError):
            pass
    return out


def run_parallel(files: list[str], jobs: int, rest: list[str]) -> int:
    """Run ``files`` on ``jobs`` hidden desktops at once and print one merged report. The files
    wait in a queue, longest first; each desktop takes the next one whenever it is free, so a
    file that runs slower than last time does not hold the others back."""
    times = _load_times()
    sizes = {f: (TESTS / f).stat().st_size for f in files}
    bundles = plan_queue(files, times, sizes)
    work = Path(tempfile.mkdtemp(prefix="sticky-results-"))
    (work / "queue").mkdir()
    (work / "claimed").mkdir()
    for k, bundle in enumerate(bundles):
        (work / "queue" / f"{k:04d}_{'+'.join(f[:-3] for f in bundle)}.todo").touch()
    n = max(1, min(jobs, len(bundles)))
    outcomes: list = [None] * n

    def run_one(i: int) -> None:
        report = work / f"group{i}.json"
        args = [sys.executable, str(Path(__file__).resolve()), "--_group", str(report),
                str(work / "queue"), str(i), *rest]
        t0 = time.perf_counter()
        try:
            code, output = run_hidden(args)
        except OSError as e:                    # (the desktop or the process could not be made)
            code, output = -1, f"{e}\n"
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        outcomes[i] = (code, output, data, time.perf_counter() - t0)

    start = time.perf_counter()
    threads = [threading.Thread(target=run_one, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - start
    taken = _claims(work)
    claimed = {i: sorted(b for b, g in taken.items() if g == i) for i in range(n)}
    left = sorted(b for b in (p.name.split("_", 1)[1][:-5].replace("+", ", ")
                              for p in (work / "queue").iterdir()) if b not in taken)
    shutil.rmtree(work, ignore_errors=True)

    run = skipped = xfail = 0
    errors, failures, unexpected, durations, new_times = [], [], [], [], {}
    for i, (code, output, data, took) in enumerate(outcomes):
        _write(output if not output or output.endswith("\n") else output + "\n")
        label = f"group {i + 1} of {n} ({', '.join(claimed[i]) or 'no files'})"
        if data is None:
            errors.append(("ERROR", label,
                           f"The group ended with exit code {code} and no report; its output is above."))
            continue
        run += data["run"]
        skipped += data["skipped"]
        xfail += data["expected_failures"]
        errors += [tuple(e) for e in data["errors"]]
        failures += [tuple(e) for e in data["failures"]]
        unexpected += data["unexpected_successes"]
        durations += data["durations"]
        new_times.update({f"{m}.py": t for m, t in data["times"].items() if f"{m}.py" in sizes})
        if code != 0 and not (data["errors"] or data["failures"] or data["unexpected_successes"]):
            errors.append(("ERROR", label, f"The group ended with exit code {code}; its output is above."))
    stopped = any(a in ("-f", "--failfast") for a in rest)
    if left and not stopped:
        errors.append(("ERROR", "files no group ran", ", ".join(left)))
    if not any(a == "-k" or a.startswith("-k") for a in rest) and not stopped:
        _save_times(new_times)                  # (only whole files: a filtered run is no measure)

    lines = [""]
    for flavour, desc, err in errors + failures:
        lines += [SEP1, f"{flavour}: {desc}", SEP2, err]
    if unexpected:
        lines.append(SEP1)
        lines += [f"UNEXPECTED SUCCESS: {d}" for d in unexpected]
    durations_arg = next((rest[k + 1] if a == "--durations" else a.split("=", 1)[1]
                          for k, a in enumerate(rest) if a == "--durations" or a.startswith("--durations=")),
                         None)
    if durations_arg is not None and durations:
        top = sorted(durations, key=lambda d: d[1], reverse=True)
        if int(durations_arg) > 0:
            top = top[:int(durations_arg)]
        lines += ["Slowest test durations", SEP2]
        lines += ["%-10s %s" % ("%.3fs" % t, name) for name, t in top] + [""]
    took = " / ".join(f"{o[3]:.0f}s ({len(claimed[i])} files)" for i, o in enumerate(outcomes))
    lines += [f"{n} hidden desktops in parallel: {took}", SEP2,
              "Ran %d test%s in %.3fs" % (run, "s" if run != 1 else "", wall), ""]
    infos = []
    ok = not (errors or failures or unexpected)
    if not ok:
        word = "FAILED"
        infos += [f"failures={len(failures)}"] if failures else []
        infos += [f"errors={len(errors)}"] if errors else []
    elif run == 0 and not skipped:
        word = "NO TESTS RAN"
    else:
        word = "OK"
    infos += [f"skipped={skipped}"] if skipped else []
    infos += [f"expected failures={xfail}"] if xfail else []
    infos += [f"unexpected successes={len(unexpected)}"] if unexpected else []
    lines.append(word + (f" ({', '.join(infos)})" if infos else ""))
    _write("\n".join(lines) + "\n")
    return 0 if ok and all(o[0] == 0 for o in outcomes) else 1


def run_group(report: str, queue: str, group: int, args: list[str]) -> int:
    """Inside a group's hidden desktop: take test files from the queue one after another and run
    them with ``unittest``'s own options into one result, print the per-test lines, and leave the
    results in ``report`` (JSON) for the merge."""
    import unittest
    import warnings
    sys.path.insert(0, str(TESTS))
    queue_dir = Path(queue)
    loader = unittest.TestLoader()

    class GroupResult(unittest.TextTestResult):
        def startTestRun(self):
            super().startTestRun()
            self.mark, self.times = time.perf_counter(), {}

        def stopTest(self, test):
            super().stopTest(test)
            now = time.perf_counter()           # (the time since the last test: set-ups count too)
            mod = type(test).__module__
            self.times[mod] = self.times.get(mod, 0.0) + now - self.mark
            self.mark = now

    class GroupRunner(unittest.TextTestRunner):
        resultclass = GroupResult

        def run(self, test):
            result = self._makeResult()
            unittest.registerResult(result)
            result.failfast, result.buffer, result.tb_locals = self.failfast, self.buffer, self.tb_locals
            with warnings.catch_warnings():
                if self.warnings:
                    warnings.simplefilter(self.warnings)
                result.startTestRun()
                try:
                    while test is not None and not result.shouldStop:
                        test(result)
                        mods = _claim(queue_dir, group)
                        test = loader.loadTestsFromNames(mods) if mods else None
                finally:
                    result.stopTestRun()
            if result.dots:
                self.stream.writeln()
            self.stream.flush()
            _report(report, result)
            return result

    first = _claim(queue_dir, group)
    if not first:                               # (the other groups took every file)
        _report(report, None)
        return 0
    prog = unittest.main(module=None, argv=["python -m unittest", *args, *first], testRunner=GroupRunner,
                         testLoader=loader, exit=False)
    return 0 if prog.result.wasSuccessful() else 1


def _report(path: str, result) -> None:
    d = result.getDescription if result else str
    r = result or type("Empty", (), {"testsRun": 0, "skipped": [], "expectedFailures": [], "times": {},
                                     "unexpectedSuccesses": [], "errors": [], "failures": []})()
    data = {"run": r.testsRun, "skipped": len(r.skipped), "expected_failures": len(r.expectedFailures),
            "unexpected_successes": [d(t) for t in r.unexpectedSuccesses],
            "errors": [("ERROR", d(t), err) for t, err in r.errors],
            "failures": [("FAIL", d(t), err) for t, err in r.failures],
            "durations": [(str(t), s) for t, s in getattr(r, "collectedDurations", [])],
            "times": r.times}
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str]) -> int:
    python = sys.executable
    if argv[:1] == ["--script"]:
        args = [python, *argv[1:]]
    elif argv[:1] == ["--_group"]:
        return run_group(argv[1], argv[2], int(argv[3]), argv[4:])
    else:
        jobs, pattern, rest, plain, every = _split_args(argv)
        files = sorted(f.name for f in TESTS.glob("*.py") if fnmatch.fnmatch(f.name, pattern))
        if plain is None and jobs > 1 and len(files) > 1:
            return run_parallel(files, jobs, rest)
        args = [python, "-m", "unittest", "discover", "-s", "tests", *every]
    code, output = run_hidden(args)
    _write(output)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
