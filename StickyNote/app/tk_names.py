"""Tcl command names never given twice (v1.2.15).

tkinter names the Tcl command behind a Python callback by the id of a wrapper freed with it plus the
function's name, so the next callback often gets the very same name ("<number><lambda>", measured:
2000 lambdas, one name). A widget's pending ``after`` timer outlives the widget (its command is
deleted with it, the timer stays queued): when it fired, a later, unrelated callback holding that
name ran in its place, with no arguments (the suite's stray "IconButton.<lambda>() missing 'e'"
TypeError; one taking no arguments would have run unseen). A counter in every name: a dead timer now
finds no command, and Tk only notes "invalid command name"."""
import itertools
import tkinter

_serial = itertools.count(1)


def _misc_register(self, func, subst=None, needcleanup=1):
    """tkinter.Misc._register, its name made unique."""
    f = tkinter.CallWrapper(func, subst, self).__call__
    name = f"{id(f)}_{next(_serial)}"
    try:
        func = func.__func__
    except AttributeError:
        pass
    try:
        name += func.__name__
    except AttributeError:
        pass
    self.tk.createcommand(name, f)
    if needcleanup:
        if self._tclCommands is None:
            self._tclCommands = []
        self._tclCommands.append(name)
    return name


def _variable_register(self, callback):
    """tkinter.Variable._register (its traces), its name made unique."""
    f = tkinter.CallWrapper(callback, None, self._root).__call__
    cbname = f"{id(f)}_{next(_serial)}"
    try:
        callback = callback.__func__
    except AttributeError:
        pass
    try:
        cbname += callback.__name__
    except AttributeError:
        pass
    self._tk.createcommand(cbname, f)
    if self._tclCommands is None:
        self._tclCommands = []
    self._tclCommands.append(cbname)
    return cbname


def install():
    """Before any Tk is made (app.py, at import)."""
    tkinter.Misc._register = _misc_register
    tkinter.Misc.register = _misc_register
    tkinter.Variable._register = _variable_register
