"""Tkinter-based graphics backend.

``tkinter`` is imported **lazily**, inside methods, so that:
* importing this module never requires a display,
* the test suite (which uses a headless stub backend) never loads tkinter,
* programs that don't draw never need Tk installed.

The backend owns a single Tk root and canvas.  ``present()`` runs a Tk
``update()`` so drawing shows immediately; ``poll()`` does a non-blocking
``update()``; ``delay(ms)`` pumps events for that many milliseconds.

Closing the window with its close button really closes it: afterwards
``closed()`` is True and any further drawing calls are silently ignored (the
window is *not* reopened behind the user's back).
"""

from __future__ import annotations

from typing import Any, Sequence


class TkBackend:
    """Tk implementation of the graphics backend interface."""

    def __init__(self) -> None:
        self._root: Any = None
        self._canvas: Any = None
        self._width = 0
        self._height = 0
        self._closed = True
        self._was_opened = False
        self._images: list = []  # keep PhotoImages alive until the next clear

    # ------------------------------------------------------------------ #
    # Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def open(self, title: str, width: int, height: int) -> None:
        import tkinter  # lazy: not imported unless a window is opened

        if self._root is not None:
            # Already open; just raise it and continue.
            self._root.deiconify()
            self._root.lift()
            return
        if self._was_opened:
            return  # the user closed the window; don't reopen it

        self._root = tkinter.Tk()
        self._root.title(title)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._canvas = tkinter.Canvas(
            self._root, width=width, height=height, highlightthickness=0,
        )
        self._canvas.pack()
        self._width = int(width)
        self._height = int(height)
        self._closed = False
        self._was_opened = True

        self._root.update_idletasks()
        self._root.update()

    def close(self) -> None:
        self._closed = True
        if self._root is not None:
            try:
                self._root.destroy()
            except Exception:
                pass
            self._root = None
            self._canvas = None

    def _on_close(self) -> None:
        self.close()

    # ------------------------------------------------------------------ #
    # Properties                                                         #
    # ------------------------------------------------------------------ #

    def width(self) -> int:
        return self._width

    def height(self) -> int:
        return self._height

    def closed(self) -> bool:
        return self._closed

    # ------------------------------------------------------------------ #
    # Drawing                                                            #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _color(r: int, g: int, b: int) -> str:
        r = max(0, min(255, int(r)))
        g = max(0, min(255, int(g)))
        b = max(0, min(255, int(b)))
        return f"#{r:02x}{g:02x}{b:02x}"

    def _ready(self) -> bool:
        """True if there is a window to draw on (opening a default one if the
        program never called ``gfx.open``); False after the user closed it."""
        if self._root is not None:
            return True
        if self._was_opened:
            return False
        self.open("Vyrel", 640, 480)
        return self._root is not None

    def clear(self, r: int, g: int, b: int) -> None:
        if not self._ready():
            return
        self._canvas.delete("all")
        self._images.clear()
        self._canvas.configure(bg=self._color(r, g, b))

    def pixel(self, x: float, y: float, r: int, g: int, b: int) -> None:
        if not self._ready():
            return
        color = self._color(r, g, b)
        self._canvas.create_rectangle(x, y, x + 1, y + 1,
                                      outline=color, fill=color)

    def line(self, x1: float, y1: float, x2: float, y2: float,
             r: int, g: int, b: int) -> None:
        if not self._ready():
            return
        self._canvas.create_line(x1, y1, x2, y2, fill=self._color(r, g, b))

    def rect(self, x: float, y: float, w: float, h: float,
             r: int, g: int, b: int, *, fill: bool = True) -> None:
        if not self._ready():
            return
        color = self._color(r, g, b)
        self._canvas.create_rectangle(
            x, y, x + w, y + h, outline=color, fill=color if fill else "",
        )

    def circle(self, cx: float, cy: float, radius: float,
               r: int, g: int, b: int, *, fill: bool = True) -> None:
        if not self._ready():
            return
        color = self._color(r, g, b)
        self._canvas.create_oval(
            cx - radius, cy - radius, cx + radius, cy + radius,
            outline=color, fill=color if fill else "",
        )

    def polygon(self, points: Sequence[Sequence[float]],
                r: int, g: int, b: int, *, fill: bool = True) -> None:
        if not self._ready():
            return
        color = self._color(r, g, b)
        flat = [coord for p in points for coord in (p[0], p[1])]
        self._canvas.create_polygon(
            flat, outline=color, fill=color if fill else "",
        )

    def text(self, x: float, y: float, text: str, r: int, g: int, b: int) -> None:
        if not self._ready():
            return
        self._canvas.create_text(x, y, text=text, fill=self._color(r, g, b),
                                 anchor="nw")

    def blit(self, rgb: bytes, width: int, height: int, scale: int = 1) -> None:
        """Draw a ``width`` x ``height`` RGB picture at the top-left corner,
        enlarged ``scale`` times (used by the 3D renderer).

        The pixels are handed to Tk as a binary PPM, which Tk decodes in C.
        """
        if not self._ready():
            return
        import tkinter  # lazy, like everywhere else in this module

        header = f"P6 {int(width)} {int(height)} 255\n".encode("ascii")
        image = tkinter.PhotoImage(data=header + bytes(rgb), format="PPM")
        if scale > 1:
            image = image.zoom(int(scale), int(scale))
        self._images.append(image)
        self._canvas.create_image(0, 0, image=image, anchor="nw")

    # ------------------------------------------------------------------ #
    # Event loop                                                         #
    # ------------------------------------------------------------------ #

    def _pump(self) -> None:
        if self._root is None:
            return
        try:
            self._root.update_idletasks()
            self._root.update()
        except Exception:
            # The window was destroyed while we were updating.
            self.close()

    def present(self) -> None:
        if self._ready():
            self._pump()

    def poll(self) -> None:
        if self._ready():
            self._pump()

    def delay(self, ms: int) -> None:
        if not self._ready():
            return
        # Pump events in small slices so the window stays responsive.
        remaining = max(0, int(ms))
        slice_ms = 16
        while remaining > 0 and self._root is not None:
            self._pump()
            if self._root is None:
                break
            self._root.after(min(slice_ms, remaining))
            remaining -= slice_ms
