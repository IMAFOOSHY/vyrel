"""Release-hardening tests (1.0): scoping, control-flow rules, uncaught
throw, block-form functions, escaped quotes in templates, strict coercion,
bool dict keys, sort keys, friendly arity errors and "called from" trails."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from vyrel import ast_nodes as ast
from vyrel.errors import ParseError, VyrelRuntimeError, format_error
from vyrel.interpreter import Interpreter
from vyrel.lexer import Lexer
from vyrel.parser import parse
from vyrel.tokens import InterpPart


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


class TestBlockScoping(unittest.TestCase):
    def test_let_in_block_shadows_and_does_not_leak(self) -> None:
        out = run("let x = 1\nif true then\n  let x = 2\n  print(x)\nend\nprint(x)")
        self.assertEqual(out, "2\n1\n")

    def test_block_variable_not_visible_after(self) -> None:
        self.assertIn("undefined variable 'z'",
                      err("if true then let z = 1 end\nprint(z)").message)

    def test_assignment_still_reaches_outer(self) -> None:
        out = run("let n = 0\nfor i in [1, 2, 3] do\n  n += i\nend\nprint(n)")
        self.assertEqual(out, "6\n")

    def test_closures_in_loops_capture_each_value(self) -> None:
        out = run("let fs = []\nfor i in [1, 2, 3] do push(fs, fn() => i) end\n"
                  "print(fs[0](), fs[1](), fs[2]())")
        self.assertEqual(out, "1 2 3\n")

    def test_while_body_gets_fresh_scope(self) -> None:
        out = run("let n = 0\nwhile n < 2 do\n  let t = n\n  n += 1\nend\nprint(n)")
        self.assertEqual(out, "2\n")

    def test_catch_variable_is_scoped(self) -> None:
        out = run('try\n  throw "a"\ncatch e\n  print(e)\nend\n'
                  'try\n  print(e)\ncatch m\n  print("gone")\nend')
        self.assertEqual(out, "a\ngone\n")

    def test_match_arm_scope(self) -> None:
        out = run("let v = 1\nmatch 1\n  case 1 then\n    let v = 5\n    print(v)\nend\nprint(v)")
        self.assertEqual(out, "5\n1\n")

    def test_functions_can_still_recurse_and_see_globals(self) -> None:
        out = run("let base = 10\nfn f(n)\n  if n == 0 then return base end\n"
                  "  return f(n - 1)\nend\nprint(f(3))")
        self.assertEqual(out, "10\n")


class TestControlFlowRules(unittest.TestCase):
    def parse_error(self, src: str) -> str:
        with self.assertRaises(ParseError) as c:
            parse(src + "\n")
        return c.exception.message

    def test_top_level_return(self) -> None:
        self.assertIn("inside a function", self.parse_error("return 1"))

    def test_top_level_break_continue(self) -> None:
        self.assertIn("inside a 'while' or 'for'", self.parse_error("break"))
        self.assertIn("inside a 'while' or 'for'", self.parse_error("continue"))

    def test_break_in_function_inside_loop(self) -> None:
        msg = self.parse_error("for i in [1] do\n  fn g() break end\nend")
        self.assertIn("'break'", msg)

    def test_break_in_if_inside_loop_is_fine(self) -> None:
        self.assertEqual(
            run("for i in [1, 2, 3] do\n  if i == 2 then break end\n  print(i)\nend"),
            "1\n")

    def test_return_in_loop_in_function_is_fine(self) -> None:
        self.assertEqual(
            run("fn f()\n  for i in [1, 2] do return i end\nend\nprint(f())"), "1\n")

    def test_return_inside_method(self) -> None:
        self.assertEqual(
            run("class A\n  fn m() return 7 end\nend\nprint(A().m())"), "7\n")


class TestUncaughtThrow(unittest.TestCase):
    def test_becomes_a_normal_error_with_position(self) -> None:
        e = err('fn f() throw "boom" end\nf()')
        self.assertEqual(e.message, "uncaught error: boom")
        self.assertEqual(e.line, 1)

    def test_thrown_dict(self) -> None:
        self.assertEqual(err("throw {code: 1}").message,
                         "uncaught error: {code: 1}")

    def test_catchable_still_works(self) -> None:
        self.assertEqual(run('try\n  throw 5\ncatch e\n  print(e)\nend'), "5\n")


class TestBlockFunctions(unittest.TestCase):
    def test_block_fn_value(self) -> None:
        out = run("let d = fn(x)\n  let y = x * 2\n  return y\nend\nprint(d(4))")
        self.assertEqual(out, "8\n")

    def test_multistatement_callback_in_call(self) -> None:
        out = run("print(map([1, 2, 3], fn(x)\n  if x > 1 then\n    return x * 10\n"
                  "  end\n  return 0\nend))")
        self.assertEqual(out, "[0, 20, 30]\n")

    def test_closure_over_loop_variable(self) -> None:
        out = run("let g = nil\nfor i in [7] do\n  g = fn()\n    return i\n  end\nend\nprint(g())")
        self.assertEqual(out, "7\n")

    def test_prints_as_fn(self) -> None:
        self.assertEqual(run("print(fn() return 1 end)"), "<fn>\n")

    def test_node_type(self) -> None:
        stmt = parse("let f = fn(a)\n  return a\nend\n").body[0]
        self.assertIsInstance(stmt.value, ast.FnExpr)

    def test_wrong_argument_count_message(self) -> None:
        self.assertIn("this anonymous function is missing argument 'b'",
                      err("let f = fn(a, b) => a\nf(1)").message)


class TestEscapedQuotesInTemplates(unittest.TestCase):
    def test_escaped_double_quotes(self) -> None:
        out = run('fn f(x) return "<" + x + ">" end\nprint("a {f(\\"x\\")} b")')
        self.assertEqual(out, "a <x> b\n")

    def test_dict_lookup_with_spec(self) -> None:
        out = run('let d = {k: "v"}\nprint("{d[\\"k\\"]:>4}|")')
        self.assertEqual(out, "   v|\n")

    def test_single_quote_outer(self) -> None:
        out = run("fn f(x) return x end\nprint('s {f(\\'y\\')}')")
        self.assertEqual(out, "s y\n")

    def test_mixed_styles_still_work(self) -> None:
        out = run("fn f(x) return x end\nprint(\"{f('z')}\")")
        self.assertEqual(out, "z\n")

    def test_inner_escaped_apostrophe(self) -> None:
        out = run("fn f(x) return x end\nprint(\"{f('it\\'s')}\")")
        self.assertEqual(out, "it's\n")

    def test_colon_inside_escaped_string_is_not_a_spec(self) -> None:
        out = run('print("{\\"a:b\\":>5}")')
        self.assertEqual(out, "  a:b\n")

    def test_token_text_is_clean(self) -> None:
        tok = Lexer('"{f(\\"x\\")}"').tokenize()[0]
        part = [p for p in tok.value if isinstance(p, InterpPart)][0]
        self.assertEqual(part.text, 'f("x")')

    def test_plain_escapes_outside_braces_unchanged(self) -> None:
        self.assertEqual(run('print("say \\"hi\\" {1 + 1}")'), 'say "hi" 2\n')


class TestStrictCoercionAndKeys(unittest.TestCase):
    def test_stdlib_rejects_text_for_numbers(self) -> None:
        self.assertIn("must be an integer",
                      err('import strings\nprint(strings.repeat("a", "3"))').message)
        self.assertIn("must be a number",
                      err('import math\nprint(math.sqrt("4"))').message)

    def test_stdlib_rejects_bool_for_numbers(self) -> None:
        self.assertIn("must be an integer",
                      err('import strings\nprint(strings.repeat("a", true))').message)

    def test_integral_float_still_ok(self) -> None:
        self.assertEqual(run('import strings\nprint(strings.repeat("a", 3.0))'), "aaa\n")

    def test_conversion_functions_still_parse_text(self) -> None:
        out = run('import core\nprint(core.to_int("42"), core.to_float("2.5"), core.to_int(3.9))')
        self.assertEqual(out, "42 2.5 3\n")

    def test_bool_dict_keys_rejected(self) -> None:
        self.assertIn("bool cannot be used as a dict key", err("print({true: 1})").message)
        self.assertIn("bool cannot be used as a dict key",
                      err("let d = {}\nd[false] = 1").message)

    def test_bool_does_not_find_int_key(self) -> None:
        self.assertIn("not found", err("let d = {1: 2}\nprint(d[true])").message)
        self.assertEqual(run("let d = {1: 2}\nprint(true in d, 1 in d)"), "false true\n")


class TestSortKeyAndArity(unittest.TestCase):
    def test_sort_with_key(self) -> None:
        out = run('print(sort(["ccc", "a", "bb"], fn(s) => len(s)))')
        self.assertEqual(out, "[a, bb, ccc]\n")

    def test_sort_dicts_by_field(self) -> None:
        out = run('let p = [{a: 3}, {a: 1}, {a: 2}]\nprint(sort(p, fn(x) => x["a"]))')
        self.assertEqual(out, "[{a: 1}, {a: 2}, {a: 3}]\n")

    def test_sort_unchanged_without_key(self) -> None:
        self.assertEqual(run("let l = [3, 1, 2]\nprint(sort(l), l)"), "[1, 2, 3] [3, 1, 2]\n")

    def test_builtin_arity_message(self) -> None:
        self.assertEqual(err("print(len())").message, "len() takes 1 argument but 0 were given")
        self.assertEqual(err("print(len(1, 2))").message,
                         "len() takes 1 argument but 2 were given")
        self.assertEqual(err("print(slice([1]))").message,
                         "slice() takes 2 to 3 arguments but 1 was given")

    def test_no_python_internals_leak(self) -> None:
        self.assertNotIn("_make", err("print(len())").message)


class TestGrammarOfMessages(unittest.TestCase):
    def test_articles(self) -> None:
        self.assertEqual(err("print(true + 1)").message, "cannot add a bool and an int")
        self.assertEqual(err('print(1 + "a")').message, "cannot add an int and a str")


class TestCallTrail(unittest.TestCase):
    SRC = ("fn inner(x)\n  return x / 0\nend\nfn outer(y)\n  return inner(y) + 1\nend\n"
           "print(outer(5))\n")

    def test_trace_recorded(self) -> None:
        e = err(self.SRC)
        self.assertEqual(e.trace, [("inner()", 5), ("outer()", 7)])

    def test_trail_is_printed(self) -> None:
        e = err(self.SRC)
        text = format_error(e, self.SRC)
        self.assertIn("called from inner() at line 5", text)
        self.assertIn("called from outer() at line 7", text)

    def test_top_level_error_has_no_trail(self) -> None:
        e = err("print(1 / 0)")
        self.assertEqual(e.trace, [])
        self.assertNotIn("called from", format_error(e, "print(1 / 0)\n"))

    def test_recursion_is_folded(self) -> None:
        src = "fn f(n) return f(n + 1) end\nf(1)\n"
        text = format_error(err(src), src)
        self.assertIn("repeated 1000 times", text)
        self.assertLess(len(text.splitlines()), 12)

    def test_callbacks_from_builtins_add_no_bogus_line(self) -> None:
        e = err("let r = map([1, 0], fn(x) => 1 / x)")
        self.assertEqual(e.trace, [])


class TestSmallKindnesses(unittest.TestCase):
    def test_plusplus_hint(self) -> None:
        with self.assertRaises(ParseError) as c:
            parse("let a = 1\na++\n")
        self.assertIn("x += 1", c.exception.message)

    def test_minusminus_hint(self) -> None:
        with self.assertRaises(ParseError) as c:
            parse("let a = 1\na--\n")
        self.assertIn("x -= 1", c.exception.message)

    def test_minus_minus_expression_still_fine(self) -> None:
        self.assertEqual(run("print(5 - -1)"), "6\n")

    def test_join_argument_order_hint(self) -> None:
        self.assertIn("separator first",
                      err('import strings\nprint(strings.join(["a"], "-"))').message)

    def test_type_of_builtin_is_function(self) -> None:
        self.assertEqual(run("print(type(print), type(fn() => 1))"),
                         "function function\n")

    def test_version_is_one_point_oh(self) -> None:
        from vyrel import __version__
        self.assertEqual(__version__, "1.0.0")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
