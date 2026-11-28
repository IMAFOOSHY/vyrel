"""Phase 8: the Vyrel-facing `gfx3d` module (and new math helpers)."""

from __future__ import annotations

import io
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout

from vyrel import gfx as gfx_registry
from vyrel.interpreter import Interpreter
from vyrel.parser import parse

SVG = "{http://www.w3.org/2000/svg}"


def run(src: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
    return buf.getvalue()


def lines(src: str) -> list:
    return run("import gfx3d\n" + src).strip().splitlines()


def caught(body: str) -> str:
    indented = "\n".join("  " + ln for ln in body.splitlines())
    return run(f"import gfx3d\ntry\n{indented}\ncatch e\n  print(e)\nend\n").strip()


class TestShapesAndTypes(unittest.TestCase):
    def test_shapes_and_counts(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube(2)\n"
            "print(gfx3d.vertex_count(c), gfx3d.face_count(c), gfx3d.edge_count(c))\n"
            "let s = gfx3d.sphere(1, 12)\n"
            "print(gfx3d.vertex_count(s), gfx3d.face_count(s), gfx3d.edge_count(s))\n"
            "let p = gfx3d.plane(4, 4, 2)\n"
            "print(gfx3d.vertex_count(p), gfx3d.face_count(p), gfx3d.edge_count(p))\n"),
            ["8 12 12", "62 120 132", "9 8 12"])

    def test_default_arguments(self) -> None:
        self.assertEqual(lines(
            "print(gfx3d.vertex_count(gfx3d.cube()), gfx3d.vertex_count(gfx3d.sphere()),"
            " gfx3d.face_count(gfx3d.plane()))"), ["8 62 2"])

    def test_type_names_and_printing(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube()\nlet cam = gfx3d.camera()\n"
            "print(type(c), type(cam))\nprint(c)\nprint(\"{c}\")\n"),
            ["mesh camera", "<cube: 8 vertices, 12 triangles>",
             "<cube: 8 vertices, 12 triangles>"])

    def test_equality_is_identity(self) -> None:
        self.assertEqual(lines(
            "let a = gfx3d.cube()\nlet b = gfx3d.copy(a)\n"
            "print(a == a, a == b)"), ["true false"])

    def test_bad_shape_arguments(self) -> None:
        for body, want in [
            ("gfx3d.cube(0)", "cube size must be a positive number"),
            ("gfx3d.cube(\"big\")", "size must be a number"),
            ("gfx3d.sphere(1, 2)", "detail must be a whole number from 3 to 128"),
            ("gfx3d.sphere(1, 2.5)", "detail must be an integer"),
            ("gfx3d.plane(1, 1, 0)", "divisions"),
        ]:
            with self.subTest(body=body):
                self.assertIn(want, caught(body))

    def test_wrong_value_types_are_explained(self) -> None:
        self.assertIn("mesh must be a mesh", caught("gfx3d.move([1, 2, 3], 1, 1, 1)"))
        self.assertIn("got list", caught("gfx3d.move([1, 2, 3], 1, 1, 1)"))
        self.assertIn("camera must be a camera",
                      caught("gfx3d.camera_fov(gfx3d.cube(), 60)"))
        self.assertIn("got mesh", caught("gfx3d.camera_fov(gfx3d.cube(), 60)"))
        self.assertIn("got camera", caught("gfx3d.vertex_count(gfx3d.camera())"))


class TestMeshOperations(unittest.TestCase):
    def test_angles_are_in_degrees(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube(2)\n"
            "gfx3d.set_rotation(c, 0, 90, 0)\n"
            "print(gfx3d.vertices(c)[0])\nprint(gfx3d.get_rotation(c))\n"),
            ["[-1.0, -1.0, 1.0]", "[0.0, 90.0, 0.0]"])

    def test_position_move_scale_and_getters(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube(2)\n"
            "gfx3d.set_position(c, 1, 2, 3)\ngfx3d.move(c, 1, 1, 1)\n"
            "print(gfx3d.get_position(c))\n"
            "gfx3d.set_scale(c, 2)\nprint(gfx3d.get_scale(c))\n"
            "gfx3d.set_scale(c, 1, 2, 3)\nprint(gfx3d.get_scale(c))\n"
            "print(gfx3d.bounds(c))\n"),
            ["[2.0, 3.0, 4.0]", "[2.0, 2.0, 2.0]", "[1.0, 2.0, 3.0]",
             "[[1.0, 1.0, 1.0], [3.0, 5.0, 7.0]]"])

    def test_rotate_accumulates_degrees(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube()\ngfx3d.rotate(c, 0, 45, 0)\ngfx3d.rotate(c, 0, 45, 0)\n"
            "print(gfx3d.get_rotation(c))"), ["[0.0, 90.0, 0.0]"])

    def test_colors(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube()\n"
            "print(gfx3d.get_color(c))\n"
            "gfx3d.set_color(c, \"orange\")\nprint(gfx3d.get_color(c))\n"
            "gfx3d.set_color(c, 1, 2, 3)\nprint(gfx3d.get_color(c))\n"
            "gfx3d.set_color(c, [9, 8, 7])\nprint(gfx3d.get_color(c))\n"),
            ["[200, 200, 200]", "[255, 165, 0]", "[1, 2, 3]", "[9, 8, 7]"])
        self.assertIn("unknown color", caught('gfx3d.set_color(gfx3d.cube(), "nope")'))

    def test_vertices_faces_edges_normals(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube(2)\n"
            "print(len(gfx3d.vertices(c)), len(gfx3d.faces(c)), len(gfx3d.edges(c)),"
            " len(gfx3d.normals(c)))\n"
            "print(gfx3d.vertices(c)[6], gfx3d.faces(c)[0], gfx3d.edges(c)[0])\n"
            "print(gfx3d.normals(c)[0])\n"),
            ["8 12 12 12", "[1.0, 1.0, 1.0] [4, 5, 6] [0, 1]", "[0.0, 0.0, 1.0]"])

    def test_vertices_reflect_the_transform(self) -> None:
        self.assertEqual(lines(
            "let c = gfx3d.cube(2)\ngfx3d.set_position(c, 10, 0, 0)\n"
            "print(gfx3d.vertices(c)[0])"), ["[9.0, -1.0, -1.0]"])

    def test_copy_is_independent(self) -> None:
        self.assertEqual(lines(
            "let a = gfx3d.cube()\nlet b = gfx3d.copy(a)\n"
            "gfx3d.set_position(b, 5, 5, 5)\n"
            "print(gfx3d.get_position(a), gfx3d.get_position(b))"),
            ["[0.0, 0.0, 0.0] [5.0, 5.0, 5.0]"])

    def test_custom_mesh(self) -> None:
        self.assertEqual(lines(
            "let m = gfx3d.mesh([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]],"
            " [[0, 1, 2], [1, 3, 2]])\n"
            "print(m)\nprint(gfx3d.edge_count(m), gfx3d.normals(m)[0])\n"),
            ["<mesh: 4 vertices, 2 triangles>", "5 [0.0, 0.0, 1.0]"])
        self.assertEqual(lines(
            "let m = gfx3d.mesh([[0, 0, 0], [1, 0, 0]], [], [[0, 1]])\n"
            "print(gfx3d.edge_count(m))"), ["1"])

    def test_custom_mesh_errors(self) -> None:
        self.assertIn("refers to vertex 7",
                      caught("gfx3d.mesh([[0, 0, 0]], [[0, 0, 7]])"))
        self.assertIn("list of vertices", caught("gfx3d.mesh(1, 2)"))
        self.assertIn("lists of 3 numbers",
                      caught('gfx3d.mesh([["a", 0, 0]], [])'))
        self.assertIn("must have 3 numbers", caught("gfx3d.mesh([[0, 0]], [])"))

    def test_invalid_numbers_are_catchable(self) -> None:
        self.assertIn("scale", caught("gfx3d.set_scale(gfx3d.cube(), 1, 2)"))
        self.assertIn("number", caught('gfx3d.set_position(gfx3d.cube(), "a", 0, 0)'))


class TestTidyOutput(unittest.TestCase):
    def test_no_negative_zero_in_results(self) -> None:
        out = run(
            "import gfx3d\nlet c = gfx3d.cube(2)\n"
            "gfx3d.set_rotation(c, 0, 90, 0)\n"
            "print(gfx3d.vertices(c))\nprint(gfx3d.normals(c))\n"
            "print(gfx3d.get_rotation(c), gfx3d.get_position(c), gfx3d.bounds(c))\n"
            "print(gfx3d.project(gfx3d.camera(0, 0, 5), -0.0, 0, 0, 100, 100))\n")
        self.assertNotIn("-0.0", out)


class TestCamera(unittest.TestCase):
    def test_position_and_orbit(self) -> None:
        self.assertEqual(lines(
            "let cam = gfx3d.camera(1, 2, 3)\nprint(gfx3d.get_camera_position(cam))\n"
            "gfx3d.camera_position(cam, 0, 0, 5)\ngfx3d.camera_look_at(cam, 0, 0, 0)\n"
            "gfx3d.camera_orbit(cam, 90, 0, 5)\nprint(gfx3d.get_camera_position(cam))\n"
            "gfx3d.camera_orbit(cam, 0, 0)\nprint(gfx3d.get_camera_position(cam))\n"),
            ["[1.0, 2.0, 3.0]", "[5.0, 0.0, 0.0]", "[0.0, 0.0, 5.0]"])

    def test_camera_move_pans(self) -> None:
        self.assertEqual(lines(
            "let cam = gfx3d.camera(0, 0, 5)\ngfx3d.camera_move(cam, 1, 0, 0)\n"
            "print(gfx3d.get_camera_position(cam))\n"
            "print(gfx3d.project(cam, 1, 0, 0, 100, 100))\n"),
            ["[1.0, 0.0, 5.0]", "[50.0, 50.0, 5.0]"])

    def test_fov_is_in_degrees_and_validated(self) -> None:
        self.assertEqual(lines(
            "let cam = gfx3d.camera(0, 0, 5)\ngfx3d.camera_fov(cam, 90)\n"
            "print(gfx3d.project(cam, 1, 0, 0, 100, 100))"), ["[60.0, 50.0, 5.0]"])
        for bad in ("0", "180", "-5", "300"):
            self.assertIn("between 0 and 180",
                          caught(f"gfx3d.camera_fov(gfx3d.camera(), {bad})"))

    def test_project(self) -> None:
        self.assertEqual(lines(
            "let cam = gfx3d.camera()\n"
            "print(gfx3d.project(cam, 0, 0, 0, 640, 480))\n"
            "print(gfx3d.project(cam, 0, 0, 10, 640, 480))\n"
            "print(gfx3d.project(cam, 0, 0, 10, 640, 480) == nil)\n"),
            ["[320.0, 240.0, 5.0]", "nil", "true"])

    def test_look_at_same_point_is_catchable(self) -> None:
        out = caught("let cam = gfx3d.camera(1, 1, 1)\ngfx3d.camera_look_at(cam, 1, 1, 1)\n"
                     "gfx3d.wireframe(gfx3d.cube(), cam, 100, 100)")
        self.assertIn("same", out)


class TestWireframeAndDrawing(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = gfx_registry.use_svg_backend(max_frames=5)

    def tearDown(self) -> None:
        gfx_registry.reset_backend()

    def svg_lines(self):
        return ET.fromstring(self.backend.render()).findall(SVG + "line")

    def test_wireframe_returns_screen_segments(self) -> None:
        out = lines(
            "let c = gfx3d.cube(2)\nlet cam = gfx3d.camera(0, 0, 6)\n"
            "let w = gfx3d.wireframe(c, cam, 640, 480)\n"
            "print(len(w), len(w[0]))\n")
        self.assertEqual(out, ["12 4"])

    def test_draw_wireframe_draws_every_edge_in_mesh_color(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 320, 240)\n"
            "let c = gfx3d.cube(2)\ngfx3d.set_color(c, \"orange\")\n"
            "let cam = gfx3d.camera(0, 0, 6)\ngfx3d.draw_wireframe(c, cam)\n")
        drawn = self.svg_lines()
        self.assertEqual(len(drawn), 12)
        self.assertEqual({e.get("stroke") for e in drawn}, {"rgb(255,165,0)"})
        for e in drawn:                    # everything lands inside the 320x240 window
            self.assertTrue(0 < float(e.get("x1")) < 320)
            self.assertTrue(0 < float(e.get("y1")) < 240)

    def test_draw_wireframe_color_override_forms(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 100, 100)\n"
            "let c = gfx3d.plane(1, 1, 1)\nlet cam = gfx3d.camera(0, 3, 3)\n"
            "gfx3d.draw_wireframe(c, cam, \"red\")\n"
            "gfx3d.draw_wireframe(c, cam, 0, 255, 0)\n"
            "gfx3d.draw_wireframe(c, cam, [0, 0, 255])\n")
        strokes = [e.get("stroke") for e in self.svg_lines()]
        self.assertEqual(set(strokes), {"rgb(255,0,0)", "rgb(0,255,0)", "rgb(0,0,255)"})
        self.assertEqual(len(strokes), 3 * 4)

    def test_draw_before_open_explains_itself(self) -> None:
        out = caught("gfx3d.draw_wireframe(gfx3d.cube(), gfx3d.camera())")
        self.assertIn("open a window first", out)

    def test_hidden_object_draws_nothing(self) -> None:
        run("import gfx\nimport gfx3d\ngfx.open(\"t\", 100, 100)\n"
            "let c = gfx3d.cube()\ngfx3d.set_position(c, 0, 0, 50)\n"
            "gfx3d.draw_wireframe(c, gfx3d.camera())\n")
        self.assertEqual(self.svg_lines(), [])

    def test_a_scene_loop_runs_and_moves(self) -> None:
        out = run(
            "import gfx\nimport gfx3d\ngfx.open(\"t\", 200, 200)\n"
            "let c = gfx3d.cube(2)\nlet cam = gfx3d.camera(0, 0, 6)\nlet n = 0\n"
            "while not gfx.closed() do\n  n += 1\n  gfx3d.rotate(c, 0, 30, 0)\n"
            "  gfx.clear(\"black\")\n  gfx3d.draw_wireframe(c, cam, \"white\")\n"
            "  gfx.present()\nend\nprint(n, gfx3d.get_rotation(c))\n")
        self.assertEqual(out.strip(), "5 [0.0, 150.0, 0.0]")
        self.assertEqual(len(self.svg_lines()), 12)


class TestMathAdditions(unittest.TestCase):
    def test_radians_degrees_lerp(self) -> None:
        out = run("import math\nprint(math.radians(180) == math.pi, math.degrees(math.pi),"
                  " math.lerp(10, 20, 0.25), math.lerp(0, 1, 2))\n")
        self.assertEqual(out.strip(), "true 180.0 12.5 2.0")

    def test_bad_arguments_are_catchable(self) -> None:
        out = run('import math\ntry\n  math.radians("x")\ncatch e\n  print(e)\nend\n')
        self.assertIn("must be a number", out)


if __name__ == "__main__":
    unittest.main()
