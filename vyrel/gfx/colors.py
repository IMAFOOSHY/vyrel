"""Color helpers shared by every graphics backend and the `gfx` module.

A *color* in Vyrel code can be written four ways::

    gfx.line(0, 0, 9, 9, 255, 128, 0)      # three numbers 0..255
    gfx.line(0, 0, 9, 9, "orange")         # a color name
    gfx.line(0, 0, 9, 9, "#ff8000")        # a hex code (#rgb or #rrggbb)
    gfx.line(0, 0, 9, 9, [255, 128, 0])    # a list of three numbers

Internally every color is an ``(r, g, b)`` tuple of ints in 0..255.  This
module has no dependencies besides the standard library, and never imports
tkinter.
"""

from __future__ import annotations

import colorsys
import math
from typing import Any, Dict, Sequence, Tuple

Color = Tuple[int, int, int]


class ColorError(ValueError):
    """Raised for a color that can't be understood (message is user-facing)."""


#: Named colors (the common CSS names, so they behave as people expect).
NAMED_COLORS: Dict[str, Color] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "lime": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 165, 0),
    "purple": (128, 0, 128),
    "pink": (255, 192, 203),
    "brown": (165, 42, 42),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "silver": (192, 192, 192),
    "gold": (255, 215, 0),
    "navy": (0, 0, 128),
    "teal": (0, 128, 128),
    "maroon": (128, 0, 0),
    "olive": (128, 128, 0),
    "skyblue": (135, 206, 235),
    "coral": (255, 127, 80),
    "violet": (238, 130, 238),
}


def clamp_byte(value: Any) -> int:
    """Round ``value`` to an int and clamp it into 0..255."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ColorError(
            "color numbers must be numbers from 0 to 255, "
            f"got {type(value).__name__}"
        )
    f = float(value)
    if math.isnan(f):
        raise ColorError("color numbers cannot be nan")
    return max(0, min(255, int(round(f))))


def _parse_hex(text: str) -> Color:
    digits = text[1:]
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    if len(digits) != 6:
        raise ColorError(
            f'bad hex color "{text}" (use #rgb or #rrggbb, like "#ff8800")'
        )
    try:
        return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))
    except ValueError:
        raise ColorError(
            f'bad hex color "{text}" (use #rgb or #rrggbb, like "#ff8800")'
        ) from None


def parse_color(value: Any) -> Color:
    """Turn a name, hex string, or 3-item sequence into an ``(r, g, b)`` tuple."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text.startswith("#"):
            return _parse_hex(text)
        if text in NAMED_COLORS:
            return NAMED_COLORS[text]
        raise ColorError(
            f'unknown color "{value}" (try a name like "red", a hex code '
            'like "#ff8800", or a list like [255, 136, 0])'
        )
    if isinstance(value, (list, tuple)):
        if len(value) != 3:
            raise ColorError(
                f"a color list needs exactly 3 numbers [r, g, b], got {len(value)}"
            )
        return (clamp_byte(value[0]), clamp_byte(value[1]), clamp_byte(value[2]))
    raise ColorError(
        'a color must be a name like "red", a hex code like "#ff8800", '
        "or a list [r, g, b]"
    )


def color_from_args(args: Sequence[Any], default: Color | None = None) -> Color:
    """Interpret the trailing color arguments of a drawing call.

    ``args`` may be empty (use ``default``), a single color value, or three
    numbers r, g, b.
    """
    if len(args) == 0:
        if default is not None:
            return default
        raise ColorError(
            'a color is needed: give r, g, b, a name like "red", or a hex code'
        )
    if len(args) == 1:
        return parse_color(args[0])
    if len(args) == 3:
        return (clamp_byte(args[0]), clamp_byte(args[1]), clamp_byte(args[2]))
    raise ColorError(
        "give a color as three numbers r, g, b, or as one name, hex code, "
        f"or [r, g, b] list (got {len(args)} values)"
    )


def to_hex(color: Color) -> str:
    """``(255, 136, 0)`` -> ``"#ff8800"``."""
    r, g, b = color
    return f"#{r:02x}{g:02x}{b:02x}"


def hsv_to_rgb(h: float, s: float = 1.0, v: float = 1.0) -> Color:
    """Hue in degrees (wraps around 360), saturation and value in 0..1."""
    s = max(0.0, min(1.0, float(s)))
    v = max(0.0, min(1.0, float(v)))
    r, g, b = colorsys.hsv_to_rgb((float(h) / 360.0) % 1.0, s, v)
    return (clamp_byte(r * 255), clamp_byte(g * 255), clamp_byte(b * 255))


def mix(a: Color, b: Color, t: float) -> Color:
    """Blend two colors: ``t = 0`` gives ``a``, ``t = 1`` gives ``b``."""
    t = max(0.0, min(1.0, float(t)))
    return (
        clamp_byte(a[0] + (b[0] - a[0]) * t),
        clamp_byte(a[1] + (b[1] - a[1]) * t),
        clamp_byte(a[2] + (b[2] - a[2]) * t),
    )


def scale_brightness(color: Color, factor: float) -> Color:
    """Multiply a color's brightness (``0.5`` darker, ``1.5`` brighter)."""
    f = max(0.0, float(factor))
    return (
        clamp_byte(color[0] * f),
        clamp_byte(color[1] * f),
        clamp_byte(color[2] * f),
    )
