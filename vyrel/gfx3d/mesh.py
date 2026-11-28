"""Triangle meshes stored in flat arrays.

A :class:`Mesh` owns

* ``vertices`` - ``array('f')`` ``[x0, y0, z0, x1, ...]`` in **local space**
  (never modified after creation, so rotating a mesh forever never drifts),
* ``faces``    - ``array('I')`` triangle indices ``[a0, b0, c0, a1, ...]``,
* ``edges``    - optional ``array('I')`` index pairs for wireframes.  Shapes
  like the cube supply their real edges (12, not 18 with diagonals); if
  absent, edges are derived from the triangles.

plus a transform (position, rotation, scale) and a color.  Local vertices are
turned into world vertices on demand with one bulk matrix transform, cached
until the transform changes.
"""

from __future__ import annotations

import math
from array import array
from typing import Iterable, Optional, Sequence, Tuple

from . import matrix as mx
from .vec3 import Vec3

Color = Tuple[int, int, int]


def _vec3(x: float, y: float, z: float, what: str) -> Vec3:
    for v in (x, y, z):
        if isinstance(v, bool) or not isinstance(v, (int, float)) \
                or not math.isfinite(v):
            raise ValueError(f"{what} must be three finite numbers")
    return (float(x), float(y), float(z))


class Mesh:
    """A triangle mesh with a transform.  See the module docstring."""

    #: Name shown by Vyrel's ``type()`` and error messages.
    vyrel_type_name = "mesh"

    __slots__ = (
        "vertices", "faces", "edges", "color", "name",
        "position", "rotation", "scale",
        "_version", "_world", "_world_version", "_derived_edges",
    )

    def __init__(
        self,
        vertices: Iterable[float],
        faces: Iterable[int],
        edges: Optional[Iterable[int]] = None,
        color: Color = (200, 200, 200),
        name: str = "mesh",
    ) -> None:
        self.vertices = array("f", vertices)
        self.faces = array("I", faces)
        self.edges = array("I", edges) if edges is not None else None
        self.color = color
        self.name = name
        self._validate()

        self.position: Vec3 = (0.0, 0.0, 0.0)
        self.rotation: Vec3 = (0.0, 0.0, 0.0)
        self.scale: Vec3 = (1.0, 1.0, 1.0)
        self._version = 0
        self._world: Optional["array[float]"] = None
        self._world_version = -1
        self._derived_edges: Optional["array[int]"] = None

    # -- validation ---------------------------------------------------- #

    def _validate(self) -> None:
        if len(self.vertices) % 3 != 0:
            raise ValueError("vertex data must be x, y, z triples")
        if len(self.faces) % 3 != 0:
            raise ValueError("face data must be triangles (index triples)")
        n = len(self.vertices) // 3
        if n == 0:
            raise ValueError("a mesh needs at least one vertex")
        if not all(map(math.isfinite, self.vertices)):
            raise ValueError("vertex coordinates must be finite numbers")
        if len(self.faces) and max(self.faces) >= n:
            raise ValueError(
                f"a face refers to vertex {max(self.faces)}, but the mesh "
                f"only has {n} vertices (0..{n - 1})"
            )
        if self.edges is not None:
            if len(self.edges) % 2 != 0:
                raise ValueError("edge data must be index pairs")
            if len(self.edges) and max(self.edges) >= n:
                raise ValueError("an edge refers to a vertex that doesn't exist")

    @classmethod
    def from_lists(
        cls,
        vertices: Sequence[Sequence[float]],
        faces: Sequence[Sequence[int]],
        edges: Optional[Sequence[Sequence[int]]] = None,
        **kwargs,
    ) -> "Mesh":
        """Build from ``[[x, y, z], ...]`` and ``[[a, b, c], ...]`` lists."""
        flat_v = []
        for i, v in enumerate(vertices):
            if len(v) != 3:
                raise ValueError(f"vertex {i} must have 3 numbers [x, y, z]")
            flat_v.extend(v)
        flat_f = []
        for i, f in enumerate(faces):
            if len(f) != 3:
                raise ValueError(f"face {i} must have 3 vertex numbers [a, b, c]")
            flat_f.extend(f)
        flat_e = None
        if edges is not None:
            flat_e = []
            for i, e in enumerate(edges):
                if len(e) != 2:
                    raise ValueError(f"edge {i} must have 2 vertex numbers [a, b]")
                flat_e.extend(e)
        return cls(flat_v, flat_f, flat_e, **kwargs)

    # -- sizes ----------------------------------------------------------- #

    @property
    def vertex_count(self) -> int:
        return len(self.vertices) // 3

    @property
    def face_count(self) -> int:
        return len(self.faces) // 3

    @property
    def edge_count(self) -> int:
        return len(self.edge_pairs()) // 2

    # -- transform ------------------------------------------------------- #

    def _changed(self) -> None:
        self._version += 1

    def set_position(self, x: float, y: float, z: float) -> None:
        self.position = _vec3(x, y, z, "position")
        self._changed()

    def set_rotation(self, rx: float, ry: float, rz: float) -> None:
        """Set the rotation (radians about X, then Y, then Z)."""
        self.rotation = _vec3(rx, ry, rz, "rotation")
        self._changed()

    def set_scale(self, sx: float, sy: Optional[float] = None,
                  sz: Optional[float] = None) -> None:
        """Scale; one number scales uniformly, three scale per axis."""
        if sy is None and sz is None:
            sy = sz = sx
        elif sy is None or sz is None:
            raise ValueError("give one scale number, or three (x, y, z)")
        self.scale = _vec3(sx, sy, sz, "scale")
        self._changed()

    def translate(self, dx: float, dy: float, dz: float) -> None:
        d = _vec3(dx, dy, dz, "movement")
        p = self.position
        self.position = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
        self._changed()

    def rotate(self, drx: float, dry: float, drz: float) -> None:
        d = _vec3(drx, dry, drz, "rotation")
        r = self.rotation
        self.rotation = (r[0] + d[0], r[1] + d[1], r[2] + d[2])
        self._changed()

    def set_color(self, color: Color) -> None:
        self.color = (int(color[0]), int(color[1]), int(color[2]))

    def model_matrix(self) -> mx.Matrix:
        return mx.compose(self.position, self.rotation, self.scale)

    def is_identity_transform(self) -> bool:
        return (self.position == (0.0, 0.0, 0.0)
                and self.rotation == (0.0, 0.0, 0.0)
                and self.scale == (1.0, 1.0, 1.0))

    # -- derived data ---------------------------------------------------- #

    def world_vertices(self) -> "array[float]":
        """Vertices after the model transform (cached; do not modify)."""
        if self._world is None or self._world_version != self._version:
            if self.is_identity_transform():
                self._world = self.vertices
            else:
                self._world = mx.transform_points(self.model_matrix(), self.vertices)
            self._world_version = self._version
        return self._world

    def face_normals(self, world: bool = True) -> "array[float]":
        """Unit normal per triangle (``(0, 0, 0)`` for degenerate ones)."""
        v = self.world_vertices() if world else self.vertices
        f = self.faces
        out = array("f")
        for i in range(0, len(f), 3):
            a, b, c = f[i] * 3, f[i + 1] * 3, f[i + 2] * 3
            ux, uy, uz = v[b] - v[a], v[b + 1] - v[a + 1], v[b + 2] - v[a + 2]
            wx, wy, wz = v[c] - v[a], v[c + 1] - v[a + 1], v[c + 2] - v[a + 2]
            nx = uy * wz - uz * wy
            ny = uz * wx - ux * wz
            nz = ux * wy - uy * wx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln < 1e-12:
                out.extend((0.0, 0.0, 0.0))
            else:
                out.extend((nx / ln, ny / ln, nz / ln))
        return out

    def edge_pairs(self) -> "array[int]":
        """Flat ``[a0, b0, a1, b1, ...]`` edges (explicit, or from triangles)."""
        if self.edges is not None:
            return self.edges
        if self._derived_edges is None:
            seen = set()
            f = self.faces
            for i in range(0, len(f), 3):
                tri = (f[i], f[i + 1], f[i + 2])
                for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                    seen.add((a, b) if a < b else (b, a))
            flat = array("I")
            for a, b in sorted(seen):
                flat.extend((a, b))
            self._derived_edges = flat
        return self._derived_edges

    def bounding_box(self, world: bool = True) -> Tuple[Vec3, Vec3]:
        v = self.world_vertices() if world else self.vertices
        xs, ys, zs = v[0::3], v[1::3], v[2::3]
        return ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))

    def copy(self) -> "Mesh":
        """An independent copy (own buffers, same transform and color)."""
        m = Mesh(self.vertices, self.faces, self.edges, self.color, self.name)
        m.position, m.rotation, m.scale = self.position, self.rotation, self.scale
        return m

    def __str__(self) -> str:
        return (f"<{self.name}: {self.vertex_count} vertices, "
                f"{self.face_count} triangles>")

    __repr__ = __str__
