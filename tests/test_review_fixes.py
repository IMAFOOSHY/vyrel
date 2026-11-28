"""Regression tests for the Phase 6 review fixes (2026-11-27).

Covers: try/catch of runtime errors, specific index messages, line numbers on
every runtime error, friendly Tk-missing error, global collection helpers, and
0-based graphics coordinates.  No display, network, or Tk is required.
"""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from vyrel import gfx as gfx_registry
from vyrel.errors import VyrelRuntimeError
from vyrel.interpreter import Interpreter
from vyrel.parser import parse


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
    return buf.getvalue()


def run_error(src: str) -> VyrelRuntimeError:
    with redirect_stdout(io.StringIO()):
        try:
            Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
        except VyrelRuntimeError as err:
            return err
    raise AssertionError("expected a VyrelRuntimeError")


def caught(body: str) -> str:
    """Run `body` inside try/catch and return what `catch e` received."""
    indented = "\n".join("  " + ln for ln in body.splitlines())
    out = run_capture(f"try\n{indented}\ncatch e\n  print(e)\nend\n")
    return out.strip()


class TestTryCatchRuntimeErrors(unittest.TestCase):
    def test_divide_by_zero_is_catchable(self) -> None:
        self.assertEqual(caught("print(1 / 0)"), "line 2: cannot divide by zero")

    def test_type_error_is_catchable(self) -> None:
        self.assertIn("cannot add", caught('print("a" + 1)'))

    def test_undefined_variable_is_catchable(self) -> None:
        self.assertIn("undefined variable 'nope'", caught("print(nope)"))

    def test_const_reassignment_is_catchable(self) -> None:
        out = run_capture(
            "const K = 1\ntry\n  K = 2\ncatch e\n  print(e)\nend\n"
        )
        self.assertIn("cannot reassign constant 'K'", out)

    def test_bad_builtin_argument_is_catchable(self) -> None:
        self.assertIn("min()", caught("print(min([]))"))

    def test_stack_overflow_is_catchable(self) -> None:
        out = run_capture(
            "fn f(n)\n  return f(n + 1)\nend\n"
            "try\n  f(0)\ncatch e\n  print(e)\nend\n"
        )
        self.assertIn("maximum call depth", out)

    def test_throw_still_passes_value_unchanged(self) -> None:
        self.assertEqual(caught('throw "boom"'), "boom")
        out = run_capture(
            'try\n  throw {"code": 7}\ncatch e\n  print(e.code)\nend\n'
        )
        self.assertEqual(out.strip(), "7")

    def test_finally_runs_after_caught_runtime_error(self) -> None:
        out = run_capture(
            "try\n  print(1 / 0)\ncatch e\n  print(\"c\")\n"
            "finally\n  print(\"f\")\nend\n"
        )
        self.assertEqual(out.split(), ["c", "f"])

    def test_two_catches_with_same_name_in_one_scope(self) -> None:
        out = run_capture(
            "try\n  print(1 / 0)\ncatch e\n  print(\"one\")\nend\n"
            "try\n  print(1 / 0)\ncatch e\n  print(\"two\")\nend\n"
        )
        self.assertEqual(out.split(), ["one", "two"])

    def test_error_inside_callback_is_catchable(self) -> None:
        self.assertIn(
            "cannot divide by zero",
            caught("map([1], fn(x) => 1 / 0)"),
        )

    def test_uncaught_runtime_error_still_propagates(self) -> None:
        err = run_error("print(1 / 0)")
        self.assertIn("divide by zero", err.message)


class TestIndexMessages(unittest.TestCase):
    def test_list_out_of_range(self) -> None:
        err = run_error("print([1, 2, 3][5])")
        self.assertEqual(
            err.message, "index 5 is out of range (list has 3 items)"
        )

    def test_singular_item(self) -> None:
        err = run_error("print([1][4])")
        self.assertIn("list has 1 item)", err.message)

    def test_string_out_of_range(self) -> None:
        err = run_error('print("abc"[10])')
        self.assertIn("string has 3 characters", err.message)

    def test_missing_dict_key(self) -> None:
        err = run_error('let d = {"a": 1}\nprint(d["zz"])')
        self.assertEqual(err.message, 'key "zz" not found in dict')

    def test_non_int_list_index(self) -> None:
        err = run_error('print([1, 2]["a"])')
        self.assertIn("list index must be an int, not str", err.message)

    def test_index_assignment_out_of_range(self) -> None:
        err = run_error("let xs = [1]\nxs[5] = 2")
        self.assertIn("out of range", err.message)

    def test_string_item_assignment_explained(self) -> None:
        err = run_error('let s = "abc"\ns[0] = "x"')
        self.assertIn("strings can't be changed by index", err.message)

    def test_negative_index_still_works(self) -> None:
        self.assertEqual(run_capture("print([1, 2, 3][-1])").strip(), "3")


class TestErrorPositions(unittest.TestCase):
    def test_undefined_variable_has_line_and_column(self) -> None:
        err = run_error("let a = 1\nprint(missing)")
        self.assertEqual(err.line, 2)
        self.assertEqual(err.column, 7)

    def test_assignment_to_undefined_has_line_and_hint(self) -> None:
        err = run_error("x = 5")
        self.assertEqual(err.line, 1)
        self.assertIn("did you forget 'let'", err.message)

    def test_const_reassignment_has_line(self) -> None:
        err = run_error("const K = 1\nK = 2")
        self.assertEqual(err.line, 2)

    def test_call_depth_error_has_line(self) -> None:
        err = run_error("fn f()\n  return f()\nend\nf()")
        self.assertIsNotNone(err.line)

    def test_existing_position_is_not_overwritten(self) -> None:
        err = run_error("let xs = [1]\n\nprint(xs[9])")
        self.assertEqual(err.line, 3)


class TestGlobalCollectionHelpers(unittest.TestCase):
    def test_common_helpers_need_no_import(self) -> None:
        out = run_capture(
            "let xs = [3, 1, 2]\npush(xs, 0)\n"
            "print(len(xs), first(xs), last(xs))\n"
            "print(sort(xs))\n"
            'print(has({"a": 1}, "a"))\n'
            "print(map(xs, fn(x) => x * 2))\n"
        )
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "4 3 0")
        self.assertEqual(lines[1], "[0, 1, 2, 3]")
        self.assertEqual(lines[2], "true")
        self.assertEqual(lines[3], "[6, 2, 4, 0]")

    def test_user_can_shadow_helper_names(self) -> None:
        out = run_capture("let values = [1, 2]\nprint(values)\n")
        self.assertEqual(out.strip(), "[1, 2]")

    def test_module_import_still_works(self) -> None:
        out = run_capture(
            "import collections\nlet xs = []\ncollections.push(xs, 1)\nprint(xs)\n"
        )
        self.assertEqual(out.strip(), "[1]")

    def test_from_import_still_works(self) -> None:
        out = run_capture(
            "from collections import push, get\nlet xs = []\npush(xs, 2)\nprint(xs)\n"
        )
        self.assertEqual(out.strip(), "[2]")


class _RecordingBackend:
    """Headless stand-in for the Tk backend that records calls."""

    def __init__(self) -> None:
        self.calls: list = []

    def open(self, title, width, height): self.calls.append(("open", width, height))
    def clear(self, r, g, b): self.calls.append(("clear", r, g, b))
    def pixel(self, x, y, r, g, b): self.calls.append(("pixel", x, y))
    def line(self, *a): self.calls.append(("line",) + a)
    def rect(self, *a, fill=True): self.calls.append(("rect",) + a)
    def text(self, *a): self.calls.append(("text",) + a)
    def present(self): pass
    def poll(self): pass
    def closed(self): return False
    def delay(self, ms): pass
    def width(self): return 640
    def height(self): return 480
    def close(self): pass


class _NoTkBackend(_RecordingBackend):
    def open(self, title, width, height):
        raise ModuleNotFoundError("No module named 'tkinter'")


class TestGraphics(unittest.TestCase):
    def tearDown(self) -> None:
        gfx_registry.reset_backend()

    def test_coordinates_are_zero_based_and_unshifted(self) -> None:
        backend = _RecordingBackend()
        gfx_registry.set_backend(backend)
        run_capture(
            'import gfx\ngfx.open("t", 640, 480)\n'
            "gfx.pixel(0, 0, 255, 255, 255)\ngfx.pixel(639, 479, 1, 2, 3)\n"
        )
        self.assertIn(("pixel", 0, 0), backend.calls)
        self.assertIn(("pixel", 639, 479), backend.calls)

    def test_missing_tk_gives_friendly_error(self) -> None:
        gfx_registry.set_backend(_NoTkBackend())
        err = run_error('import gfx\ngfx.open("t", 10, 10)\n')
        self.assertIn("Tk", err.message)
        self.assertIn("sudo pacman -S tk", err.message)
        self.assertIn("python3-tk", err.message)
        self.assertEqual(err.line, 2)

    def test_missing_tk_is_catchable(self) -> None:
        gfx_registry.set_backend(_NoTkBackend())
        out = run_capture(
            'import gfx\ntry\n  gfx.open("t", 10, 10)\ncatch e\n  print("ok")\nend\n'
        )
        self.assertEqual(out.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
