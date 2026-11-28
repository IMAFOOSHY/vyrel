"""Vyrel `csv` module (internally ``csvx`` to avoid shadowing).

Registered under the Vyrel module name ``"csv"``.  Comma-separated tables:

* ``csv.parse(text, delimiter=",")``       -> list of rows (lists of strings)
* ``csv.parse_dicts(text, delimiter=",")`` -> list of dicts, keyed by the
                                              first row (the header)
* ``csv.read(path, delimiter=",")`` / ``csv.read_dicts(path, delimiter=",")``
                                           - the same, straight from a file
* ``csv.encode(rows, delimiter=",")``      -> text; ``rows`` is a list of
                                              lists, or a list of dicts (the
                                              first dict's keys become the
                                              header row)
* ``csv.write(path, rows, delimiter=",")`` - save it to a file

Everything read from CSV is a *string* (use ``int()``/``float()``); blank
lines are skipped; quotes, embedded commas and embedded newlines follow the
usual CSV rules.  Files are UTF-8; a leading byte-order mark (Excel adds one)
is ignored when reading.  Written cells: ``nil`` is empty, booleans are
``true``/``false``, numbers and strings as usual; lists and dicts are refused.
Lines end with ``\\n``.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any, Dict, List

from ._util import StdlibError, _describe, as_list, as_str


def _delim(delimiter: Any) -> str:
    d = as_str(delimiter, "delimiter")
    if len(d) != 1 or d in ('"', "\n", "\r"):
        raise StdlibError(
            "delimiter must be a single character such as \",\" or \";\""
        )
    return d


def _parse(text: Any, delimiter: Any = ",") -> List[List[str]]:
    d = _delim(delimiter)
    # newline="" keeps line breaks inside quoted cells intact.
    reader = csv.reader(io.StringIO(as_str(text, "text"), newline=""),
                        delimiter=d)
    try:
        return [list(row) for row in reader if row]  # [] == blank line
    except csv.Error as e:
        raise StdlibError(f"cannot read that CSV text: {e}")


def _to_dicts(rows: List[List[str]]) -> List[Dict[str, str]]:
    if not rows:
        return []
    header = rows[0]
    seen = set()
    for name in header:
        if name in seen:
            raise StdlibError(f"the header row has the name '{name}' twice")
        seen.add(name)
    out: List[Dict[str, str]] = []
    for number, row in enumerate(rows[1:], start=2):
        if len(row) > len(header):
            raise StdlibError(
                f"row {number} has {len(row)} values but the header has "
                f"{len(header)}"
            )
        # A short row (e.g. trailing empty cells dropped) is padded with "".
        padded = row + [""] * (len(header) - len(row))
        out.append(dict(zip(header, padded)))
    return out


def _parse_dicts(text: Any, delimiter: Any = ",") -> List[Dict[str, str]]:
    return _to_dicts(_parse(text, delimiter))


def _read_text(path: Any) -> str:
    p = Path(as_str(path, "path"))
    try:
        return p.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise StdlibError(f"file not found: {p}")
    except (OSError, UnicodeDecodeError) as e:
        raise StdlibError(f"cannot read {p}: {e}")


def _read(path: Any, delimiter: Any = ",") -> List[List[str]]:
    return _parse(_read_text(path), delimiter)


def _read_dicts(path: Any, delimiter: Any = ",") -> List[Dict[str, str]]:
    return _parse_dicts(_read_text(path), delimiter)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float, str)):
        return str(value)
    raise StdlibError(
        f"a CSV cell must be text, a number, a bool or nil, got "
        f"{_describe(value)}"
    )


def _encode(rows: Any, delimiter: Any = ",") -> str:
    d = _delim(delimiter)
    items = as_list(rows, "rows")
    table: List[List[str]] = []
    if items and isinstance(items[0], dict):
        header = [str(k) for k in items[0].keys()]
        table.append(header)
        for n, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise StdlibError(
                    f"item {n} is a {_describe(item)}, but the first item is "
                    "a dict - use all dicts or all lists"
                )
            table.append([_cell(item.get(k)) for k in header])
    else:
        for n, item in enumerate(items, start=1):
            if not isinstance(item, list):
                raise StdlibError(
                    f"row {n} must be a list, got {_describe(item)}"
                )
            table.append([_cell(v) for v in item])
    buf = io.StringIO()
    csv.writer(buf, delimiter=d, lineterminator="\n").writerows(table)
    return buf.getvalue()


def _write(path: Any, rows: Any, delimiter: Any = ",") -> None:
    text = _encode(rows, delimiter)
    p = Path(as_str(path, "path"))
    try:
        # newline="" so the "\n" line endings are written exactly as given.
        with p.open("w", encoding="utf-8", newline="") as f:
            f.write(text)
    except OSError as e:
        raise StdlibError(f"cannot write {p}: {e}")


def attrs() -> Dict[str, Any]:
    return {
        "parse": _parse,
        "parse_dicts": _parse_dicts,
        "read": _read,
        "read_dicts": _read_dicts,
        "encode": _encode,
        "write": _write,
    }
