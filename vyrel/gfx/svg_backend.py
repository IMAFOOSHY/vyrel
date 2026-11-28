"""Headless SVG graphics backend.

Records every drawing call and can write the *current frame* as an SVG file.
It needs no display, no tkinter, and nothing outside the standard library, so
graphics programs can run (and be tested) anywhere, e.g. over SSH or in CI::

    python3 -m vyrel --headless --frames 60 --svg-out ball.svg examples/bouncing_ball.vyr

Frame model
-----------
* ``clear()`` sets the background color and forgets everything drawn so far.
* Drawing calls append shapes to the current frame (in drawing order).
* ``present()`` counts a frame.  After ``max_frames`` frames :meth:`closed`
  returns True, so ``while not gfx.closed() do ... end`` loops end by
  themselves.
* :meth:`delay` and :meth:`poll` do nothing (no waiting, no events).

The backend implements exactly the same interface as
:class:`vyrel.gfx.tk_backend.TkBackend`.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import List, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

from .png import encode_png


def _num(value: float) -> str:
    """Compact number formatting: ``12.50 -> "12.5"``, ``3.0 -> "3"``."""
    text = f"{float(value):.2f}"
    text = text.rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _rgb(r: int, g: int, b: int) -> str:
    return f"rgb({int(r)},{int(g)},{int(b)})"


class _LazyImage:
    """An embedded picture whose PNG is only encoded if the SVG is written.

    Rendering a 3D frame calls ``blit`` every frame, but only the last frame
    is ever saved, so encoding is postponed until ``str()`` is called.
    """

    def __init__(self, rgb: bytes, width: int, height: int, scale: int) -> None:
        self._rgb, self._w, self._h, self._scale = rgb, width, height, scale

    def __str__(self) -> str:
        data = base64.b64encode(encode_png(self._rgb, self._w, self._h))
        return (
            f'<image x="0" y="0" width="{self._w * self._scale}" '
            f'height="{self._h * self._scale}" '
            f'image-rendering="pixelated" '
            f'xlink:href="data:image/png;base64,{data.decode("ascii")}"/>'
        )


class SvgBackend:
    """Graphics backend that renders to an SVG document in memory."""

    def __init__(self, max_frames: int = 60, svg_path: str = "out.svg") -> None:
        self.max_frames = max(1, int(max_frames))
        self.svg_path = svg_path
        self._title = "Vyrel"
        self._width = 640
        self._height = 480
        self._opened = False
        self._closed = True
        self._presented = 0
        self._bg: Tuple[int, int, int] = (0, 0, 0)
        self._items: list = []  # str, or _LazyImage for blitted pictures

    # ------------------------------------------------------------------ #
    # Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def open(self, title: str, width: int, height: int) -> None:
        if self._opened:
            return
        self._title = str(title)
        self._width = max(1, int(width))
        self._height = max(1, int(height))
        self._opened = True
        self._closed = False

    def close(self) -> None:
        self._closed = True

    def was_opened(self) -> bool:
        return self._opened

    def frames_presented(self) -> int:
        return self._presented

    def width(self) -> int:
        return self._width if self._opened else 0

    def height(self) -> int:
        return self._height if self._opened else 0

    def closed(self) -> bool:
        return self._closed or self._presented >= self.max_frames

    def _ensure_open(self) -> None:
        if not self._opened:
            self.open("Vyrel", 640, 480)

    # ------------------------------------------------------------------ #
    # Drawing                                                            #
    # ------------------------------------------------------------------ #

    def clear(self, r: int, g: int, b: int) -> None:
        self._ensure_open()
        self._bg = (int(r), int(g), int(b))
        self._items.clear()

    def pixel(self, x: float, y: float, r: int, g: int, b: int) -> None:
        self._ensure_open()
        self._items.append(
            f'<rect x="{_num(x)}" y="{_num(y)}" width="1" height="1" '
            f'fill="{_rgb(r, g, b)}"/>'
        )

    def line(self, x1: float, y1: float, x2: float, y2: float,
             r: int, g: int, b: int) -> None:
        self._ensure_open()
        self._items.append(
            f'<line x1="{_num(x1)}" y1="{_num(y1)}" x2="{_num(x2)}" '
            f'y2="{_num(y2)}" stroke="{_rgb(r, g, b)}" stroke-width="1"/>'
        )

    @staticmethod
    def _paint(r: int, g: int, b: int, fill: bool) -> str:
        color = _rgb(r, g, b)
        if fill:
            return f'fill="{color}"'
        return f'fill="none" stroke="{color}" stroke-width="1"'

    def rect(self, x: float, y: float, w: float, h: float,
             r: int, g: int, b: int, *, fill: bool = True) -> None:
        self._ensure_open()
        self._items.append(
            f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" '
            f'height="{_num(h)}" {self._paint(r, g, b, fill)}/>'
        )

    def circle(self, cx: float, cy: float, radius: float,
               r: int, g: int, b: int, *, fill: bool = True) -> None:
        self._ensure_open()
        self._items.append(
            f'<circle cx="{_num(cx)}" cy="{_num(cy)}" r="{_num(radius)}" '
            f'{self._paint(r, g, b, fill)}/>'
        )

    def polygon(self, points: Sequence[Sequence[float]],
                r: int, g: int, b: int, *, fill: bool = True) -> None:
        self._ensure_open()
        pts = " ".join(f"{_num(p[0])},{_num(p[1])}" for p in points)
        self._items.append(
            f'<polygon points="{pts}" {self._paint(r, g, b, fill)}/>'
        )

    def text(self, x: float, y: float, text: str, r: int, g: int, b: int) -> None:
        self._ensure_open()
        self._items.append(
            f'<text x="{_num(x)}" y="{_num(y)}" fill="{_rgb(r, g, b)}" '
            f'font-family="monospace" font-size="14" '
            f'dominant-baseline="hanging">{escape(str(text))}</text>'
        )

    def blit(self, rgb: bytes, width: int, height: int, scale: int = 1) -> None:
        """Draw a ``width`` x ``height`` RGB picture at the top-left corner,
        enlarged ``scale`` times (used by the 3D renderer)."""
        self._ensure_open()
        self._items.append(_LazyImage(bytes(rgb), int(width), int(height),
                                      max(1, int(scale))))

    # ------------------------------------------------------------------ #
    # Frame / event API (no-ops except for counting frames)               #
    # ------------------------------------------------------------------ #

    def present(self) -> None:
        self._ensure_open()
        self._presented += 1

    def poll(self) -> None:
        pass

    def delay(self, ms: int) -> None:
        pass  # headless runs never wait

    # ------------------------------------------------------------------ #
    # Output                                                             #
    # ------------------------------------------------------------------ #

    def render(self) -> str:
        """Return the current frame as an SVG document (a string)."""
        w, h = self._width, self._height
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" '
            f'height="{h}" viewBox="0 0 {w} {h}">'
        )
        parts = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            head,
            f"<title>{escape(self._title)}</title>",
            f'<rect width="100%" height="100%" fill="{_rgb(*self._bg)}"/>',
        ]
        parts.extend(str(item) for item in self._items)
        parts.append("</svg>")
        return "\n".join(parts) + "\n"

    def save(self, path: str | None = None) -> Path:
        """Write the current frame to ``path`` (default: ``svg_path``)."""
        target = Path(path if path is not None else self.svg_path)
        target.write_text(self.render(), encoding="utf-8")
        return target
