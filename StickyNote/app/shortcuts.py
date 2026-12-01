"""Keys the user chooses (v1.2.18). One table of the functions with a key (ACTIONS, their defaults),
what may not be chosen, the keys page's rows, and the Tk sequences a combo is bound with. A combo is
written "Ctrl+Shift+K": the modifiers in the order Ctrl, Shift, Alt, then the key.

The chosen ones are saved in Prefs.shortcuts (only those changed); ``use`` makes them the ones in
force for ``current`` and ``keyed`` (the tooltips and menus that name a key).
"""
from __future__ import annotations

import re

ACTIONS = {                         # action -> its default key, in the keys page's order
    "bold": "Ctrl+B", "italic": "Ctrl+I", "underline": "Ctrl+U", "strike": "Ctrl+T",
    "bullets": "Ctrl+Shift+L", "todo": "Ctrl+Shift+C",
    "prev_picture": "Ctrl+PgUp", "next_picture": "Ctrl+PgDn",
    "new_memo": "Ctrl+N", "new_window": "Ctrl+Shift+N", "close": "Ctrl+W", "reopen": "Ctrl+Shift+T",
    "trash": "Ctrl+D",
}
NAMES = {                           # action -> its name (texts)
    "bold": "key_bold", "italic": "key_italic", "underline": "key_underline", "strike": "key_strike",
    "bullets": "keys_bullets", "todo": "keys_todo", "prev_picture": "key_prev_picture",
    "next_picture": "key_next_picture", "new_memo": "keys_new_memo", "new_window": "keys_new_window",
    "close": "keys_close", "reopen": "keys_reopen", "trash": "keys_trash",
}
IN_TEXT = ("bold", "italic", "underline", "strike", "bullets", "todo")     # bound in the memo text only

# the keys page: cards of rows; a row is its functions, or keys that are not chosen (FIXED)
GROUPS = (("keys_group_write", ("format", "bullets", "todo", "paste", "pictures")),
          ("keys_group_window", ("new_memo", "new_window", "close", "reopen", "trash")),
          ("keys_group_list", ("back", "list_pick")))
ROWS = {"format": ("bold", "italic", "underline", "strike"), "bullets": ("bullets",), "todo": ("todo",),
        "pictures": ("prev_picture", "next_picture"), "new_memo": ("new_memo",),
        "new_window": ("new_window",), "close": ("close",), "reopen": ("reopen",), "trash": ("trash",)}
FIXED = {"paste": (["Ctrl", "+", "V"], "keys_paste"), "back": (["Esc"], "keys_back"),
         "list_pick": (["↑↓", "·", "Enter"], "keys_list_pick")}

# keys a text box (or Windows) uses: never chosen. combo -> its name (texts)
EDITING = {"Ctrl+C": "keyname_copy", "Ctrl+X": "keyname_cut", "Ctrl+V": "keyname_paste",
           "Ctrl+A": "keyname_select_all", "Ctrl+Z": "keyname_undo", "Ctrl+Y": "keyname_redo",
           "Ctrl+Shift+Z": "keyname_redo", "Alt+F4": "keyname_close_window", "Shift+F10": "keyname_menu"}

MODS = ("Ctrl", "Shift", "Alt")
_STATE = (("Ctrl", 0x4), ("Shift", 0x1), ("Alt", 0x20000))      # Tk's state bits on Windows
_VK = {33: "PgUp", 34: "PgDn", 8: "Backspace", 9: "Tab", 13: "Enter", 27: "Esc", 32: "Space",
       35: "End", 36: "Home", 37: "Left", 38: "Up", 39: "Right", 40: "Down", 45: "Ins", 46: "Del"}
_VK_MODS = {16, 17, 18, 91, 92, 160, 161, 162, 163, 164, 165}      # Shift, Ctrl, Alt, Windows
_TK = {"PgUp": "Prior", "PgDn": "Next"}

_active: dict = {}                  # the chosen ones in force (use)


def use(chosen) -> None:
    """``chosen`` (Prefs.shortcuts) are the keys in force from now on."""
    global _active
    _active = dict(chosen or {})


def current(chosen, action) -> str:
    return (chosen or {}).get(action, ACTIONS[action])


def split(combo: str):
    """"Ctrl+Shift+K" -> (["Ctrl", "Shift"], "K")."""
    parts = combo.split("+")
    return parts[:-1], parts[-1]


def usable_key(key: str) -> bool:
    return ((len(key) == 1 and (key.isalpha() or key.isdigit())) or key in ("PgUp", "PgDn")
            or bool(re.fullmatch(r"F([1-9]|1[0-2])", key)))


def normal(combo) -> str | None:
    """``combo`` written the one way (modifiers in order, the key upper case); None when it is not one."""
    if not isinstance(combo, str) or not combo:
        return None
    mods, key = split(combo)
    if any(m not in MODS for m in mods) or len(set(mods)) != len(mods):
        return None
    key = key.upper() if len(key) == 1 else key
    if not usable_key(key) and key not in _VK.values():
        return None
    return "+".join([m for m in MODS if m in mods] + [key])


def combo_of(state: int, keycode: int) -> str | None:
    """The combo of a key pressed (``state``, Windows' ``keycode``); None for a modifier alone."""
    if keycode in _VK_MODS:
        return None
    if 65 <= keycode <= 90 or 48 <= keycode <= 57:
        key = chr(keycode)
    elif 112 <= keycode <= 123:
        key = f"F{keycode - 111}"
    else:
        key = _VK.get(keycode, f"#{keycode}")
    return "+".join([m for m, bit in _STATE if state & bit] + [key])


def held(state: int, keysym: str = "") -> list[str]:
    """The modifiers held (``state``, and the one just pressed: ``keysym``), in order."""
    down = {m for m, bit in _STATE if state & bit}
    for m, names in (("Ctrl", ("Control_L", "Control_R")), ("Shift", ("Shift_L", "Shift_R")),
                     ("Alt", ("Alt_L", "Alt_R"))):
        if keysym in names:
            down.add(m)
    return [m for m in MODS if m in down]


def problem(chosen, action, combo):
    """Why ``combo`` may not be ``action``'s: ("editing", name key) a text editing or Windows key,
    ("key", None) a key not offered, ("modifier", None) no Ctrl or Alt (an F key alone is fine),
    ("taken", other action); None when it may."""
    if combo in EDITING:
        return ("editing", EDITING[combo])
    mods, key = split(combo)
    if not usable_key(key) or (key.isdigit() and "Shift" in mods):
        return ("key", None)
    if not {"Ctrl", "Alt"} & set(mods) and not key.startswith("F"):
        return ("modifier", None)
    for other in ACTIONS:
        if other != action and current(chosen, other) == combo:
            return ("taken", other)
    return None


def clean(value) -> dict:
    """Prefs.shortcuts as it may be: known actions, good combos not their default, none refused or
    the same as another's (the later one dropped)."""
    if not isinstance(value, dict):
        return {}
    cand = {}
    for action in ACTIONS:
        combo = normal(value.get(action))
        if combo is None or combo == ACTIONS[action]:
            continue
        kind = problem({}, action, combo)
        if kind is None or kind[0] == "taken":          # (taken: checked below, all of them in place)
            cand[action] = combo
    while True:
        seen, bad = {}, None
        for action in ACTIONS:
            combo = current(cand, action)
            if combo in seen:
                bad = action if action in cand else seen[combo]
                break
            seen[combo] = action
        if bad is None:
            return cand
        cand.pop(bad)


def tokens(combos: list[str]) -> list[str]:
    """Keys to show for ``combos`` (one row's): "Ctrl + B / I / U / T" when they share their
    modifiers, else each written in full, "/" between."""
    split_up = [split(c) for c in combos]
    mods = split_up[0][0]
    out: list[str] = []
    if all(m == mods for m, _k in split_up):
        for m in mods:
            out += [m, "+"]
        for i, (_m, k) in enumerate(split_up):
            out += (["/"] if i else []) + [k]
        return out
    for i, (m, k) in enumerate(split_up):
        out += (["/"] if i else [])
        for part in m:
            out += [part, "+"]
        out.append(k)
    return out


def row_tokens(chosen, row) -> list[str]:
    if row in FIXED:
        return list(FIXED[row][0])
    return tokens([current(chosen, a) for a in ROWS[row]])


def combo_tokens(combo: str) -> list[str]:
    mods, key = split(combo)
    out: list[str] = []
    for m in mods:
        out += [m, "+"]
    return out + [key]


def sequences(combo: str) -> list[str]:
    """The Tk event sequences ``combo`` is bound with: a letter as the key sends it, Caps Lock on or off."""
    mods, key = split(combo)
    pre = "".join({"Ctrl": "Control-", "Shift": "Shift-", "Alt": "Alt-"}[m] for m in mods)
    if len(key) == 1 and key.isalpha():
        lo, up = key.lower(), key.upper()
        if "Shift" in mods:                 # (Caps Lock on: Shift gives the small letter)
            return [f"<{pre}{up}>", f"<{pre}{lo}>"]
        return [f"<{pre}{lo}>", f"<{pre}Lock-{up}>"]
    if len(key) == 1:
        return [f"<{pre}Key-{key}>"]
    return [f"<{pre}{_TK.get(key, key)}>"]


def keyed(text: str) -> str:
    """``text`` (a tooltip, a menu's key) naming the keys in force: a default changed is written as
    the key chosen."""
    changed = {ACTIONS[a]: c for a, c in _active.items() if a in ACTIONS and c != ACTIONS[a]}
    if not changed or not text:
        return text
    pattern = "|".join(re.escape(d) for d in sorted(changed, key=len, reverse=True))
    return re.sub(rf"(?<![\w+])(?:{pattern})(?![\w+])", lambda m: changed[m.group(0)], text)
