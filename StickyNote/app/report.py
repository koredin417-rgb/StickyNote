"""Error reports (v1.2.7, the user: an error or a crash goes to GitHub in one click).

error.log holds every error the app met, each entry "[<ISO time>] <text>". The ones that are a
Python traceback (that format only: other lines in the log are left out) become a GitHub issue,
opened ready-filled in the browser; the user reads it there and submits it themselves (no account
or token here). Nothing of the memos goes in: only the traceback, with the user's folders made
"~" and the app's own paths cut to app/..., and the version, Windows, Python and display scale.
Pure: no Tk."""
from __future__ import annotations

import os
import platform
import re
import sys
import urllib.parse
from datetime import datetime

ISSUES_URL = "https://github.com/koredin417-rgb/StickyNote/issues/new"
MAX_URL = 7000              # browsers and GitHub take about 8k of address: room to spare
MAX_ERRORS = 3              # the newest distinct errors in one report
MESSAGE_CHARS = 200         # an exception's message at most this long (it may quote anything)

_ENTRY = re.compile(r"^\[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\] ", re.M)
_LAST = re.compile(r"^[A-Za-z_][\w.]*(?::|$)")
_FRAME = re.compile(r'^  File "([^"]*)", line (\d+), in (.+)$')
_KEEP = ("Traceback (most recent call last):", "During handling of the above exception",
         "The above exception was the direct cause")


def entries(log_text: str) -> list[tuple[datetime, str]]:
    """error.log as (when, text) entries, oldest first."""
    marks = list(_ENTRY.finditer(log_text or ""))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(log_text)
        try:
            when = datetime.fromisoformat(m.group(1))
        except ValueError:
            continue
        out.append((when, log_text[m.end():end].rstrip("\n")))
    return out


def is_error(text: str) -> bool:
    """A Python traceback: it starts as one and ends with the exception's line."""
    lines = [ln for ln in (text or "").strip("\n").splitlines() if ln.strip()]
    return (len(lines) >= 2 and lines[0].startswith("Traceback (most recent call last):")
            and bool(_LAST.match(lines[-1])))


def scrub(text: str, home: str | None = None) -> str:
    """Only the traceback's own lines; the user's folders as "~", the app's files as app/<file>, the
    runtime's as Lib/<file>; each exception message cut to MESSAGE_CHARS."""
    home = home if home is not None else os.path.expanduser("~")
    homes = {h for h in (home, home.replace("\\", "/"), home.replace("/", "\\")) if h and len(h) > 3}
    user = os.path.basename(home.rstrip("\\/")) if home else ""
    out = []
    for line in (text or "").splitlines():
        m = _FRAME.match(line)
        if m:
            path = m.group(1).replace("\\", "/")
            i = path.rfind("/app/")
            j = path.rfind("/Lib/")
            if i >= 0:
                path = "app/" + path[i + 5:]
            elif j >= 0:
                path = "Lib/" + path[j + 5:]
            else:
                path = os.path.basename(path)
            out.append(f'  File "{path}", line {m.group(2)}, in {m.group(3)}')
        elif line.startswith("    ") or line.startswith(_KEEP) or (_LAST.match(line) and not line.startswith(" ")):
            if not line.startswith(" ") and not line.startswith(_KEEP) and len(line) > MESSAGE_CHARS:
                line = line[:MESSAGE_CHARS] + "…"
            out.append(line)
        # (anything else in an entry is not the traceback's: left out)
    text = "\n".join(out)
    for h in sorted(homes, key=len, reverse=True):
        text = re.sub(re.escape(h), "~", text, flags=re.I)
    if user and len(user) > 2:              # (the user's name anywhere else, e.g. in a message)
        text = re.sub(rf"(?<![\w]){re.escape(user)}(?![\w])", "<user>", text, flags=re.I)
    return text


def summary(text: str) -> str:
    """The exception's line, short: "TclError: bad window path name …"."""
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    last = lines[-1].strip() if lines else "Error"
    name, sep, message = last.partition(":")
    last = name.rsplit(".", 1)[-1] + sep + message      # (_tkinter.TclError -> TclError)
    return last if len(last) <= 80 else last[:79] + "…"


def where(text: str) -> str:
    """The last frame in the app's own code: "arrange (app/tiles.py:178)", or ""."""
    for line in reversed(text.splitlines()):
        m = _FRAME.match(line)
        if m and m.group(1).startswith("app/"):
            return f"{m.group(3)} ({m.group(1)}:{m.group(2)})"
    return ""


def recent(log_text: str, since: datetime | None = None, limit: int = MAX_ERRORS, home: str | None = None):
    """The newest distinct errors (scrubbed), oldest first, each (when, text, times seen): errors
    alike (the same exception at the same place) are one, counted."""
    seen: dict = {}
    for when, text in entries(log_text):
        if (since is not None and when < since) or not is_error(text):
            continue
        clean = scrub(text, home)
        key = (summary(clean).split(":", 1)[0], where(clean))
        if key in seen:
            _w, _t, n = seen.pop(key)
            seen[key] = (when, clean, n + 1)
        else:
            seen[key] = (when, clean, 1)
    return list(seen.values())[-limit:]


def system_info(version: str, scale: float | None = None, language: str | None = None) -> str:
    rows = [f"- StickyNote: v{version}", f"- Windows: {platform.release()} ({platform.version()})",
            f"- Python: {sys.version.split()[0]}"]
    if scale:
        rows.append(f"- Display scale: {round(scale * 100)}%")
    if language:
        rows.append(f"- Language: {language}")
    return "\n".join(rows)


def issue_url(errors, version: str, info: str, prompt: str) -> str:
    """The new-issue address, ready-filled: a title from the newest error, ``prompt`` for the user's
    own words, ``info``, and the errors (fewer, then shorter, until it fits MAX_URL)."""
    errors = list(errors)

    def build(errs, cut=None):
        if errs:
            title = f"[v{version}] {summary(errs[-1][1])}"
            parts = []
            for when, text, n in errs:
                lines = text.splitlines()
                if cut is not None and len(lines) > cut + 1:
                    lines = lines[:1] + ["  …"] + lines[-cut:]
                head = f"{when.isoformat(sep=' ')}" + (f" (×{n})" if n > 1 else "")
                parts.append(f"{head}\n" + "\n".join(lines))
            errs_md = "\n\n**Error**\n```text\n" + "\n\n".join(parts) + "\n```"
        else:
            title, errs_md = f"[v{version}] Problem report", ""
        body = f"{prompt}\n\n\n**System**\n{info}{errs_md}\n"
        return f"{ISSUES_URL}?" + urllib.parse.urlencode({"title": title, "body": body})

    url = build(errors)
    while len(url) > MAX_URL and len(errors) > 1:
        errors = errors[1:]                 # (the oldest goes first)
        url = build(errors)
    for cut in (24, 14, 8, 4, 2):
        if len(url) <= MAX_URL:
            break
        url = build(errors, cut)
    return url
