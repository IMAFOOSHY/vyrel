"""World space -> screen space.

Screen coordinates follow the 2D graphics convention: 0-based pixels, origin
at the top-left, x to the right, y **down**.  A world point straight ahead of
the camera lands at the center ``(width / 2, height / 2)``.

Everything is done on flat buffers in bulk: one matrix transform of all
vertices into view space, one list comprehension per screen column, then a
single pass over the edges.  Edges that cross the near plane are clipped
there, so geometry passing through the camera never produces garbage lines.
"""

from __future__ import annotations

import math
from array import array
from typing import TYPE_CHECKING, List, Optional, Tuple

from . import matrix as mx

if TYPE_CHECKING:  # pragma: no cover
    from .camera import Camera

Segment = Tuple[float, float, float, float]


def _check_screen(width: float, height: float) -> None:
    if not (width > 0 and height > 0):
        raise ValueError("screen width and height must be positive")


def project_point(camera: "Camera", p, width: float, height: float
                  ) -> Optional[Tuple[float, float, float]]:
    """Project one world point.  Returns ``(sx, sy, depth)`` or ``None``."""
    _check_screen(width, height)
    vx, vy, vz = mx.transform_point(camera.view_matrix(), p)
    if vz > -camera.near:
        return None
    f = 1.0 / math.tan(camera.fov / 2.0)
    aspect = width / height
    w = -vz
    sx = (f / aspect * vx / w + 1.0) * 0.5 * width
    sy = (1.0 - f * vy / w) * 0.5 * height
    return (sx, sy, w)


def project_points(camera: "Camera", world: "array[float]",
                   width: float, height: float):
    """Project a whole vertex buffer.

    Returns ``(xs, ys, depths, visible)`` as parallel lists; ``visible[i]`` is
    False for points behind the near plane (their coordinates are 0).
    """
    _check_screen(width, height)
    vx, vy, vz = mx.components(camera.view_matrix(), world)
    f = 1.0 / math.tan(camera.fov / 2.0)
    kx = f / (width / height)
    near = camera.near
    half_w, half_h = 0.5 * width, 0.5 * height
    visible = [z <= -near for z in vz]
    xs, ys, ds = [], [], []
    for x, y, z, ok in zip(vx, vy, vz, visible):
        if ok:
            w = -z
            xs.append((kx * x / w + 1.0) * half_w)
            ys.append((1.0 - f * y / w) * half_h)
            ds.append(w)
        else:
            xs.append(0.0)
            ys.append(0.0)
            ds.append(0.0)
    return xs, ys, ds, visible


def project_edges(camera: "Camera", world: "array[float]",
                  edge_pairs: "array[int]", width: float, height: float
                  ) -> List[Segment]:
    """Project line segments (flat index pairs into ``world``), clipping each
    against the near plane.  Segments completely behind the camera or beyond
    the far plane are dropped."""
    _check_screen(width, height)
    vx, vy, vz = mx.components(camera.view_matrix(), world)
    f = 1.0 / math.tan(camera.fov / 2.0)
    kx = f / (width / height)
    near, far = camera.near, camera.far
    half_w, half_h = 0.5 * width, 0.5 * height

    inside = [z <= -near for z in vz]
    px = [0.0] * len(vz)
    py = [0.0] * len(vz)
    for i, ok in enumerate(inside):
        if ok:
            w = -vz[i]
            px[i] = (kx * vx[i] / w + 1.0) * half_w
            py[i] = (1.0 - f * vy[i] / w) * half_h

    out: List[Segment] = []
    for k in range(0, len(edge_pairs), 2):
        a, b = edge_pairs[k], edge_pairs[k + 1]
        ia, ib = inside[a], inside[b]
        if ia and ib:
            if vz[a] < -far and vz[b] < -far:
                continue
            out.append((px[a], py[a], px[b], py[b]))
        elif ia or ib:
            i_in, i_out = (a, b) if ia else (b, a)
            z_in, z_out = vz[i_in], vz[i_out]
            t = (-near - z_in) / (z_out - z_in)
            cx = vx[i_in] + t * (vx[i_out] - vx[i_in])
            cy = vy[i_in] + t * (vy[i_out] - vy[i_in])
            sx = (kx * cx / near + 1.0) * half_w
            sy = (1.0 - f * cy / near) * half_h
            out.append((px[i_in], py[i_in], sx, sy))
    return out
