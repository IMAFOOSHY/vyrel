"""Phase 12 tests: ternaries, list comprehensions, format specs, slice step.

Covers lexer (format-spec tokens), parser (new nodes, errors), interpreter
(behaviour, scoping, errors) and the formatting module.  No display/network.
"""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from vyrel import ast_nodes as ast
from vyrel.errors import LexError, ParseError, VyrelRuntimeError
from vyrel.formatting import FormatSpecError, format_value
from vyrel.interpreter import Interpreter
from vyrel.lexer import Lexer
from vyrel.parser import parse
from vyrel.tokens import InterpPart, TokenType


def run(src: str) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        Interpreter().run(parse(src if src.endswith("\n") else src + "\n"))
    return buf.getvalue()


def err(src: str) -> VyrelRuntimeError:
    try:
        run(src)
    except VyrelRuntimeError as e:
        return e
    raise AssertionError("expected a runtime error")


def first_expr(src: str):
    stmt = parse(src + "\n").body[0]
    return stmt.value if isinstance(stmt, ast.LetStmt) else stmt.expr


def interp_parts(src: str) -> list:
    tok = Lexer(src).tokenize()[0]
    assert tok.type is TokenType.TEMPLATE
    return [p for p in tok.value if isinstance(p, InterpPart)]


class TestLexerFormatSpecs(unittest.TestCase):
    def test_spec_is_split_off(self) -> None:
        (p,) = interp_parts('"{x:.2f}"')
        self.assertEqual((p.text, p.spec), ("x", ".2f"))

    def test_no_spec(self) -> None:
        (p,) = interp_parts('"{x}"')
        self.assertEqual(p.spec, "")

    def test_empty_spec_is_no_spec(self) -> None:
        (p,) = interp_parts('"{x:}"')
        self.assertEqual(p.spec, "")

    def test_colon_in_brackets_is_not_a_spec(self) -> None:
        (p,) = interp_parts('"{d[1:2]}"')
        self.assertEqual((p.text, p.spec), ("d[1:2]", ""))

    def test_colon_in_dict_literal_is_not_a_spec(self) -> None:
        (p,) = interp_parts('"{ {a: 1}.a }"')
        self.assertEqual((p.text, p.spec), ("{a: 1}.a", ""))

    def test_colon_in_string_is_not_a_spec(self) -> None:
        (p,) = interp_parts("\"{f('a:b'):>8}\"")
        self.assertEqual((p.text, p.spec), ("f('a:b')", ">8"))

    def test_quote_char_as_fill(self) -> None:
        (p,) = interp_parts("\"{x:'>8}\"")
        self.assertEqual(p.spec, "'>8")

    def test_slice_with_step_then_spec(self) -> None:
        (p,) = interp_parts('"{s[::2]:>4}"')
        self.assertEqual((p.text, p.spec), ("s[::2]", ">4"))

    def test_several_parts(self) -> None:
        parts = interp_parts('"{a} {b:5}"')
        self.assertEqual([p.spec for p in parts], ["", "5"])

    def test_nested_brace_in_spec_is_an_error(self) -> None:
        with self.assertRaises(LexError):
            Lexer('"{x:{w}}"').tokenize()

    def test_empty_expression_with_spec(self) -> None:
        with self.assertRaises(LexError):
            Lexer('"{:x}"').tokenize()


class TestParser(unittest.TestCase):
    def test_if_expression_node(self) -> None:
        e = first_expr("let v = if a then 1 else 2 end")
        self.assertIsInstance(e, ast.IfExpr)

    def test_elif_nests_in_else(self) -> None:
        e = first_expr("let v = if a then 1 elif b then 2 else 3 end")
        self.assertIsInstance(e.else_value, ast.IfExpr)

    def test_if_expression_needs_else(self) -> None:
        with self.assertRaises(ParseError) as c:
            parse("let x = if a then 1 end\n")
        self.assertIn("needs an 'else'", c.exception.message)

    def test_if_expression_needs_end(self) -> None:
        with self.assertRaises(ParseError):
            parse("let x = if a then 1 else 2\n")

    def test_if_statement_is_still_a_statement(self) -> None:
        prog = parse("if a then b = 1 else b = 2 end\n")
        self.assertIsInstance(prog.body[0], ast.IfStmt)

    def test_list_comp_node(self) -> None:
        e = first_expr("[x for x in xs if x > 1]")
        self.assertIsInstance(e, ast.ListComp)
        self.assertEqual((e.key_name, e.value_name), (None, "x"))
        self.assertIsNotNone(e.condition)

    def test_list_comp_two_variables(self) -> None:
        e = first_expr("[k for k, v in d]")
        self.assertEqual((e.key_name, e.value_name), ("k", "v"))

    def test_plain_list_unchanged(self) -> None:
        self.assertIsInstance(first_expr("[1, 2, 3,]"), ast.ListLit)
        self.assertIsInstance(first_expr("[]"), ast.ListLit)

    def test_two_fors_rejected(self) -> None:
        with self.assertRaises(ParseError) as c:
            parse("[x for x in a for y in b]\n")
        self.assertIn("only have one 'for'", c.exception.message)

    def test_comp_missing_in(self) -> None:
        with self.assertRaises(ParseError):
            parse("[x for x xs]\n")

    def test_slice_step_node(self) -> None:
        e = first_expr("a[1:5:2]")
        self.assertIsInstance(e, ast.Slice)
        self.assertIsNotNone(e.step)

    def test_double_colon_slices(self) -> None:
        for src in ("a[::2]", "a[::-1]", "a[1::2]", "a[:3:]", "a[::]"):
            self.assertIsInstance(first_expr(src), ast.Slice, src)

    def test_plain_slice_has_no_step(self) -> None:
        self.assertIsNone(first_expr("a[1:2]").step)

    def test_template_part_becomes_format_part(self) -> None:
        e = first_expr('"{x:.2f} {y}"')
        kinds = [type(p) for p in e.parts if not isinstance(p, str)]
        self.assertEqual(kinds, [ast.FormatPart, ast.Ident])


class TestTernary(unittest.TestCase):
    def test_basic(self) -> None:
        self.assertEqual(run('print(if 3 > 1 then "y" else "n" end)'), "y\n")
        self.assertEqual(run('print(if 3 < 1 then "y" else "n" end)'), "n\n")

    def test_elif_chain(self) -> None:
        src = ('fn g(n) return if n < 0 then "neg" elif n == 0 then "zero" '
               'else "pos" end end\nprint(g(-1), g(0), g(5))')
        self.assertEqual(run(src), "neg zero pos\n")

    def test_only_chosen_branch_runs(self) -> None:
        src = "print(if true then 1 else 1 / 0 end)"
        self.assertEqual(run(src), "1\n")

    def test_uses_truthiness(self) -> None:
        self.assertEqual(run('print(if [] then 1 else 2 end)'), "2\n")
        self.assertEqual(run('print(if "x" then 1 else 2 end)'), "1\n")

    def test_multiline(self) -> None:
        src = "let x = if false then\n  1\nelse\n  2\nend\nprint(x)"
        self.assertEqual(run(src), "2\n")

    def test_in_arithmetic_and_nested(self) -> None:
        src = "print(1 + (if true then 2 else 3 end) * 2)\n" \
              "print(if true then if false then 1 else 2 end else 3 end)"
        self.assertEqual(run(src), "5\n2\n")

    def test_in_list_and_call(self) -> None:
        self.assertEqual(run("print([if true then 1 else 2 end, 3])"),
                         "[1, 3]\n")


class TestListComprehension(unittest.TestCase):
    def test_map(self) -> None:
        self.assertEqual(run("print([x * 2 for x in [1, 2, 3]])"),
                         "[2, 4, 6]\n")

    def test_filter(self) -> None:
        self.assertEqual(run("print([x for x in range(10) if x % 3 == 0])"),
                         "[0, 3, 6, 9]\n")

    def test_empty_and_nothing_matches(self) -> None:
        self.assertEqual(run("print([x for x in []], [x for x in [1] if x > 5])"),
                         "[] []\n")

    def test_over_string(self) -> None:
        self.assertEqual(run('print([c for c in "hello" if c != "l"])'),
                         "[h, e, o]\n")

    def test_over_dict_keys(self) -> None:
        self.assertEqual(run("print([k for k in {a: 1, b: 2}])"), "[a, b]\n")

    def test_two_variables_dict(self) -> None:
        self.assertEqual(
            run('print([k + str(v) for k, v in {a: 1, b: 2} if v > 1])'),
            "[b2]\n")

    def test_two_variables_list_gives_index(self) -> None:
        self.assertEqual(run("print([i for i, x in [5, 6, 7] if x > 5])"),
                         "[1, 2]\n")

    def test_nested(self) -> None:
        self.assertEqual(
            run("print([[a * b for b in [1, 2]] for a in [1, 2]])"),
            "[[1, 2], [2, 4]]\n")

    def test_variable_does_not_leak_or_overwrite(self) -> None:
        self.assertEqual(run("let x = 99\nprint([x for x in [1, 2]], x)"),
                         "[1, 2] 99\n")
        self.assertIn("undefined variable 'y'",
                      err("let a = [y for y in [1]]\nprint(y)").message)

    def test_closures_capture_each_item(self) -> None:
        src = "let fs = [fn() => i for i in [1, 2, 3]]\n" \
              "print(fs[0](), fs[1](), fs[2]())"
        self.assertEqual(run(src), "1 2 3\n")

    def test_sees_outer_variables(self) -> None:
        self.assertEqual(run("let k = 10\nprint([x + k for x in [1, 2]])"),
                         "[11, 12]\n")

    def test_multiline(self) -> None:
        src = "print([\n  x + 1\n  for x in [1, 2]\n  if x > 0\n])"
        self.assertEqual(run(src), "[2, 3]\n")

    def test_not_iterable(self) -> None:
        self.assertIn("cannot iterate over int", err("print([x for x in 5])").message)

    def test_error_in_element_is_catchable(self) -> None:
        src = 'try\n  print([1 / x for x in [1, 0]])\ncatch e\n  print("caught")\nend'
        self.assertEqual(run(src), "caught\n")

    def test_source_is_snapshotted(self) -> None:
        src = "let l = [1, 2]\nprint([push(l, 9) for x in l], len(l))"
        self.assertEqual(run(src).split()[-1], "4")

    def test_ternary_inside(self) -> None:
        self.assertEqual(
            run('print([if x > 1 then "b" else "s" end for x in [1, 2]])'),
            "[s, b]\n")


class TestSliceStep(unittest.TestCase):
    A = "let a = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]\n"

    def test_steps(self) -> None:
        cases = {
            "a[::2]": "[0, 2, 4, 6, 8]",
            "a[1::2]": "[1, 3, 5, 7, 9]",
            "a[::-1]": "[9, 8, 7, 6, 5, 4, 3, 2, 1, 0]",
            "a[2:8:3]": "[2, 5]",
            "a[8:2:-2]": "[8, 6, 4]",
            "a[-1::-3]": "[9, 6, 3, 0]",
            "a[::1]": "[0, 1, 2, 3, 4, 5, 6, 7, 8, 9]",
            "a[100::2]": "[]",
        }
        for expr, want in cases.items():
            self.assertEqual(run(self.A + f"print({expr})"), want + "\n", expr)

    def test_strings(self) -> None:
        self.assertEqual(run('print("abcdef"[::2], "abcdef"[::-1], "abcdef"[1:5:2])'),
                         "ace fedcba bd\n")

    def test_zero_step(self) -> None:
        self.assertIn("cannot be 0", err(self.A + "print(a[::0])").message)

    def test_non_int_step(self) -> None:
        self.assertIn("step must be an int", err(self.A + "print(a[::1.5])").message)
        self.assertIn("step must be an int", err(self.A + "print(a[::true])").message)

    def test_old_slices_unchanged(self) -> None:
        self.assertEqual(run(self.A + "print(a[7:], a[:2], a[-2:], a[2:4])"),
                         "[7, 8, 9] [0, 1] [8, 9] [2, 3]\n")

    def test_step_expression(self) -> None:
        self.assertEqual(run(self.A + "let s = 3\nprint(a[::s])"),
                         "[0, 3, 6, 9]\n")


class TestFormatSpecs(unittest.TestCase):
    def test_floats(self) -> None:
        out = run('let p = 3.14159265\n'
                  'print("{p:.2f}|{p:8.3f}|{p:<10.1f}|{p:^10.2f}|{p:08.3f}|{p:+.1f}")')
        self.assertEqual(out, "3.14|   3.142|3.1       |   3.14   |0003.142|+3.1\n")

    def test_ints(self) -> None:
        out = run('let n = 42\nprint("{n:5d}|{n:<5d}|{n:05d}|{1234567:,d}|{n:x}|{n:b}|{n:X}")')
        self.assertEqual(out, "   42|42   |00042|1,234,567|2a|101010|2A\n")

    def test_text(self) -> None:
        out = run('let s = "Ada"\nprint("[{s:>6}][{s:<6}][{s:^7}][{s:*^9}][{s:.2}][{s:s}]")')
        self.assertEqual(out, "[   Ada][Ada   ][  Ada  ][***Ada***][Ad][Ada]\n")

    def test_percent_comma_exponent(self) -> None:
        self.assertEqual(run('print("{0.256:.1%} {1234567.891:,.2f} {42:e}")'),
                         "25.6% 1,234,567.89 4.200000e+01\n")

    def test_non_numbers_are_padded_as_text(self) -> None:
        self.assertEqual(run('print("{true:>6}|{nil:>5}|{[1, 2]:>8}|")'),
                         "  true|  nil|  [1, 2]|\n")

    def test_expressions_and_spaces(self) -> None:
        self.assertEqual(run('let n = 4\nprint("{ n : >4}|{n + 1:3d}|{n * 2.5:.1f}")'),
                         "   4|  5|10.0\n")

    def test_no_spec_unchanged(self) -> None:
        self.assertEqual(run('let x = 2.50\nprint("v={x} {1 + 1}")'), "v=2.5 2\n")

    def test_slice_inside_interpolation(self) -> None:
        self.assertEqual(run('let s = "Ada"\nprint("{s[0:2]:>5}")'), "   Ad\n")

    def test_ternary_via_variable(self) -> None:
        self.assertEqual(
            run('let n = 9\nlet w = if n > 5 then "big" else "small" end\nprint("{w:>6}|")'),
            "   big|\n")

    def test_errors_are_runtime_errors(self) -> None:
        cases = {
            '"{3.5:d}"': "needs a whole number",
            '"{true:d}"': "needs a whole number",
            '"{\'a\':.2f}"': None,
            '"{5:q}"': "not a valid format",
            '"{5:.2}"': "Precision not allowed",
            '"{5:99999f}"': "too big",
        }
        for lit, want in cases.items():
            if want is None:
                continue
            self.assertIn(want, err(f"print({lit})").message, lit)

    def test_text_with_float_type(self) -> None:
        e = err('let s = "a"\nprint("{s:f}")')
        self.assertIn("needs a number", e.message)

    def test_json_looking_text_is_a_spec_not_a_crash(self) -> None:
        # "{a: 1}" means "format a with spec ' 1'" (documented gotcha).
        self.assertEqual(run('let a = 2\nprint("{a: 1}")'), " 2\n")

    def test_error_catchable_with_line(self) -> None:
        out = run('try\n  print("{1.5:d}")\ncatch e\n  print(e)\nend')
        self.assertTrue(out.startswith("line 2:"))


class TestFormattingModule(unittest.TestCase):
    S = staticmethod(lambda v: "<%s>" % (v,))

    def test_empty_spec_uses_stringify(self) -> None:
        self.assertEqual(format_value(5, "", self.S), "<5>")

    def test_number_formatting(self) -> None:
        self.assertEqual(format_value(2.0, ".1f", self.S), "2.0")

    def test_text_uses_callback(self) -> None:
        self.assertEqual(format_value(None, ">6", self.S), "<None>")

    def test_s_type_on_number(self) -> None:
        self.assertEqual(format_value(5, "s", self.S), "<5>")

    def test_bad_spec(self) -> None:
        with self.assertRaises(FormatSpecError):
            format_value(1, "zz", self.S)

    def test_huge_width(self) -> None:
        with self.assertRaises(FormatSpecError):
            format_value(1, "5000", self.S)

    def test_huge_int_with_f(self) -> None:
        with self.assertRaises(FormatSpecError):
            format_value(10 ** 400, ".2f", self.S)

    def test_bool_rejected_for_numeric_types(self) -> None:
        with self.assertRaises(FormatSpecError):
            format_value(True, ".1f", self.S)


class TestPhase12Misc(unittest.TestCase):
    def test_ast_dump_works(self) -> None:
        from vyrel.main import main
        import os, tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.vyr")
        with open(p, "w", encoding="utf-8") as f:
            f.write('print([x for x in [1] if x], if true then 1 else 2 end, '
                    '[1][::2], "{1:3d}")\n')
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--ast", p]), 0)
        for name in ("ListComp", "IfExpr", "Slice", "FormatPart"):
            self.assertIn(name, buf.getvalue())

    def test_repl_balanced_if_expression(self) -> None:
        from vyrel.repl import _looks_incomplete
        self.assertFalse(_looks_incomplete("let x = if a then 1 else 2 end"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
