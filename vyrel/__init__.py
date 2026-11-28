"""Vyrel language package.

This package contains the reference tree-walking interpreter for the Vyrel
language (file extension ``.vyr``).  The package is organized into strictly
one-way layers to keep the codebase approachable for beginners and to make
each layer independently testable:

    errors  -> tokens -> lexer -> parser -> interpreter -> main/repl

The package version lives here (``__version__``) and nowhere else: the CLI's
``--version`` flag, ``sys.vyrel_version()`` and ``pyproject.toml`` all read it.

Public re-exports
-----------------
``VyrelError``, ``LexError`` and ``format_error`` are surfaced here so user
code and the CLI can import them without digging into submodules.
"""

from __future__ import annotations

from .errors import LexError, VyrelError, format_error

__all__ = ["VyrelError", "LexError", "format_error"]

#: The one place the version number is written.  ``pyproject.toml`` reads it
#: with ``attr = "vyrel.__version__"``, so keep it a plain string literal.
__version__ = "1.0.0"
