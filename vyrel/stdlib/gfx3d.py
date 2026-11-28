"""Public ``gfx3d`` module for Vyrel: meshes, a camera, and wireframe drawing.

A beginner-friendly facade over the engine in :mod:`vyrel.gfx3d`::

    import gfx
    import gfx3d

    gfx.open("cube", 640, 480)
    let cube = gfx3d.cube(2)
    let cam = gfx3d.camera(0, 2, 6)
    gfx3d.camera_look_at(cam, 0, 0, 0)

    let angle = 0
    while not gfx.closed() do
      angle += 1
      gfx3d.set_rotation(cube, angle, angle * 2, 0)
      gfx.clear("black")
      gfx3d.draw_wireframe(cube, cam, "orange")
      gfx.present()
      gfx.delay(16)
    end

Solid, shaded 3D (Phase 9) is one call per frame::

    gfx3d.light(1, 2, 1)            # direction toward the light
    gfx3d.render([cube, ball], cam)  # z-buffered, backface-culled, lit

Meshes and cameras are opaque values (``type(cube)`` is ``"mesh"``); change
them with the functions below.  **All angles are in degrees** (a full turn is
360), including the camera's field of view.  World space: +X right, +Y up,
+Z toward the viewer; the default camera sits at ``(0, 0, 5)`` looking at the
origin.  Drawing uses the window opened with ``gfx.open``.
"""

from __future__ import annotations

import functools
import math
import time
from pathlib import Path
from typing import Any, Callable, Dict, List


def attrs() -> Dict[str, Any]:
    """Return the mapping the interpreter installs into a `gfx3d` module."""
    # Imported here so programs that never use 3D don't pay for the engine.
    from ..gfx import colors as _colors
    from ..gfx import get_backend
    from ..gfx.png import encode_png
    from ..gfx3d import Camera, Mesh, projection
    from ..gfx3d.renderer import Renderer
    from ..gfx3d import cube as _cube
    from ..gfx3d import plane as _plane
    from ..gfx3d import sphere as _sphere
    from ._util import StdlibError, _describe, as_int, as_number

    # -- helpers --------------------------------------------------------- #

    def guarded(fn: Callable[..., Any]) -> Callable[..., Any]:
        """Turn engine ``ValueError``s into Vyrel-visible stdlib errors."""
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except (ValueError, _colors.ColorError) as exc:
                raise StdlibError(str(exc)) from None
        return wrapper

    def as_mesh(value: Any, name: str = "mesh") -> Any:
        if not isinstance(value, Mesh):
            raise StdlibError(
                f"{name} must be a mesh (made with gfx3d.cube, gfx3d.sphere, "
                f"gfx3d.plane or gfx3d.mesh), got {_describe(value)}"
            )
        return value

    def as_camera(value: Any, name: str = "camera") -> Any:
        if not isinstance(value, Camera):
            raise StdlibError(
                f"{name} must be a camera (made with gfx3d.camera), "
                f"got {_describe(value)}"
            )
        return value

    def n(value: Any, name: str) -> float:
        return as_number(value, name)

    def rad(value: Any, name: str) -> float:
        return math.radians(as_number(value, name))

    def clean(value: float, places: int = 6) -> float:
        """Round for display; ``+ 0.0`` turns a stray ``-0.0`` into ``0.0``."""
        return round(float(value), places) + 0.0

    def deg(value: float) -> float:
        return clean(math.degrees(value))

    def out3(v: Any) -> List[float]:
        return [clean(v[0]), clean(v[1]), clean(v[2])]

    def pairs(flat: Any, size: int, ints: bool) -> List[List[Any]]:
        if ints:
            return [[int(flat[i + k]) for k in range(size)]
                    for i in range(0, len(flat), size)]
        return [[clean(flat[i + k]) for k in range(size)]
                for i in range(0, len(flat), size)]

    def to_color(args: Any) -> Any:
        return _colors.color_from_args(args, None)

    # Scene settings and the cached renderer (one per program / import).
    state: Dict[str, Any] = {
        "light": (0.5, 1.0, 0.7), "ambient": 0.25, "background": (0, 0, 0),
        "quality": 2, "renderer": None, "last_ms": 0.0, "last_pixels": None,
    }

    def get_renderer(width: int, height: int) -> Any:
        r = state["renderer"]
        if r is None or r.width != width or r.height != height:
            r = Renderer(width, height)
            state["renderer"] = r
        r.set_light(*state["light"])
        r.set_ambient(state["ambient"])
        r.set_background(state["background"])
        return r

    # -- creating shapes -------------------------------------------------- #

    @guarded
    def cube(size: Any = 1) -> Any:
        return _cube(n(size, "size"))

    @guarded
    def sphere(radius: Any = 1, detail: Any = 12) -> Any:
        return _sphere(n(radius, "radius"), as_int(detail, "detail"))

    @guarded
    def plane(width: Any = 1, depth: Any = 1, divisions: Any = 1) -> Any:
        return _plane(n(width, "width"), n(depth, "depth"),
                      as_int(divisions, "divisions"))

    @guarded
    def mesh(vertices: Any, faces: Any, edges: Any = None) -> Any:
        if not isinstance(vertices, list) or not isinstance(faces, list):
            raise StdlibError(
                "mesh needs a list of vertices [[x, y, z], ...] and a list "
                "of faces [[a, b, c], ...]"
            )
        try:
            vs = [[float(c) for c in v] for v in vertices]
            fs = [[int(c) for c in f] for f in faces]
            es = None if edges is None else [[int(c) for c in e] for e in edges]
        except (TypeError, ValueError):
            raise StdlibError(
                "mesh vertices must be lists of 3 numbers and faces lists of "
                "3 whole numbers"
            ) from None
        return Mesh.from_lists(vs, fs, es, name="mesh")

    @guarded
    def camera(x: Any = 0, y: Any = 0, z: Any = 5) -> Any:
        return Camera(n(x, "x"), n(y, "y"), n(z, "z"))

    # -- changing a mesh -------------------------------------------------- #

    @guarded
    def set_position(m: Any, x: Any, y: Any, z: Any) -> None:
        as_mesh(m).set_position(n(x, "x"), n(y, "y"), n(z, "z"))

    @guarded
    def set_rotation(m: Any, rx: Any, ry: Any, rz: Any) -> None:
        as_mesh(m).set_rotation(rad(rx, "rx"), rad(ry, "ry"), rad(rz, "rz"))

    @guarded
    def set_scale(m: Any, sx: Any, sy: Any = None, sz: Any = None) -> None:
        as_mesh(m).set_scale(
            n(sx, "scale"),
            None if sy is None else n(sy, "scale y"),
            None if sz is None else n(sz, "scale z"),
        )

    @guarded
    def move(m: Any, dx: Any, dy: Any, dz: Any) -> None:
        as_mesh(m).translate(n(dx, "dx"), n(dy, "dy"), n(dz, "dz"))

    @guarded
    def rotate(m: Any, rx: Any, ry: Any, rz: Any) -> None:
        as_mesh(m).rotate(rad(rx, "rx"), rad(ry, "ry"), rad(rz, "rz"))

    @guarded
    def set_color(m: Any, *color: Any) -> None:
        as_mesh(m).set_color(to_color(color))

    @guarded
    def copy(m: Any) -> Any:
        return as_mesh(m).copy()

    # -- reading a mesh --------------------------------------------------- #

    def get_position(m: Any) -> List[float]:
        return out3(as_mesh(m).position)

    def get_rotation(m: Any) -> List[float]:
        r = as_mesh(m).rotation
        return [deg(r[0]), deg(r[1]), deg(r[2])]

    def get_scale(m: Any) -> List[float]:
        return out3(as_mesh(m).scale)

    def get_color(m: Any) -> List[int]:
        return list(as_mesh(m).color)

    def vertex_count(m: Any) -> int:
        return as_mesh(m).vertex_count

    def face_count(m: Any) -> int:
        return as_mesh(m).face_count

    def edge_count(m: Any) -> int:
        return as_mesh(m).edge_count

    def vertices(m: Any) -> List[List[float]]:
        """World-space vertices as ``[[x, y, z], ...]``."""
        return pairs(as_mesh(m).world_vertices(), 3, False)

    def faces(m: Any) -> List[List[int]]:
        return pairs(as_mesh(m).faces, 3, True)

    def edges(m: Any) -> List[List[int]]:
        return pairs(as_mesh(m).edge_pairs(), 2, True)

    def normals(m: Any) -> List[List[float]]:
        """World-space unit normal of each triangle."""
        return pairs(as_mesh(m).face_normals(), 3, False)

    def bounds(m: Any) -> List[List[float]]:
        lo, hi = as_mesh(m).bounding_box()
        return [out3(lo), out3(hi)]

    # -- camera ----------------------------------------------------------- #

    @guarded
    def camera_position(c: Any, x: Any, y: Any, z: Any) -> None:
        as_camera(c).set_position(n(x, "x"), n(y, "y"), n(z, "z"))

    @guarded
    def camera_look_at(c: Any, x: Any, y: Any, z: Any) -> None:
        as_camera(c).look_at(n(x, "x"), n(y, "y"), n(z, "z"))

    @guarded
    def camera_fov(c: Any, degrees: Any) -> None:
        as_camera(c).set_fov(rad(degrees, "fov"))

    @guarded
    def camera_move(c: Any, dx: Any, dy: Any, dz: Any) -> None:
        as_camera(c).move(n(dx, "dx"), n(dy, "dy"), n(dz, "dz"))

    @guarded
    def camera_orbit(c: Any, yaw: Any, pitch: Any, distance: Any = None) -> None:
        as_camera(c).orbit(rad(yaw, "yaw"), rad(pitch, "pitch"),
                           None if distance is None else n(distance, "distance"))

    def get_camera_position(c: Any) -> List[float]:
        return out3(as_camera(c).position)

    # -- projecting and drawing -------------------------------------------- #

    @guarded
    def project(c: Any, x: Any, y: Any, z: Any, width: Any, height: Any) -> Any:
        """Screen position ``[x, y, depth]`` of a world point, or nil if it is
        behind the camera."""
        res = as_camera(c).project_point(
            (n(x, "x"), n(y, "y"), n(z, "z")), n(width, "width"),
            n(height, "height"))
        return None if res is None else [clean(v, 4) for v in res]

    @guarded
    def wireframe(m: Any, c: Any, width: Any, height: Any) -> List[List[float]]:
        """The mesh's edges as screen lines ``[[x1, y1, x2, y2], ...]``."""
        mm, cc = as_mesh(m), as_camera(c)
        segs = projection.project_edges(
            cc, mm.world_vertices(), mm.edge_pairs(),
            n(width, "width"), n(height, "height"))
        return [[clean(v, 3) for v in s] for s in segs]

    @guarded
    def draw_wireframe(m: Any, c: Any, *color: Any) -> None:
        """Draw the mesh's edges into the ``gfx`` window.  With no color, the
        mesh's own color is used."""
        mm, cc = as_mesh(m), as_camera(c)
        r, g, b = to_color(color) if color else mm.color
        backend = get_backend()
        w, h = backend.width(), backend.height()
        if w <= 0 or h <= 0:
            raise StdlibError(
                "open a window first with gfx.open(...) before drawing 3D"
            )
        line = backend.line
        for x1, y1, x2, y2 in projection.project_edges(
                cc, mm.world_vertices(), mm.edge_pairs(), w, h):
            line(x1, y1, x2, y2, r, g, b)

    # -- solid rendering (Phase 9) ----------------------------------------- #

    @guarded
    def light(x: Any, y: Any, z: Any) -> None:
        """Set the direction *toward* the light, e.g. ``light(1, 2, 1)``."""
        Renderer(1, 1).set_light(n(x, "x"), n(y, "y"), n(z, "z"))  # validates
        state["light"] = (float(x), float(y), float(z))

    @guarded
    def ambient(amount: Any) -> None:
        """Set how bright unlit faces are, from 0 (black) to 1 (no shading)."""
        Renderer(1, 1).set_ambient(n(amount, "amount"))  # validates
        state["ambient"] = float(amount)

    @guarded
    def background(*color: Any) -> None:
        """Set the sky color used behind rendered meshes."""
        state["background"] = to_color(color)

    @guarded
    def quality(pixel_size: Any) -> None:
        """Set the size of one rendered pixel on screen: 1 is sharpest (and
        slowest), 2 is the default, 4 is chunky but fast."""
        k = as_int(pixel_size, "pixel_size")
        if not 1 <= k <= 8:
            raise StdlibError("quality must be a whole number from 1 to 8 "
                              "(1 = sharpest, 8 = chunkiest)")
        state["quality"] = k

    def window_renderer() -> Any:
        backend = get_backend()
        w, h = backend.width(), backend.height()
        if w <= 0 or h <= 0:
            raise StdlibError(
                "open a window first with gfx.open(...) before drawing 3D")
        k = state["quality"]
        return get_renderer(max(1, w // k), max(1, h // k)), k

    @guarded
    def render(meshes: Any, c: Any) -> None:
        """Draw solid, lit meshes into the ``gfx`` window.  ``meshes`` is one
        mesh or a list of meshes.  Call it once per frame, after
        ``gfx.clear`` and before any 2D drawing that should appear on top."""
        cam = as_camera(c)
        items = meshes if isinstance(meshes, list) else [meshes]
        for i, m in enumerate(items):
            as_mesh(m, "meshes" if len(items) == 1 else f"meshes[{i}]")
        renderer, k = window_renderer()
        t0 = time.perf_counter()
        renderer.render(items, cam)
        state["last_ms"] = (time.perf_counter() - t0) * 1000.0
        pixels = renderer.pixels()
        state["last_pixels"] = (pixels, renderer.width, renderer.height)
        get_backend().blit(pixels, renderer.width, renderer.height, k)

    def stats() -> Dict[str, Any]:
        """Numbers about the last ``render``: meshes, triangles, culled,
        clipped, drawn (triangles that reached the rasterizer) and ms."""
        r = state["renderer"]
        out: Dict[str, Any] = dict(r.stats) if r is not None else {
            "meshes": 0, "triangles": 0, "culled": 0, "clipped": 0, "drawn": 0}
        out["ms"] = round(state["last_ms"], 3)
        return out

    @guarded
    def save_image(path: Any) -> None:
        """Write the last rendered frame to a PNG file."""
        if not isinstance(path, str):
            raise StdlibError(f"path must be text, got {_describe(path)}")
        if state["last_pixels"] is None:
            raise StdlibError("nothing has been rendered yet - call "
                              "gfx3d.render(...) first")
        pixels, w, h = state["last_pixels"]
        try:
            Path(path).write_bytes(encode_png(pixels, w, h))
        except OSError as exc:
            raise StdlibError(f"could not write {path}: {exc.strerror or exc}")

    return {
        # shapes
        "cube": cube, "sphere": sphere, "plane": plane, "mesh": mesh,
        "camera": camera,
        # mesh: change
        "set_position": set_position, "set_rotation": set_rotation,
        "set_scale": set_scale, "move": move, "rotate": rotate,
        "set_color": set_color, "copy": copy,
        # mesh: read
        "get_position": get_position, "get_rotation": get_rotation,
        "get_scale": get_scale, "get_color": get_color,
        "vertex_count": vertex_count, "face_count": face_count,
        "edge_count": edge_count, "vertices": vertices, "faces": faces,
        "edges": edges, "normals": normals, "bounds": bounds,
        # camera
        "camera_position": camera_position, "camera_look_at": camera_look_at,
        "camera_fov": camera_fov, "camera_move": camera_move,
        "camera_orbit": camera_orbit, "get_camera_position": get_camera_position,
        # projection / drawing
        "project": project, "wireframe": wireframe,
        "draw_wireframe": draw_wireframe,
        # solid rendering
        "light": light, "ambient": ambient, "background": background,
        "quality": quality, "render": render, "stats": stats,
        "save_image": save_image,
    }
