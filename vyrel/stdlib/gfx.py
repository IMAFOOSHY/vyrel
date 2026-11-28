"""Public ``gfx`` module for Vyrel.

A thin, beginner-friendly facade over the graphics backend in
:mod:`vyrel.gfx` (a Tk window live, or an SVG recorder with ``--headless``)::

    import gfx
    gfx.open("hello", 640, 480)
    while not gfx.closed() do
      gfx.clear("navy")
      gfx.line(0, 0, 639, 479, "white")
      gfx.circle(320, 240, 50, 255, 128, 0)
      gfx.present()
      gfx.delay(16)
    end

Coordinates are 0-based pixels: the origin ``(0, 0)`` is the top-left pixel,
x grows to the right and y grows downward, so a 640x480 window spans
x = 0..639 and y = 0..479.  Fractions are allowed (``gfx.circle(10.5, ...)``).

Colors can be given as three numbers (``255, 128, 0``), a name (``"orange"``),
a hex code (``"#ff8000"``) or a list (``[255, 128, 0]``).  Drawing functions
take the color as their last argument(s).
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from ..gfx import colors as _colors

Color = Tuple[int, int, int]


def attrs() -> Dict[str, Any]:
    """Return the mapping the interpreter installs into a `gfx` module."""
    from ..gfx import get_backend
    from ._util import StdlibError, as_number

    # -- argument helpers ------------------------------------------------ #

    def _num(value: Any, name: str) -> Any:
        """A coordinate/size: int when whole, float otherwise."""
        v = as_number(value, name)
        if v != v or v in (float("inf"), float("-inf")):
            raise StdlibError(f"{name} must be a finite number")
        return int(v) if v.is_integer() else v

    def _color(args: Sequence[Any], default: Color | None = None) -> Color:
        try:
            return _colors.color_from_args(args, default)
        except _colors.ColorError as exc:
            raise StdlibError(str(exc)) from None

    def _points(points: Any) -> List[Tuple[Any, Any]]:
        if not isinstance(points, list) or len(points) < 3:
            raise StdlibError(
                "polygon needs a list of at least 3 points, like "
                "[[0, 0], [50, 0], [25, 40]]"
            )
        out = []
        for i, p in enumerate(points):
            if not isinstance(p, (list, tuple)) or len(p) != 2:
                raise StdlibError(
                    f"polygon point {i} must be a list [x, y], got {p!r}"
                )
            out.append((_num(p[0], "x"), _num(p[1], "y")))
        return out

    # -- window ---------------------------------------------------------- #

    def _open(title: str = "Vyrel", width: int = 640, height: int = 480) -> None:
        w, h = _num(width, "width"), _num(height, "height")
        if w < 1 or h < 1:
            raise StdlibError("window width and height must be at least 1")
        try:
            get_backend().open(str(title), int(w), int(h))
        except ImportError:
            raise StdlibError(
                "graphics need Tk, which is not installed on this computer.\n"
                "  Arch / EndeavourOS / CachyOS:  sudo pacman -S tk\n"
                "  ChromeOS (Linux) / Debian / Ubuntu:  sudo apt install python3-tk\n"
                "  Then check it with:  python3 -m tkinter\n"
                "  (To run without a window, use:  python3 -m vyrel --headless FILE)"
            ) from None
        except Exception as exc:
            # tkinter.TclError (e.g. "no display name") without importing tkinter.
            if type(exc).__name__ == "TclError":
                raise StdlibError(
                    "could not open a window (is a graphical display "
                    f"available?): {exc}\n"
                    "  (To run without a window, use:  python3 -m vyrel --headless FILE)"
                ) from None
            raise

    # -- drawing --------------------------------------------------------- #

    def _clear(*color: Any) -> None:
        r, g, b = _color(color, (0, 0, 0))
        get_backend().clear(r, g, b)

    def _pixel(x: Any, y: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().pixel(_num(x, "x"), _num(y, "y"), r, g, b)

    def _line(x1: Any, y1: Any, x2: Any, y2: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().line(_num(x1, "x1"), _num(y1, "y1"),
                           _num(x2, "x2"), _num(y2, "y2"), r, g, b)

    def _rect(x: Any, y: Any, w: Any, h: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().rect(_num(x, "x"), _num(y, "y"),
                           _num(w, "width"), _num(h, "height"), r, g, b,
                           fill=True)

    def _rect_outline(x: Any, y: Any, w: Any, h: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().rect(_num(x, "x"), _num(y, "y"),
                           _num(w, "width"), _num(h, "height"), r, g, b,
                           fill=False)

    def _circle(cx: Any, cy: Any, radius: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().circle(_num(cx, "x"), _num(cy, "y"),
                             _num(radius, "radius"), r, g, b, fill=True)

    def _circle_outline(cx: Any, cy: Any, radius: Any, *color: Any) -> None:
        r, g, b = _color(color)
        get_backend().circle(_num(cx, "x"), _num(cy, "y"),
                             _num(radius, "radius"), r, g, b, fill=False)

    def _polygon(points: Any, *color: Any) -> None:
        pts = _points(points)
        r, g, b = _color(color)
        get_backend().polygon(pts, r, g, b, fill=True)

    def _polygon_outline(points: Any, *color: Any) -> None:
        pts = _points(points)
        r, g, b = _color(color)
        get_backend().polygon(pts, r, g, b, fill=False)

    def _text(x: Any, y: Any, text: Any, *color: Any) -> None:
        r, g, b = _color(color, (255, 255, 255))
        get_backend().text(_num(x, "x"), _num(y, "y"), str(text), r, g, b)

    # -- frame / events -------------------------------------------------- #

    def _present() -> None:
        get_backend().present()

    def _poll() -> None:
        get_backend().poll()

    def _closed() -> bool:
        return get_backend().closed()

    def _delay(ms: Any = 16) -> None:
        get_backend().delay(int(_num(ms, "ms")))

    def _width() -> int:
        return get_backend().width()

    def _height() -> int:
        return get_backend().height()

    # -- color helpers (return [r, g, b] lists) --------------------------- #

    def _color_fn(*value: Any) -> List[int]:
        return list(_color(value))

    def _rgb(r: Any, g: Any, b: Any) -> List[int]:
        return list(_color((r, g, b)))

    def _hsv(h: Any, s: Any = 1, v: Any = 1) -> List[int]:
        return list(_colors.hsv_to_rgb(as_number(h, "hue"),
                                       as_number(s, "saturation"),
                                       as_number(v, "value")))

    def _mix(a: Any, b: Any, t: Any) -> List[int]:
        return list(_colors.mix(_color((a,)), _color((b,)), as_number(t, "t")))

    def _brighten(c: Any, factor: Any) -> List[int]:
        return list(_colors.scale_brightness(_color((c,)), as_number(factor, "factor")))

    def _hex(c: Any) -> str:
        return _colors.to_hex(_color((c,)))

    def _color_names() -> List[str]:
        return sorted(_colors.NAMED_COLORS)

    return {
        "open": _open,
        "clear": _clear,
        "pixel": _pixel,
        "line": _line,
        "rect": _rect,
        "rect_outline": _rect_outline,
        "circle": _circle,
        "circle_outline": _circle_outline,
        "polygon": _polygon,
        "polygon_outline": _polygon_outline,
        "text": _text,
        "present": _present,
        "poll": _poll,
        "closed": _closed,
        "delay": _delay,
        "width": _width,
        "height": _height,
        "color": _color_fn,
        "rgb": _rgb,
        "hsv": _hsv,
        "mix": _mix,
        "brighten": _brighten,
        "hex": _hex,
        "color_names": _color_names,
    }
