"""Phase 10: polish - every example is documented, runs headless, and the 3D
examples stay fast enough.  No display needed."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "examples").glob("*.vyr"))
SOLID_3D = ("spinning_cube", "solar_system", "terrain")


def run_headless(path: Path, frames: int, out: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "vyrel", "--headless", "--frames", str(frames),
         "--svg-out", str(out), str(path)],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class TestExamplesPolish(unittest.TestCase):
    def test_every_example_has_a_header_comment(self) -> None:
        for p in EXAMPLES:
            with self.subTest(example=p.name):
                self.assertTrue(p.read_text(encoding="utf-8").lstrip().startswith("#"))

    def test_every_example_is_listed_in_the_examples_readme(self) -> None:
        readme = (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
        for p in EXAMPLES:
            with self.subTest(example=p.name):
                self.assertIn(p.name, readme)

    def test_graphics_examples_say_how_to_run_headless(self) -> None:
        for p in EXAMPLES:
            text = p.read_text(encoding="utf-8")
            if "import gfx" in text and p.stem in SOLID_3D:
                with self.subTest(example=p.name):
                    self.assertIn("--headless", text)

    def test_terrain_draws_land_water_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "t.svg"
            res = run_headless(ROOT / "examples" / "terrain.vyr", 3, out)
            self.assertEqual(res.returncode, 0, res.stderr)
            svg = out.read_text(encoding="utf-8")
        self.assertEqual(svg.count("<image"), 1)
        self.assertIn("triangles drawn", svg)
        self.assertIsNotNone(re.search(r"data:image/png;base64,", svg))

    def test_solid_examples_are_fast_enough_headless(self) -> None:
        """Interpreter + engine per frame; generous limit so slow CI passes
        but a 10x regression does not."""
        frames = 20
        with tempfile.TemporaryDirectory() as tmp:
            for name in SOLID_3D:
                with self.subTest(example=name):
                    start = time.perf_counter()
                    res = run_headless(ROOT / "examples" / f"{name}.vyr",
                                       frames, Path(tmp) / f"{name}.svg")
                    elapsed = time.perf_counter() - start
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertLess(elapsed / frames, 0.15)


if __name__ == "__main__":
    unittest.main()
