# Spec extensions

The original language spec is the starting point; `docs/HANDOFF.md` and
`docs/DECISIONS.md` say where the project has moved past it.  This file is the
**checklist of everything added beyond the spec's wording**, so the language
surface can be reviewed in one place.  Rule: no language feature is added
without an entry here (if it touches the grammar) and in `docs/DECISIONS.md`.

## Grammar changes

**Phase 12 (version 0.3.0)** added four grammar extensions.  Programs that did
not use them behave exactly as before, apart from the audit fixes listed in
`docs/DECISIONS.md` ("Phase 11 audit").

```
expr        ::= ... | if_expr
if_expr     ::= "if" expr "then" expr { "elif" expr "then" expr } "else" expr "end"
list        ::= "[" [ expr { "," expr } [","] ] "]"
              | "[" expr "for" IDENT [ "," IDENT ] "in" expr [ "if" expr ] "]"
slice       ::= expr "[" [expr] ":" [expr] [ ":" [expr] ] "]"
interp      ::= "{" expr [ ":" spec ] "}"          (inside a string)
spec        ::= [[fill]align][sign][0][width][","][.precision][type]
```

| Feature | Notes |
|---|---|
| `if c then a else b end` | an *expression*; `else` is required; newlines allowed after `then`/`else` and before `elif`/`else`/`end`. A line starting with `if` is still the `if` statement. Only the chosen branch is evaluated. |
| `[e for x in xs if c]` | one `for`, optional `if`. `for i, x in xs` gives index/value (list, string) or key/value (dict), like the `for` statement. The variables live in a fresh scope per item (no leaking; closures keep their own `x`). Dict comprehensions and several `for` clauses are **not** supported. |
| `x[a:b:step]`, `x[::2]`, `x[::-1]` | lists and strings. `step` must be a non-zero int. Plain `x[a:b]` is unchanged. |
| `"{x:.2f}"` | the first `:` that is not inside `()`, `[]`, `{}` or a quoted string starts the spec. Types: `d b o x X` (int only), `f F e E g G %` (numbers), `s` (text). Anything that is not a number is printed as text first, so `{flag:>6}` works. `bool` is not a number: `{true:d}` is an error. Width/precision are limited to 1000. Nested `{}` inside a spec are **not** supported. |

Gotchas: `"{a: 1}"` is now "format `a` with spec ` 1`" (it used to be a syntax
error), so for literal braces always write `\{` and `\}`.  The REPL treats a
line that starts with `if` as the statement; wrap an if-expression in
`print(...)` or `let` to see its value.

## Language rules added in 1.0

* **Block scope.**  `if`, `while`, `for`, `try`/`catch`/`finally` and `match`
  bodies have their own scope.  A `let` inside one is invisible afterwards and
  shadows an outer variable of the same name; assignment (`x = 1`) changes the
  nearest existing variable.  Each pass of a `for` loop and each item of a
  comprehension gets a fresh loop variable, so `fn() => i` captures that
  pass's value.
* **`return`** is only allowed inside a function; **`break`** / **`continue`**
  only inside a `while`/`for` loop of the *same* function (syntax errors
  otherwise).
* **Uncaught `throw`** is a runtime error: `uncaught error: <value>`.
* **Anonymous functions**: `fn(x) => expr` or `fn(x) ... end` (block form,
  usable anywhere a value is, e.g. `map(xs, fn(x) ... end)`).
* **Strings**: inside `{...}` an escaped quote starts a string, so
  `"{names[\"first\"]}"` works; plain quotes of the other kind also work.
* **Dict keys** may be text, numbers, `nil`; not lists, dicts or bools.
* `sort(list)` / `sort(list, fn(x) => key)`.

## Builtins (no import needed)

| Name | Added | Behaviour |
|---|---|---|
| `push pop first last slice reverse sort contains keys values has map filter each reduce` | post-Phase 6 audit | everyday collection helpers are global |
| `input(prompt = "")` | Phase 11 | prints `prompt`, reads one line from standard input, returns it **as a string** without the newline. When there is nothing left to read it raises a *catchable* runtime error (it does not return `nil`). |

## Standard-library additions in Phase 11

All modules are pure standard library and work the same on Arch and ChromeOS.
Argument errors are catchable runtime errors with plain-English messages.

### `import sys` (extended)

| Name | Meaning |
|---|---|
| `sys.argv` | list of strings: the program path, then each command-line argument (`python3 -m vyrel prog.vyr a b` gives `[prog.vyr, a, b]`). In the REPL it is `[""]`. |
| `sys.exit(code = 0)` | stop now. Whole number = exit code; a string is printed to stderr and exits 1; `true`/`false` and other types are errors. Cannot be caught by `catch`; `finally` blocks still run. |
| `sys.vyrel_version()` | the Vyrel version, e.g. `"1.0.0"` (`sys.version()` is still the Python version) |

### `import os` - paths and folders (no shell access)

`cwd()` `chdir(path)` `home()` `join(a, b, ...)` `basename(p)` `dirname(p)`
`stem(p)` `ext(p)` `abspath(p)` `sep` `is_file(p)` `is_dir(p)` `rename(a, b)`
`copy(a, b)` `remove_dir(p)` (empty folders only) `walk(p)` (every file below
`p`, sorted) `cpu_count()`.  There is deliberately no `system`/`popen`/`exec`
(Rule 3: no shells) and no recursive delete.  `dirname("a.txt")` is `"."`.
Reading and writing file *contents* stays in `import files`.

### `import csv` - tables

`parse(text, delimiter = ",")` `parse_dicts(text, delimiter = ",")`
`read(path, delimiter = ",")` `read_dicts(path, delimiter = ",")`
`encode(rows, delimiter = ",")` `write(path, rows, delimiter = ",")`.
Every cell read is a **string**; blank lines are skipped; a short row is
padded with `""`, a row longer than the header is an error; a UTF-8 byte-order
mark is ignored.  `encode`/`write` take a list of lists or a list of dicts
(the first dict's keys are the header); `nil` writes as empty, booleans as
`true`/`false`, lists and dicts are refused.

### `import datetime` - dates as plain dicts

A date-time is a dict `{year, month, day, hour, minute, second}` (whole
numbers, no time zone), so `d.year` works, it prints, and `==` compares.
`now()` `utc_now()` `make(y, m, d, h = 0, mi = 0, s = 0)` `parse(text, fmt = nil)`
`format(dt, fmt = "%Y-%m-%d %H:%M:%S")` `from_timestamp(ts, utc = false)`
`to_timestamp(dt, utc = false)` `add_seconds / add_minutes / add_hours /
add_days (dt, n)` `diff_seconds(a, b)` `diff_days(a, b)` `compare(a, b)`
`weekday(dt)` (0 = Monday) `weekday_name(dt)` `day_of_year(dt)`
`is_leap_year(y)` `days_in_month(y, m)`.
`parse` with no format accepts `YYYY-MM-DD` plus optional `[ T]HH:MM[:SS]`.
No month arithmetic; no time zones; fractions of a second are dropped.

### `import re` - small regular expressions

Python regex syntax.  **Text first, then the pattern** (like
`strings.replace(text, old, new)`; the reverse of Python's `re`).
`test(text, pattern, flags = "")` `find(...)` (first match or `nil`)
`find_all(...)` (whole matches) `search(...)` (`nil` or a dict `text start end
groups named`) `replace(text, pattern, repl, flags = "")` (`\1` = group 1)
`split(text, pattern, flags = "")` `escape(text)`.  `flags` is a string of
`i m s x`.  In a Vyrel string `{...}` is interpolation, so write a quantifier
`{3}` as `\{3\}`.  No timeout on pathological patterns.

## Command line (Phase 11)

* `vyrel [options] FILE [ARGS...]`: the first non-option word is the program;
  everything after it - even words starting with `-` - is the program's
  `sys.argv`.  Before Phase 11 a second word was a "too many arguments"
  error.
* `-V` / `--version` prints `vyrel X.Y.Z (Python A.B.C)`.
* A program's `sys.exit(n)` becomes the process exit code; Ctrl-C ends a
  program with exit code 130.

## Packaging (Phase 11)

`pyproject.toml` (setuptools; no runtime dependencies; version read from
`vyrel.__version__`), the `vyrel` console command via `pip install -e .`, and
`bin/vyrel`, a launcher that runs from a checkout.
