"""Vyrel 3D engine (pure Python, standard library only).

Conventions (used everywhere in this package)
---------------------------------------------
* Right-handed world: +X right, +Y up, +Z toward the viewer.
* A camera looks down its own **-Z** axis; the default camera sits at
  ``(0, 0, 5)`` looking at the origin.
* Triangles are wound **counter-clockwise when seen from outside**, so a face
  normal ``cross(v1 - v0, v2 - v0)`` points outward.
* Angles in this Python API are **radians**.  (The Vyrel-facing ``gfx3d``
  module takes degrees, which is friendlier for beginners.)
* Matrices are flat 16-tuples, row-major, applied to column vectors
  (``p' = M @ p``).
* Vertex data lives in flat ``array.array('f')`` buffers ``[x0, y0, z0, x1,
  ...]`` and triangle indices in flat ``array.array('I')`` buffers - there is
  deliberately **no per-vertex object**.  All math is done in bulk over those
  arrays.

Modules: :mod:`.vec3`, :mod:`.matrix`, :mod:`.mesh`, :mod:`.primitives`,
:mod:`.camera`, :mod:`.projection`, :mod:`.renderer`.
"""

from __future__ import annotations

from .camera import Camera
from .mesh import Mesh
from .primitives import cube, plane, sphere
from .renderer import Renderer

__all__ = ["Camera", "Mesh", "Renderer", "cube", "plane", "sphere"]
