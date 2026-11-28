"""Vyrel `sys` module (internally ``sysx`` to avoid shadowing).

Registered under the Vyrel module name ``"sys"``.

* ``sys.argv``            - list of strings: the program path, then every
                            command-line argument after it (Python's layout,
                            so ``sys.argv[1]`` is the first argument).  In the
                            REPL it is ``[""]``.
* ``sys.exit(code)``      - stop the program now.  ``code`` is a whole number
                            (0 = success, the default), or a message string
                            which is printed to stderr and exits with 1.
                            ``try``/``catch`` cannot catch it; ``finally``
                            blocks still run.
* ``sys.env`` / ``sys.has_env`` / ``sys.env_all`` - environment variables.
* ``sys.version()``       - the Python version; ``sys.vyrel_version()`` - the
                            Vyrel version.
* ``sys.platform()``      - e.g. ``"linux"``.

``exit`` is implemented by raising Python's ``SystemExit``: it derives from
``BaseException`` so neither the interpreter's builtin-error conversion nor
Vyrel's ``catch`` can swallow it, and the CLI/REPL turn it into the process
exit code.  The module never imports the interpreter (Rule 4).
"""

from __future__ import annotations

import os
import sys as _sys
from typing import Any, Dict, List, Optional

from .. import __version__ as _VYREL_VERSION
from ._util import StdlibError, _describe, as_str


def attrs(argv: Optional[List[str]] = None) -> Dict[str, Any]:
    def _env(name: Any, default: Any = None) -> Any:
        return os.environ.get(as_str(name, "name"), default)

    def _has_env(name: Any) -> bool:
        return as_str(name, "name") in os.environ

    def _version() -> str:
        return _sys.version.split()[0]

    def _vyrel_version() -> str:
        return _VYREL_VERSION

    def _platform() -> str:
        return _sys.platform

    def _getenv_all() -> Dict[str, str]:
        return dict(os.environ)

    def _exit(code: Any = None) -> None:
        if code is None:
            raise SystemExit(0)
        # bool is an int subclass in Python; `sys.exit(true)` is almost
        # certainly a mistake, so it gets a clear message instead of "1".
        if isinstance(code, bool):
            raise StdlibError(
                "exit() needs a whole number or a message, got bool"
            )
        if isinstance(code, int):
            raise SystemExit(code)
        if isinstance(code, str):
            print(code, file=_sys.stderr)
            raise SystemExit(1)
        raise StdlibError(
            f"exit() needs a whole number or a message, got {_describe(code)}"
        )

    return {
        # Share the interpreter's list so the program sees one consistent
        # value however many times it imports sys.
        "argv": argv if argv is not None else [""],
        "exit": _exit,
        "env": _env,
        "has_env": _has_env,
        "version": _version,
        "vyrel_version": _vyrel_version,
        "platform": _platform,
        "env_all": _getenv_all,
    }
