"""Regression tests for the Phase 11 audit fixes (2026-11-28).

Each test pins a bug that used to leak a Python traceback, a raw Python
repr, or a wrong answer: arithmetic edge cases, bool-vs-number mixups,
unfriendly printing of functions, huge ranges/repeats, unreadable source
files, broken pipes, and runaway nesting.  No display, network or root.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from vyrel.errors import ParseError, VyrelRuntimeError, format_error
from vyrel.interpreter import Interpreter
from vyrel.main import main
from vyrel.parser import parse

ROOT = Path(__file__).resolve().parent.parent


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


class TestArithmeticEdges(unittest.TestCase):
    def test_zero_to_negative_power(self) -> None:
        self.assertIn("negative power", run_error("print(0 ** -1)").message)
        self.assertIn("negative power", run_error("print(0.0 ** -2)").message)

    def test_negative_base_fractional_power(self) -> None:
        err = run_error("print((-8) ** 0.5)")
        self.assertIn("not a real number", err.message)

    def test_float_overflow(self) -> None:
        self.assertIn("too big", run_error("print(2.0 ** 10000)").message)

    def test_huge_integer_power_is_refused_quickly(self) -> None:
        self.assertIn("too big", run_error("print(2 ** 100000000)").message)

    def test_big_but_reasonable_power_works(self) -> None:
        self.assertEqual(run_capture("print(len(str(2 ** 5000)))"), "1506\n")

    def test_normal_powers_unchanged(self) -> None:
        self.assertEqual(run_capture("print(2 ** 10, 2 ** -1, 2 ** 3 ** 2)"),
                         "1024 0.5 512\n")

    def test_int_to_float_division_overflow(self) -> None:
        self.assertIn("too big", run_error("print(10 ** 400 / 1)").message)

    def test_errors_are_catchable(self) -> None:
        out = run_capture(
            "try\n  print(0 ** -1)\ncatch e\n  print(\"caught\")\nend\n")
        self.assertEqual(out, "caught\n")

    def test_text_repeat_is_capped(self) -> None:
        err = run_error('print("ab" * 100000000000)')
        self.assertIn("too long", err.message)
        self.assertEqual(run_capture('print("ab" * 3)'), "ababab\n")
        self.assertEqual(run_capture('print(2 * "ab")'), "abab\n")

    def test_strings_repeat_is_capped(self) -> None:
        err = run_error('import strings\nprint(strings.repeat("ab", 10 ** 11))')
        self.assertIn("50 million", err.message)
        self.assertEqual(
            run_capture('import strings\nprint(strings.repeat("ab", 2))'),
            "abab\n")


class TestBoolIsNotANumber(unittest.TestCase):
    def test_ordering_a_bool_is_an_error(self) -> None:
        self.assertIn("cannot compare bool and int",
                      run_error("print(true < 2)").message)
        self.assertIn("cannot compare", run_error("print(1 >= false)").message)

    def test_ordering_still_works_for_numbers_strings_lists(self) -> None:
        out = run_capture('print(1 < 2.5, "a" < "b", [1, 2] < [1, 3], 2 >= 2)')
        self.assertEqual(out, "true true true true\n")

    def test_mixed_list_ordering_is_an_error(self) -> None:
        self.assertIn("cannot compare",
                      run_error('print([1] < ["a"])').message)

    def test_bool_inside_collections_is_not_a_number(self) -> None:
        out = run_capture("print([1] == [true], [1] == [1.0], "
                          "{a: 1} == {a: true})")
        self.assertEqual(out, "false true false\n")

    def test_membership_distinguishes_bool(self) -> None:
        out = run_capture("print(true in [1], 1 in [1], false in [0])")
        self.assertEqual(out, "false true false\n")

    def test_bool_is_not_an_index(self) -> None:
        self.assertIn("not bool", run_error("print([1, 2][true])").message)
        self.assertIn("not bool", run_error('print("ab"[true])').message)
        self.assertIn("not bool",
                      run_error("let l = [1, 2]\nl[true] = 5").message)

    def test_self_referencing_list_equals_itself(self) -> None:
        out = run_capture("let l = [1]\npush(l, l)\nprint(l == l)")
        self.assertEqual(out, "true\n")


class TestIndexingAndKeys(unittest.TestCase):
    def test_list_as_dict_literal_key(self) -> None:
        self.assertIn("cannot be used as a dict key",
                      run_error("print({[1]: 2})").message)

    def test_slice_with_float_bound(self) -> None:
        self.assertIn("slice positions must be ints",
                      run_error("print([1, 2, 3][1.5:])").message)

    def test_slice_of_non_sequence(self) -> None:
        self.assertIn("cannot slice int", run_error("print(5[1:])").message)

    def test_slice_still_works(self) -> None:
        out = run_capture('let a = [1, 2, 3]\nprint(a[1:], a[:2], a[-2:], "abc"[1:])')
        self.assertEqual(out, "[2, 3] [1, 2] [2, 3] bc\n")


class TestPrintingValues(unittest.TestCase):
    def test_functions_print_nicely(self) -> None:
        out = run_capture("fn f() return 1 end\nprint(f, fn(x) => x, [f])")
        self.assertEqual(out, "<fn f> <fn> [<fn f>]\n")

    def test_builtins_modules_classes(self) -> None:
        out = run_capture("import math\nclass A end\nprint(print, math, A, A())")
        self.assertEqual(out, "<builtin print> <module math> <class A> "
                              "<A instance>\n")

    def test_bound_method(self) -> None:
        out = run_capture("class A\n  fn m() return 1 end\nend\nprint(A().m)")
        self.assertEqual(out, "<method m>\n")

    def test_str_of_function(self) -> None:
        self.assertEqual(run_capture("fn g() end\nprint(str(g))"), "<fn g>\n")


class TestConversionsAndLimits(unittest.TestCase):
    def test_int_of_infinity(self) -> None:
        self.assertEqual(run_error("print(int(1e999))").message,
                         "cannot convert float to int")

    def test_error_names_are_plain(self) -> None:
        # Used to say "to_int() could not do that".
        err = run_error('print(int("abc"))')
        self.assertEqual(err.message, 'cannot convert the text "abc" to int')

    def test_underscores_are_not_numbers(self) -> None:
        self.assertIn("cannot convert", run_error('print(int("1_000"))').message)
        self.assertIn("cannot convert",
                      run_error('print(float("1_0"))').message)

    def test_normal_conversions_unchanged(self) -> None:
        out = run_capture('print(int("42"), int(3.9), float("2.5"), int(true))')
        self.assertEqual(out, "42 3 2.5 1\n")

    def test_huge_range_is_refused(self) -> None:
        err = run_error("print(range(100000000))")
        self.assertIn("range is too big", err.message)

    def test_normal_range_unchanged(self) -> None:
        self.assertEqual(run_capture("print(range(3), range(1, 6, 2))"),
                         "[0, 1, 2] [1, 3, 5]\n")

    def test_builtin_error_names(self) -> None:
        err = run_error("print(len(5))")
        self.assertEqual(err.message, "cannot get length of int")


class TestParserDepthAndErrors(unittest.TestCase):
    def test_deep_brackets_are_a_syntax_error_not_a_crash(self) -> None:
        src = "print(" + "(" * 3000 + "1" + ")" * 3000 + ")\n"
        with self.assertRaises(ParseError) as ctx:
            parse(src)
        self.assertIn("nested too deeply", ctx.exception.message)

    def test_parse_error_class_is_shared(self) -> None:
        from vyrel import errors, parser
        self.assertIs(parser.ParseError, errors.ParseError)

    def test_long_line_snippet_is_trimmed(self) -> None:
        src = "print(" + "(" * 3000 + "1" + ")" * 3000 + ")\n"
        try:
            parse(src)
        except ParseError as err:
            text = format_error(err, src)
        self.assertLess(max(len(ln) for ln in text.splitlines()), 200)

    def test_short_lines_are_not_trimmed(self) -> None:
        src = "let x = 1 +\n"
        try:
            parse(src)
        except ParseError as err:
            text = format_error(err, src)
        self.assertIn("let x = 1 +", text)
        self.assertNotIn("...", text)


class TestCli(unittest.TestCase):
    def _run_main(self, argv: list) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def _write(self, data: bytes, name: str = "prog.vyr") -> str:
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, True))
        p = Path(d) / name
        p.write_bytes(data)
        return str(p)

    def test_non_utf8_source_is_reported(self) -> None:
        path = self._write(b'print("caf\xe9")\n')
        code, _out, err = self._run_main([path])
        self.assertEqual(code, 1)
        self.assertIn("not valid UTF-8", err)
        self.assertNotIn("Traceback", err)

    def test_non_utf8_with_tokens_flag(self) -> None:
        path = self._write(b'print("caf\xe9")\n')
        code, _out, err = self._run_main(["--tokens", path])
        self.assertEqual(code, 1)
        self.assertIn("not valid UTF-8", err)

    def test_byte_order_mark_is_ignored(self) -> None:
        path = self._write(b'\xef\xbb\xbfprint("bom")\n')
        code, out, _err = self._run_main([path])
        self.assertEqual((code, out), (0, "bom\n"))

    def test_crlf_line_endings(self) -> None:
        path = self._write(b'let x = 1\r\nprint(x)\r\n')
        code, out, _err = self._run_main([path])
        self.assertEqual((code, out), (0, "1\n"))

    def test_internal_errors_do_not_show_a_traceback(self) -> None:
        path = self._write(b"print(1)\n")
        from vyrel import main as main_mod

        class Boom(Exception):
            pass

        original = main_mod.Interpreter

        class Broken:
            def __init__(self, *a, **k) -> None:
                pass

            def run(self, program) -> None:
                raise Boom("kaput")

        main_mod.Interpreter = Broken  # type: ignore[misc]
        try:
            old = os.environ.pop("VYREL_DEBUG", None)
            code, _out, err = self._run_main([path])
        finally:
            main_mod.Interpreter = original  # type: ignore[misc]
            if old is not None:
                os.environ["VYREL_DEBUG"] = old
        self.assertEqual(code, 70)
        self.assertIn("internal error (Boom: kaput)", err)
        self.assertNotIn("Traceback", err)

    def test_broken_pipe_is_quiet(self) -> None:
        """`vyrel prog.vyr | head -1` must not print an error."""
        path = self._write(b"for i in range(200000) do print(i) end\n")
        proc = subprocess.Popen(
            [sys.executable, "-m", "vyrel", path],
            cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        assert proc.stdout is not None
        first = proc.stdout.readline()
        proc.stdout.close()  # the "head" goes away
        err = proc.stderr.read().decode("utf-8", "replace")  # type: ignore[union-attr]
        code = proc.wait(timeout=60)
        proc.stderr.close()  # type: ignore[union-attr]
        self.assertEqual(first, b"0\n")
        self.assertEqual(err, "")
        self.assertEqual(code, 0)

    def test_output_survives_an_ascii_locale(self) -> None:
        path = self._write('print("café ✓")\n'.encode("utf-8"))
        env = dict(os.environ, LC_ALL="C", PYTHONIOENCODING="ascii")
        env.pop("PYTHONUTF8", None)
        proc = subprocess.run(
            [sys.executable, "-m", "vyrel", path],
            cwd=str(ROOT), env=env, capture_output=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.decode("utf-8"), "café ✓\n")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
