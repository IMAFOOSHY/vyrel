"""Phase 7: colors, SVG backend, extended `gfx` facade, headless CLI."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path

from vyrel import gfx as gfx_registry
from vyrel.errors import VyrelRuntimeError
from vyrel.gfx import colors
from vyrel.gfx.svg_backend import SvgBackend
from vyrel.interpreter import Interpreter
from vyrel.parser import parse

ROOT = Path(__file__).resolve().parent.parent
SVG = "{http://www.w3.org/2000/svg}"


def run(src: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
    return buf.getvalue()


class TestColors(unittest.TestCase):
    def test_names_hex_and_lists(self) -> None:
        self.assertEqual(colors.parse_color("Orange"), (255, 165, 0))
        self.assertEqual(colors.parse_color("#ff8800"), (255, 136, 0))
        self.assertEqual(colors.parse_color("#f80"), (255, 136, 0))
        self.assertEqual(colors.parse_color([1, 2, 3]), (1, 2, 3))
        self.assertEqual(colors.parse_color((9.4, 9.6, 0)), (9, 10, 0))

    def test_numbers_are_clamped(self) -> None:
        self.assertEqual(colors.color_from_args([-5, 300, 127.5]), (0, 255, 128))

    def test_color_from_args_shapes(self) -> None:
        self.assertEqual(colors.color_from_args(["red"]), (255, 0, 0))
        self.assertEqual(colors.color_from_args([]) if False else
                         colors.color_from_args([], (1, 1, 1)), (1, 1, 1))
        with self.assertRaises(colors.ColorError):
            colors.color_from_args([])
        with self.assertRaises(colors.ColorError):
            colors.color_from_args([1, 2])

    def test_bad_colors_explain_themselves(self) -> None:
        for bad in ("nonsense", "#12", "#gggggg", [1, 2], None, 5, {"r": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(colors.ColorError):
                    colors.parse_color(bad)
        with self.assertRaises(colors.ColorError):
            colors.clamp_byte("12")
        with self.assertRaises(colors.ColorError):
            colors.clamp_byte(float("nan"))

    def test_hsv_mix_brightness_hex(self) -> None:
        self.assertEqual(colors.hsv_to_rgb(0), (255, 0, 0))
        self.assertEqual(colors.hsv_to_rgb(120), (0, 255, 0))
        self.assertEqual(colors.hsv_to_rgb(480), colors.hsv_to_rgb(120))
        self.assertEqual(colors.mix((0, 0, 0), (200, 100, 50), 0.5), (100, 50, 25))
        self.assertEqual(colors.mix((0, 0, 0), (255, 255, 255), 9), (255, 255, 255))
        self.assertEqual(colors.scale_brightness((100, 200, 10), 2), (200, 255, 20))
        self.assertEqual(colors.to_hex((255, 136, 0)), "#ff8800")


class TestSvgBackend(unittest.TestCase):
    def make(self, frames: int = 3) -> SvgBackend:
        b = SvgBackend(max_frames=frames)
        b.open("My <Title>", 200, 100)
        return b

    def test_renders_well_formed_svg_for_every_primitive(self) -> None:
        b = self.make()
        b.clear(1, 2, 3)
        b.pixel(1, 2, 9, 9, 9)
        b.line(0, 0, 10.5, 10, 255, 0, 0)
        b.rect(1, 1, 5, 5, 0, 255, 0)
        b.rect(1, 1, 5, 5, 0, 255, 0, fill=False)
        b.circle(20, 20, 5, 0, 0, 255)
        b.circle(20, 20, 5, 0, 0, 255, fill=False)
        b.polygon([(0, 0), (10, 0), (5, 8)], 7, 7, 7)
        b.text(3, 3, "a < b & c", 255, 255, 255)
        root = ET.fromstring(b.render())
        tags = [e.tag.replace(SVG, "") for e in root]
        self.assertEqual(tags, ["title", "rect", "rect", "line", "rect", "rect",
                                "circle", "circle", "polygon", "text"])
        self.assertEqual(root.get("width"), "200")
        self.assertEqual(root.find(SVG + "title").text, "My <Title>")
        self.assertEqual(root.find(SVG + "text").text, "a < b & c")

    def test_clear_resets_the_frame_and_sets_background(self) -> None:
        b = self.make()
        b.line(0, 0, 1, 1, 1, 1, 1)
        b.clear(10, 20, 30)
        root = ET.fromstring(b.render())
        self.assertEqual(root.find(SVG + "line"), None)
        self.assertEqual(root.findall(SVG + "rect")[0].get("fill"), "rgb(10,20,30)")

    def test_closes_after_max_frames(self) -> None:
        b = self.make(frames=2)
        self.assertFalse(b.closed())
        b.present()
        self.assertFalse(b.closed())
        b.present()
        self.assertTrue(b.closed())
        self.assertEqual(b.frames_presented(), 2)

    def test_unopened_backend_reports_zero_size_and_closed(self) -> None:
        b = SvgBackend()
        self.assertEqual((b.width(), b.height()), (0, 0))
        self.assertTrue(b.closed())
        self.assertFalse(b.was_opened())

    def test_drawing_before_open_opens_a_default_window(self) -> None:
        b = SvgBackend()
        b.line(0, 0, 1, 1, 1, 1, 1)
        self.assertTrue(b.was_opened())
        self.assertEqual((b.width(), b.height()), (640, 480))

    def test_number_formatting_is_compact(self) -> None:
        b = self.make()
        b.line(1.0, 2.50, 3.126, 4, 0, 0, 0)
        self.assertIn('x1="1" y1="2.5" x2="3.13" y2="4"', b.render())

    def test_delay_and_poll_never_wait(self) -> None:
        b = self.make()
        b.delay(10_000)   # would hang the test if it actually slept
        b.poll()

    def test_save_writes_the_file(self) -> None:
        b = self.make()
        with tempfile.TemporaryDirectory() as tmp:
            target = b.save(str(Path(tmp) / "x.svg"))
            self.assertTrue(ET.parse(target).getroot().tag.endswith("svg"))


class TestGfxFacade(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = gfx_registry.use_svg_backend(max_frames=5)

    def tearDown(self) -> None:
        gfx_registry.reset_backend()

    def svg(self):
        return ET.fromstring(self.backend.render())

    def test_colors_may_be_rgb_name_hex_or_list(self) -> None:
        run('import gfx\ngfx.open("t", 50, 50)\n'
            'gfx.line(0, 0, 9, 9, 255, 0, 0)\n'
            'gfx.line(0, 0, 9, 9, "lime")\n'
            'gfx.line(0, 0, 9, 9, "#0000ff")\n'
            'gfx.line(0, 0, 9, 9, [1, 2, 3])\n')
        strokes = [e.get("stroke") for e in self.svg().findall(SVG + "line")]
        self.assertEqual(strokes, ["rgb(255,0,0)", "rgb(0,255,0)",
                                   "rgb(0,0,255)", "rgb(1,2,3)"])

    def test_defaults_black_clear_and_white_text(self) -> None:
        run('import gfx\ngfx.open("t", 50, 50)\ngfx.clear()\ngfx.text(1, 1, "hi")\n')
        root = self.svg()
        self.assertEqual(root.findall(SVG + "rect")[0].get("fill"), "rgb(0,0,0)")
        self.assertEqual(root.find(SVG + "text").get("fill"), "rgb(255,255,255)")

    def test_filled_and_outline_shapes(self) -> None:
        run('import gfx\ngfx.open("t", 50, 50)\n'
            'gfx.rect(1, 1, 4, 4, "red")\ngfx.rect_outline(1, 1, 4, 4, "red")\n'
            'gfx.circle(5, 5, 3, "red")\ngfx.circle_outline(5, 5, 3, "red")\n'
            'gfx.polygon([[0,0],[5,0],[0,5]], "red")\n'
            'gfx.polygon_outline([[0,0],[5,0],[0,5]], "red")\n')
        root = self.svg()
        fills = [e.get("fill") for e in root if e.tag != SVG + "title"][1:]
        self.assertEqual(fills, ["rgb(255,0,0)", "none"] * 3)

    def test_fractional_coordinates_are_kept(self) -> None:
        run('import gfx\ngfx.open("t", 50, 50)\ngfx.circle(10.25, 3, 2.5, "red")\n')
        c = self.svg().find(SVG + "circle")
        self.assertEqual((c.get("cx"), c.get("cy"), c.get("r")), ("10.25", "3", "2.5"))

    def test_coordinates_are_zero_based(self) -> None:
        run('import gfx\ngfx.open("t", 50, 50)\ngfx.pixel(0, 0, "white")\n')
        pix = [e for e in self.svg().findall(SVG + "rect")][-1]
        self.assertEqual((pix.get("x"), pix.get("y")), ("0", "0"))

    def test_color_helpers_return_lists(self) -> None:
        out = run('import gfx\n'
                  'print(gfx.rgb(1, 2, 300), gfx.color("orange"), gfx.hex("lime"))\n'
                  'print(gfx.mix("black", "white", 0.5), gfx.hsv(120), '
                  'gfx.brighten([100, 100, 100], 2))\n'
                  'print(len(gfx.color_names()) > 10)\n')
        self.assertEqual(out.splitlines(), [
            "[1, 2, 255] [255, 165, 0] #00ff00",
            "[128, 128, 128] [0, 255, 0] [200, 200, 200]",
            "true"])

    def test_closed_loop_ends_by_itself_in_headless_mode(self) -> None:
        out = run('import gfx\ngfx.open("t", 50, 50)\nlet n = 0\n'
                  'while not gfx.closed() do\n  n += 1\n  gfx.present()\nend\nprint(n)\n')
        self.assertEqual(out.strip(), "5")

    def test_width_and_height(self) -> None:
        out = run('import gfx\ngfx.open("t", 123, 45)\nprint(gfx.width(), gfx.height())\n')
        self.assertEqual(out.strip(), "123 45")

    def test_bad_arguments_give_clear_catchable_errors(self) -> None:
        cases = [
            ('gfx.line(0, 0, 1, 1)', "a color is needed"),
            ('gfx.line(0, 0, 1, 1, "nope")', "unknown color"),
            ('gfx.line("a", 0, 1, 1, "red")', "x1 must be a number"),
            ('gfx.polygon([[0, 0], [1, 1]], "red")', "at least 3 points"),
            ('gfx.polygon([[0, 0], [1, 1], 5], "red")', "polygon point 2"),
            ('gfx.line(0, 0, 1, 1, 1, 2)', "three numbers"),
            ('gfx.open("t", 0, 10)', "at least 1"),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                out = run('import gfx\ntry\n  ' + body + '\ncatch e\n  print(e)\nend\n')
                self.assertIn(expected, out)

    def test_open_ignored_if_already_open(self) -> None:
        run('import gfx\ngfx.open("a", 100, 100)\ngfx.open("b", 5, 5)\n')
        self.assertEqual(self.backend.width(), 100)


class TestHeadlessCli(unittest.TestCase):
    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "vyrel", *args], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", timeout=60)

    def program(self, tmp: str, body: str) -> str:
        path = Path(tmp) / "p.vyr"
        path.write_text(body, encoding="utf-8")
        return str(path)

    LOOP = ('import gfx\ngfx.open("t", 80, 60)\nlet n = 0\n'
            'while not gfx.closed() do\n  gfx.clear("navy")\n'
            '  gfx.circle(10 + n, 30, 5, "red")\n  n += 1\n  gfx.present()\nend\n'
            'print("frames:", n)\n')

    def test_headless_runs_n_frames_and_saves_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.svg"
            r = self.cli("--headless", "--frames", "7", "--svg-out", str(out),
                         self.program(tmp, self.LOOP))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "frames: 7")
            self.assertIn("saved", r.stderr)
            circle = ET.parse(out).getroot().find(SVG + "circle")
            self.assertEqual(circle.get("cx"), "16")   # drawn on the 7th frame

    def test_default_is_60_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = self.cli("--headless", "--svg-out", str(Path(tmp) / "a.svg"),
                         self.program(tmp, self.LOOP))
            self.assertEqual(r.stdout.strip(), "frames: 60")

    def test_frames_alone_implies_headless(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = self.cli("--frames", "2", "--svg-out", str(Path(tmp) / "a.svg"),
                         self.program(tmp, self.LOOP))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "frames: 2")

    def test_program_that_never_opens_a_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "none.svg"
            r = self.cli("--headless", "--svg-out", str(out),
                         self.program(tmp, 'print("hi")\n'))
            self.assertEqual(r.returncode, 0)
            self.assertFalse(out.exists())
            self.assertIn("never opened a window", r.stderr)

    def test_runtime_error_still_saves_and_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "e.svg"
            r = self.cli("--headless", "--svg-out", str(out), self.program(
                tmp, 'import gfx\ngfx.open("t", 10, 10)\ngfx.clear("red")\nprint(1 / 0)\n'))
            self.assertEqual(r.returncode, 1)
            self.assertIn("divide by zero", r.stderr)
            self.assertTrue(out.exists())

    def test_bad_option_usage(self) -> None:
        self.assertEqual(self.cli("--frames", "0", "x.vyr").returncode, 2)
        self.assertEqual(self.cli("--frames", "abc", "x.vyr").returncode, 2)
        self.assertEqual(self.cli("--frames").returncode, 2)
        self.assertEqual(self.cli("--svg-out").returncode, 2)
        self.assertEqual(self.cli("--nope", "x.vyr").returncode, 2)
        self.assertEqual(self.cli("--headless").returncode, 2)
        # Phase 11: a second word is a program argument, not a usage error,
        # so this runs "a.vyr" (which does not exist) and fails with exit 1.
        self.assertEqual(self.cli("a.vyr", "b.vyr").returncode, 1)

    def test_unwritable_svg_path_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = self.cli("--headless", "--svg-out", str(Path(tmp) / "no" / "x.svg"),
                         self.program(tmp, self.LOOP))
            self.assertEqual(r.returncode, 1)
            self.assertIn("cannot write SVG", r.stderr)

    def test_help_mentions_the_new_flags(self) -> None:
        out = self.cli("--help").stdout
        for flag in ("--headless", "--frames", "--svg-out"):
            self.assertIn(flag, out)


if __name__ == "__main__":
    unittest.main()
