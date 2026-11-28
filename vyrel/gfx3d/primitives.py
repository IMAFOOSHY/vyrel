"""Ready-made meshes: cube, sphere, plane.

All shapes are centered on the origin, built from flat arrays, wound
counter-clockwise seen from outside, and carry their natural wireframe edges.
"""

from __future__ import annotations

import math
from typing import List

from .mesh import Mesh


def _check_size(value: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{what} must be a positive number")
    return float(value)


def cube(size: float = 1.0) -> Mesh:
    """An axis-aligned cube with side length ``size``: 8 vertices, 12 triangles,
    12 edges."""
    h = _check_size(size, "cube size") / 2.0
    verts = [
        -h, -h, -h,   # 0
        h, -h, -h,    # 1
        h, h, -h,     # 2
        -h, h, -h,    # 3
        -h, -h, h,    # 4
        h, -h, h,     # 5
        h, h, h,      # 6
        -h, h, h,     # 7
    ]
    faces = [
        4, 5, 6, 4, 6, 7,    # +Z
        1, 0, 3, 1, 3, 2,    # -Z
        1, 2, 6, 1, 6, 5,    # +X
        0, 4, 7, 0, 7, 3,    # -X
        3, 7, 6, 3, 6, 2,    # +Y
        0, 1, 5, 0, 5, 4,    # -Y
    ]
    edges = [
        0, 1, 1, 2, 2, 3, 3, 0,    # back square
        4, 5, 5, 6, 6, 7, 7, 4,    # front square
        0, 4, 1, 5, 2, 6, 3, 7,    # connecting edges
    ]
    return Mesh(verts, faces, edges, name="cube")


def sphere(radius: float = 1.0, detail: int = 12) -> Mesh:
    """A UV sphere.  ``detail`` is the number of segments around the equator
    (3..128); there are ``detail // 2`` bands from pole to pole."""
    r = _check_size(radius, "sphere radius")
    if isinstance(detail, bool) or not isinstance(detail, int) \
            or not 3 <= detail <= 128:
        raise ValueError("sphere detail must be a whole number from 3 to 128")
    segs = detail
    rings = max(2, segs // 2)

    verts: List[float] = [0.0, r, 0.0]  # index 0: north pole
    for i in range(1, rings):
        theta = math.pi * i / rings
        y = r * math.cos(theta)
        rr = r * math.sin(theta)
        for j in range(segs):
            phi = 2.0 * math.pi * j / segs
            verts.extend((rr * math.cos(phi), y, rr * math.sin(phi)))
    south = 1 + (rings - 1) * segs
    verts.extend((0.0, -r, 0.0))

    def ring(i: int, j: int) -> int:
        return 1 + (i - 1) * segs + (j % segs)

    def outward(a: int, b: int, c: int) -> List[int]:
        """Return the triangle wound so its normal points away from the center."""
        pa, pb, pc = (verts[a * 3:a * 3 + 3], verts[b * 3:b * 3 + 3],
                      verts[c * 3:c * 3 + 3])
        ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        wx, wy, wz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
        n = (uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx)
        cx = pa[0] + pb[0] + pc[0]
        cy = pa[1] + pb[1] + pc[1]
        cz = pa[2] + pb[2] + pc[2]
        if n[0] * cx + n[1] * cy + n[2] * cz < 0:
            return [a, c, b]
        return [a, b, c]

    faces: List[int] = []
    edges: List[int] = []
    for j in range(segs):
        faces += outward(0, ring(1, j), ring(1, j + 1))            # north cap
        faces += outward(south, ring(rings - 1, j), ring(rings - 1, j + 1))
        for i in range(1, rings - 1):                               # bands
            a, b = ring(i, j), ring(i, j + 1)
            c, d = ring(i + 1, j), ring(i + 1, j + 1)
            faces += outward(a, c, b)
            faces += outward(b, c, d)
        # meridian edges, pole to pole
        edges += [0, ring(1, j)]
        for i in range(1, rings - 1):
            edges += [ring(i, j), ring(i + 1, j)]
        edges += [ring(rings - 1, j), south]
    for i in range(1, rings):                                       # latitude rings
        for j in range(segs):
            edges += [ring(i, j), ring(i, j + 1)]
    return Mesh(verts, faces, edges, name="sphere")


def plane(width: float = 1.0, depth: float = 1.0, divisions: int = 1) -> Mesh:
    """A flat grid in the XZ plane (y = 0) facing +Y, ``width`` along X and
    ``depth`` along Z, split into ``divisions`` x ``divisions`` squares."""
    w = _check_size(width, "plane width")
    d = _check_size(depth, "plane depth")
    if isinstance(divisions, bool) or not isinstance(divisions, int) \
            or not 1 <= divisions <= 128:
        raise ValueError("plane divisions must be a whole number from 1 to 128")
    n = divisions
    verts: List[float] = []
    for j in range(n + 1):
        z = -d / 2.0 + d * j / n
        for i in range(n + 1):
            verts.extend((-w / 2.0 + w * i / n, 0.0, z))

    def vid(i: int, j: int) -> int:
        return j * (n + 1) + i

    faces: List[int] = []
    for j in range(n):
        for i in range(n):
            faces += [vid(i, j), vid(i, j + 1), vid(i + 1, j)]
            faces += [vid(i + 1, j), vid(i, j + 1), vid(i + 1, j + 1)]
    edges: List[int] = []
    for j in range(n + 1):
        for i in range(n):
            edges += [vid(i, j), vid(i + 1, j)]
    for i in range(n + 1):
        for j in range(n):
            edges += [vid(i, j), vid(i, j + 1)]
    return Mesh(verts, faces, edges, name="plane")
