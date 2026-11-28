"""Software triangle renderer: z-buffer, backface culling, flat lighting.

Pipeline for one mesh (everything before the per-triangle loop is *bulk*
work over flat buffers, as in the rest of the engine):

1. one matrix transform of all world vertices into **view space**,
2. one list comprehension per output column projects every vertex to the
   screen and computes its inverse depth ``1 / w``,
3. for every triangle: view-space normal -> **backface cull** -> Lambert
   lighting (one color lookup) -> near-plane clip if needed -> rasterize.

The rasterizer is a scanline filler.  Depth testing uses a real **z-buffer**
(of inverse depth, which is linear across a triangle's screen area), but
done *per span* rather than per pixel wherever possible: when a whole span is
in front of what is already there - the usual case - one slice assignment
writes the depths and one writes the colors, both at C speed.  Only spans
that are partly hidden fall back to a per-pixel loop.

Pixels live in a flat ``bytearray`` of RGB triples, so a frame can be handed
straight to a backend's ``blit``.
"""

from __future__ import annotations

import math
from itertools import accumulate, repeat
from math import sqrt
from operator import lt
from typing import Dict, Iterable, List, Optional, Tuple

from . import matrix as mx
from .mesh import Mesh
from .vec3 import normalize

Color = Tuple[int, int, int]

DEFAULT_LIGHT = (0.5, 1.0, 0.7)   # direction *toward* the light, world space
DEFAULT_AMBIENT = 0.25


def fill_triangle(fb: bytearray, zb: List[float], w: int, h: int,
                  x0: float, y0: float, z0: float,
                  x1: float, y1: float, z1: float,
                  x2: float, y2: float, z2: float,
                  rgb: bytes) -> None:
    """Rasterize one flat-colored triangle into ``fb`` / ``zb``.

    ``(x, y)`` are screen pixels (y down); ``z`` is **inverse depth** (bigger
    = nearer).  ``rgb`` is the 3-byte color.  Pixels are covered when their
    centre is inside the triangle, and the same rounding is used for left and
    right edges, so triangles that share an edge leave no gaps and no overlap.
    """
    # Sort the three vertices by y (top to bottom).
    if y0 > y1:
        x0, y0, z0, x1, y1, z1 = x1, y1, z1, x0, y0, z0
    if y1 > y2:
        x1, y1, z1, x2, y2, z2 = x2, y2, z2, x1, y1, z1
    if y0 > y1:
        x0, y0, z0, x1, y1, z1 = x1, y1, z1, x0, y0, z0
    if y2 <= y0:
        return
    # int() truncates toward zero, floor() toward -inf; they differ only for
    # negative values, which are clamped to the screen below anyway - and int
    # is much cheaper.
    ys = int(y0 + 0.5)
    ye = int(y2 + 0.5)
    if ys < 0:
        ys = 0
    if ye > h:
        ye = h
    if ys >= ye:
        return

    # Plane equation of inverse depth: z(x, y) = z0 + dzdx*(x-x0) + dzdy*(y-y0)
    ex1, ey1 = x1 - x0, y1 - y0
    ex2, ey2 = x2 - x0, y2 - y0
    det = ex1 * ey2 - ex2 * ey1
    if -1e-12 < det < 1e-12:
        return  # zero area
    dzdx = ((z1 - z0) * ey2 - (z2 - z0) * ey1) / det
    dzdy = (ex1 * (z2 - z0) - ex2 * (z1 - z0)) / det

    sa = ex2 / ey2                                   # long edge 0 -> 2
    sb = ex1 / ey1 if y1 > y0 else 0.0               # upper short edge 0 -> 1
    sc = (x2 - x1) / (y2 - y1) if y2 > y1 else 0.0   # lower short edge 1 -> 2

    for y in range(ys, ye):
        yc = y + 0.5
        xa = x0 + sa * (yc - y0)
        if yc < y1:
            xb = x0 + sb * (yc - y0)
        else:
            xb = x1 + sc * (yc - y1)
        if xa < xb:
            ix0, ix1 = int(xa + 0.5), int(xb + 0.5)
        else:
            ix0, ix1 = int(xb + 0.5), int(xa + 0.5)
        if ix0 < 0:
            ix0 = 0
        if ix1 > w:
            ix1 = w
        n = ix1 - ix0
        if n <= 0:
            continue
        a = y * w + ix0
        b = a + n
        zstart = z0 + dzdx * (ix0 + 0.5 - x0) + dzdy * (yc - y0)
        if n <= 4:
            # Tiny span (typical for small triangles): skip the list machinery.
            p = a
            z = zstart
            for _ in range(n):
                if z > zb[p]:
                    zb[p] = z
                    fb[p * 3:p * 3 + 3] = rgb
                p += 1
                z += dzdx
            continue
        new = list(accumulate(repeat(dzdx, n - 1), initial=zstart))
        old = zb[a:b]
        if all(map(lt, old, new)):
            # Whole span is in front: two slice assignments, no Python loop.
            zb[a:b] = new
            fb[a * 3:b * 3] = rgb * n
        else:
            for i in range(n):
                if new[i] > old[i]:
                    p = a + i
                    zb[p] = new[i]
                    fb[p * 3:p * 3 + 3] = rgb


def _clip_near(pts: List[Tuple[float, float, float]], near: float
               ) -> List[Tuple[float, float, float]]:
    """Clip a view-space polygon against the near plane ``z = -near``."""
    out: List[Tuple[float, float, float]] = []
    limit = -near
    count = len(pts)
    for i in range(count):
        p = pts[i]
        q = pts[(i + 1) % count]
        p_in = p[2] <= limit
        q_in = q[2] <= limit
        if p_in:
            out.append(p)
        if p_in != q_in:
            t = (limit - p[2]) / (q[2] - p[2])
            out.append((p[0] + t * (q[0] - p[0]),
                        p[1] + t * (q[1] - p[1]),
                        limit))
    return out


class Renderer:
    """Renders meshes into an RGB pixel buffer with a z-buffer.

    ``draw_mesh`` may be called several times per frame (depth is shared);
    call :meth:`clear` at the start of each frame.
    """

    def __init__(self, width: int, height: int) -> None:
        if (isinstance(width, bool) or isinstance(height, bool)
                or not isinstance(width, int) or not isinstance(height, int)
                or width < 1 or height < 1):
            raise ValueError("renderer size must be whole numbers of at "
                             "least 1 pixel")
        self.width = width
        self.height = height
        self.fb = bytearray(width * height * 3)
        self.zb: List[float] = [0.0] * (width * height)
        self.background: Color = (0, 0, 0)
        self.ambient = DEFAULT_AMBIENT
        self.light = normalize(DEFAULT_LIGHT)
        self.stats: Dict[str, int] = {}
        self._luts: Dict[Color, List[bytes]] = {}
        self._reset_stats()

    # -- settings ---------------------------------------------------------- #

    def set_light(self, x: float, y: float, z: float) -> None:
        """Direction *toward* the light (world space).  Need not be unit."""
        for v in (x, y, z):
            if isinstance(v, bool) or not isinstance(v, (int, float)) \
                    or not math.isfinite(v):
                raise ValueError("light direction must be three finite numbers")
        if x == 0 and y == 0 and z == 0:
            raise ValueError("the light direction cannot be (0, 0, 0)")
        self.light = normalize((float(x), float(y), float(z)))

    def set_ambient(self, amount: float) -> None:
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) \
                or not 0.0 <= amount <= 1.0:
            raise ValueError("ambient light must be a number from 0 to 1")
        self.ambient = float(amount)

    def set_background(self, color: Color) -> None:
        self.background = (int(color[0]), int(color[1]), int(color[2]))

    # -- frame control ----------------------------------------------------- #

    def _reset_stats(self) -> None:
        self.stats = {"meshes": 0, "triangles": 0, "culled": 0,
                      "clipped": 0, "drawn": 0}

    def clear(self, color: Optional[Color] = None) -> None:
        """Fill the picture with the background and reset the z-buffer."""
        if color is not None:
            self.set_background(color)
        n = self.width * self.height
        self.fb[:] = bytes(self.background) * n
        self.zb[:] = [0.0] * n
        self._reset_stats()

    def pixels(self) -> bytes:
        """A copy of the current frame as ``width * height * 3`` RGB bytes."""
        return bytes(self.fb)

    def pixel_at(self, x: int, y: int) -> Color:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("pixel is outside the picture")
        i = (y * self.width + x) * 3
        return (self.fb[i], self.fb[i + 1], self.fb[i + 2])

    # -- shading ----------------------------------------------------------- #

    def _lut(self, color: Color) -> List[bytes]:
        """256 pre-shaded colors, indexed by light intensity (0..255)."""
        lut = self._luts.get(color)
        if lut is None:
            r, g, b = (max(0, min(255, int(c))) for c in color)
            lut = [bytes((int(r * k / 255.0 + 0.5), int(g * k / 255.0 + 0.5),
                          int(b * k / 255.0 + 0.5))) for k in range(256)]
            if len(self._luts) > 256:
                self._luts.clear()
            self._luts[color] = lut
        return lut

    # -- drawing ----------------------------------------------------------- #

    def render(self, meshes: Iterable[Mesh], camera) -> None:
        """Clear, then draw every mesh in ``meshes``."""
        self.clear()
        for m in meshes:
            self.draw_mesh(m, camera)

    def draw_mesh(self, mesh: Mesh, camera) -> None:
        """Draw one mesh into the current frame."""
        w, h = self.width, self.height
        fb, zb = self.fb, self.zb
        view = camera.view_matrix()
        vx, vy, vz = mx.components(view, mesh.world_vertices())

        fov_f = 1.0 / math.tan(camera.fov / 2.0)
        kx = fov_f / (w / h)
        near, far = camera.near, camera.far
        half_w, half_h = 0.5 * w, 0.5 * h

        # Bulk projection of every vertex (zi == 0 marks "behind the near
        # plane"; those vertices are only used via the clipping path).
        zi = [-1.0 / z if z <= -near else 0.0 for z in vz]
        sx = [(kx * x / -z + 1.0) * half_w if z <= -near else 0.0
              for x, z in zip(vx, vz)]
        sy = [(1.0 - fov_f * y / -z) * half_h if z <= -near else 0.0
              for y, z in zip(vy, vz)]

        lx, ly, lz = mx.transform_direction(view, self.light)
        ln = sqrt(lx * lx + ly * ly + lz * lz) or 1.0
        lx, ly, lz = lx / ln, ly / ln, lz / ln
        ambient = self.ambient
        diffuse = 1.0 - ambient
        lut = self._lut(mesh.color)
        inv_far = 1.0 / far

        faces = mesh.faces
        total = len(faces) // 3
        culled = clipped = drawn = 0

        for i in range(0, len(faces), 3):
            a, b, c = faces[i], faces[i + 1], faces[i + 2]
            za, zb_, zc = zi[a], zi[b], zi[c]
            if not (za or zb_ or zc):
                continue                      # entirely behind the camera

            # View-space normal: used for culling *and* lighting.
            ax, ay, az = vx[a], vy[a], vz[a]
            ux, uy, uz = vx[b] - ax, vy[b] - ay, vz[b] - az
            wx, wy, wz = vx[c] - ax, vy[c] - ay, vz[c] - az
            nx = uy * wz - uz * wy
            ny = uz * wx - ux * wz
            nz = ux * wy - uy * wx
            if nx * ax + ny * ay + nz * az >= 0.0:
                culled += 1                   # facing away from the eye
                continue
            nlen = sqrt(nx * nx + ny * ny + nz * nz)
            if nlen < 1e-12:
                continue                      # degenerate triangle
            lam = (nx * lx + ny * ly + nz * lz) / nlen
            level = ambient + diffuse * lam if lam > 0.0 else ambient
            rgb = lut[int(level * 255.0 + 0.5) if level < 1.0 else 255]

            if za and zb_ and zc:
                if za < inv_far and zb_ < inv_far and zc < inv_far:
                    continue                  # entirely beyond the far plane
                x0, x1, x2 = sx[a], sx[b], sx[c]
                if (x0 < 0 and x1 < 0 and x2 < 0) or \
                        (x0 >= w and x1 >= w and x2 >= w):
                    continue
                y0, y1, y2 = sy[a], sy[b], sy[c]
                if (y0 < 0 and y1 < 0 and y2 < 0) or \
                        (y0 >= h and y1 >= h and y2 >= h):
                    continue
                fill_triangle(fb, zb, w, h, x0, y0, za, x1, y1, zb_,
                              x2, y2, zc, rgb)
                drawn += 1
            else:
                # Crosses the near plane: clip, then fan-triangulate.
                clipped += 1
                poly = _clip_near([(ax, ay, az),
                                   (vx[b], vy[b], vz[b]),
                                   (vx[c], vy[c], vz[c])], near)
                if len(poly) < 3:
                    continue
                pts = [((kx * px / -pz + 1.0) * half_w,
                        (1.0 - fov_f * py / -pz) * half_h,
                        -1.0 / pz) for px, py, pz in poly]
                p0 = pts[0]
                for k in range(1, len(pts) - 1):
                    p1, p2 = pts[k], pts[k + 1]
                    fill_triangle(fb, zb, w, h, p0[0], p0[1], p0[2],
                                  p1[0], p1[1], p1[2],
                                  p2[0], p2[1], p2[2], rgb)
                drawn += 1

        st = self.stats
        st["meshes"] += 1
        st["triangles"] += total
        st["culled"] += culled
        st["clipped"] += clipped
        st["drawn"] += drawn
