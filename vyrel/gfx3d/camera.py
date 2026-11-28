"""A perspective camera."""

from __future__ import annotations

import math
from array import array
from typing import Optional, Tuple

from . import matrix as mx
from . import projection
from .vec3 import Vec3, length, normalize, sub


def _finite3(x: float, y: float, z: float, what: str) -> Vec3:
    for v in (x, y, z):
        if isinstance(v, bool) or not isinstance(v, (int, float)) \
                or not math.isfinite(v):
            raise ValueError(f"{what} must be three finite numbers")
    return (float(x), float(y), float(z))


class Camera:
    """Position, look-at target and lens settings.

    ``fov`` is the vertical field of view in **radians** (Vyrel's ``gfx3d``
    module accepts degrees and converts).  The camera looks down its own -Z
    axis, so by default it sits at ``(0, 0, 5)`` and looks at the origin.
    """

    vyrel_type_name = "camera"

    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 5.0) -> None:
        self.position: Vec3 = _finite3(x, y, z, "camera position")
        self.target: Vec3 = (0.0, 0.0, 0.0)
        self.up: Vec3 = (0.0, 1.0, 0.0)
        self.fov: float = math.radians(60.0)
        self.near: float = 0.1
        self.far: float = 100.0

    # -- setters --------------------------------------------------------- #

    def set_position(self, x: float, y: float, z: float) -> None:
        self.position = _finite3(x, y, z, "camera position")

    def look_at(self, x: float, y: float, z: float) -> None:
        self.target = _finite3(x, y, z, "look-at point")

    def set_fov(self, radians: float) -> None:
        if isinstance(radians, bool) or not isinstance(radians, (int, float)) \
                or not 0.0 < radians < math.pi:
            raise ValueError("field of view must be between 0 and 180 degrees")
        self.fov = float(radians)

    def move(self, dx: float, dy: float, dz: float) -> None:
        """Move the camera *and* its target together (a pan)."""
        d = _finite3(dx, dy, dz, "movement")
        self.position = (self.position[0] + d[0], self.position[1] + d[1],
                         self.position[2] + d[2])
        self.target = (self.target[0] + d[0], self.target[1] + d[1],
                       self.target[2] + d[2])

    def orbit(self, yaw: float, pitch: float,
              distance: Optional[float] = None) -> None:
        """Place the camera on a sphere around its target (radians).

        ``yaw`` turns around the vertical axis (0 = on the +Z side);
        ``pitch`` lifts the camera above (+) or below (-) the target, clamped
        to just under +-90 degrees.  ``distance`` defaults to the current one.
        """
        d = length(sub(self.position, self.target)) if distance is None \
            else float(distance)
        if not math.isfinite(d) or d <= 0:
            raise ValueError("orbit distance must be a positive number")
        limit = math.radians(89.0)
        pitch = max(-limit, min(limit, float(pitch)))
        cp = math.cos(pitch)
        t = self.target
        self.position = (
            t[0] + d * cp * math.sin(yaw),
            t[1] + d * math.sin(pitch),
            t[2] + d * cp * math.cos(yaw),
        )

    # -- matrices -------------------------------------------------------- #

    def forward(self) -> Vec3:
        """Unit vector the camera is looking along."""
        return normalize(sub(self.target, self.position))

    def view_matrix(self) -> mx.Matrix:
        return mx.look_at(self.position, self.target, self.up)

    def projection_matrix(self, aspect: float) -> mx.Matrix:
        return mx.perspective(self.fov, aspect, self.near, self.far)

    def view_projection(self, aspect: float) -> mx.Matrix:
        return mx.multiply(self.projection_matrix(aspect), self.view_matrix())

    # -- projection helpers --------------------------------------------- #

    def project_point(self, p: Vec3, width: float, height: float
                      ) -> Optional[Tuple[float, float, float]]:
        """Screen position ``(x, y, depth)`` of a world point, or ``None`` if
        the point is behind the camera (or nearer than the near plane)."""
        return projection.project_point(self, p, width, height)

    def project_edges(self, world_vertices: "array[float]",
                      edge_pairs: "array[int]", width: float, height: float):
        """Project line segments to screen space, clipping at the near plane.
        Returns a list of ``(x1, y1, x2, y2)``."""
        return projection.project_edges(
            self, world_vertices, edge_pairs, width, height)
