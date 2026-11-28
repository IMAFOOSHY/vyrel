"""Phase 11 tests: input(), sys.argv / sys.exit, and the os, csv, datetime and
re modules.  No display, network or root needed; files live in temp folders."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from vyrel import __version__
from vyrel.errors import VyrelRuntimeError
from vyrel.interpreter import Interpreter
from vyrel.parser import parse


def run(src: str, argv=None) -> str:
    """Run a program and return what it printed."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        Interpreter(argv=argv).run(parse(src))
    return buf.getvalue()


def ev(src: str, argv=None):
    """Run statements, then return the value of the last expression."""
    from vyrel import ast_nodes as ast
    prog = parse(src + "\n")
    interp = Interpreter(argv=argv)
    for stmt in prog.body[:-1]:
        interp.exec_block((stmt,))
    last = prog.body[-1]
    return interp.eval_expr(last.expr) if isinstance(last, ast.ExprStmt) else None


def with_stdin(text: str):
    """Context manager: make sys.stdin read from ``text``."""
    @contextlib.contextmanager
    def cm():
        old = sys.stdin
        sys.stdin = io.StringIO(text)
        try:
            yield
        finally:
            sys.stdin = old
    return cm()


class TestInputBuiltin(unittest.TestCase):
    def test_reads_a_line_without_the_newline(self) -> None:
        with with_stdin("Ada\n"):
            self.assertEqual(ev("input()"), "Ada")

    def test_reads_successive_lines(self) -> None:
        with with_stdin("one\ntwo\n"):
            self.assertEqual(ev('let a = input()\nlet b = input()\na + "," + b'),
                             "one,two")

    def test_prompt_is_shown(self) -> None:
        with with_stdin("x\n"):
            out = run('let v = input("Name? ")')
        self.assertIn("Name? ", out)

    def test_non_string_prompt_is_converted(self) -> None:
        with with_stdin("x\n"):
            out = run("let v = input(42)")
        self.assertIn("42", out)

    def test_result_is_a_string_not_a_number(self) -> None:
        with with_stdin("5\n"):
            self.assertEqual(ev("type(input())"), "str")
        with with_stdin("5\n"):
            self.assertEqual(ev("int(input()) + 1"), 6)

    def test_blank_line_is_empty_string(self) -> None:
        with with_stdin("\n"):
            self.assertEqual(ev("input()"), "")

    def test_end_of_input_is_a_friendly_runtime_error(self) -> None:
        with with_stdin(""):
            with self.assertRaises(VyrelRuntimeError) as cm:
                ev("input()")
        self.assertIn("end of the input", cm.exception.message)

    def test_end_of_input_can_be_caught(self) -> None:
        with with_stdin(""):
            out = run('try\n  input()\ncatch e\n  print("none left")\nend')
        self.assertEqual(out, "none left\n")

    def test_input_is_a_global_builtin(self) -> None:
        # Same kind of value as the other builtins ("native").
        self.assertEqual(ev("type(input)"), ev("type(print)"))

    def test_user_can_still_use_input_as_a_variable_name(self) -> None:
        self.assertEqual(ev("let input = 5\ninput"), 5)


class TestSysArgv(unittest.TestCase):
    def test_default_argv_is_one_empty_string(self) -> None:
        self.assertEqual(ev("import sys\nsys.argv"), [""])

    def test_argv_shows_the_given_list(self) -> None:
        self.assertEqual(ev("import sys\nsys.argv", argv=["p.vyr", "a", "b"]),
                         ["p.vyr", "a", "b"])

    def test_argv_can_be_indexed_and_measured(self) -> None:
        src = "import sys\nsys.argv[1] + str(len(sys.argv))"
        self.assertEqual(ev(src, argv=["p.vyr", "hi"]), "hi2")

    def test_global_slice_gives_just_the_arguments(self) -> None:
        self.assertEqual(ev("import sys\nslice(sys.argv, 1)",
                            argv=["p.vyr", "x", "y"]), ["x", "y"])

    def test_every_import_sees_the_same_list(self) -> None:
        src = ("import sys\nlet a = sys.argv\n"
               "import sys as again\nlet b = again.argv\na == b")
        self.assertTrue(ev(src, argv=["p", "z"]))

    def test_from_import_argv(self) -> None:
        self.assertEqual(ev("from sys import argv\nargv", argv=["p", "q"]),
                         ["p", "q"])

    def test_interpreter_copies_the_list_it_is_given(self) -> None:
        given = ["p", "a"]
        interp = Interpreter(argv=given)
        given.append("later")
        self.assertEqual(interp.argv, ["p", "a"])


class TestSysExit(unittest.TestCase):
    def _exit_code(self, call: str):
        try:
            run(f"import sys\n{call}")
        except SystemExit as e:
            return e.code
        self.fail("sys.exit did not exit")

    def test_exit_without_argument_is_zero(self) -> None:
        self.assertEqual(self._exit_code("sys.exit()"), 0)

    def test_exit_with_number(self) -> None:
        self.assertEqual(self._exit_code("sys.exit(3)"), 3)

    def test_exit_with_message_prints_to_stderr_and_is_one(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = self._exit_code('sys.exit("bad input")')
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue(), "bad input\n")

    def test_exit_with_bool_is_refused(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            run("import sys\nsys.exit(true)")

    def test_exit_with_list_is_refused(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            run("import sys\nsys.exit([1])")
        self.assertIn("list", cm.exception.message)

    def test_catch_cannot_swallow_exit(self) -> None:
        src = ('import sys\ntry\n  sys.exit(2)\ncatch e\n'
               '  print("caught")\nend')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                Interpreter().run(parse(src))
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(buf.getvalue(), "")

    def test_finally_still_runs_on_exit(self) -> None:
        src = ('import sys\ntry\n  sys.exit(4)\nfinally\n'
               '  print("cleanup")\nend')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit):
                Interpreter().run(parse(src))
        self.assertEqual(buf.getvalue(), "cleanup\n")

    def test_exit_inside_a_function_and_a_loop(self) -> None:
        src = ("import sys\nfn stop()\n  sys.exit(7)\nend\n"
               "for i in range(3) do\n  print(i)\n  if i == 1 then\n"
               "    stop()\n  end\nend")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                Interpreter().run(parse(src))
        self.assertEqual(cm.exception.code, 7)
        self.assertEqual(buf.getvalue(), "0\n1\n")

    def test_vyrel_version_matches_the_package(self) -> None:
        self.assertEqual(ev("import sys\nsys.vyrel_version()"), __version__)

    def test_old_sys_functions_still_work(self) -> None:
        self.assertTrue(ev("import sys\nsys.has_env(\"PATH\")") in (True, False))
        self.assertIsInstance(ev("import sys\nsys.platform()"), str)


class TestOsModule(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def vy(self, expr: str, **names: str):
        """Evaluate ``expr`` after ``import os`` with string variables."""
        lets = "".join(f"let {k} = {v!r}\n".replace("'", '"')
                       for k, v in names.items())
        return ev("import os\n" + lets + expr)

    def test_join(self) -> None:
        self.assertEqual(ev('import os\nos.join("a", "b", "c.txt")'),
                         os.path.join("a", "b", "c.txt"))

    def test_join_needs_a_piece_and_strings(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import os\nos.join()")
        with self.assertRaises(VyrelRuntimeError):
            ev("import os\nos.join(\"a\", 1)")

    def test_path_pieces(self) -> None:
        self.assertEqual(ev('import os\nos.basename("/x/y/data.tar.gz")'),
                         "data.tar.gz")
        self.assertEqual(ev('import os\nos.dirname("/x/y/data.csv")'), "/x/y")
        self.assertEqual(ev('import os\nos.stem("/x/y/data.csv")'), "data")
        self.assertEqual(ev('import os\nos.ext("/x/y/data.csv")'), ".csv")
        self.assertEqual(ev('import os\nos.ext("/x/y/README")'), "")

    def test_dirname_of_a_bare_name_is_dot(self) -> None:
        self.assertEqual(ev('import os\nos.dirname("a.txt")'), ".")

    def test_abspath_is_absolute(self) -> None:
        out = ev('import os\nos.abspath("some/where")')
        self.assertTrue(os.path.isabs(out))
        self.assertTrue(out.endswith(os.path.join("some", "where")))

    def test_sep_and_home_and_cpu_count(self) -> None:
        self.assertEqual(ev("import os\nos.sep"), os.sep)
        self.assertIsInstance(ev("import os\nos.home()"), str)
        self.assertGreaterEqual(ev("import os\nos.cpu_count()"), 1)

    def test_cwd_and_chdir(self) -> None:
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        ev(f'import os\nos.chdir("{self.tmp}")')
        self.assertEqual(os.path.realpath(os.getcwd()),
                         os.path.realpath(self.tmp))
        self.assertEqual(os.path.realpath(ev("import os\nos.cwd()")),
                         os.path.realpath(self.tmp))

    def test_chdir_errors_are_friendly(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev(f'import os\nos.chdir("{self.tmp}/nope")')
        self.assertIn("folder not found", cm.exception.message)
        f = Path(self.tmp) / "f.txt"
        f.write_text("x")
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev(f'import os\nos.chdir("{f}")')
        self.assertIn("not a folder", cm.exception.message)

    def test_is_file_and_is_dir(self) -> None:
        f = Path(self.tmp) / "f.txt"
        f.write_text("x")
        self.assertTrue(ev(f'import os\nos.is_file("{f}")'))
        self.assertFalse(ev(f'import os\nos.is_dir("{f}")'))
        self.assertTrue(ev(f'import os\nos.is_dir("{self.tmp}")'))
        self.assertFalse(ev(f'import os\nos.is_file("{self.tmp}/missing")'))

    def test_rename_and_copy(self) -> None:
        a = Path(self.tmp) / "a.txt"
        a.write_text("hello", encoding="utf-8")
        ev(f'import os\nos.copy("{a}", "{self.tmp}/b.txt")')
        self.assertEqual((Path(self.tmp) / "b.txt").read_text(), "hello")
        self.assertTrue(a.exists())
        ev(f'import os\nos.rename("{self.tmp}/b.txt", "{self.tmp}/c.txt")')
        self.assertFalse((Path(self.tmp) / "b.txt").exists())
        self.assertTrue((Path(self.tmp) / "c.txt").exists())

    def test_copy_and_rename_missing_source(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev(f'import os\nos.copy("{self.tmp}/no", "{self.tmp}/x")')
        with self.assertRaises(VyrelRuntimeError):
            ev(f'import os\nos.rename("{self.tmp}/no", "{self.tmp}/x")')

    def test_remove_dir_only_removes_empty_folders(self) -> None:
        d = Path(self.tmp) / "d"
        d.mkdir()
        (d / "f.txt").write_text("x")
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev(f'import os\nos.remove_dir("{d}")')
        self.assertIn("must be empty", cm.exception.message)
        (d / "f.txt").unlink()
        ev(f'import os\nos.remove_dir("{d}")')
        self.assertFalse(d.exists())

    def test_remove_dir_missing(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev(f'import os\nos.remove_dir("{self.tmp}/nope")')

    def test_walk_is_recursive_and_sorted(self) -> None:
        root = Path(self.tmp)
        (root / "b").mkdir()
        (root / "a").mkdir()
        (root / "z.txt").write_text("1")
        (root / "b" / "y.txt").write_text("1")
        (root / "a" / "x.txt").write_text("1")
        found = ev(f'import os\nos.walk("{self.tmp}")')
        rel = [os.path.relpath(p, self.tmp) for p in found]
        self.assertEqual(rel, [os.path.join("z.txt"),
                               os.path.join("a", "x.txt"),
                               os.path.join("b", "y.txt")])

    def test_walk_needs_a_folder(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev(f'import os\nos.walk("{self.tmp}/missing")')

    def test_no_shell_access(self) -> None:
        for name in ("system", "popen", "exec", "spawn", "run"):
            with self.subTest(name=name):
                with self.assertRaises(VyrelRuntimeError):
                    ev(f"import os\nos.{name}")


class TestCsvModule(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def test_parse_basic(self) -> None:
        self.assertEqual(ev('import csv\ncsv.parse("a,b\\n1,2\\n")'),
                         [["a", "b"], ["1", "2"]])

    def test_parse_values_are_strings(self) -> None:
        self.assertEqual(ev('import csv\ncsv.parse("1,2.5")'), [["1", "2.5"]])

    def test_parse_quoted_commas_and_quotes(self) -> None:
        # Single-quoted Vyrel string so the CSV's double quotes need no escape.
        out = ev("import csv\nlet t = 'a,\"b,c\",\"say \"\"hi\"\"\"'\ncsv.parse(t)")
        self.assertEqual(out, [["a", "b,c", 'say "hi"']])

    def test_parse_newline_inside_quotes(self) -> None:
        # \n inside a Vyrel string is a real newline, so the quoted cell
        # spans two lines.
        out = ev("import csv\nlet t = 'a,\"x\\ny\"\\n'\ncsv.parse(t)")
        self.assertEqual(out, [["a", "x\ny"]])

    def test_parse_skips_blank_lines_and_handles_crlf(self) -> None:
        from vyrel.stdlib import csvx
        parse = csvx.attrs()["parse"]
        self.assertEqual(parse("a,b\r\n\r\n1,2\r\n"), [["a", "b"], ["1", "2"]])

    def test_parse_empty_text(self) -> None:
        self.assertEqual(ev('import csv\ncsv.parse("")'), [])

    def test_parse_other_delimiter(self) -> None:
        self.assertEqual(ev('import csv\ncsv.parse("a;b", ";")'), [["a", "b"]])

    def test_bad_delimiters(self) -> None:
        for bad in ('""', '",,"', "'\"'"):
            with self.subTest(delim=bad):
                with self.assertRaises(VyrelRuntimeError):
                    ev(f'import csv\ncsv.parse("a,b", {bad})')

    def test_parse_needs_a_string(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import csv\ncsv.parse(5)")

    def test_parse_dicts(self) -> None:
        out = ev('import csv\ncsv.parse_dicts("n,s\\nAda,90\\nBo,70\\n")')
        self.assertEqual(out, [{"n": "Ada", "s": "90"},
                               {"n": "Bo", "s": "70"}])

    def test_parse_dicts_dot_access(self) -> None:
        self.assertEqual(
            ev('import csv\nlet r = csv.parse_dicts("n,s\\nAda,90\\n")\n'
               'r[0].s'), "90")

    def test_parse_dicts_pads_short_rows(self) -> None:
        out = ev('import csv\ncsv.parse_dicts("a,b,c\\n1,2\\n")')
        self.assertEqual(out, [{"a": "1", "b": "2", "c": ""}])

    def test_parse_dicts_rejects_long_rows(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import csv\ncsv.parse_dicts("a,b\\n1,2,3\\n")')
        self.assertIn("row 2", cm.exception.message)

    def test_parse_dicts_rejects_duplicate_header(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import csv\ncsv.parse_dicts("a,a\\n1,2\\n")')
        self.assertIn("twice", cm.exception.message)

    def test_parse_dicts_header_only_and_empty(self) -> None:
        self.assertEqual(ev('import csv\ncsv.parse_dicts("a,b\\n")'), [])
        self.assertEqual(ev('import csv\ncsv.parse_dicts("")'), [])

    def test_read_and_read_dicts_from_file(self) -> None:
        p = Path(self.tmp) / "t.csv"
        p.write_text("name,score\nAda,90\n", encoding="utf-8")
        self.assertEqual(ev(f'import csv\ncsv.read("{p}")'),
                         [["name", "score"], ["Ada", "90"]])
        self.assertEqual(ev(f'import csv\ncsv.read_dicts("{p}")'),
                         [{"name": "Ada", "score": "90"}])

    def test_read_ignores_a_byte_order_mark(self) -> None:
        p = Path(self.tmp) / "bom.csv"
        p.write_bytes(b"\xef\xbb\xbfname,score\nAda,90\n")
        self.assertEqual(ev(f'import csv\ncsv.read_dicts("{p}")'),
                         [{"name": "Ada", "score": "90"}])

    def test_read_missing_file(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev(f'import csv\ncsv.read("{self.tmp}/none.csv")')
        self.assertIn("file not found", cm.exception.message)

    def test_encode_lists(self) -> None:
        self.assertEqual(ev('import csv\ncsv.encode([["a", "b"], [1, 2.5]])'),
                         "a,b\n1,2.5\n")

    def test_encode_quotes_when_needed(self) -> None:
        self.assertEqual(ev('import csv\ncsv.encode([["x,y", "z"]])'),
                         '"x,y",z\n')

    def test_encode_dicts_use_first_dicts_keys_as_header(self) -> None:
        out = ev('import csv\ncsv.encode([{a: 1, b: 2}, {a: 3}])')
        self.assertEqual(out, "a,b\n1,2\n3,\n")

    def test_encode_cell_conversions(self) -> None:
        out = ev('import csv\ncsv.encode([[nil, true, false, 7, "s"]])')
        self.assertEqual(out, ",true,false,7,s\n")

    def test_encode_other_delimiter(self) -> None:
        self.assertEqual(ev('import csv\ncsv.encode([["a", "b"]], ";")'),
                         "a;b\n")

    def test_encode_refuses_nested_values(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev("import csv\ncsv.encode([[[1, 2]]])")
        self.assertIn("list", cm.exception.message)

    def test_encode_refuses_mixed_rows(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import csv\ncsv.encode([{a: 1}, [1]])")
        with self.assertRaises(VyrelRuntimeError):
            ev("import csv\ncsv.encode([[1], {a: 1}])")

    def test_encode_empty(self) -> None:
        self.assertEqual(ev("import csv\ncsv.encode([])"), "")

    def test_write_then_read_round_trip(self) -> None:
        p = Path(self.tmp) / "out.csv"
        ev(f'import csv\ncsv.write("{p}", [{{name: "Ada, L.", n: 1}}, '
           f'{{name: "Bo", n: 2}}])')
        self.assertEqual(p.read_bytes(), b'name,n\n"Ada, L.",1\nBo,2\n')
        back = ev(f'import csv\ncsv.read_dicts("{p}")')
        self.assertEqual(back, [{"name": "Ada, L.", "n": "1"},
                                {"name": "Bo", "n": "2"}])

    def test_write_to_a_bad_place(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev(f'import csv\ncsv.write("{self.tmp}/no/such/dir/x.csv", [[1]])')


class TestDatetimeModule(unittest.TestCase):
    def test_make_gives_a_dict_with_all_fields(self) -> None:
        self.assertEqual(
            ev("import datetime\ndatetime.make(2026, 11, 28)"),
            {"year": 2026, "month": 11, "day": 28,
             "hour": 0, "minute": 0, "second": 0})
        self.assertEqual(
            ev("import datetime\ndatetime.make(2026, 1, 2, 3, 4, 5)"),
            {"year": 2026, "month": 1, "day": 2,
             "hour": 3, "minute": 4, "second": 5})

    def test_fields_are_readable_with_dot(self) -> None:
        self.assertEqual(
            ev("import datetime\nlet d = datetime.make(2026, 11, 28)\nd.month"),
            11)

    def test_make_rejects_impossible_dates(self) -> None:
        for args in ("2026, 2, 30", "2026, 13, 1", "2026, 1, 1, 25", "0, 1, 1"):
            with self.subTest(args=args):
                with self.assertRaises(VyrelRuntimeError) as cm:
                    ev(f"import datetime\ndatetime.make({args})")
                self.assertIn("not a real date", cm.exception.message)

    def test_equal_dates_compare_equal(self) -> None:
        self.assertTrue(ev("import datetime\n"
                           "datetime.make(2026, 1, 1) == datetime.make(2026, 1, 1)"))

    def test_now_and_utc_now_have_the_fields(self) -> None:
        for fn in ("now", "utc_now"):
            with self.subTest(fn=fn):
                d = ev(f"import datetime\ndatetime.{fn}()")
                self.assertEqual(sorted(d), sorted(
                    ["year", "month", "day", "hour", "minute", "second"]))
                self.assertGreaterEqual(d["year"], 2026)

    def test_parse_iso_forms(self) -> None:
        cases = {
            "2026-11-28": (2026, 11, 28, 0, 0, 0),
            "2026-11-28 13:45": (2026, 11, 28, 13, 45, 0),
            "2026-11-28 13:45:10": (2026, 11, 28, 13, 45, 10),
            "2026-11-28T13:45:10": (2026, 11, 28, 13, 45, 10),
            "  2026-11-28  ": (2026, 11, 28, 0, 0, 0),
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                d = ev(f'import datetime\ndatetime.parse("{text}")')
                self.assertEqual(tuple(d.values()), want)

    def test_parse_bad_text(self) -> None:
        for text in ("tomorrow", "2026-13-01", "28/11/2026", "2026-11-28Z"):
            with self.subTest(text=text):
                with self.assertRaises(VyrelRuntimeError):
                    ev(f'import datetime\ndatetime.parse("{text}")')

    def test_parse_with_format(self) -> None:
        d = ev('import datetime\ndatetime.parse("28/11/2026", "%d/%m/%Y")')
        self.assertEqual((d["year"], d["month"], d["day"]), (2026, 11, 28))
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import datetime\ndatetime.parse("2026-11-28", "%d/%m/%Y")')
        self.assertIn("does not match", cm.exception.message)

    def test_format_default_and_custom(self) -> None:
        self.assertEqual(
            ev("import datetime\n"
               "datetime.format(datetime.make(2026, 11, 28, 9, 5, 7))"),
            "2026-11-28 09:05:07")
        self.assertEqual(
            ev('import datetime\n'
               'datetime.format(datetime.make(2026, 11, 28), "%d/%m/%Y")'),
            "28/11/2026")

    def test_date_only_dict_is_accepted(self) -> None:
        self.assertEqual(
            ev('import datetime\n'
               'datetime.format({year: 2026, month: 1, day: 9}, "%H:%M")'),
            "00:00")

    def test_missing_field_is_explained(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev("import datetime\ndatetime.format({year: 2026})")
        self.assertIn("'month'", cm.exception.message)

    def test_not_a_dict(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev('import datetime\ndatetime.format("2026-01-01")')

    def test_add_helpers(self) -> None:
        base = "import datetime\nlet d = datetime.make(2026, 12, 31, 23, 59, 30)\n"
        self.assertEqual(
            ev(base + "datetime.format(datetime.add_seconds(d, 45))"),
            "2027-01-01 00:00:15")
        self.assertEqual(
            ev(base + "datetime.format(datetime.add_minutes(d, 1))"),
            "2027-01-01 00:00:30")
        self.assertEqual(
            ev(base + "datetime.format(datetime.add_hours(d, -24))"),
            "2026-12-30 23:59:30")
        self.assertEqual(
            ev(base + "datetime.format(datetime.add_days(d, 1))"),
            "2027-01-01 23:59:30")

    def test_add_days_across_a_leap_day(self) -> None:
        out = ev("import datetime\n"
                 "datetime.add_days(datetime.make(2028, 2, 28), 1)")
        self.assertEqual((out["month"], out["day"]), (2, 29))

    def test_add_does_not_change_the_original(self) -> None:
        src = ("import datetime\nlet d = datetime.make(2026, 1, 1)\n"
               "let e = datetime.add_days(d, 5)\nd.day")
        self.assertEqual(ev(src), 1)

    def test_add_overflow_is_an_error(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import datetime\n"
               "datetime.add_days(datetime.make(9999, 12, 31), 1)")

    def test_diff(self) -> None:
        src = ("import datetime\nlet a = datetime.make(2026, 3, 1, 12)\n"
               "let b = datetime.make(2026, 3, 1)\n")
        self.assertEqual(ev(src + "datetime.diff_seconds(a, b)"), 43200.0)
        self.assertEqual(ev(src + "datetime.diff_seconds(b, a)"), -43200.0)
        self.assertEqual(ev(src + "datetime.diff_days(a, b)"), 0.5)

    def test_compare(self) -> None:
        src = ("import datetime\nlet a = datetime.make(2026, 1, 1)\n"
               "let b = datetime.make(2026, 1, 2)\n")
        self.assertEqual(ev(src + "datetime.compare(a, b)"), -1)
        self.assertEqual(ev(src + "datetime.compare(b, a)"), 1)
        self.assertEqual(ev(src + "datetime.compare(a, a)"), 0)

    def test_weekday(self) -> None:
        # 2026-11-28 is a Saturday.
        src = "import datetime\nlet d = datetime.make(2026, 11, 28)\n"
        self.assertEqual(ev(src + "datetime.weekday(d)"), 5)
        self.assertEqual(ev(src + "datetime.weekday_name(d)"), "Saturday")

    def test_day_of_year(self) -> None:
        self.assertEqual(
            ev("import datetime\ndatetime.day_of_year(datetime.make(2024, 12, 31))"),
            366)
        self.assertEqual(
            ev("import datetime\ndatetime.day_of_year(datetime.make(2026, 1, 1))"),
            1)

    def test_leap_years(self) -> None:
        for year, want in ((2024, True), (2026, False), (1900, False),
                           (2000, True)):
            with self.subTest(year=year):
                self.assertIs(
                    ev(f"import datetime\ndatetime.is_leap_year({year})"), want)

    def test_days_in_month(self) -> None:
        self.assertEqual(ev("import datetime\ndatetime.days_in_month(2024, 2)"), 29)
        self.assertEqual(ev("import datetime\ndatetime.days_in_month(2026, 2)"), 28)
        self.assertEqual(ev("import datetime\ndatetime.days_in_month(2026, 12)"), 31)
        with self.assertRaises(VyrelRuntimeError):
            ev("import datetime\ndatetime.days_in_month(2026, 13)")

    def test_utc_timestamps(self) -> None:
        self.assertEqual(
            ev("import datetime\ndatetime.from_timestamp(0, true)"),
            {"year": 1970, "month": 1, "day": 1,
             "hour": 0, "minute": 0, "second": 0})
        self.assertEqual(
            ev("import datetime\n"
               "datetime.to_timestamp(datetime.make(1970, 1, 2), true)"),
            86400.0)

    def test_timestamp_round_trip_local(self) -> None:
        d = ev("import datetime\nlet d = datetime.make(2026, 6, 15, 12, 30, 0)\n"
               "datetime.from_timestamp(datetime.to_timestamp(d))")
        self.assertEqual((d["year"], d["month"], d["day"], d["hour"],
                          d["minute"]), (2026, 6, 15, 12, 30))

    def test_timestamp_out_of_range(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import datetime\ndatetime.from_timestamp(1e30, true)")

    def test_now_is_close_to_the_real_clock(self) -> None:
        got = ev("import datetime\ndatetime.to_timestamp(datetime.now())")
        self.assertLess(abs(got - time.time()), 5)


class TestReModule(unittest.TestCase):
    def test_test(self) -> None:
        self.assertTrue(ev('import re\nre.test("abc123", "[0-9]+")'))
        self.assertFalse(ev('import re\nre.test("abc", "[0-9]+")'))

    def test_test_searches_anywhere_in_the_text(self) -> None:
        self.assertTrue(ev('import re\nre.test("xxabcxx", "abc")'))

    def test_find(self) -> None:
        self.assertEqual(ev('import re\nre.find("a1b22", "[0-9]+")'), "1")
        self.assertIsNone(ev('import re\nre.find("abc", "[0-9]+")'))

    def test_find_all(self) -> None:
        self.assertEqual(ev('import re\nre.find_all("a1b22c333", "[0-9]+")'),
                         ["1", "22", "333"])
        self.assertEqual(ev('import re\nre.find_all("abc", "[0-9]+")'), [])

    def test_find_all_returns_whole_matches_not_groups(self) -> None:
        self.assertEqual(ev('import re\nre.find_all("a1 b2", "([a-z])([0-9])")'),
                         ["a1", "b2"])

    def test_search_details(self) -> None:
        out = ev('import re\nre.search("id: 42-x", "([0-9]+)-(y)?")')
        self.assertEqual(out["text"], "42-")
        self.assertEqual((out["start"], out["end"]), (4, 7))
        self.assertEqual(out["groups"], ["42", None])
        self.assertEqual(out["named"], {})

    def test_search_named_groups_and_no_match(self) -> None:
        out = ev('import re\nre.search("k=v", "(?P<key>[a-z])=(?P<val>[a-z])")')
        self.assertEqual(out["named"], {"key": "k", "val": "v"})
        self.assertIsNone(ev('import re\nre.search("abc", "[0-9]")'))

    def test_search_result_is_usable_with_dot_access(self) -> None:
        self.assertEqual(
            ev('import re\nlet m = re.search("ab12", "[0-9]+")\nm.start'), 2)

    def test_replace_all_matches(self) -> None:
        self.assertEqual(ev('import re\nre.replace("a1b22", "[0-9]", "#")'),
                         "a#b##")

    def test_replace_with_group_reference(self) -> None:
        self.assertEqual(
            ev('import re\nre.replace("Ada Lovelace", "(\\\\w+) (\\\\w+)", "\\\\2, \\\\1")'),
            "Lovelace, Ada")

    def test_replace_bad_replacement(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import re\nre.replace("a", "a", "\\\\9")')
        self.assertIn("bad replacement", cm.exception.message)

    def test_split(self) -> None:
        self.assertEqual(ev('import re\nre.split("a, b;c", "[,;] *")'),
                         ["a", "b", "c"])

    def test_escape(self) -> None:
        self.assertEqual(ev('import re\nre.escape("a.b*c")'), "a\\.b\\*c")
        self.assertTrue(ev('import re\nre.test("a.b", re.escape("a.b"))'))
        self.assertFalse(ev('import re\nre.test("axb", re.escape("a.b"))'))

    def test_flags(self) -> None:
        self.assertFalse(ev('import re\nre.test("ABC", "abc")'))
        self.assertTrue(ev('import re\nre.test("ABC", "abc", "i")'))
        self.assertEqual(
            ev('import re\nre.find_all("a\\nb", "^[a-z]$", "m")'), ["a", "b"])
        self.assertEqual(ev('import re\nre.find("a\\nb", "a.b", "s")'), "a\nb")
        self.assertTrue(ev('import re\nre.test("ab", "a b", "x")'))

    def test_unknown_flag(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import re\nre.test("a", "a", "z")')
        self.assertIn("unknown flag 'z'", cm.exception.message)

    def test_bad_pattern_is_a_friendly_catchable_error(self) -> None:
        with self.assertRaises(VyrelRuntimeError) as cm:
            ev('import re\nre.test("a", "(")')
        self.assertIn("bad pattern", cm.exception.message)
        out = run('import re\ntry\n  re.test("a", "[")\ncatch e\n'
                  '  print("caught")\nend')
        self.assertEqual(out, "caught\n")

    def test_arguments_must_be_strings(self) -> None:
        with self.assertRaises(VyrelRuntimeError):
            ev("import re\nre.test(5, \"a\")")
        with self.assertRaises(VyrelRuntimeError):
            ev("import re\nre.test(\"a\", 5)")

    def test_text_comes_before_pattern(self) -> None:
        # Swapped arguments would look for the text "[0-9]+" inside "a1".
        self.assertEqual(ev('import re\nre.find("a1", "[0-9]+")'), "1")

    def test_quantifier_braces_need_escaping_in_vyrel_strings(self) -> None:
        self.assertEqual(
            ev('import re\nre.find_all("555-1234 12", "[0-9]\\{3\\}-[0-9]\\{4\\}")'),
            ["555-1234"])


if __name__ == "__main__":
    unittest.main()
