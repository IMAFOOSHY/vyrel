"""Tree-walking interpreter for Vyrel.

Evaluates a :class:`vyrel.ast_nodes.Program` against an
:class:`Environment` (lexical scoping, closures, ``let``/``const``).
Provides builtins, a stdlib registry (core/collections/strings/files/math/gfx
in Phase 5 batch A), classes/instances with implicit ``self`` and ``super``,
exceptions (``throw``/``try``/``catch``/``finally``), and a call-depth limit
of 1000.

Interpretation calls not pinned by the spec are documented in
``docs/DECISIONS.md``.
"""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional, Tuple

from . import ast_nodes as ast
from .formatting import FormatSpecError, format_value
from .errors import VyrelError, VyrelRuntimeError

# Our MAX_CALL_DEPTH check must fire before Python's own RecursionError.
if sys.getrecursionlimit() < 10000:
    sys.setrecursionlimit(10000)


# --------------------------------------------------------------------------- #
# Internal control-flow signals                                               #
# --------------------------------------------------------------------------- #


class _ReturnSignal(Exception):
    def __init__(self, value: Any) -> None:
        self.value = value


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


class _ThrownValue(Exception):
    def __init__(self, value: Any, line: Optional[int] = None,
                 column: Optional[int] = None) -> None:
        self.value = value
        self.line = line
        self.column = column


def _attach_position(err: VyrelRuntimeError, node: Any) -> None:
    """Give ``err`` the line/column of ``node`` if it doesn't have one yet.

    Errors raised deep inside helpers (scope lookups, stdlib code) don't know
    where they happened.  The interpreter fills the position in as the error
    travels up through the statement or expression that was running.
    """
    if err.line is None:
        err.line = getattr(node, "line", None)
        err.column = getattr(node, "column", None)
        err.args = (err._render_plain(),)


def _caught_value(exc: BaseException) -> Any:
    """Value a ``catch`` variable receives for a given exception.

    ``throw`` hands over the thrown value unchanged.  Runtime errors arrive as
    plain strings such as ``"line 7: cannot divide by zero"`` (spec 1.3).
    """
    if isinstance(exc, _ThrownValue):
        return exc.value
    if isinstance(exc, VyrelRuntimeError):
        if exc.line is not None:
            return f"line {exc.line}: {exc.message}"
        return exc.message
    return "stack overflow: too many nested calls"


def _show_key(key: Any) -> str:
    """Short, readable form of a dict key for error messages."""
    if isinstance(key, str):
        return f'"{key}"'
    return _stringify(key)


def _size_phrase(target: Any) -> str:
    n = len(target)
    if isinstance(target, str):
        return f"string has {n} character{'s' if n != 1 else ''}"
    return f"list has {n} item{'s' if n != 1 else ''}"



# --------------------------------------------------------------------------- #
# Environment                                                                 #
# --------------------------------------------------------------------------- #


class _Binding:
    __slots__ = ("value", "is_const")

    def __init__(self, value: Any, is_const: bool) -> None:
        self.value = value
        self.is_const = is_const


class Environment:
    """Lexical scope chain used by the interpreter."""

    __slots__ = ("parent", "bindings", "name")

    def __init__(
        self, parent: Optional["Environment"] = None, name: str = "",
    ) -> None:
        self.parent = parent
        self.bindings: Dict[str, _Binding] = {}
        self.name = name

    def define(self, name: str, value: Any, *, is_const: bool = False) -> None:
        self.bindings[name] = _Binding(value, is_const)

    def get(self, name: str) -> Any:
        env: Optional[Environment] = self
        while env is not None:
            b = env.bindings.get(name)
            if b is not None:
                return b.value
            env = env.parent
        raise VyrelRuntimeError(f"undefined variable '{name}'")

    def has(self, name: str) -> bool:
        env: Optional[Environment] = self
        while env is not None:
            if name in env.bindings:
                return True
            env = env.parent
        return False

    def assign(self, name: str, value: Any) -> None:
        env: Optional[Environment] = self
        while env is not None:
            b = env.bindings.get(name)
            if b is not None:
                if b.is_const:
                    raise VyrelRuntimeError(
                        f"cannot reassign constant '{name}'"
                    )
                b.value = value
                return
            env = env.parent
        raise VyrelRuntimeError(
            f"undefined variable '{name}' (did you forget 'let'?)"
        )


# --------------------------------------------------------------------------- #
# User-defined value wrappers                                                 #
# --------------------------------------------------------------------------- #


class VyrelFunction:
    __slots__ = ("params", "body", "closure", "name")

    def __init__(
        self,
        params: Tuple[ast.Param, ...],
        body: Tuple[ast.Stmt, ...],
        closure: Environment,
        name: str,
    ) -> None:
        self.params = params
        self.body = body
        self.closure = closure
        self.name = name


class VyrelLambda:
    __slots__ = ("params", "body", "closure", "name")

    def __init__(
        self,
        params: Tuple[ast.Param, ...],
        body: ast.Expr,
        closure: Environment,
        name: str = "<lambda>",
    ) -> None:
        self.params = params
        self.body = body
        self.closure = closure
        self.name = name


class VyrelClass:
    __slots__ = ("name", "superclass", "methods")

    def __init__(
        self,
        name: str,
        superclass: Optional["VyrelClass"],
        methods: Dict[str, VyrelFunction],
    ) -> None:
        self.name = name
        self.superclass = superclass
        self.methods = methods

    def find_method(self, name: str) -> Optional[VyrelFunction]:
        cls: Optional[VyrelClass] = self
        while cls is not None:
            m = cls.methods.get(name)
            if m is not None:
                return m
            cls = cls.superclass
        return None


class VyrelInstance:
    __slots__ = ("cls", "fields")

    def __init__(self, cls: VyrelClass) -> None:
        self.cls = cls
        self.fields: Dict[str, Any] = {}


class VyrelModule:
    __slots__ = ("name", "attrs")

    def __init__(self, name: str, attrs: Dict[str, Any]) -> None:
        self.name = name
        self.attrs = attrs


class _BoundMethod:
    __slots__ = ("fn", "instance")

    def __init__(self, fn: VyrelFunction, instance: VyrelInstance) -> None:
        self.fn = fn
        self.instance = instance


class _SuperProxy:
    __slots__ = ("instance",)

    def __init__(self, instance: VyrelInstance) -> None:
        self.instance = instance


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


def _truthy(value: Any) -> bool:
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, list, dict)):
        return len(value) > 0
    return True


def _type_name(value: Any) -> str:
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    if isinstance(value, (VyrelFunction, VyrelLambda, _BoundMethod)):
        return "function"
    if isinstance(value, VyrelClass):
        return "class"
    if isinstance(value, VyrelInstance):
        return "instance"
    if isinstance(value, VyrelModule):
        return "module"
    # Native handles (meshes, cameras, ...) may advertise a friendlier name.
    name = getattr(value, "vyrel_type_name", None)
    if isinstance(name, str):
        return name
    if callable(value):
        return "function"  # builtins such as print / len
    return "native"


#: Biggest list ``range()`` will build.
MAX_RANGE_ITEMS = 10_000_000


def _describe_for_convert(value: Any) -> str:
    """Wording for int()/float() errors: show a bad string, name other types."""
    if isinstance(value, str):
        shown = value if len(value) <= 30 else value[:27] + "..."
        return f'the text "{shown}"'
    return _type_name(value)


def _stringify(value: Any, interp: "Optional[Interpreter]" = None) -> str:
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, float):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, VyrelInstance):
        to_string = value.cls.find_method("to_string")
        if to_string is not None and interp is not None:
            result = interp._call_function(to_string, [], instance=value)
            return _stringify(result, interp)
        return f"<{value.cls.name} instance>"
    if isinstance(value, list):
        return "[" + ", ".join(_stringify(v, interp) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(
            f"{_stringify(k, interp)}: {_stringify(v, interp)}"
            for k, v in value.items()
        ) + "}"
    # Everything below used to fall through to Python's repr, which leaked
    # text like "<vyrel.interpreter.VyrelFunction object at 0x7f...>".
    if isinstance(value, (VyrelFunction, VyrelLambda)):
        return f"<fn {value.name}>" if value.name != "<lambda>" else "<fn>"
    if isinstance(value, _BoundMethod):
        return f"<method {value.fn.name}>"
    if isinstance(value, VyrelClass):
        return f"<class {value.name}>"
    if isinstance(value, VyrelModule):
        return f"<module {value.name}>"
    if callable(value):
        name = getattr(value, "__name__", "function").lstrip("_")
        return f"<builtin {name}>"
    # Native handles (meshes, cameras, ...): keep their own text if they
    # define a readable __str__/__repr__, else show a neutral placeholder.
    text = str(value)
    if " object at 0x" in text:
        return f"<{_type_name(value)}>"
    return text


def _eq(a: Any, b: Any) -> bool:
    """Vyrel equality: like Python's, but ``true`` is never equal to ``1``
    (also when they sit inside lists or dicts)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, list) and isinstance(b, list):
        if a is b:
            return True
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if a is b:
            return True
        if a.keys() != b.keys():
            return False
        return all(_eq(v, b[k]) for k, v in a.items())
    return a == b


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _call_label(func: Any) -> str:
    """How a called function is named in a "called from" line."""
    if isinstance(func, _BoundMethod):
        return f"{func.fn.name}()"
    if isinstance(func, VyrelClass):
        return f"{func.name}()"
    name = func.name
    return "an anonymous function" if name == "<lambda>" else f"{name}()"


def _arity_text(name: str, func: Any, given: int) -> str:
    """"sort() takes 1 or 2 arguments but 3 were given" for a builtin."""
    import inspect
    try:
        params = [
            p for p in inspect.signature(func).parameters.values()
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
        ]
        variadic = any(
            p.kind is p.VAR_POSITIONAL
            for p in inspect.signature(func).parameters.values())
    except (TypeError, ValueError):
        return f"{name}() was called with the wrong number of arguments"
    most = len(params)
    least = sum(1 for p in params if p.default is p.empty)
    if variadic:
        want = f"at least {least}"
    elif least == most:
        want = str(most)
    else:
        want = f"{least} to {most}"
    plural = "argument" if want == "1" else "arguments"
    return f"{name}() takes {want} {plural} but {given} " \
           f"{'was' if given == 1 else 'were'} given"


_BOOL_KEY_HINT = ' (use the text "true"/"false", or a number)'


def _a(value: Any) -> str:
    """"a bool" / "an int": the value's type name with the right article."""
    name = _type_name(value)
    return f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --------------------------------------------------------------------------- #
# The interpreter                                                             #
# --------------------------------------------------------------------------- #


#: Collection helpers installed as globals (no import needed).
GLOBAL_COLLECTION_NAMES = (
    "push", "pop", "first", "last", "slice", "reverse", "sort", "contains",
    "keys", "values", "has", "map", "filter", "each", "reduce",
)


class Interpreter:
    MAX_CALL_DEPTH = 1000

    def __init__(self, argv: Optional[List[str]] = None) -> None:
        self.globals = Environment(name="<global>")
        self._depth = 0
        # What ``sys.argv`` shows: the program path, then its arguments.
        # Like Python's own REPL, a session with no program has [""].
        self.argv: List[str] = list(argv) if argv is not None else [""]
        self._install_builtins()

    def run(self, program: ast.Program) -> None:
        try:
            self._exec_block(program.body, self.globals)
        except _ThrownValue as thrown:
            raise self._uncaught(thrown) from None

    def eval_expr(self, expr: ast.Expr, env: Optional[Environment] = None) -> Any:
        if env is None:
            env = self.globals
        try:
            return self._eval(expr, env)
        except _ThrownValue as thrown:
            raise self._uncaught(thrown) from None

    def exec_block(self, stmts: Tuple[ast.Stmt, ...]) -> None:
        try:
            self._exec_block(stmts, self.globals)
        except _ThrownValue as thrown:
            raise self._uncaught(thrown) from None

    def _uncaught(self, thrown: "_ThrownValue") -> VyrelRuntimeError:
        """A ``throw`` that nothing caught ends the program like any error."""
        return VyrelRuntimeError(
            f"uncaught error: {_stringify(thrown.value, self)}",
            line=thrown.line, column=thrown.column,
        )

    # ------------------------------------------------------------------ #
    # Builtins                                                           #
    # ------------------------------------------------------------------ #

    def _install_builtins(self) -> None:
        def _print(*args: Any) -> None:
            print(" ".join(_stringify(a, self) for a in args))

        def _range(*args: int) -> List[int]:
            r = range(*args)
            if len(r) > MAX_RANGE_ITEMS:
                raise VyrelRuntimeError(
                    f"range is too big ({len(r)} items; the limit is "
                    f"{MAX_RANGE_ITEMS:,}) - use a while loop instead"
                )
            return list(r)

        def _len(x: Any) -> int:
            try:
                return len(x)
            except TypeError:
                raise VyrelRuntimeError(
                    f"cannot get length of {_type_name(x)}"
                )

        def _to_str(x: Any = "") -> str:
            return _stringify(x, self)

        def _to_int(x: Any = 0) -> int:
            if isinstance(x, bool):
                return int(x)
            if isinstance(x, (int, float, str)) and not (
                    isinstance(x, str) and "_" in x):
                # (Python accepts "1_000"; Vyrel text must be plain digits.)
                try:
                    return int(x)
                except (TypeError, ValueError, OverflowError):
                    pass
            raise VyrelRuntimeError(
                f"cannot convert {_describe_for_convert(x)} to int"
            )

        def _to_float(x: Any = 0.0) -> float:
            if isinstance(x, (int, float, str)) and not (
                    isinstance(x, str) and "_" in x):
                try:
                    return float(x)
                except (TypeError, ValueError, OverflowError):
                    pass
            raise VyrelRuntimeError(
                f"cannot convert {_describe_for_convert(x)} to float"
            )

        def _to_bool(x: Any = False) -> bool:
            return _truthy(x)

        def _type_of(x: Any = None) -> str:
            return _type_name(x)

        def _input(prompt: Any = "") -> str:
            # Python's input() shows the prompt, reads one line and strips
            # the newline.  Running out of input is a catchable Vyrel error
            # (not nil) so `"Hi, " + input()` never fails with a confusing
            # "cannot add str and nil" message.
            try:
                return input(_stringify(prompt, self))
            except EOFError:
                raise VyrelRuntimeError(
                    "input() reached the end of the input - "
                    "there was nothing more to read"
                ) from None

        builtins: Tuple[Tuple[str, Any], ...] = (
            ("print", _print),
            ("range", _range),
            ("len", _len),
            ("str", _to_str),
            ("int", _to_int),
            ("float", _to_float),
            ("bool", _to_bool),
            ("abs", abs),
            ("min", min),
            ("max", max),
            ("round", round),
            ("type", _type_of),
            ("input", _input),
        )
        for name, value in builtins:
            try:
                value.__name__ = name  # error text says int(), not to_int()
            except (AttributeError, TypeError):
                pass  # C builtins (abs, min, ...) already have their name
            self.globals.define(name, value, is_const=True)

        # Everyday list/dict helpers are available without an import.  (The
        # rarer ones, `get` and `items`, stay in `import collections`.)
        from . import stdlib as _stdlib

        def _global_call_fn(fn_value: Any, args: list) -> Any:
            return self._call_value(fn_value, args, None, None)  # type: ignore[arg-type]

        coll = _stdlib.load_module("collections", call_fn=_global_call_fn) or {}
        for name in GLOBAL_COLLECTION_NAMES:
            if name in coll:
                self.globals.define(name, coll[name], is_const=True)

    # ------------------------------------------------------------------ #
    # Statements                                                         #
    # ------------------------------------------------------------------ #

    def _exec_block(self, stmts: Tuple[ast.Stmt, ...], env: Environment) -> None:
        for stmt in stmts:
            try:
                self._exec_stmt(stmt, env)
            except VyrelRuntimeError as err:
                _attach_position(err, stmt)
                raise

    def _exec_stmt(self, stmt: ast.Stmt, env: Environment) -> None:
        if isinstance(stmt, ast.ExprStmt):
            self._eval(stmt.expr, env)
            return

        if isinstance(stmt, ast.LetStmt):
            value = self._eval(stmt.value, env)
            env.define(stmt.name, value, is_const=stmt.is_const)
            return

        if isinstance(stmt, ast.AssignStmt):
            value = self._eval(stmt.value, env)
            if stmt.op != "=":
                current = self._read_target(stmt.target, env)
                value = self._apply_binop(
                    stmt.op[0], current, value,
                    stmt.target.line, stmt.target.column,
                )
            self._write_target(stmt.target, value, env)
            return

        if isinstance(stmt, ast.ReturnStmt):
            value = self._eval(stmt.value, env) if stmt.value is not None else None
            raise _ReturnSignal(value)

        if isinstance(stmt, ast.BreakStmt):
            raise _BreakSignal()

        if isinstance(stmt, ast.ContinueStmt):
            raise _ContinueSignal()

        if isinstance(stmt, ast.IfStmt):
            for cond, body in stmt.branches:
                if _truthy(self._eval(cond, env)):
                    self._exec_block(body, Environment(env))
                    return
            if stmt.else_body:
                self._exec_block(stmt.else_body, Environment(env))
            return

        if isinstance(stmt, ast.WhileStmt):
            while _truthy(self._eval(stmt.condition, env)):
                try:
                    self._exec_block(stmt.body, Environment(env))
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
            return

        if isinstance(stmt, ast.ForStmt):
            self._exec_for(stmt, env)
            return

        if isinstance(stmt, ast.ThrowStmt):
            raise _ThrownValue(
                self._eval(stmt.value, env), stmt.line, stmt.column,
            )

        if isinstance(stmt, ast.TryStmt):
            self._exec_try(stmt, env)
            return

        if isinstance(stmt, ast.MatchStmt):
            self._exec_match(stmt, env)
            return

        if isinstance(stmt, ast.FunctionDecl):
            env.define(stmt.name, VyrelFunction(
                stmt.params, stmt.body, env, stmt.name,
            ))
            return

        if isinstance(stmt, ast.ClassDecl):
            superclass: Optional[VyrelClass] = None
            if stmt.superclass is not None:
                sup = env.get(stmt.superclass)
                if not isinstance(sup, VyrelClass):
                    raise VyrelRuntimeError(
                        f"'{stmt.superclass}' is not a class",
                        line=stmt.line, column=stmt.column,
                    )
                superclass = sup
            methods: Dict[str, VyrelFunction] = {}
            for m in stmt.methods:
                methods[m.name] = VyrelFunction(m.params, m.body, env, m.name)
            env.define(stmt.name, VyrelClass(stmt.name, superclass, methods))
            return

        if isinstance(stmt, ast.ImportStmt):
            if stmt.is_file:
                raise VyrelRuntimeError(
                    "importing .vyr files is not yet supported",
                    line=stmt.line, column=stmt.column,
                )
            mod = self._load_builtin_module(stmt.module, stmt.line, stmt.column)
            name = stmt.alias if stmt.alias is not None else stmt.module
            env.define(name, mod)
            return

        if isinstance(stmt, ast.FromImportStmt):
            if stmt.is_file:
                raise VyrelRuntimeError(
                    "importing .vyr files is not yet supported",
                    line=stmt.line, column=stmt.column,
                )
            mod = self._load_builtin_module(stmt.module, stmt.line, stmt.column)
            for orig, alias in stmt.names:
                if orig not in mod.attrs:
                    raise VyrelRuntimeError(
                        f"module '{stmt.module}' has no name '{orig}'",
                        line=stmt.line, column=stmt.column,
                    )
                env.define(alias if alias else orig, mod.attrs[orig])
            return

        raise VyrelRuntimeError(
            f"internal: unknown statement {type(stmt).__name__}",
        )

    def _iteration_pairs(
        self, iterable: Any, want_key: bool, node: ast.Node,
    ) -> List[Tuple[Any, Any]]:
        """The ``(key, value)`` pairs a ``for`` loop or comprehension visits.

        Dicts give ``(key, value)``; lists and strings give ``(index,
        item)``.  Without a key variable the first element is None and only
        the value (a dict's *key*, or a list's item) is used.  The pairs are
        a snapshot, so changing the collection while looping is safe.
        """
        items: List[Tuple[Any, Any]] = []
        if isinstance(iterable, dict):
            for k, v in iterable.items():
                items.append((k, v) if want_key else (None, k))
        elif isinstance(iterable, (list, str)):
            for i, v in enumerate(iterable):
                items.append((i, v) if want_key else (None, v))
        else:
            raise VyrelRuntimeError(
                f"cannot iterate over {_type_name(iterable)}",
                line=node.line, column=node.column,
            )
        return items

    def _exec_for(self, stmt: ast.ForStmt, env: Environment) -> None:
        iterable = self._eval(stmt.iterable, env)
        items = self._iteration_pairs(
            iterable, stmt.key_name is not None, stmt,
        )
        for k, v in items:
            inner = Environment(env)  # fresh scope per pass: closures keep their own value
            if stmt.key_name is not None:
                inner.define(stmt.key_name, k)
            inner.define(stmt.value_name, v)
            try:
                self._exec_block(stmt.body, inner)
            except _ContinueSignal:
                continue
            except _BreakSignal:
                break

    def _exec_try(self, stmt: ast.TryStmt, env: Environment) -> None:
        try:
            try:
                self._exec_block(stmt.body, Environment(env))
            except (_ThrownValue, VyrelRuntimeError, RecursionError) as exc:
                if stmt.catch_name is None:
                    raise
                catch_env = Environment(env)
                catch_env.define(stmt.catch_name, _caught_value(exc))
                self._exec_block(stmt.catch_body, catch_env)
        finally:
            if stmt.finally_body:
                self._exec_block(stmt.finally_body, Environment(env))

    def _exec_match(self, stmt: ast.MatchStmt, env: Environment) -> None:
        subject = self._eval(stmt.subject, env)
        for arm in stmt.arms:
            for pat in arm.patterns:
                if _eq(subject, pat):
                    self._exec_block(arm.body, Environment(env))
                    return
        if stmt.else_body:
            self._exec_block(stmt.else_body, Environment(env))

    def _read_target(self, target: ast.Expr, env: Environment) -> Any:
        if isinstance(target, ast.Ident):
            return env.get(target.name)
        if isinstance(target, ast.Attr):
            return self._eval_attr(target, env)
        if isinstance(target, ast.Index):
            return self._index(
                self._eval(target.target, env),
                self._eval(target.index, env),
                target,
            )
        raise VyrelRuntimeError(
            "internal: invalid assignment target",
            line=target.line, column=target.column,
        )

    def _write_target(self, target: ast.Expr, value: Any, env: Environment) -> None:
        if isinstance(target, ast.Ident):
            try:
                env.assign(target.name, value)
            except VyrelRuntimeError as err:
                _attach_position(err, target)
                raise
            return
        if isinstance(target, ast.Attr):
            obj = self._eval(target.target, env)
            if isinstance(obj, VyrelInstance):
                obj.fields[target.name] = value
                return
            if isinstance(obj, dict):
                obj[target.name] = value
                return
            raise VyrelRuntimeError(
                f"cannot set attribute '{target.name}' on {_type_name(obj)}",
                line=target.line, column=target.column,
            )
        if isinstance(target, ast.Index):
            obj = self._eval(target.target, env)
            idx = self._eval(target.index, env)
            if isinstance(idx, bool) and isinstance(obj, list):
                raise VyrelRuntimeError(
                    "list index must be an int, not bool",
                    line=target.line, column=target.column,
                )
            if isinstance(idx, bool) and isinstance(obj, dict):
                raise VyrelRuntimeError(
                    f"a bool cannot be used as a dict key{_BOOL_KEY_HINT}",
                    line=target.line, column=target.column,
                )
            try:
                obj[idx] = value
            except IndexError:
                raise VyrelRuntimeError(
                    f"index {idx} is out of range ({_size_phrase(obj)})",
                    line=target.line, column=target.column,
                ) from None
            except TypeError:
                if isinstance(obj, str):
                    msg = ("strings can't be changed by index; "
                           "build a new string instead")
                elif isinstance(obj, list):
                    msg = (f"list index must be an int, "
                           f"not {_type_name(idx)}")
                elif isinstance(obj, dict):
                    msg = f"{_a(idx)} cannot be used as a dict key"
                else:
                    msg = f"cannot assign into {_a(obj)}"
                raise VyrelRuntimeError(
                    msg, line=target.line, column=target.column,
                ) from None
            return
        raise VyrelRuntimeError(
            "internal: invalid assignment target",
            line=target.line, column=target.column,
        )

    # ------------------------------------------------------------------ #
    # Expressions                                                        #
    # ------------------------------------------------------------------ #

    def _eval(self, expr: ast.Expr, env: Environment) -> Any:
        if isinstance(expr, ast.IntLit):
            return expr.value
        if isinstance(expr, ast.FloatLit):
            return expr.value
        if isinstance(expr, ast.StringLit):
            return expr.value
        if isinstance(expr, ast.BoolLit):
            return expr.value
        if isinstance(expr, ast.NilLit):
            return None
        if isinstance(expr, ast.TemplateExpr):
            return self._eval_template(expr, env)
        if isinstance(expr, ast.Ident):
            try:
                return env.get(expr.name)
            except VyrelRuntimeError as err:
                _attach_position(err, expr)
                raise
        if isinstance(expr, ast.SelfExpr):
            return env.get("self")
        if isinstance(expr, ast.ListLit):
            return [self._eval(e, env) for e in expr.items]
        if isinstance(expr, ast.DictLit):
            d: Dict[Any, Any] = {}
            for k, v in expr.entries:
                if isinstance(k, ast.Ident):
                    key: Any = k.name
                else:
                    key = self._eval(k, env)
                if isinstance(key, (list, dict, bool)):
                    raise VyrelRuntimeError(
                        f"{_a(key)} cannot be used as a dict key"
                        + _BOOL_KEY_HINT * isinstance(key, bool),
                        line=k.line, column=k.column,
                    )
                d[key] = self._eval(v, env)
            return d
        if isinstance(expr, ast.UnaryOp):
            operand = self._eval(expr.operand, env)
            if expr.op == "-":
                if not _is_number(operand):
                    raise VyrelRuntimeError(
                        f"cannot negate {_type_name(operand)}",
                        line=expr.line, column=expr.column,
                    )
                return -operand
            if expr.op == "not":
                return not _truthy(operand)
            raise VyrelRuntimeError(
                f"internal: unknown unary {expr.op!r}",
                line=expr.line, column=expr.column,
            )
        if isinstance(expr, ast.BinaryOp):
            return self._eval_binary(expr, env)
        if isinstance(expr, ast.Index):
            return self._index(
                self._eval(expr.target, env),
                self._eval(expr.index, env),
                expr,
            )
        if isinstance(expr, ast.Slice):
            return self._eval_slice(expr, env)
        if isinstance(expr, ast.Attr):
            return self._eval_attr(expr, env)
        if isinstance(expr, ast.Call):
            return self._eval_call(expr, env)
        if isinstance(expr, ast.Lambda):
            return VyrelLambda(expr.params, expr.body, env)
        if isinstance(expr, ast.FnExpr):
            return VyrelFunction(expr.params, expr.body, env, "<lambda>")
        if isinstance(expr, ast.IfExpr):
            if _truthy(self._eval(expr.cond, env)):
                return self._eval(expr.then_value, env)
            return self._eval(expr.else_value, env)
        if isinstance(expr, ast.ListComp):
            return self._eval_list_comp(expr, env)
        if isinstance(expr, ast.FormatPart):
            return self._eval_format_part(expr, env)
        raise VyrelRuntimeError(
            f"internal: unknown expression {type(expr).__name__}",
        )

    def _eval_list_comp(self, expr: ast.ListComp, env: Environment) -> list:
        """``[element for x in items if cond]`` (Phase 12).

        The loop variable(s) live in a fresh scope per item, so they never
        leak into (or overwrite) variables outside the comprehension, and a
        ``fn`` created in the element keeps its own copy of ``x``.
        """
        iterable = self._eval(expr.iterable, env)
        pairs = self._iteration_pairs(
            iterable, expr.key_name is not None, expr,
        )
        out: list = []
        for k, v in pairs:
            inner = Environment(env)
            if expr.key_name is not None:
                inner.define(expr.key_name, k)
            inner.define(expr.value_name, v)
            if expr.condition is not None and not _truthy(
                    self._eval(expr.condition, inner)):
                continue
            out.append(self._eval(expr.element, inner))
        return out

    def _eval_format_part(self, expr: ast.FormatPart, env: Environment) -> str:
        """``{value:spec}`` inside a template string (Phase 12)."""
        value = self._eval(expr.expr, env)
        try:
            return format_value(
                value, expr.spec, lambda v: _stringify(v, self),
            )
        except FormatSpecError as err:
            raise VyrelRuntimeError(
                str(err), line=expr.line, column=expr.column,
            ) from None

    def _eval_template(self, expr: ast.TemplateExpr, env: Environment) -> str:
        out: List[str] = []
        for part in expr.parts:
            if isinstance(part, str):
                out.append(part)
            else:
                out.append(_stringify(self._eval(part, env), self))
        return "".join(out)

    def _eval_slice(self, expr: ast.Slice, env: Environment) -> Any:
        target = self._eval(expr.target, env)
        lo = self._eval(expr.lower, env) if expr.lower is not None else None
        hi = self._eval(expr.upper, env) if expr.upper is not None else None
        step = self._eval(expr.step, env) if expr.step is not None else None
        if not isinstance(target, (list, str)):
            raise VyrelRuntimeError(
                f"cannot slice {_type_name(target)}",
                line=expr.line, column=expr.column,
            )
        for what, bound in (("positions must be ints", lo),
                            ("positions must be ints", hi),
                            ("step must be an int", step)):
            if bound is not None and not _is_int(bound):
                raise VyrelRuntimeError(
                    f"slice {what}, not {_type_name(bound)}",
                    line=expr.line, column=expr.column,
                )
        if step == 0:
            raise VyrelRuntimeError(
                "a slice step cannot be 0",
                line=expr.line, column=expr.column,
            )
        return target[lo:hi:step]

    def _eval_attr(self, expr: ast.Attr, env: Environment) -> Any:
        obj = self._eval(expr.target, env)

        if isinstance(obj, _SuperProxy):
            superclass = obj.instance.cls.superclass
            if superclass is None:
                raise VyrelRuntimeError(
                    f"class '{obj.instance.cls.name}' has no superclass",
                    line=expr.line, column=expr.column,
                )
            method = superclass.find_method(expr.name)
            if method is None:
                raise VyrelRuntimeError(
                    f"superclass '{superclass.name}' has no method "
                    f"'{expr.name}'",
                    line=expr.line, column=expr.column,
                )
            return _BoundMethod(method, obj.instance)

        if isinstance(obj, VyrelInstance):
            if expr.name in obj.fields:
                return obj.fields[expr.name]
            method = obj.cls.find_method(expr.name)
            if method is not None:
                return _BoundMethod(method, obj)
            raise VyrelRuntimeError(
                f"'{obj.cls.name}' has no attribute '{expr.name}'",
                line=expr.line, column=expr.column,
            )
        if isinstance(obj, VyrelModule):
            if expr.name in obj.attrs:
                return obj.attrs[expr.name]
            raise VyrelRuntimeError(
                f"module '{obj.name}' has no attribute '{expr.name}'",
                line=expr.line, column=expr.column,
            )
        if isinstance(obj, dict):
            if expr.name in obj:
                return obj[expr.name]
            raise VyrelRuntimeError(
                f"key '{expr.name}' not found in dict",
                line=expr.line, column=expr.column,
            )
        if hasattr(obj, expr.name):
            return getattr(obj, expr.name)
        raise VyrelRuntimeError(
            f"cannot read attribute '{expr.name}' from {_type_name(obj)}",
            line=expr.line, column=expr.column,
        )

    def _index(self, target: Any, index: Any, node: ast.Node) -> Any:
        if isinstance(index, bool) and isinstance(target, (list, str)):
            # Python treats true as 1 here; Vyrel does not.
            raise VyrelRuntimeError(
                f"{_type_name(target)} index must be an int, not bool",
                line=node.line, column=node.column,
            )
        if isinstance(index, bool) and isinstance(target, dict):
            # Python would find the key 1 for true; Vyrel keeps them apart.
            raise VyrelRuntimeError(
                f"key {_show_key(index)} not found in dict",
                line=node.line, column=node.column,
            )
        try:
            return target[index]
        except IndexError:
            msg = f"index {index} is out of range ({_size_phrase(target)})"
        except KeyError:
            msg = f"key {_show_key(index)} not found in dict"
        except TypeError:
            if isinstance(target, (list, str)):
                msg = (f"{_type_name(target)} index must be an int, "
                       f"not {_type_name(index)}")
            elif isinstance(target, dict):
                msg = f"{_a(index)} cannot be used as a dict key"
            else:
                msg = f"cannot index into {_a(target)}"
        raise VyrelRuntimeError(msg, line=node.line, column=node.column)

    def _eval_call(self, expr: ast.Call, env: Environment) -> Any:
        func = self._eval(expr.func, env)
        args = [self._eval(a, env) for a in expr.args]
        return self._call_value(func, args, expr.line, expr.column)

    def _call_value(
        self, func: Any, args: List[Any], line: int, column: int,
    ) -> Any:
        try:
            return self._call_value_inner(func, args, line, column)
        except RecursionError:
            raise VyrelRuntimeError(
                "stack overflow: too many nested calls",
                line=line, column=column,
            ) from None
        except VyrelRuntimeError as err:
            if line is not None and isinstance(
                    func, (VyrelFunction, VyrelLambda, _BoundMethod,
                           VyrelClass)):
                err.trace.append((_call_label(func), line))
            raise

    def _call_value_inner(
        self, func: Any, args: List[Any], line: int, column: int,
    ) -> Any:
        if isinstance(func, VyrelFunction):
            return self._call_function(func, args)
        if isinstance(func, VyrelLambda):
            return self._call_lambda(func, args)
        if isinstance(func, _BoundMethod):
            return self._call_function(func.fn, args, instance=func.instance)
        if isinstance(func, VyrelClass):
            return self._instantiate(func, args, line, column)
        if callable(func):
            try:
                return func(*args)
            except (VyrelError, RecursionError, _ReturnSignal, _BreakSignal,
                    _ContinueSignal, _ThrownValue, BrokenPipeError):
                # BrokenPipeError: the reader of our output went away
                # (`vyrel prog.vyr | head`).  main.py ends quietly.
                raise
            except Exception as exc:
                # Stdlib functions raise StdlibError; any other Python error
                # from a builtin (wrong argument type, empty min(), ...) is
                # also turned into a catchable Vyrel runtime error.
                name = getattr(func, "__name__", "function").lstrip("_")
                try:
                    from .stdlib._util import StdlibError
                except Exception:
                    StdlibError = ()  # type: ignore
                if isinstance(exc, StdlibError):
                    text = str(exc)
                elif isinstance(exc, (OverflowError, MemoryError)):
                    text = f"{name}() was given a number that is too big"
                elif isinstance(exc, TypeError) and (
                        "positional argument" in str(exc)):
                    text = _arity_text(name, func, len(args))
                elif str(exc):
                    text = f"{name}() could not do that: {exc}"
                else:
                    text = f"{name}() could not do that ({type(exc).__name__})"
                raise VyrelRuntimeError(
                    text, line=line, column=column,
                ) from None
        raise VyrelRuntimeError(
            f"{_type_name(func)} is not callable",
            line=line, column=column,
        )

    def _instantiate(
        self, cls: VyrelClass, args: List[Any], line: int, column: int,
    ) -> Any:
        inst = VyrelInstance(cls)
        init = cls.find_method("init")
        if init is not None:
            self._call_function(init, args, instance=inst)
        elif args:
            raise VyrelRuntimeError(
                f"class '{cls.name}' has no init() but was called with "
                f"{len(args)} argument(s)",
                line=line, column=column,
            )
        return inst

    def _call_function(
        self,
        fn: VyrelFunction,
        args: List[Any],
        instance: Optional[VyrelInstance] = None,
    ) -> Any:
        self._depth += 1
        if self._depth > self.MAX_CALL_DEPTH:
            self._depth -= 1
            raise VyrelRuntimeError(
                f"maximum call depth ({self.MAX_CALL_DEPTH}) exceeded",
            )
        try:
            frame = Environment(fn.closure, name=fn.name)
            if instance is not None:
                frame.define("self", instance)
                if instance.cls.superclass is not None:
                    frame.define("super", _SuperProxy(instance))
            self._bind_params(frame, fn.params, args, fn.name)
            try:
                self._exec_block(fn.body, frame)
            except _ReturnSignal as r:
                return r.value
            return None
        finally:
            self._depth -= 1

    def _call_lambda(self, fn: VyrelLambda, args: List[Any]) -> Any:
        self._depth += 1
        if self._depth > self.MAX_CALL_DEPTH:
            self._depth -= 1
            raise VyrelRuntimeError(
                f"maximum call depth ({self.MAX_CALL_DEPTH}) exceeded",
            )
        try:
            frame = Environment(fn.closure, name=fn.name)
            self._bind_params(frame, fn.params, args, fn.name)
            return self._eval(fn.body, frame)
        finally:
            self._depth -= 1

    def _bind_params(
        self,
        frame: Environment,
        params: Tuple[ast.Param, ...],
        args: List[Any],
        fn_name: str,
    ) -> None:
        label = ("this anonymous function" if fn_name == "<lambda>"
                 else f"function '{fn_name}'")
        if len(args) > len(params):
            raise VyrelRuntimeError(
                f"{label} expects {len(params)} argument(s), "
                f"got {len(args)}",
            )
        for i, p in enumerate(params):
            if i < len(args):
                frame.define(p.name, args[i])
            elif p.default is not None:
                frame.define(
                    p.name,
                    self._eval(p.default, frame.parent or self.globals),
                )
            else:
                raise VyrelRuntimeError(
                    f"{label} is missing argument '{p.name}'",
                )

    def _eval_binary(self, expr: ast.BinaryOp, env: Environment) -> Any:
        op = expr.op

        if op == "and":
            left = self._eval(expr.left, env)
            if not _truthy(left):
                return left
            return self._eval(expr.right, env)
        if op == "or":
            left = self._eval(expr.left, env)
            if _truthy(left):
                return left
            return self._eval(expr.right, env)

        left = self._eval(expr.left, env)
        right = self._eval(expr.right, env)
        return self._apply_binop(op, left, right, expr.line, expr.column)

    #: Longest text a ``"ab" * n`` may build (characters).
    MAX_TEXT_LENGTH = 50_000_000
    #: Biggest whole-number result of ``a ** b``, in bits (~300,000 digits).
    MAX_POWER_BITS = 1_000_000

    def _repeat_text(self, text: str, count: int, line: int, column: int) -> str:
        if count > 0 and len(text) * count > self.MAX_TEXT_LENGTH:
            raise VyrelRuntimeError(
                "that text would be too long (over 50 million characters)",
                line=line, column=column,
            )
        return text * count

    def _power(self, base: Any, exp: Any, line: int, column: int) -> Any:
        if base == 0 and exp < 0:
            raise VyrelRuntimeError(
                "cannot raise 0 to a negative power (that divides by zero)",
                line=line, column=column,
            )
        if (_is_int(base) and _is_int(exp) and exp > 0
                and abs(base) > 1
                and abs(base).bit_length() * exp > self.MAX_POWER_BITS):
            raise VyrelRuntimeError(
                "that number would be too big to work with",
                line=line, column=column,
            )
        result = base ** exp
        if isinstance(result, complex):
            # Python quietly returns a complex number for (-8) ** 0.5.
            raise VyrelRuntimeError(
                "cannot raise a negative number to a fractional power "
                "(the answer is not a real number)",
                line=line, column=column,
            )
        return result

    def _compare(self, op: str, left: Any, right: Any,
                 line: int, column: int) -> bool:
        """``<  <=  >  >=`` on two numbers, two strings or two lists.

        Booleans are not numbers in Vyrel, so ``true < 2`` is an error
        (Python would quietly allow it).
        """
        ok = ((_is_number(left) and _is_number(right))
              or (isinstance(left, str) and isinstance(right, str))
              or (isinstance(left, list) and isinstance(right, list)))
        if ok:
            try:
                if op == "<":
                    return left < right
                if op == "<=":
                    return left <= right
                if op == ">":
                    return left > right
                return left >= right
            except TypeError:
                pass  # e.g. [1] < ["a"]; reported below
        raise VyrelRuntimeError(
            f"cannot compare {_type_name(left)} and "
            f"{_type_name(right)} with '{op}'",
            line=line, column=column,
        )

    def _apply_binop(
        self, op: str, left: Any, right: Any, line: int, column: int,
    ) -> Any:
        """Apply one binary operator.  Python arithmetic errors that a
        beginner could hit (huge numbers, 0 ** -1, ...) become Vyrel errors
        instead of tracebacks."""
        try:
            return self._apply_binop_inner(op, left, right, line, column)
        except OverflowError:
            raise VyrelRuntimeError(
                "that number is too big to work with",
                line=line, column=column,
            ) from None
        except MemoryError:
            raise VyrelRuntimeError(
                "that result would be too big to fit in memory",
                line=line, column=column,
            ) from None
        except ZeroDivisionError:
            raise VyrelRuntimeError(
                "cannot divide by zero", line=line, column=column,
            ) from None

    def _apply_binop_inner(
        self, op: str, left: Any, right: Any, line: int, column: int,
    ) -> Any:
        if op == "+":
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if _is_number(left) and _is_number(right):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            raise VyrelRuntimeError(
                f"cannot add {_a(left)} and {_a(right)}",
                line=line, column=column,
            )

        if op == "-":
            if _is_number(left) and _is_number(right):
                return left - right
            raise VyrelRuntimeError(
                f"cannot subtract {_a(right)} from a "
                f"{_type_name(left)}",
                line=line, column=column,
            )

        if op == "*":
            if _is_number(left) and _is_number(right):
                return left * right
            if isinstance(left, str) and _is_int(right):
                return self._repeat_text(left, right, line, column)
            if _is_int(left) and isinstance(right, str):
                return self._repeat_text(right, left, line, column)
            raise VyrelRuntimeError(
                f"cannot multiply {_a(left)} by a "
                f"{_type_name(right)}",
                line=line, column=column,
            )

        if op == "/":
            if _is_number(left) and _is_number(right):
                if right == 0:
                    raise VyrelRuntimeError(
                        "cannot divide by zero",
                        line=line, column=column,
                    )
                return left / right
            raise VyrelRuntimeError(
                f"cannot divide {_a(left)} by a "
                f"{_type_name(right)}",
                line=line, column=column,
            )

        if op == "//":
            if _is_number(left) and _is_number(right):
                if right == 0:
                    raise VyrelRuntimeError(
                        "cannot divide by zero",
                        line=line, column=column,
                    )
                return left // right
            raise VyrelRuntimeError(
                f"cannot divide {_a(left)} by a "
                f"{_type_name(right)}",
                line=line, column=column,
            )

        if op == "%":
            if _is_number(left) and _is_number(right):
                if right == 0:
                    raise VyrelRuntimeError(
                        "cannot modulo by zero",
                        line=line, column=column,
                    )
                return left % right
            raise VyrelRuntimeError(
                f"cannot compute {_type_name(left)} % {_type_name(right)}",
                line=line, column=column,
            )

        if op == "**":
            if _is_number(left) and _is_number(right):
                return self._power(left, right, line, column)
            raise VyrelRuntimeError(
                f"cannot raise {_a(left)} to {_a(right)}",
                line=line, column=column,
            )

        if op == "==":
            return _eq(left, right)
        if op == "!=":
            return not _eq(left, right)
        if op == "<":
            return self._compare("<", left, right, line, column)
        if op == "<=":
            return self._compare("<=", left, right, line, column)
        if op == ">":
            return self._compare(">", left, right, line, column)
        if op == ">=":
            return self._compare(">=", left, right, line, column)
        if op == "in":
            if isinstance(right, list):
                return any(_eq(left, item) for item in right)
            if isinstance(right, dict) and isinstance(left, bool):
                return False
            try:
                return left in right
            except TypeError:
                raise VyrelRuntimeError(
                    f"cannot check if {_a(left)} is in a "
                    f"{_type_name(right)}",
                    line=line, column=column,
                )

        raise VyrelRuntimeError(
            f"internal: unknown operator {op!r}",
            line=line, column=column,
        )

    # ------------------------------------------------------------------ #
    # Stdlib registry                                                    #
    # ------------------------------------------------------------------ #

    def _load_builtin_module(
        self, name: str, line: int, column: int,
    ) -> VyrelModule:
        from . import stdlib as _stdlib

        def _call_fn(fn_value: Any, args: list) -> Any:
            return self._call_value(fn_value, args, line, column)

        attrs = _stdlib.load_module(name, call_fn=_call_fn, argv=self.argv)
        if attrs is None:
            raise VyrelRuntimeError(
                f"unknown module '{name}'",
                line=line, column=column,
            )
        return VyrelModule(name, attrs)
