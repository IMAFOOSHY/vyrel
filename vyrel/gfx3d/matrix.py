"""4x4 matrices and bulk point transforms.

A matrix is a flat tuple of 16 floats, **row-major**, applied to column
vectors: ``p' = M @ p``.  ``multiply(a, b)`` means "apply ``b`` first, then
``a``".

Bulk functions take and return *flat* ``array('f')`` buffers
(``[x0, y0, z0, x1, ...]``).  They slice the buffer into x/y/z columns (done
at C speed by ``array``) and do one list comprehension per output column, so
a whole mesh is transformed with a handful of Python-level loops.
"""

from __future__ import annotations

import math
from array import array
from typing import List, Sequence, Tuple

from .vec3 import Vec3, cross, dot, normalize, sub

Matrix = Tuple[float, ...]

_IDENTITY: Matrix = (
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
)


def identity() -> Matrix:
    return _IDENTITY


def multiply(a: Sequence[float], b: Sequence[float]) -> Matrix:
    """Matrix product ``a @ b`` (apply ``b`` first, then ``a``)."""
    out: List[float] = []
    for r in range(0, 16, 4):
        a0, a1, a2, a3 = a[r], a[r + 1], a[r + 2], a[r + 3]
        out.append(a0 * b[0] + a1 * b[4] + a2 * b[8] + a3 * b[12])
        out.append(a0 * b[1] + a1 * b[5] + a2 * b[9] + a3 * b[13])
        out.append(a0 * b[2] + a1 * b[6] + a2 * b[10] + a3 * b[14])
        out.append(a0 * b[3] + a1 * b[7] + a2 * b[11] + a3 * b[15])
    return tuple(out)


def translation(x: float, y: float, z: float) -> Matrix:
    return (
        1.0, 0.0, 0.0, x,
        0.0, 1.0, 0.0, y,
        0.0, 0.0, 1.0, z,
        0.0, 0.0, 0.0, 1.0,
    )


def scaling(x: float, y: float, z: float) -> Matrix:
    return (
        x, 0.0, 0.0, 0.0,
        0.0, y, 0.0, 0.0,
        0.0, 0.0, z, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


def rotation_x(angle: float) -> Matrix:
    c, s = math.cos(angle), math.sin(angle)
    return (
        1.0, 0.0, 0.0, 0.0,
        0.0, c, -s, 0.0,
        0.0, s, c, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


def rotation_y(angle: float) -> Matrix:
    c, s = math.cos(angle), math.sin(angle)
    return (
        c, 0.0, s, 0.0,
        0.0, 1.0, 0.0, 0.0,
        -s, 0.0, c, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


def rotation_z(angle: float) -> Matrix:
    c, s = math.cos(angle), math.sin(angle)
    return (
        c, -s, 0.0, 0.0,
        s, c, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


def rotation_euler(rx: float, ry: float, rz: float) -> Matrix:
    """Rotate about X first, then Y, then Z (angles in radians)."""
    return multiply(rotation_z(rz), multiply(rotation_y(ry), rotation_x(rx)))


def compose(position: Vec3, rotation: Vec3, scale: Vec3) -> Matrix:
    """Model matrix ``T @ R @ S``: scale, then rotate, then translate."""
    t = translation(position[0], position[1], position[2])
    r = rotation_euler(rotation[0], rotation[1], rotation[2])
    s = scaling(scale[0], scale[1], scale[2])
    return multiply(t, multiply(r, s))


def transpose(m: Sequence[float]) -> Matrix:
    return tuple(m[c + 4 * r] for c in range(4) for r in range(4))


def invert(m: Sequence[float]) -> Matrix:
    """General 4x4 inverse (Gauss-Jordan).  Raises ValueError if singular."""
    a = [[float(m[r * 4 + c]) for c in range(4)] +
         [1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("this matrix cannot be inverted (it is singular)")
        a[col], a[pivot] = a[pivot], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(4):
            if r != col:
                f = a[r][col]
                if f != 0.0:
                    a[r] = [rv - f * cv for rv, cv in zip(a[r], a[col])]
    return tuple(a[r][4 + c] for r in range(4) for c in range(4))


def look_at(eye: Vec3, target: Vec3, up: Vec3 = (0.0, 1.0, 0.0)) -> Matrix:
    """View matrix for a camera at ``eye`` looking at ``target``.

    The camera looks down its own -Z axis.  Raises ValueError if ``eye`` and
    ``target`` are the same point.
    """
    f = sub(target, eye)
    if dot(f, f) < 1e-18:
        raise ValueError("the camera position and the point it looks at "
                         "are the same")
    f = normalize(f)
    side = cross(f, up)
    if dot(side, side) < 1e-12:
        # Looking straight along `up`: pick any other up direction.
        side = cross(f, (0.0, 0.0, 1.0) if abs(f[2]) < 0.9 else (1.0, 0.0, 0.0))
    s = normalize(side)
    u = cross(s, f)
    return (
        s[0], s[1], s[2], -dot(s, eye),
        u[0], u[1], u[2], -dot(u, eye),
        -f[0], -f[1], -f[2], dot(f, eye),
        0.0, 0.0, 0.0, 1.0,
    )


def perspective(fov_y: float, aspect: float, near: float, far: float) -> Matrix:
    """OpenGL-style perspective projection.  ``fov_y`` is in **radians**."""
    if not 0.0 < fov_y < math.pi:
        raise ValueError("field of view must be between 0 and 180 degrees")
    if aspect <= 0.0:
        raise ValueError("aspect ratio must be positive")
    if near <= 0.0 or far <= near:
        raise ValueError("need 0 < near < far")
    f = 1.0 / math.tan(fov_y / 2.0)
    return (
        f / aspect, 0.0, 0.0, 0.0,
        0.0, f, 0.0, 0.0,
        0.0, 0.0, (far + near) / (near - far), 2.0 * far * near / (near - far),
        0.0, 0.0, -1.0, 0.0,
    )


# --------------------------------------------------------------------------- #
# Single points                                                               #
# --------------------------------------------------------------------------- #


def transform_point(m: Sequence[float], p: Vec3) -> Vec3:
    """Apply the affine part of ``m`` to a point (``w`` is assumed to be 1)."""
    x, y, z = p
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


def transform_direction(m: Sequence[float], d: Vec3) -> Vec3:
    """Apply only the rotation/scale part of ``m`` (``w`` = 0)."""
    x, y, z = d
    return (
        m[0] * x + m[1] * y + m[2] * z,
        m[4] * x + m[5] * y + m[6] * z,
        m[8] * x + m[9] * y + m[10] * z,
    )


# --------------------------------------------------------------------------- #
# Bulk transforms over flat buffers                                            #
# --------------------------------------------------------------------------- #


def interleave(xs: Sequence[float], ys: Sequence[float],
               zs: Sequence[float]) -> "array[float]":
    """Pack three equal-length columns into one flat ``array('f')``."""
    n = len(xs)
    out = array("f", bytes(12 * n))  # 3n zero floats
    out[0::3] = array("f", xs)
    out[1::3] = array("f", ys)
    out[2::3] = array("f", zs)
    return out


def components(m: Sequence[float], flat: "array[float]"
               ) -> Tuple[List[float], List[float], List[float]]:
    """Transform a whole buffer, returning Python lists ``(xs, ys, zs)``.

    Same math as :func:`transform_points` but without rounding to float32,
    which is what the projection code wants.
    """
    xs, ys, zs = flat[0::3], flat[1::3], flat[2::3]
    m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11 = m[:12]
    nx = [m0 * x + m1 * y + m2 * z + m3 for x, y, z in zip(xs, ys, zs)]
    ny = [m4 * x + m5 * y + m6 * z + m7 for x, y, z in zip(xs, ys, zs)]
    nz = [m8 * x + m9 * y + m10 * z + m11 for x, y, z in zip(xs, ys, zs)]
    return nx, ny, nz


def transform_points(m: Sequence[float], flat: "array[float]") -> "array[float]":
    """Apply the affine part of ``m`` to every point in a flat buffer."""
    nx, ny, nz = components(m, flat)
    return interleave(nx, ny, nz)


def transform_directions(m: Sequence[float], flat: "array[float]") -> "array[float]":
    """Like :func:`transform_points` but ignoring the translation column."""
    xs, ys, zs = flat[0::3], flat[1::3], flat[2::3]
    m0, m1, m2, m4, m5, m6, m8, m9, m10 = (
        m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10])
    nx = [m0 * x + m1 * y + m2 * z for x, y, z in zip(xs, ys, zs)]
    ny = [m4 * x + m5 * y + m6 * z for x, y, z in zip(xs, ys, zs)]
    nz = [m8 * x + m9 * y + m10 * z for x, y, z in zip(xs, ys, zs)]
    return interleave(nx, ny, nz)
