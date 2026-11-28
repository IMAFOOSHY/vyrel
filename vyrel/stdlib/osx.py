"""Vyrel `os` module (internally ``osx`` to avoid shadowing).

Registered under the Vyrel module name ``"os"``.  Paths and folders - the
parts of "the operating system" a beginner needs - and nothing else:

* where am I:      ``cwd()``, ``chdir(path)``, ``home()``
* build/split paths: ``join(a, b, ...)``, ``basename(p)``, ``dirname(p)``,
                   ``stem(p)``, ``ext(p)``, ``abspath(p)``, ``sep``
* ask about paths: ``is_file(p)``, ``is_dir(p)``  (``files.exists`` already
                   covers "does it exist")
* change things:   ``rename(a, b)``, ``copy(a, b)``, ``remove_dir(p)``
                   (empty folders only; ``files.remove`` deletes a file)
* look around:     ``walk(p)`` (every file below ``p``, sorted), ``cpu_count()``

Deliberately absent: running programs or shell commands (``system``,
``popen``, ``exec``) - Rule 3 says no shells - and recursive delete.  Paths
are handled with ``pathlib``/``os.path`` only, so behaviour is the same on
Arch and ChromeOS.  Like ``files`` there is no sandbox: Vyrel runs with the
user's own permissions.

``dirname("a.txt")`` is ``"."`` (the pathlib convention) rather than ``""``.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path, PurePath
from typing import Any, Dict, List

from ._util import StdlibError, as_str


def _cwd() -> str:
    try:
        return os.getcwd()
    except OSError as e:
        raise StdlibError(f"cannot find the current folder: {e}")


def _chdir(path: Any) -> None:
    p = as_str(path, "path")
    try:
        os.chdir(p)
    except FileNotFoundError:
        raise StdlibError(f"folder not found: {p}")
    except NotADirectoryError:
        raise StdlibError(f"not a folder: {p}")
    except OSError as e:
        raise StdlibError(f"cannot go to {p}: {e}")


def _home() -> str:
    return str(Path.home())


def _join(*parts: Any) -> str:
    if not parts:
        raise StdlibError("join() needs at least one path piece")
    return os.path.join(*(as_str(x, "path piece") for x in parts))


def _basename(path: Any) -> str:
    return PurePath(as_str(path, "path")).name


def _dirname(path: Any) -> str:
    return str(PurePath(as_str(path, "path")).parent)


def _stem(path: Any) -> str:
    return PurePath(as_str(path, "path")).stem


def _ext(path: Any) -> str:
    return PurePath(as_str(path, "path")).suffix


def _abspath(path: Any) -> str:
    return os.path.abspath(as_str(path, "path"))


def _is_file(path: Any) -> bool:
    return Path(as_str(path, "path")).is_file()


def _is_dir(path: Any) -> bool:
    return Path(as_str(path, "path")).is_dir()


def _rename(src: Any, dst: Any) -> None:
    a, b = as_str(src, "from path"), as_str(dst, "to path")
    try:
        os.rename(a, b)
    except FileNotFoundError:
        raise StdlibError(f"not found: {a}")
    except OSError as e:
        raise StdlibError(f"cannot rename {a} to {b}: {e}")


def _copy(src: Any, dst: Any) -> None:
    a, b = as_str(src, "from path"), as_str(dst, "to path")
    if not Path(a).is_file():
        raise StdlibError(f"file not found: {a} (copy() copies single files)")
    try:
        shutil.copyfile(a, b)
    except OSError as e:
        raise StdlibError(f"cannot copy {a} to {b}: {e}")


def _remove_dir(path: Any) -> None:
    p = as_str(path, "path")
    try:
        os.rmdir(p)
    except FileNotFoundError:
        raise StdlibError(f"folder not found: {p}")
    except OSError as e:
        raise StdlibError(
            f"cannot remove folder {p} (it must be empty): {e}"
        )


def _walk(path: Any = ".") -> List[str]:
    root = as_str(path, "path")
    if not Path(root).is_dir():
        raise StdlibError(f"not a folder: {root}")
    found: List[str] = []
    for here, dirs, names in os.walk(root):
        dirs.sort()  # in-place: makes the walk order deterministic
        for name in sorted(names):
            found.append(os.path.join(here, name))
    return found


def _cpu_count() -> int:
    return os.cpu_count() or 1


def attrs() -> Dict[str, Any]:
    return {
        "cwd": _cwd,
        "chdir": _chdir,
        "home": _home,
        "join": _join,
        "basename": _basename,
        "dirname": _dirname,
        "stem": _stem,
        "ext": _ext,
        "abspath": _abspath,
        "sep": os.sep,
        "is_file": _is_file,
        "is_dir": _is_dir,
        "rename": _rename,
        "copy": _copy,
        "remove_dir": _remove_dir,
        "walk": _walk,
        "cpu_count": _cpu_count,
    }
