"""Vyrel `datetime` module (internally ``datetimex`` to avoid shadowing).

Registered under the Vyrel module name ``"datetime"``.

A date-and-time is a plain **dict** with whole-number fields ``year``,
``month`` (1-12), ``day``, ``hour``, ``minute``, ``second`` - so
``when.year`` works, it prints readably and ``==`` compares two of them.
Times have no time zone ("wall-clock" values).  Functions that take one also
accept a dict with only ``year``/``month``/``day`` (the time is then 00:00:00).

Make and read:   ``now()``, ``utc_now()``, ``make(y, m, d, h=0, mi=0, s=0)``,
                 ``parse(text, fmt=nil)``, ``format(dt, fmt=...)``
Timestamps:      ``from_timestamp(ts, utc=false)``, ``to_timestamp(dt, utc=false)``
                 (seconds since 1970-01-01; local time unless ``utc`` is true)
Do arithmetic:   ``add_seconds/add_minutes/add_hours/add_days(dt, n)``
                 (``n`` may be negative), ``diff_seconds(a, b)`` = a - b,
                 ``diff_days(a, b)`` (a float), ``compare(a, b)`` -> -1/0/1
Calendar:        ``weekday(dt)`` (0 = Monday), ``weekday_name(dt)``,
                 ``day_of_year(dt)``, ``is_leap_year(y)``, ``days_in_month(y, m)``

``parse`` with no format accepts ``YYYY-MM-DD`` plus an optional
``[ T]HH:MM[:SS]``.  With a ``fmt`` it uses ``strptime`` codes (``%d/%m/%Y``).
Fractions of a second are dropped; years run 1..9999.  There is no month
arithmetic (months differ in length - use ``add_days``).  ``format`` uses
``strftime`` codes, so exotic codes may vary by platform.
"""

from __future__ import annotations

import calendar
import datetime as _dt
from typing import Any, Dict

from ._util import StdlibError, as_dict, as_int, as_number, as_str

_FIELDS = ("year", "month", "day", "hour", "minute", "second")
_DEFAULT_FORMAT = "%Y-%m-%d %H:%M:%S"
_ISO_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
)
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
             "Saturday", "Sunday")


def _from_py(p: "_dt.datetime") -> Dict[str, int]:
    return {name: getattr(p, name) for name in _FIELDS}


def _make_py(year: int, month: int, day: int,
             hour: int = 0, minute: int = 0, second: int = 0) -> "_dt.datetime":
    try:
        return _dt.datetime(year, month, day, hour, minute, second)
    except ValueError as e:
        raise StdlibError(f"that is not a real date and time: {e}")


def _to_py(value: Any, name: str = "date") -> "_dt.datetime":
    d = as_dict(value, name)
    for needed in ("year", "month", "day"):
        if needed not in d:
            raise StdlibError(
                f"{name} needs a '{needed}' (make one with "
                "datetime.make(year, month, day))"
            )
    return _make_py(
        as_int(d["year"], "year"), as_int(d["month"], "month"),
        as_int(d["day"], "day"), as_int(d.get("hour", 0), "hour"),
        as_int(d.get("minute", 0), "minute"),
        as_int(d.get("second", 0), "second"),
    )


def _now() -> Dict[str, int]:
    return _from_py(_dt.datetime.now())


def _utc_now() -> Dict[str, int]:
    # utcnow() is deprecated in 3.12; build it from an aware "now" instead.
    return _from_py(
        _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
    )


def _make(year: Any, month: Any, day: Any, hour: Any = 0, minute: Any = 0,
          second: Any = 0) -> Dict[str, int]:
    return _from_py(_make_py(
        as_int(year, "year"), as_int(month, "month"), as_int(day, "day"),
        as_int(hour, "hour"), as_int(minute, "minute"),
        as_int(second, "second"),
    ))


def _parse(text: Any, fmt: Any = None) -> Dict[str, int]:
    s = as_str(text, "text").strip()
    # Fixed formats (not fromisoformat) so 3.10 and 3.13 accept the same text.
    formats = _ISO_FORMATS if fmt is None else (as_str(fmt, "fmt"),)
    for f in formats:
        try:
            return _from_py(_dt.datetime.strptime(s, f))
        except ValueError:
            continue
    if fmt is None:
        raise StdlibError(
            f"cannot read '{s}' as a date - use YYYY-MM-DD, optionally "
            "followed by HH:MM or HH:MM:SS (or pass a format)"
        )
    raise StdlibError(f"'{s}' does not match the format '{fmt}'")


def _format(value: Any, fmt: Any = _DEFAULT_FORMAT) -> str:
    try:
        return _to_py(value).strftime(as_str(fmt, "fmt"))
    except ValueError as e:
        raise StdlibError(f"cannot format that date: {e}")


def _from_timestamp(ts: Any, utc: Any = False) -> Dict[str, int]:
    seconds = as_number(ts, "timestamp")
    try:
        if utc:
            p = _dt.datetime.fromtimestamp(seconds, _dt.timezone.utc)
            return _from_py(p.replace(tzinfo=None))
        return _from_py(_dt.datetime.fromtimestamp(seconds))
    except (OverflowError, OSError, ValueError) as e:
        raise StdlibError(f"that timestamp is out of range: {e}")


def _to_timestamp(value: Any, utc: Any = False) -> float:
    p = _to_py(value)
    try:
        if utc:
            return p.replace(tzinfo=_dt.timezone.utc).timestamp()
        return p.timestamp()  # a naive value is read as local time
    except (OverflowError, OSError, ValueError) as e:
        raise StdlibError(f"cannot turn that date into a timestamp: {e}")


def _shift(value: Any, **delta: float) -> Dict[str, int]:
    try:
        return _from_py(_to_py(value) + _dt.timedelta(**delta))
    except OverflowError:
        raise StdlibError("that date is out of range (years 1 to 9999)")


def _add_seconds(value: Any, n: Any) -> Dict[str, int]:
    return _shift(value, seconds=as_number(n, "seconds"))


def _add_minutes(value: Any, n: Any) -> Dict[str, int]:
    return _shift(value, minutes=as_number(n, "minutes"))


def _add_hours(value: Any, n: Any) -> Dict[str, int]:
    return _shift(value, hours=as_number(n, "hours"))


def _add_days(value: Any, n: Any) -> Dict[str, int]:
    return _shift(value, days=as_number(n, "days"))


def _diff_seconds(a: Any, b: Any) -> float:
    return (_to_py(a, "first date") - _to_py(b, "second date")).total_seconds()


def _diff_days(a: Any, b: Any) -> float:
    return _diff_seconds(a, b) / 86400


def _compare(a: Any, b: Any) -> int:
    x, y = _to_py(a, "first date"), _to_py(b, "second date")
    return (x > y) - (x < y)


def _weekday(value: Any) -> int:
    return _to_py(value).weekday()


def _weekday_name(value: Any) -> str:
    return _WEEKDAYS[_to_py(value).weekday()]


def _day_of_year(value: Any) -> int:
    return _to_py(value).timetuple().tm_yday


def _is_leap_year(year: Any) -> bool:
    return calendar.isleap(as_int(year, "year"))


def _days_in_month(year: Any, month: Any) -> int:
    y, m = as_int(year, "year"), as_int(month, "month")
    if not 1 <= m <= 12:
        raise StdlibError(f"month must be 1 to 12, got {m}")
    if not 1 <= y <= 9999:
        raise StdlibError(f"year must be 1 to 9999, got {y}")
    return calendar.monthrange(y, m)[1]


def attrs() -> Dict[str, Any]:
    return {
        "now": _now,
        "utc_now": _utc_now,
        "make": _make,
        "parse": _parse,
        "format": _format,
        "from_timestamp": _from_timestamp,
        "to_timestamp": _to_timestamp,
        "add_seconds": _add_seconds,
        "add_minutes": _add_minutes,
        "add_hours": _add_hours,
        "add_days": _add_days,
        "diff_seconds": _diff_seconds,
        "diff_days": _diff_days,
        "compare": _compare,
        "weekday": _weekday,
        "weekday_name": _weekday_name,
        "day_of_year": _day_of_year,
        "is_leap_year": _is_leap_year,
        "days_in_month": _days_in_month,
    }
