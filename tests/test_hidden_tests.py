"""tools/hidden_tests.py, the parallel runner: its queue, its argument split, a group's run of
several files into one result, and the merge with a second run alone."""
import io
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
import uuid
from collections import Counter
from pathlib import Path

from _support import patched

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import hidden_tests as ht  # noqa: E402

CLAIMER = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[3])
import hidden_tests as ht
got = []
while (m := ht._claim(Path(sys.argv[1]), int(sys.argv[2]))) is not None:
    got += m
print(" ".join(got))
"""


class PlanTest(unittest.TestCase):
    def test_longest_first_with_together_bundled(self):
        files = sorted(["test_a.py", "test_b.py", "test_phase9a.py", "test_phase9_review.py"])
        times = {"test_a.py": 5.0, "test_b.py": 35.0, "test_phase9a.py": 10.0, "test_phase9_review.py": 30.0}
        self.assertEqual(ht.plan_queue(files, times, {f: 1 for f in files}),     # (the two: 40 s together)
                         [["test_phase9_review.py", "test_phase9a.py"], ["test_b.py"], ["test_a.py"]])

    def test_no_history_goes_by_size(self):
        files = ["test_a.py", "test_b.py"]
        self.assertEqual(ht.plan_queue(files, {}, {"test_a.py": 900, "test_b.py": 100}),
                         [["test_a.py"], ["test_b.py"]])

    def test_new_file_guessed_from_size_beside_known_ones(self):
        files = ["test_old.py", "test_new.py"]           # old: 10 s for 1000 bytes; new: 3000 bytes ~ 30 s
        plan = ht.plan_queue(files, {"test_old.py": 10.0}, {"test_old.py": 1000, "test_new.py": 3000})
        self.assertEqual(plan, [["test_new.py"], ["test_old.py"]])


class ArgsTest(unittest.TestCase):
    def test_jobs_and_pattern_taken_out(self):
        for jobs_args in (["-j", "3"], ["-j3"], ["--jobs=3"], ["--jobs", "3"]):
            jobs, pattern, rest, plain, every = ht._split_args([*jobs_args, "-v", "-k", "quit", "-p", "x*.py"])
            self.assertEqual((jobs, pattern, rest, plain), (3, "x*.py", ["-v", "-k", "quit"], None))
            self.assertEqual(every, ["-v", "-k", "quit", "-p", "x*.py"])

    def test_unknown_arguments_mean_one_discover_run(self):
        self.assertEqual(ht._split_args(["-s", "tests"])[3], ["-s", "tests"])
        self.assertEqual(ht._split_args(["test_smoke"])[3], ["test_smoke"])

    def test_bad_jobs_is_a_usage_error(self):
        for bad in (["-j", "x"], ["-j", "0"], ["--jobs=-2"]):
            with self.assertRaises(SystemExit, msg=bad):
                ht._split_args(bad)


class ClaimTest(unittest.TestCase):
    def test_each_file_taken_once_by_racing_processes(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            (work / "queue").mkdir()
            (work / "claimed").mkdir()
            for k in range(200):
                (work / "queue" / f"{k:04d}_test_m{k}.todo").touch()
            procs = [subprocess.Popen([sys.executable, "-c", CLAIMER, str(work / "queue"), str(i),
                                       str(Path(ht.__file__).parent)], stdout=subprocess.PIPE, text=True,
                                      creationflags=subprocess.CREATE_NO_WINDOW) for i in range(4)]
            taken = Counter(m for p in procs for m in p.communicate(timeout=60)[0].split())
            self.assertEqual(sum(taken.values()), 200)
            self.assertEqual(set(taken), {f"test_m{k}" for k in range(200)})
            self.assertEqual(sum(len(v) for v in ht._claims(work).values()), 200)


class GroupRunTest(unittest.TestCase):
    """A group runs the files it takes one after another into one result."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        tag = uuid.uuid4().hex[:6]
        self.a, self.b = f"fake_first_{tag}", f"fake_second_{tag}"
        self.log = self.dir / "teardowns.txt"
        (self.dir / f"{self.a}.py").write_text(textwrap.dedent(f"""
            import unittest
            class Last(unittest.TestCase):
                @classmethod
                def tearDownClass(cls):
                    with open(r"{self.log}", "a") as f:
                        f.write("class\\n")
                def test_fails(self):
                    self.assertEqual(1, 2)
                @unittest.skip("not here")
                def test_skipped(self):
                    pass
            def tearDownModule():
                with open(r"{self.log}", "a") as f:
                    f.write("module\\n")
            """), encoding="utf-8")
        (self.dir / f"{self.b}.py").write_text(textwrap.dedent("""
            import unittest
            class Next(unittest.TestCase):
                def test_ok(self):
                    pass
                def test_error(self):
                    raise RuntimeError("boom")
            """), encoding="utf-8")
        sys.path.insert(0, str(self.dir))

    def tearDown(self):
        sys.path.remove(str(self.dir))
        for name in (self.a, self.b):
            sys.modules.pop(name, None)
        self._tmp.cleanup()

    def run_group(self) -> dict:
        work = self.dir / "work"
        (work / "queue").mkdir(parents=True)
        (work / "claimed").mkdir()
        for k, name in enumerate((self.a, self.b)):
            (work / "queue" / f"{k:04d}_{name}.todo").touch()
        report = work / "report.json"
        with patched(sys, "stderr", io.StringIO()):
            code = ht.run_group(str(report), str(work / "queue"), 0, ["-v"])
        self.assertEqual(code, 1)
        return json.loads(report.read_text(encoding="utf-8"))

    def test_a_file_is_torn_down_once_before_the_next(self):
        self.run_group()
        self.assertEqual(self.log.read_text().split(), ["class", "module"])

    def test_report_is_per_module(self):
        data = self.run_group()
        self.assertEqual(data["mods"][self.a]["run"], 2)
        self.assertEqual(data["mods"][self.a]["skipped"], 1)
        self.assertEqual(data["mods"][self.b]["run"], 2)
        kinds = sorted((e["kind"], e["mod"]) for e in data["entries"])
        self.assertEqual(kinds, [("ERROR", self.b), ("FAIL", self.a)])
        self.assertIn("boom", next(e["err"] for e in data["entries"] if e["kind"] == "ERROR"))


class MergeTest(unittest.TestCase):
    def report(self, mods, entries):
        return {"mods": {m: {"run": n, "skipped": 0, "xfail": 0, "time": 1.0} for m, n in mods.items()},
                "entries": entries, "durations": []}

    def test_a_second_run_replaces_its_files_first_results(self):
        first = [[1, "", self.report({"test_x": 3, "test_y": 2}, [
                     {"kind": "FAIL", "mod": "test_x", "desc": "t (test_x.C.t)", "err": "starved"}]), 1.0,
                  ["test_x", "test_y"]]]
        merged = ht._Merged()
        merged.add(first, 1)
        self.assertEqual(merged.failed_mods(), {"test_x"})
        merged.drop({"test_x"})
        merged.add([[0, "", self.report({"test_x": 3}, []), 1.0, ["test_x"]]], 1)
        self.assertEqual((merged.total("run"), merged.failed_mods(), merged.entries), (5, set(), []))

    def test_a_group_without_a_report_is_an_error_over_its_files(self):
        merged = ht._Merged()
        unknown = merged.add([[3, "crash", None, 1.0, ["test_x", "test_y"]]], 2)
        self.assertEqual(unknown, {"test_x", "test_y"})
        self.assertEqual(merged.failed_mods(), {"test_x", "test_y"})
        merged.drop({"test_x", "test_y"})
        self.assertEqual(merged.entries, [])


if __name__ == "__main__":
    unittest.main()
