"""Where a transition's time goes: every call into the app's own modules that takes over a threshold,
with its depth, while one action and its animation run (no cProfile in the bundled runtime: a
sys.setprofile timer). A scratch data folder, on the hidden desktop:

    .\\StickyNote\\runtime\\python.exe tools\\hidden_tests.py --script tools\\slow_calls.py <action> [--see N] [--ms 5]

actions: list home bin settings settings_home drill new calendar expand
"""
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "StickyNote" / "app"
sys.path[:0] = [str(ROOT / "tests"), str(APP)]
from _support import close_app, make_app, pump  # noqa: E402

ACTION = sys.argv[1]
SEE = int(sys.argv[sys.argv.index("--see") + 1]) if "--see" in sys.argv else 0
MS = float(sys.argv[sys.argv.index("--ms") + 1]) if "--ms" in sys.argv else 5.0
WAIT = float(sys.argv[sys.argv.index("--wait") + 1]) if "--wait" in sys.argv else 2.5

tmp = tempfile.TemporaryDirectory()
app = make_app(Path(tmp.name), rail=True)
pump(app, lambda: len(app.windows) == 1)
nw = next(iter(app.windows.values()))
px = app.px
nw.win.geometry(f"{px(300)}x{px(380)}+200+150")
nw.body.insert("1.0", "\n".join(f"Line {i}: the quick brown fox jumps over the lazy dog" for i in range(40)))
if SEE:
    nw.set_transparency(SEE)


def quiet():
    c = app.clock
    return not c.busy and not c._anims and not app.motion.busy()


def settle(s=0.8):
    pump(app, quiet, timeout=4)
    pump(app, timeout=s)


settle(WAIT)
pre = {"home": nw.show_list, "bin_home": nw.show_bin, "settings_home": nw.show_settings,
       "drill": nw.show_settings, "expand": nw.toggle_calendar}
if ACTION in pre:
    pre[ACTION]()
    settle(WAIT)
act = {"list": nw.show_list, "home": nw.show_home, "bin": nw.show_bin, "bin_home": nw.show_home,
       "settings": nw.show_settings, "settings_home": nw.show_home,
       "drill": lambda: nw.settings_view.open("set_color"),
       "new": lambda: app.new_window(from_window=nw), "calendar": nw.toggle_calendar,
       "expand": lambda: nw.calendar.toggle_expand()}[ACTION]

app_dir = str(APP)
stack, out = [], []
T0 = [0.0]


def prof(frame, event, arg):
    if event == "call":
        co = frame.f_code
        if co.co_filename.startswith(app_dir):
            stack.append((co, time.perf_counter(), len(out)))
            out.append(None)
        else:
            stack.append(None)
    elif event == "return":
        if not stack:
            return
        top = stack.pop()
        if top is None:
            return
        co, t, slot = top
        d = (time.perf_counter() - t) * 1000
        depth = sum(1 for s in stack if s is not None)
        out[slot] = (d, depth, (t - T0[0]) * 1000, f"{Path(co.co_filename).stem}.{co.co_qualname}:{co.co_firstlineno}")


T0[0] = time.perf_counter()
sys.setprofile(prof)
act()
end = time.perf_counter() + 1.5
while time.perf_counter() < end:
    app.root.dooneevent(2)
sys.setprofile(None)
print(f"--- {ACTION} (see {SEE}%): calls over {MS} ms; start ms after the action, depth-indented")
for r in out:
    if r is not None and r[0] >= MS and r[1] <= 9:
        d, depth, at, name = r
        print(f"{at:8.1f} {d:8.1f}  {'  ' * depth}{name}")
close_app(app)
tmp.cleanup()
