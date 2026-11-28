"""Graphics backend registry.

Two backends exist: ``tk_backend`` (a live window) and ``svg_backend`` (headless,
records frames and writes SVG).  The backend is chosen lazily so that
importing :mod:`vyrel.gfx` never requires tkinter (and never requires a
display).  The CLI's ``--headless`` flag installs the SVG backend with
:func:`use_svg_backend`.
"""

from __future__ import annotations

from typing import Optional


_backend = None


def get_backend():
    """Return (and lazily construct) the current graphics backend."""
    global _backend
    if _backend is None:
        from .tk_backend import TkBackend
        _backend = TkBackend()
    return _backend


def reset_backend() -> None:
    """Close and clear the current backend (used by tests)."""
    global _backend
    if _backend is not None:
        try:
            _backend.close()
        except Exception:
            pass
        _backend = None


def set_backend(backend) -> None:
    """Install a custom backend (used by tests to avoid a display)."""
    global _backend
    if _backend is not None:
        try:
            _backend.close()
        except Exception:
            pass
    _backend = backend


def use_svg_backend(max_frames: int = 60, svg_path: str = "out.svg"):
    """Install (and return) the headless SVG backend."""
    from .svg_backend import SvgBackend

    backend = SvgBackend(max_frames=max_frames, svg_path=svg_path)
    set_backend(backend)
    return backend
