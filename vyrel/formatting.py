"""Format specs for template strings: ``"{price:.2f}"`` (Phase 12).

The text after the ``:`` in ``{value:spec}`` is a *format spec*.  Vyrel uses
the familiar mini-language shared by Python and many other languages::

    [[fill]align][sign][0][width][,][.precision][type]

``align`` is ``<`` (left), ``>`` (right), ``^`` (centre) or ``=`` (numbers
only: padding goes between the sign and the digits); ``sign`` is ``+``, ``-``
or a space; a leading ``0`` pads numbers with zeros; ``,`` adds thousands
separators; ``type`` is one of::

    d        whole number (int only)
    b o x X  binary / octal / hex (int only)
    f F      fixed point,   e E  exponent,   g G  general,   %  percent
    s        text

Examples: ``.2f`` ``>8`` ``<10`` ``^7`` ``08.3f`` ``,d`` ``+.1f`` ``*^9`` ``.1%``.

Booleans are not numbers in Vyrel, so numeric types reject them.  A value
that is not a number is converted to text first (``nil`` -> ``"nil"``), so
``{flag:>6}`` pads ``true``/``false`` like any other text.

This module knows nothing about the interpreter: the interpreter passes in a
``stringify`` callback for non-numbers, and turns :class:`FormatSpecError`
into a normal Vyrel runtime error with a line number.  Python's own
``format()`` does the actual padding/rounding once the spec has been checked.
"""

from __future__ import annotations

import re
from typing import Any, Callable

#: Widest field and highest precision accepted (guards against ``{x:999999999}``).
MAX_WIDTH = 1000

_SPEC_RE = re.compile(
    r"""^
    (?:(?P<fill>[^{}])?(?P<align>[<>^=]))?
    (?P<sign>[+\- ])?
    (?P<zero>0)?
    (?P<width>\d+)?
    (?P<group>,)?
    (?:\.(?P<precision>\d+))?
    (?P<type>[bdoxXeEfFgG%s])?
    $""",
    re.VERBOSE,
)

_INT_TYPES = frozenset("bdoxX")
_FLOAT_TYPES = frozenset("eEfFgG%")


class FormatSpecError(ValueError):
    """The spec is malformed or does not fit the value.  ``str(err)`` is a
    plain-English message (no line number; the interpreter adds that)."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _art(name: str) -> str:
    return f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"


def _kind(value: Any) -> str:
    """Short type name for messages (matches Vyrel's ``type()``)."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    return "value"


def format_value(
    value: Any, spec: str, stringify: Callable[[Any], str],
) -> str:
    """Return ``value`` formatted by ``spec`` (see the module docstring).

    ``stringify`` converts any Vyrel value to its printed text; it is used
    for everything that is not a number.  Raises :class:`FormatSpecError`.
    """
    if spec == "":
        return stringify(value)

    m = _SPEC_RE.match(spec)
    if m is None:
        raise FormatSpecError(
            f"'{spec}' is not a valid format. Examples: .2f  >8  <10  ^7  "
            f"08.3f  ,d  .1%  (to print a literal brace, write \\{{ or \\}})"
        )

    for part in ("width", "precision"):
        digits = m.group(part)
        if digits is not None and int(digits) > MAX_WIDTH:
            raise FormatSpecError(
                f"the {part} in '{spec}' is too big (the limit is {MAX_WIDTH})"
            )

    kind = m.group("type")
    shown = _kind(value)

    if kind is not None and kind in _INT_TYPES:
        if not _is_int(value):
            hint = (" (use int(x) first, or the 'f' type)"
                    if isinstance(value, float) else "")
            raise FormatSpecError(
                f"format '{kind}' needs a whole number (int), "
                f"but got {_art(shown)}{hint}"
            )
    elif kind is not None and kind in _FLOAT_TYPES:
        if not _is_number(value):
            raise FormatSpecError(
                f"format '{kind}' needs a number, but got {_art(shown)}"
            )

    # 's' (or no type) on a non-number: format the printed text.
    if _is_number(value) and kind != "s":
        target: Any = value
        py_spec = spec
    else:
        target = stringify(value)
        py_spec = spec[:-1] if kind == "s" else spec
        if kind == "s" and py_spec == "":
            return target

    try:
        return format(target, py_spec)
    except OverflowError:
        raise FormatSpecError(
            f"that number is too big to format with '{spec}'"
        ) from None
    except ValueError as exc:
        # Python explains e.g. "Sign not allowed in string format
        # specifier"; keep it but say which value it was about.
        raise FormatSpecError(
            f"the format '{spec}' cannot be used on a value of type {shown}: {exc}"
        ) from None
