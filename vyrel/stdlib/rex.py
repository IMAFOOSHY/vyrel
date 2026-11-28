"""Vyrel `re` module (internally ``rex`` to avoid shadowing) - small regexes.

Registered under the Vyrel module name ``"re"``.  Patterns use Python's
regular-expression syntax.  Following the rest of Vyrel's text functions
(``strings.replace(text, old, new)``), the **text comes first, then the
pattern** - the opposite of Python's own ``re``.

* ``re.test(text, pattern, flags="")``            -> bool
* ``re.find(text, pattern, flags="")``            -> first match as a string,
                                                    or nil
* ``re.find_all(text, pattern, flags="")``        -> list of every match
                                                    (whole matches, never
                                                    the groups)
* ``re.search(text, pattern, flags="")``          -> nil, or a dict with
                                                    ``text``, ``start``,
                                                    ``end``, ``groups`` (list;
                                                    nil for a group that did
                                                    not take part) and
                                                    ``named`` (dict)
* ``re.replace(text, pattern, repl, flags="")``   -> text with every match
                                                    replaced; ``repl`` may use
                                                    ``\\1`` for group 1
* ``re.split(text, pattern, flags="")``           -> list of pieces
* ``re.escape(text)``                             -> text made safe to embed
                                                    in a pattern

Vyrel strings treat ``{...}`` as interpolation, so write a regex quantifier
``{3}`` as ``\\{3\\}`` inside the Vyrel string (``"[0-9]\\{3\\}"``), or just
repeat the class.

``flags`` is a string of letters: ``i`` ignore case, ``m`` ^/$ match at every
line, ``s`` dot matches newline, ``x`` verbose.  A bad pattern is a catchable
error that says what is wrong.  Like any backtracking engine, a pathological
pattern on long text can be slow; there is no timeout.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ._util import StdlibError, as_str

_FLAG_BITS = {
    "i": re.IGNORECASE,
    "m": re.MULTILINE,
    "s": re.DOTALL,
    "x": re.VERBOSE,
}


def _compile(pattern: Any, flags: Any) -> "re.Pattern[str]":
    pat = as_str(pattern, "pattern")
    bits = 0
    for letter in as_str(flags, "flags"):
        if letter not in _FLAG_BITS:
            raise StdlibError(
                f"unknown flag '{letter}' (use i, m, s or x)"
            )
        bits |= _FLAG_BITS[letter]
    try:
        return re.compile(pat, bits)
    except re.error as e:
        where = f" at position {e.pos}" if e.pos is not None else ""
        raise StdlibError(f"bad pattern {pat!r}: {e.msg}{where}")


def _test(text: Any, pattern: Any, flags: Any = "") -> bool:
    return _compile(pattern, flags).search(as_str(text, "text")) is not None


def _find(text: Any, pattern: Any, flags: Any = "") -> Optional[str]:
    m = _compile(pattern, flags).search(as_str(text, "text"))
    return m.group(0) if m else None


def _find_all(text: Any, pattern: Any, flags: Any = "") -> List[str]:
    rx = _compile(pattern, flags)
    # finditer + group(0): findall would return the groups instead.
    return [m.group(0) for m in rx.finditer(as_str(text, "text"))]


def _search(text: Any, pattern: Any, flags: Any = "") -> Optional[Dict[str, Any]]:
    m = _compile(pattern, flags).search(as_str(text, "text"))
    if m is None:
        return None
    return {
        "text": m.group(0),
        "start": m.start(),
        "end": m.end(),
        "groups": list(m.groups()),
        "named": dict(m.groupdict()),
    }


def _replace(text: Any, pattern: Any, repl: Any, flags: Any = "") -> str:
    rx = _compile(pattern, flags)
    try:
        return rx.sub(as_str(repl, "replacement"), as_str(text, "text"))
    except (re.error, IndexError) as e:
        raise StdlibError(f"bad replacement text: {e}")


def _split(text: Any, pattern: Any, flags: Any = "") -> List[str]:
    return _compile(pattern, flags).split(as_str(text, "text"))


def _escape(text: Any) -> str:
    return re.escape(as_str(text, "text"))


def attrs() -> Dict[str, Any]:
    return {
        "test": _test,
        "find": _find,
        "find_all": _find_all,
        "search": _search,
        "replace": _replace,
        "split": _split,
        "escape": _escape,
    }
