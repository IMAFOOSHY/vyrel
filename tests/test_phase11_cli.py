"""Phase 11 tests: program arguments, exit codes, --version, the REPL's
sys.exit, and the launchers (python -m vyrel, bin/vyrel, examples with stdin).
No display, network or root needed."""

from __future__ import annotations

import contextlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vyrel import __version__
from vyrel.main import VERSION, main, run_file

ROOT = Path(__file__).resolve().parent.parent


def write_program(tmp: str, text: str, name: str = "prog.vyr") -> str:
    path = Path(tmp) / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def run_main(argv: list, stdin: str = "") -> tuple:
    """Call main() in-process; returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


def run_subprocess(args: list, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], cwd=ROOT, input=stdin, capture_output=True,
        text=True, encoding="utf-8", timeout=60,
    )


class TestProgramArguments(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.prog = write_program(
            self._tmp.name, "import sys\nprint(sys.argv)\n")

    def test_no_arguments_leaves_just_the_program_path(self) -> None:
        code, out, _ = run_main([self.prog])
        self.assertEqual(code, 0)
        self.assertEqual(out, f"[{self.prog}]\n")

    def test_arguments_follow_the_program_path(self) -> None:
        code, out, _ = run_main([self.prog, "a", "b c", "3"])
        self.assertEqual(code, 0)
        self.assertEqual(out, f"[{self.prog}, a, b c, 3]\n")

    def test_arguments_that_look_like_options_belong_to_the_program(self) -> None:
        code, out, _ = run_main([self.prog, "--headless", "-x", "--frames"])
        self.assertEqual(code, 0)
        self.assertEqual(out, f"[{self.prog}, --headless, -x, --frames]\n")

    def test_arguments_are_always_strings(self) -> None:
        prog = write_program(self._tmp.name,
                             "import sys\nprint(type(sys.argv[1]))\n", "t.vyr")
        _, out, _ = run_main([prog, "42"])
        self.assertEqual(out, "str\n")

    def test_options_before_the_file_still_work(self) -> None:
        svg = Path(self._tmp.name) / "o.svg"
        gfx = write_program(
            self._tmp.name,
            'import gfx\nimport sys\ngfx.open("t", 20, 20)\n'
            'gfx.clear("white")\ngfx.present()\nprint(len(sys.argv))\n', "g.vyr")
        code, out, _ = run_main(
            ["--headless", "--frames", "1", "--svg-out", str(svg), gfx, "x"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "2\n")
        self.assertTrue(svg.exists())

    def test_unknown_option_before_the_file_is_an_error(self) -> None:
        code, _, err = run_main(["--nope", self.prog])
        self.assertEqual(code, 2)
        self.assertIn("unknown option", err)

    def test_options_only_and_no_file_is_an_error(self) -> None:
        code, _, err = run_main(["--headless"])
        self.assertEqual(code, 2)
        self.assertIn("no program file", err)

    def test_a_second_word_is_an_argument_not_a_second_file(self) -> None:
        # Phase 11 changed this: it used to be "too many arguments".
        code, _, err = run_main([self.prog, "other.vyr"])
        self.assertEqual(code, 0, err)

    def test_run_file_args_parameter(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = run_file(self.prog, args=["one"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), f"[{self.prog}, one]\n")


class TestExitCodes(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def prog(self, body: str) -> str:
        return write_program(self._tmp.name, "import sys\n" + body)

    def test_exit_zero(self) -> None:
        code, out, _ = run_main([self.prog('print("a")\nsys.exit(0)\nprint("b")\n')])
        self.assertEqual((code, out), (0, "a\n"))

    def test_exit_with_a_number(self) -> None:
        code, out, _ = run_main([self.prog("sys.exit(5)\n")])
        self.assertEqual(code, 5)

    def test_exit_without_argument(self) -> None:
        code, _, _ = run_main([self.prog("sys.exit()\n")])
        self.assertEqual(code, 0)

    def test_exit_with_message(self) -> None:
        code, out, err = run_main([self.prog('sys.exit("no good")\n')])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no good", err)

    def test_exit_deep_inside_calls_and_try(self) -> None:
        body = ('fn go()\n  try\n    sys.exit(9)\n  catch e\n'
                '    print("caught")\n  finally\n    print("done")\n  end\nend\n'
                'go()\nprint("unreachable")\n')
        code, out, _ = run_main([self.prog(body)])
        self.assertEqual((code, out), (9, "done\n"))

    def test_runtime_error_is_still_exit_one(self) -> None:
        code, _, err = run_main([self.prog('"a" + 1\n')])
        self.assertEqual(code, 1)
        self.assertIn("cannot add", err)

    def test_exit_after_a_graphics_run_still_saves_headless_svg(self) -> None:
        svg = Path(self._tmp.name) / "e.svg"
        body = ('import gfx\ngfx.open("t", 20, 20)\ngfx.clear("white")\n'
                'gfx.present()\nsys.exit(4)\n')
        code, _, err = run_main(["--headless", "--svg-out", str(svg),
                                 self.prog(body)])
        self.assertEqual(code, 4)
        self.assertTrue(svg.exists())

    def test_ctrl_c_is_exit_130_with_a_short_message(self) -> None:
        prog = self.prog('print("x")\n')
        with mock.patch("vyrel.main.Interpreter") as fake:
            fake.return_value.run.side_effect = KeyboardInterrupt
            code, _, err = run_main([prog])
        self.assertEqual(code, 130)
        self.assertIn("interrupted", err)
        self.assertNotIn("Traceback", err)


class TestVersionAndHelp(unittest.TestCase):
    def test_version_line(self) -> None:
        code, out, _ = run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(
            out, f"vyrel {__version__} (Python {sys.version.split()[0]})\n")

    def test_short_version_flag(self) -> None:
        self.assertEqual(run_main(["-V"]), run_main(["--version"]))

    def test_version_is_written_once(self) -> None:
        self.assertEqual(VERSION, __version__)
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")

    def test_help_documents_arguments_and_version_flag(self) -> None:
        _, out, _ = run_main(["--help"])
        self.assertIn("args", out)
        self.assertIn("sys.argv", out)
        self.assertIn("-V, --version", out)

    def test_version_after_the_file_belongs_to_the_program(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prog = write_program(tmp, "import sys\nprint(sys.argv[1])\n")
            code, out, _ = run_main([prog, "--version"])
        self.assertEqual((code, out), (0, "--version\n"))


class TestRepl(unittest.TestCase):
    def repl(self, lines: list) -> tuple:
        from vyrel.repl import run_repl
        old = sys.stdin
        sys.stdin = io.StringIO("\n".join(lines) + "\n")
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = run_repl()
        finally:
            sys.stdin = old
        return code, out.getvalue()

    def test_sys_exit_ends_the_session_with_that_code(self) -> None:
        code, out = self.repl(["import sys", "sys.exit(4)", 'print("never")'])
        self.assertEqual(code, 4)
        self.assertNotIn("never", out)

    def test_sys_exit_with_no_code_is_zero(self) -> None:
        code, _ = self.repl(["import sys", "sys.exit()"])
        self.assertEqual(code, 0)

    def test_input_reads_the_next_line_of_the_session(self) -> None:
        _, out = self.repl(["let name = input()", "Ada", "name"])
        self.assertIn("Ada", out)

    def test_repl_argv_is_one_empty_string(self) -> None:
        _, out = self.repl(["import sys", "len(sys.argv)"])
        self.assertIn("1", out)


class TestLaunchers(unittest.TestCase):
    def test_python_dash_m_passes_arguments_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prog = write_program(
                tmp, "import sys\nprint(sys.argv[1])\nsys.exit(6)\n")
            res = run_subprocess(["-m", "vyrel", prog, "hello"])
        self.assertEqual(res.returncode, 6)
        self.assertEqual(res.stdout, "hello\n")

    def test_python_dash_m_reads_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prog = write_program(tmp, 'print("hi " + input())\n')
            res = run_subprocess(["-m", "vyrel", prog], stdin="Ada\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "hi Ada\n")

    def test_launcher_script_runs_from_any_directory(self) -> None:
        launcher = ROOT / "bin" / "vyrel"
        with tempfile.TemporaryDirectory() as tmp:
            prog = write_program(tmp, "import sys\nprint(len(sys.argv))\n")
            res = subprocess.run(
                [sys.executable, str(launcher), prog, "x", "y"], cwd=tmp,
                capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "3\n")

    def test_launcher_script_version(self) -> None:
        res = run_subprocess([str(ROOT / "bin" / "vyrel"), "--version"])
        self.assertEqual(res.returncode, 0)
        self.assertTrue(res.stdout.startswith(f"vyrel {__version__}"))


class TestNewExamples(unittest.TestCase):
    def example(self, name: str, *args: str, stdin: str = ""):
        return run_subprocess(["-m", "vyrel", f"examples/{name}", *args],
                              stdin=stdin)

    def test_cli_args_with_names(self) -> None:
        res = self.example("cli_args.vyr", "Ada", "Grace")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Hello, Ada!", res.stdout)
        self.assertIn("Hello, Grace!", res.stdout)
        self.assertIn("(2 argument(s)", res.stdout)

    def test_cli_args_without_names(self) -> None:
        res = self.example("cli_args.vyr")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Hello, world!", res.stdout)
        self.assertIn("No names given", res.stdout)

    def test_guess_number_can_be_won(self) -> None:
        # random.seed(7) fixes the secret at 11 (see the example's comments).
        res = self.example("guess_number.vyr", stdin="10\nabc\n15\n12\n11\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Too low.", res.stdout)
        self.assertIn("Too high.", res.stdout)
        self.assertIn("Please type a whole number.", res.stdout)
        self.assertIn("Correct! You needed 4 guess(es).", res.stdout)

    def test_guess_number_says_goodbye_when_input_runs_out(self) -> None:
        res = self.example("guess_number.vyr", stdin="1\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("No more input - goodbye!", res.stdout)
        self.assertNotIn("Traceback", res.stderr)

    def test_text_tools_output(self) -> None:
        res = self.example("text_tools.vyr")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("3 rows, average score 87.6", res.stdout)
        self.assertIn("phone numbers: [555-1234, 555-9876]", res.stdout)
        self.assertIn("masked: Call ###-#### or ###-#### before #pm.",
                      res.stdout)
        self.assertIn("launch is a Saturday", res.stdout)
        self.assertIn("100 days later: 2027-03-08", res.stdout)
        self.assertIn("days between: 100.0", res.stdout)
        self.assertIn("scores.csv lives in data/reports (extension .csv)",
                      res.stdout)


if __name__ == "__main__":
    unittest.main()
