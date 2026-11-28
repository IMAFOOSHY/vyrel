"""Every example must run.  Graphics examples run headless (no Tk needed)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
SVG_NS = "{http://www.w3.org/2000/svg}"


def _is_graphics(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    return any(line.strip() in ("import gfx", "import gfx3d")
               for line in text.splitlines())


def _run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "vyrel", *args], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", timeout=120,
        # Examples may call input(); an empty stdin makes them stop politely
        # instead of waiting on a terminal.
        stdin=subprocess.DEVNULL,
    )


class TestExamples(unittest.TestCase):
    def test_examples_exist(self) -> None:
        self.assertTrue(list(EXAMPLES.glob("*.vyr")))

    def test_every_example_parses(self) -> None:
        from vyrel.parser import parse
        for path in sorted(EXAMPLES.glob("*.vyr")):
            with self.subTest(example=path.name):
                parse(path.read_text(encoding="utf-8"))

    def test_non_graphics_examples_run_cleanly(self) -> None:
        for path in sorted(EXAMPLES.glob("*.vyr")):
            if _is_graphics(path):
                continue
            with self.subTest(example=path.name):
                result = _run([str(path)])
                self.assertEqual(
                    result.returncode, 0,
                    msg=f"{path.name} failed:\n{result.stderr}",
                )
                self.assertTrue(result.stdout.strip())

    def test_graphics_examples_run_headless_and_write_valid_svg(self) -> None:
        graphics = [p for p in sorted(EXAMPLES.glob("*.vyr")) if _is_graphics(p)]
        self.assertGreaterEqual(len(graphics), 4)
        with tempfile.TemporaryDirectory() as tmp:
            for path in graphics:
                with self.subTest(example=path.name):
                    out = Path(tmp) / (path.stem + ".svg")
                    result = _run(["--headless", "--frames", "3",
                                   "--svg-out", str(out), str(path)])
                    self.assertEqual(
                        result.returncode, 0,
                        msg=f"{path.name} failed:\n{result.stderr}",
                    )
                    root = ET.parse(out).getroot()
                    self.assertEqual(root.tag, SVG_NS + "svg")
                    shapes = [e for e in root if e.tag != SVG_NS + "title"]
                    self.assertGreater(len(shapes), 2, "nothing was drawn")


if __name__ == "__main__":
    unittest.main()
