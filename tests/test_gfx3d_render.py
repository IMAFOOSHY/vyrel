"""Phase 9: the software renderer, PNG encoder, backend ``blit`` and the
Vyrel-facing ``render`` / ``light`` / ``stats`` functions.  No display needed."""

from __future__ import annotations

import base64
import io
import re
import struct
import sys
import time
import types
import unittest
import xml.etree.ElementTree as ET
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from vyrel import gfx as gfx_registry
from vyrel.gfx.png import encode_png
from vyrel.gfx.svg_backend import SvgBackend
from vyrel.gfx.tk_backend import TkBackend
from vyrel.gfx3d import Camera, Mesh, Renderer, cube, plane, sphere
from vyrel.gfx3d.renderer import fill_triangle
from vyrel.interpreter import Interpreter
from vyrel.parser import parse

RED = bytes((255, 0, 0))


def blank(w: int, h: int):
    return bytearray(w * h * 3), [0.0] * (w * h)


def covered(fb: bytearray, w: int, h: int):
    """Set of (x, y) pixels that are not black."""
    return {(x, y) for y in range(h) for x in range(w)
            if any(fb[(y * w + x) * 3:(y * w + x) * 3 + 3])}


def run(src: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Rasterizer                                                                  #
# --------------------------------------------------------------------------- #

class TestFillTriangle(unittest.TestCase):
    def test_pixel_centres_decide_coverage(self) -> None:
        fb, zb = blank(8, 8)
        # Right triangle with legs of 4 pixels, corner at (0, 0).
        fill_triangle(fb, zb, 8, 8, 0, 0, 1, 4, 0, 1, 0, 4, 1, RED)
        got = covered(fb, 8, 8)
        self.assertIn((0, 0), got)
        self.assertIn((1, 1), got)
        self.assertNotIn((3, 3), got)      # centre (3.5, 3.5) is past the hypotenuse
        self.assertNotIn((5, 0), got)
        self.assertEqual(len(got), 10)     # 4 + 3 + 2 + 1

    def test_vertex_order_does_not_matter(self) -> None:
        results = []
        pts = [(1.0, 1.0, 1.0), (7.0, 2.0, 1.0), (3.0, 6.0, 1.0)]
        for order in ((0, 1, 2), (2, 1, 0), (1, 2, 0), (1, 0, 2)):
            fb, zb = blank(8, 8)
            a, b, c = (pts[i] for i in order)
            fill_triangle(fb, zb, 8, 8, *a, *b, *c, RED)
            results.append(covered(fb, 8, 8))
        self.assertTrue(all(r == results[0] for r in results))
        self.assertGreater(len(results[0]), 10)

    def test_shared_edge_leaves_no_gap_and_no_overlap(self) -> None:
        # A square split along its diagonal must cover every pixel exactly once.
        w = h = 10
        fb, zb = blank(w, h)
        fill_triangle(fb, zb, w, h, 1.3, 1.7, 1, 8.6, 1.7, 1, 1.3, 8.2, 1, RED)
        first = covered(fb, w, h)
        fb2, zb2 = blank(w, h)
        fill_triangle(fb2, zb2, w, h, 8.6, 1.7, 1, 8.6, 8.2, 1, 1.3, 8.2, 1,
                      bytes((0, 255, 0)))
        second = covered(fb2, w, h)
        self.assertFalse(first & second, "triangles overlap on the shared edge")
        # Every pixel centre inside the rectangle belongs to exactly one.
        for y in range(h):
            for x in range(w):
                inside = 1.3 <= x + 0.5 < 8.6 and 1.7 <= y + 0.5 < 8.2
                if inside:
                    self.assertIn((x, y), first | second, (x, y))

    def test_nearer_triangle_wins_in_either_order(self) -> None:
        green = bytes((0, 255, 0))
        for near_first in (True, False):
            fb, zb = blank(10, 10)
            far = (0, 0, 0.1, 10, 0, 0.1, 0, 10, 0.1)
            near = (0, 0, 0.5, 10, 0, 0.5, 0, 10, 0.5)
            order = [(near, green), (far, RED)] if near_first \
                else [(far, RED), (near, green)]
            for tri, rgb in order:
                fill_triangle(fb, zb, 10, 10, *tri, rgb)
            i = (1 * 10 + 1) * 3
            self.assertEqual(bytes(fb[i:i + 3]), green, near_first)

    def test_partly_hidden_span_uses_per_pixel_test(self) -> None:
        # A nearer wall covers the left half; a farther big triangle is drawn
        # afterwards and must only show on the right.
        green = bytes((0, 255, 0))
        fb, zb = blank(12, 12)
        fill_triangle(fb, zb, 12, 12, 0, 0, 0.9, 6, 0, 0.9, 0, 12, 0.9, green)
        fill_triangle(fb, zb, 12, 12, 0, 0, 0.1, 24, 0, 0.1, 0, 24, 0.1, RED)
        left = bytes(fb[(1 * 12 + 1) * 3:(1 * 12 + 1) * 3 + 3])
        right = bytes(fb[(1 * 12 + 9) * 3:(1 * 12 + 9) * 3 + 3])
        self.assertEqual(left, green)
        self.assertEqual(right, RED)

    def test_slanted_depth_intersection(self) -> None:
        # Two triangles that cross: the visible color flips across the line.
        green = bytes((0, 255, 0))
        fb, zb = blank(20, 4)
        fill_triangle(fb, zb, 20, 4, 0, 0, 0.1, 20, 0, 0.5, 0, 4, 0.1, RED)
        fill_triangle(fb, zb, 20, 4, 0, 0, 0.5, 20, 0, 0.1, 0, 4, 0.5, green)
        row = [bytes(fb[(0 * 20 + x) * 3:(0 * 20 + x) * 3 + 3]) for x in range(20)]
        self.assertEqual(row[1], green)
        self.assertEqual(row[15], RED)    # (the triangle ends near x = 17.5)

    def test_offscreen_and_huge_triangles_are_safe(self) -> None:
        fb, zb = blank(8, 8)
        fill_triangle(fb, zb, 8, 8, -1e6, -1e6, 1, 1e6, -1e6, 1, 0, 1e6, 1, RED)
        self.assertEqual(len(covered(fb, 8, 8)), 64)   # covers the whole screen
        fb, zb = blank(8, 8)
        fill_triangle(fb, zb, 8, 8, 20, 20, 1, 30, 20, 1, 20, 30, 1, RED)
        fill_triangle(fb, zb, 8, 8, -30, 2, 1, -20, 2, 1, -25, 6, 1, RED)
        self.assertEqual(covered(fb, 8, 8), set())

    def test_degenerate_triangles_draw_nothing(self) -> None:
        fb, zb = blank(8, 8)
        fill_triangle(fb, zb, 8, 8, 1, 1, 1, 5, 5, 1, 3, 3, 1, RED)   # a line
        fill_triangle(fb, zb, 8, 8, 2, 2, 1, 2, 2, 1, 2, 2, 1, RED)   # a point
        fill_triangle(fb, zb, 8, 8, 0, 3, 1, 5, 3, 1, 8, 3, 1, RED)   # flat
        self.assertEqual(covered(fb, 8, 8), set())


# --------------------------------------------------------------------------- #
# Renderer                                                                    #
# --------------------------------------------------------------------------- #

def front_camera() -> Camera:
    return Camera(0, 0, 5)


class TestRenderer(unittest.TestCase):
    def test_size_validation(self) -> None:
        for bad in ((0, 5), (5, 0), (-1, 5), (2.5, 4), (True, 4)):
            with self.assertRaises(ValueError):
                Renderer(*bad)

    def test_setting_validation(self) -> None:
        r = Renderer(4, 4)
        with self.assertRaises(ValueError):
            r.set_light(0, 0, 0)
        with self.assertRaises(ValueError):
            r.set_light(float("nan"), 1, 1)
        with self.assertRaises(ValueError):
            r.set_ambient(1.5)
        with self.assertRaises(ValueError):
            r.set_ambient(True)

    def test_clear_fills_background_and_resets_depth(self) -> None:
        r = Renderer(6, 4)
        r.clear((10, 20, 30))
        self.assertEqual(r.pixel_at(0, 0), (10, 20, 30))
        self.assertEqual(r.pixel_at(5, 3), (10, 20, 30))
        self.assertEqual(len(r.pixels()), 6 * 4 * 3)
        c = cube(2)
        r.draw_mesh(c, front_camera())
        r.clear()
        self.assertEqual(r.pixel_at(3, 2), (10, 20, 30))
        self.assertTrue(all(z == 0.0 for z in r.zb))
        with self.assertRaises(ValueError):
            r.pixel_at(6, 0)

    def test_cube_is_drawn_in_the_middle_with_backfaces_culled(self) -> None:
        r = Renderer(80, 60)
        r.clear((0, 0, 0))
        c = cube(2)
        c.set_color((200, 100, 50))
        r.draw_mesh(c, front_camera())
        self.assertEqual(r.stats["triangles"], 12)
        # Head-on and centred: the side faces point away from the eye (they
        # are culled too), so only the +Z face (2 triangles) is drawn.
        self.assertEqual(r.stats["culled"], 10)
        self.assertEqual(r.stats["drawn"], 2)
        self.assertNotEqual(r.pixel_at(40, 30), (0, 0, 0))
        self.assertEqual(r.pixel_at(2, 2), (0, 0, 0))

    def test_three_quarter_view_shows_three_faces(self) -> None:
        r = Renderer(40, 40)
        r.clear()
        r.draw_mesh(cube(2), Camera(3, 3, 5))
        self.assertEqual((r.stats["culled"], r.stats["drawn"]), (6, 6))

    def test_winding_matches_the_engine_convention(self) -> None:
        # Seen from outside, every primitive shows its front faces; seen from
        # *inside* a closed shape nothing is drawn (all faces point away).
        for mesh in (cube(2), sphere(1, 12)):
            r = Renderer(40, 40)
            r.clear()
            r.draw_mesh(mesh, Camera(0, 0, 0.0001 + 0.0))  # camera inside
            r2 = Renderer(40, 40)
            r2.clear()
            r2.draw_mesh(mesh, Camera(0, 0, 6))
            self.assertGreater(r2.stats["drawn"], 0, mesh.name)
            self.assertEqual(r.stats["drawn"], 0, mesh.name)

    def test_plane_faces_up(self) -> None:
        p = plane(4, 4, 2)
        above, below = Renderer(30, 30), Renderer(30, 30)
        for r, cam in ((above, Camera(0, 3, 4)), (below, Camera(0, -3, 4))):
            r.clear()
            r.draw_mesh(p, cam)
        self.assertGreater(above.stats["drawn"], 0)
        self.assertEqual(below.stats["drawn"], 0)   # one-sided, seen from below

    def test_nothing_behind_the_camera_is_drawn(self) -> None:
        r = Renderer(30, 30)
        r.clear()
        c = cube(1)
        c.set_position(0, 0, 20)           # behind a camera at z = 5 looking -Z
        r.draw_mesh(c, front_camera())
        self.assertEqual(r.stats["drawn"], 0)
        self.assertEqual(r.pixel_at(15, 15), (0, 0, 0))

    def test_far_plane_rejects_distant_triangles(self) -> None:
        r = Renderer(30, 30)
        r.clear()
        c = cube(1)
        c.set_position(0, 0, -500)
        r.draw_mesh(c, front_camera())      # default far = 100
        self.assertEqual(r.stats["drawn"], 0)

    def test_near_plane_clipping_keeps_geometry_that_passes_the_camera(self) -> None:
        # A big floor under a camera that is flying just above it: triangles
        # cross the near plane and must be clipped, not dropped or garbled.
        r = Renderer(60, 40)
        r.clear((0, 0, 0))
        floor = plane(50, 50, 1)
        floor.set_color((100, 200, 100))
        cam = Camera(0, 1, 0)
        cam.look_at(0, 1, -10)
        r.draw_mesh(floor, cam)
        self.assertGreater(r.stats["clipped"], 0)
        self.assertNotEqual(r.pixel_at(30, 39), (0, 0, 0))     # ground below
        self.assertEqual(r.pixel_at(30, 0), (0, 0, 0))         # sky above

    def test_lighting_brighter_when_facing_the_light(self) -> None:
        c = cube(2)
        c.set_color((200, 200, 200))
        shades = {}
        for name, light in (("toward", (0, 0, 1)), ("away", (0, 0, -1))):
            r = Renderer(40, 40)
            r.set_ambient(0.2)
            r.set_light(*light)
            r.clear()
            r.draw_mesh(c, front_camera())
            shades[name] = r.pixel_at(20, 20)
        self.assertEqual(shades["toward"], (200, 200, 200))   # full brightness
        self.assertEqual(shades["away"], (40, 40, 40))        # ambient only

    def test_ambient_one_means_flat_color(self) -> None:
        r = Renderer(40, 40)
        r.set_ambient(1.0)
        r.set_light(0, 0, -1)
        c = cube(2)
        c.set_color((10, 120, 250))
        r.clear()
        r.draw_mesh(c, front_camera())
        self.assertEqual(r.pixel_at(20, 20), (10, 120, 250))

    def test_nearer_mesh_hides_farther_mesh_in_any_order(self) -> None:
        results = []
        for order in (0, 1):
            near, far = cube(2), cube(2)
            near.set_color((255, 0, 0))
            far.set_color((0, 0, 255))
            near.set_position(0, 0, 1)
            far.set_position(0, 0, -3)
            r = Renderer(40, 40)
            r.set_ambient(1.0)
            r.clear()
            for m in ([near, far] if order == 0 else [far, near]):
                r.draw_mesh(m, front_camera())
            results.append(r.pixels())
            self.assertEqual(r.pixel_at(20, 20), (255, 0, 0))
        self.assertEqual(results[0], results[1])

    def test_intersecting_meshes_are_depth_correct(self) -> None:
        # A sphere poking through a plane: both colors must show.
        ball, floor = sphere(1.5, 24), plane(8, 8, 1)
        ball.set_color((255, 0, 0))
        floor.set_color((0, 255, 0))
        r = Renderer(80, 60)
        r.set_ambient(1.0)
        r.clear()
        cam = Camera(0, 3, 6)
        r.render([ball, floor], cam)
        seen = {r.pixel_at(x, y) for x in range(80) for y in range(60)}
        self.assertIn((255, 0, 0), seen)
        self.assertIn((0, 255, 0), seen)

    def test_transform_changes_the_picture(self) -> None:
        r = Renderer(40, 40)
        c = cube(1)
        r.clear()
        r.draw_mesh(c, front_camera())
        centre = r.pixels()
        c.set_position(3, 0, 0)
        r.clear()
        r.draw_mesh(c, front_camera())
        self.assertNotEqual(centre, r.pixels())

    def test_render_accepts_any_iterable_and_counts_meshes(self) -> None:
        r = Renderer(20, 20)
        r.render((cube(1) for _ in range(3)), front_camera())
        self.assertEqual(r.stats["meshes"], 3)
        self.assertEqual(r.stats["triangles"], 36)

    def test_empty_mesh_and_degenerate_faces(self) -> None:
        r = Renderer(10, 10)
        r.clear()
        r.draw_mesh(Mesh([0, 0, 0, 1, 0, 0], []), front_camera())
        flat = Mesh([0, 0, 0, 1, 1, 1, 2, 2, 2], [0, 1, 2])   # collinear
        r.draw_mesh(flat, front_camera())
        self.assertEqual(r.stats["drawn"], 0)

    def test_deterministic(self) -> None:
        def frame() -> bytes:
            r = Renderer(50, 40)
            c = cube(2)
            c.set_rotation(0.4, 0.9, 0.1)
            r.render([c, sphere(0.8, 10)], Camera(1, 2, 6))
            return r.pixels()
        self.assertEqual(frame(), frame())

    def test_speed_sanity(self) -> None:
        """Not a benchmark - just guards against an accidental 100x slowdown."""
        r = Renderer(320, 240)
        floor, c = plane(12, 12, 1), cube(2)
        floor.set_position(0, -1.5, 0)
        cam = Camera(0, 2.5, 6)
        start = time.perf_counter()
        for i in range(10):
            c.set_rotation(i * 0.1, i * 0.2, 0)
            r.render([floor, c], cam)
        per_frame = (time.perf_counter() - start) / 10
        self.assertLess(per_frame, 0.25)


# --------------------------------------------------------------------------- #
# PNG encoder                                                                 #
# --------------------------------------------------------------------------- #

def decode_png(data: bytes):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, {}
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        (crc,) = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF
        chunks.setdefault(kind, b"")
        chunks[kind] += body
        pos += 12 + n
    w, h = struct.unpack(">II", chunks[b"IHDR"][:8])
    raw = zlib.decompress(chunks[b"IDAT"])
    rows = [raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)] for y in range(h)]
    return w, h, b"".join(rows)


class TestPng(unittest.TestCase):
    def test_round_trip(self) -> None:
        pixels = bytes(range(60))            # 5 x 4 image
        w, h, back = decode_png(encode_png(pixels, 5, 4))
        self.assertEqual((w, h, back), (5, 4, pixels))

    def test_bad_input(self) -> None:
        with self.assertRaises(ValueError):
            encode_png(b"\x00" * 5, 2, 2)
        with self.assertRaises(ValueError):
            encode_png(b"", 0, 1)


# --------------------------------------------------------------------------- #
# Backends                                                                    #
# --------------------------------------------------------------------------- #

class TestSvgBlit(unittest.TestCase):
    def test_blit_embeds_a_png_image(self) -> None:
        b = SvgBackend()
        b.open("t", 100, 60)
        b.clear(0, 0, 0)
        pixels = bytes((i * 7) % 256 for i in range(5 * 3 * 3))
        b.blit(pixels, 5, 3, 4)
        b.text(1, 1, "hi", 255, 255, 255)
        root = ET.fromstring(b.render())
        ns = "{http://www.w3.org/2000/svg}"
        images = root.findall(ns + "image")
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].get("width"), "20")
        self.assertEqual(images[0].get("height"), "12")
        href = images[0].get("{http://www.w3.org/1999/xlink}href")
        self.assertTrue(href.startswith("data:image/png;base64,"))
        w, h, back = decode_png(base64.b64decode(href.split(",", 1)[1]))
        self.assertEqual((w, h, back), (5, 3, pixels))
        # Drawing order is kept: the image comes before the text.
        tags = [e.tag for e in root]
        self.assertLess(tags.index(ns + "image"), tags.index(ns + "text"))

    def test_clear_forgets_blits(self) -> None:
        b = SvgBackend()
        b.blit(bytes(12), 2, 2, 1)
        b.clear(1, 2, 3)
        self.assertNotIn("<image", b.render())

    def test_image_is_encoded_lazily(self) -> None:
        b = SvgBackend()
        with mock.patch("vyrel.gfx.svg_backend.encode_png",
                        side_effect=AssertionError("encoded too early")):
            for _ in range(3):
                b.blit(bytes(12), 2, 2, 1)
                b.present()


class FakePhoto:
    made: list = []

    def __init__(self, **kw) -> None:
        self.kw, self.zoomed = kw, None
        FakePhoto.made.append(self)

    def zoom(self, x, y):
        z = FakePhoto(zoom_of=self)
        z.factor = (x, y)
        return z


class FakeCanvas2:
    def __init__(self, root, **kw) -> None:
        self.images, self.deleted = [], 0

    def pack(self): pass
    def delete(self, tag): self.deleted += 1
    def configure(self, **kw): pass
    def create_image(self, x, y, **kw): self.images.append((x, y, kw))


class FakeTk2:
    def title(self, t): pass
    def protocol(self, n, cb): pass
    def update_idletasks(self): pass
    def update(self): pass
    def destroy(self): pass


class TestTkBlit(unittest.TestCase):
    def setUp(self) -> None:
        FakePhoto.made = []
        mod = types.ModuleType("tkinter")
        mod.Tk, mod.Canvas, mod.PhotoImage = FakeTk2, FakeCanvas2, FakePhoto
        mod.TclError = type("TclError", (Exception,), {})
        p = mock.patch.dict(sys.modules, {"tkinter": mod})
        p.start()
        self.addCleanup(p.stop)

    def test_blit_sends_a_ppm_and_zooms(self) -> None:
        b = TkBackend()
        b.open("t", 8, 6)
        pixels = bytes(range(24))            # 4 x 2 image
        b.blit(pixels, 4, 2, 2)
        first = FakePhoto.made[0]
        self.assertEqual(first.kw["format"], "PPM")
        self.assertEqual(first.kw["data"], b"P6 4 2 255\n" + pixels)
        self.assertEqual(len(b._canvas.images), 1)
        x, y, kw = b._canvas.images[0]
        self.assertEqual((x, y, kw["anchor"]), (0, 0, "nw"))
        self.assertEqual(FakePhoto.made[1].factor, (2, 2))    # zoomed copy shown

    def test_no_zoom_at_scale_one_and_clear_releases_images(self) -> None:
        b = TkBackend()
        b.open("t", 8, 6)
        b.blit(bytes(12), 2, 2, 1)
        self.assertEqual(len(FakePhoto.made), 1)
        self.assertEqual(len(b._images), 1)
        b.clear(0, 0, 0)
        self.assertEqual(b._images, [])

    def test_blit_after_close_is_ignored(self) -> None:
        b = TkBackend()
        b.open("t", 8, 6)
        b.close()
        b.blit(bytes(12), 2, 2, 1)
        self.assertEqual(FakePhoto.made, [])


# --------------------------------------------------------------------------- #
# Vyrel-facing gfx3d functions                                                #
# --------------------------------------------------------------------------- #

class VyrelRenderCase(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = gfx_registry.use_svg_backend(max_frames=5)
        self.addCleanup(gfx_registry.reset_backend)

    def lines(self, src: str) -> list:
        return run("import gfx\nimport gfx3d\n" + src).strip().splitlines()

    def caught(self, body: str) -> str:
        indented = "\n".join("  " + ln for ln in body.splitlines())
        return run("import gfx\nimport gfx3d\ntry\n" + indented
                   + "\ncatch e\n  print(e)\nend\n").strip()


class TestVyrelRender(VyrelRenderCase):
    def test_render_draws_an_image_into_the_window(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 200, 100)\n"
            "let c = gfx3d.cube(2)\nlet cam = gfx3d.camera()\n"
            "gfx.clear(0, 0, 0)\ngfx3d.render([c], cam)\ngfx.present()\n")
        svg = self.backend.render()
        self.assertEqual(svg.count("<image"), 1)
        root = ET.fromstring(svg)
        img = root.find("{http://www.w3.org/2000/svg}image")
        # Default quality 2: a 200x100 window renders 100x50 pixels, shown 2x.
        self.assertEqual((img.get("width"), img.get("height")), ("200", "100"))
        href = img.get("{http://www.w3.org/1999/xlink}href")
        w, h, rgb = decode_png(base64.b64decode(href.split(",", 1)[1]))
        self.assertEqual((w, h), (100, 50))
        centre = rgb[(25 * 100 + 50) * 3:(25 * 100 + 50) * 3 + 3]
        self.assertNotEqual(centre, b"\x00\x00\x00")           # the cube

    def test_single_mesh_or_list(self) -> None:
        out = self.lines(
            "gfx.open(\"t\", 100, 100)\nlet c = gfx3d.cube()\n"
            "let cam = gfx3d.camera()\n"
            "gfx3d.render(c, cam)\nprint(gfx3d.stats().meshes)\n"
            "gfx3d.render([c, c, c], cam)\nprint(gfx3d.stats().meshes)\n"
            "gfx3d.render([], cam)\nprint(gfx3d.stats().meshes)\n")
        self.assertEqual(out, ["1", "3", "0"])

    def test_stats_fields(self) -> None:
        out = self.lines(
            "gfx.open(\"t\", 100, 100)\nlet c = gfx3d.cube(2)\n"
            "print(gfx3d.stats().triangles)\n"          # before any render
            "gfx3d.render([c], gfx3d.camera())\n"
            "let s = gfx3d.stats()\n"
            "print(s.triangles, s.culled, s.drawn, s.clipped, s.ms >= 0)\n")
        self.assertEqual(out, ["0", "12 10 2 0 true"])

    def test_quality_changes_render_resolution(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 120, 80)\n"
            "gfx3d.quality(4)\ngfx3d.render([gfx3d.cube()], gfx3d.camera())\n")
        href = re.search(r'base64,([^"]+)"', self.backend.render()).group(1)
        w, h, _ = decode_png(base64.b64decode(href))
        self.assertEqual((w, h), (30, 20))

    def test_background_light_and_ambient_settings(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 40, 40)\n"
            "gfx3d.background(1, 2, 3)\ngfx3d.ambient(1)\ngfx3d.light(0, 0, -1)\n"
            "let c = gfx3d.cube(2)\ngfx3d.set_color(c, 10, 20, 30)\n"
            "gfx3d.quality(1)\ngfx3d.render([c], gfx3d.camera())\n")
        href = re.search(r'base64,([^"]+)"', self.backend.render()).group(1)
        w, h, rgb = decode_png(base64.b64decode(href))
        self.assertEqual(rgb[:3], bytes((1, 2, 3)))                   # corner: sky
        mid = (20 * w + 20) * 3
        self.assertEqual(rgb[mid:mid + 3], bytes((10, 20, 30)))      # flat cube

    def test_text_drawn_after_render_stays_on_top(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 60, 60)\n"
            "gfx3d.render([gfx3d.cube()], gfx3d.camera())\n"
            "gfx.text(1, 1, \"fps\", \"white\")\n")
        root = ET.fromstring(self.backend.render())
        tags = [e.tag.split("}")[1] for e in root]
        self.assertLess(tags.index("image"), tags.index("text"))

    def test_save_image_writes_a_png(self) -> None:
        with TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "shot.png")
            run("import gfx\nimport gfx3d\ngfx.open(\"t\", 64, 48)\n"
                "gfx3d.quality(1)\ngfx3d.render([gfx3d.cube(2)], gfx3d.camera())\n"
                f"gfx3d.save_image(\"{path}\")\n")
            w, h, rgb = decode_png(Path(path).read_bytes())
        self.assertEqual((w, h), (64, 48))
        self.assertEqual(len(rgb), 64 * 48 * 3)


class TestVyrelRenderErrors(VyrelRenderCase):
    def test_needs_an_open_window(self) -> None:
        gfx_registry.reset_backend()
        gfx_registry.use_svg_backend(max_frames=2)      # never opened
        msg = self.caught("gfx3d.render([gfx3d.cube()], gfx3d.camera())")
        self.assertIn("open a window first", msg)

    def test_argument_types(self) -> None:
        self.assertIn("must be a camera", self.caught(
            "gfx.open(\"t\", 50, 50)\ngfx3d.render([gfx3d.cube()], 5)"))
        self.assertIn("must be a mesh", self.caught(
            "gfx.open(\"t\", 50, 50)\ngfx3d.render([gfx3d.cube(), 3], gfx3d.camera())"))
        self.assertIn("must be a mesh", self.caught(
            "gfx.open(\"t\", 50, 50)\ngfx3d.render(\"cube\", gfx3d.camera())"))

    def test_setting_errors_are_friendly(self) -> None:
        self.assertIn("light direction", self.caught("gfx3d.light(0, 0, 0)"))
        self.assertIn("0 to 1", self.caught("gfx3d.ambient(2)"))
        self.assertIn("1 to 8", self.caught("gfx3d.quality(0)"))
        self.assertIn("1 to 8", self.caught("gfx3d.quality(9)"))
        self.assertIn("must be", self.caught("gfx3d.quality(\"big\")"))
        self.assertIn("unknown color", self.caught("gfx3d.background(\"nope\")"))

    def test_camera_on_its_target_is_reported(self) -> None:
        msg = self.caught(
            "gfx.open(\"t\", 50, 50)\nlet cam = gfx3d.camera(0, 0, 0)\n"
            "gfx3d.render([gfx3d.cube()], cam)")
        self.assertIn("same", msg)

    def test_save_image_errors(self) -> None:
        self.assertIn("nothing has been rendered", self.caught(
            "gfx3d.save_image(\"x.png\")"))
        self.assertIn("must be text", self.caught("gfx3d.save_image(5)"))
        self.assertIn("could not write", self.caught(
            "gfx.open(\"t\", 20, 20)\ngfx3d.render([gfx3d.cube()], gfx3d.camera())\n"
            "gfx3d.save_image(\"/nonexistent_dir_vyrel/x.png\")"))


class TestEndToEndHeadless(unittest.TestCase):
    def test_example_programs_render_solid_frames(self) -> None:
        import subprocess
        root = Path(__file__).resolve().parent.parent
        with TemporaryDirectory() as tmp:
            for name in ("spinning_cube", "solar_system"):
                out = Path(tmp) / f"{name}.svg"
                res = subprocess.run(
                    [sys.executable, "-m", "vyrel", "--headless", "--frames", "4",
                     "--svg-out", str(out), str(root / "examples" / f"{name}.vyr")],
                    cwd=root, capture_output=True, text=True, timeout=120)
                self.assertEqual(res.returncode, 0, res.stderr)
                svg = out.read_text(encoding="utf-8")
                self.assertEqual(svg.count("<image"), 1, name)
                ET.fromstring(svg)


if __name__ == "__main__":
    unittest.main()
