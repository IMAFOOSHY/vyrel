"""Vyrel CLI — file runner and REPL dispatch.

Usage::

    python3 -m vyrel                       # start the REPL
    python3 -m vyrel program.vyr           # run a file
    python3 -m vyrel program.vyr a b c     # ... passing arguments (sys.argv)
    python3 -m vyrel --headless program.vyr  # run graphics without a window
    python3 -m vyrel --tokens program.vyr  # dump the token stream
    python3 -m vyrel --ast program.vyr     # dump the AST
    python3 -m vyrel --version             # print the version
    python3 -m vyrel --help                # print usage

The same commands work as ``vyrel ...`` after ``pip install -e .`` or via the
``bin/vyrel`` launcher.

Everything after the program file belongs to the program (it shows up in
``sys.argv``); options such as ``--headless`` must come *before* the file.

Errors are rendered with the source line and caret, printed to stderr, and
result in exit code 1.  Missing files and bad usage return exit code 1 or 2
respectively.  A program can choose its own exit code with ``sys.exit(n)``.
Successful runs return 0.  Ctrl-C stops a program with exit code 130.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .errors import VyrelError, format_error
from .interpreter import Interpreter
from .lexer import Lexer
from .parser import parse


#: Re-exported so ``vyrel.main.VERSION`` keeps working; the number itself is
#: written once, in ``vyrel/__init__.py``.
VERSION = __version__


def _use_utf8_stdio() -> None:
    """Make stdin/stdout/stderr UTF-8 whatever the terminal's locale says.

    Without this, ``print("café")`` fails under ``LANG=C`` or when output is
    piped on some systems.  Unencodable characters become ``?`` rather than
    crashing the program.  (Streams that cannot be reconfigured, such as the
    in-memory ones used by the tests, are left alone.)
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    # Python 3.11+ refuses to print integers over 4300 digits by default.
    # Vyrel's ** already limits how large a number can get.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)


def _quiet_broken_pipe() -> int:
    """The reader of our output went away (``vyrel prog.vyr | head``).

    That is normal for shell pipelines, so end quietly with success.  Output
    is pointed at the null device so Python's exit-time flush stays silent.
    """
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    except (OSError, ValueError, AttributeError):
        pass
    return 0


def _read_source(path: str) -> Optional[str]:
    """Read a program as UTF-8 (a leading byte-order mark is ignored).

    Prints a friendly message and returns None if the file cannot be read.
    """
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        print(f"error: cannot read {path}: {e}", file=sys.stderr)
    except UnicodeDecodeError as e:
        print(f"error: cannot read {path}: it is not valid UTF-8 text "
              f"(bad byte at position {e.start}). Save the file as UTF-8.",
              file=sys.stderr)
    return None


def _print_tokens(source: str) -> int:
    """Print the token stream, one token per line, to stdout."""
    try:
        tokens = Lexer(source).tokenize()
    except VyrelError as e:
        print(format_error(e, source), file=sys.stderr)
        return 1
    for tok in tokens:
        print(f"{tok.line:>4}:{tok.column:<4} {tok.type.name:<14} "
              f"{_render_value(tok.value)!r}")
    return 0


def _render_value(value: object) -> object:
    """Compact rendering of a token value for --tokens output."""
    from .tokens import InterpPart
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(repr(item))
            elif isinstance(item, InterpPart):
                parts.append(f"<expr {item.text!r}>")
            else:
                parts.append(repr(item))
        return "TEMPLATE[" + ", ".join(parts) + "]"
    return value


def _dump_ast(node: object, indent: int = 0) -> None:
    """Pretty-print an AST node as an indented tree."""
    from dataclasses import fields

    from . import ast_nodes as ast

    def _is_tree(v: object) -> bool:
        if isinstance(v, (ast.Node, ast.Param, ast.MatchArm)):
            return True
        if isinstance(v, (list, tuple)) and len(v) > 0:
            return any(
                isinstance(x, (ast.Node, ast.Param, ast.MatchArm))
                or isinstance(x, (list, tuple))
                for x in v
            )
        return False

    pad = "  " * indent

    if isinstance(node, (ast.Param, ast.MatchArm)):
        print(f"{pad}{type(node).__name__}")
        for f in fields(node):
            v = getattr(node, f.name)
            if _is_tree(v):
                print(f"{pad}  {f.name}:")
                _dump_ast(v, indent + 2)
            else:
                print(f"{pad}  {f.name} = {v!r}")
        return

    if isinstance(node, (list, tuple)):
        for item in node:
            _dump_ast(item, indent)
        return

    if isinstance(node, ast.Node):
        print(f"{pad}{type(node).__name__}")
        for f in fields(node):
            v = getattr(node, f.name)
            if _is_tree(v):
                print(f"{pad}  {f.name}:")
                _dump_ast(v, indent + 2)
            else:
                print(f"{pad}  {f.name} = {v!r}")
        return

    print(f"{pad}{node!r}")


def _print_ast(source: str) -> int:
    try:
        program = parse(source)
    except VyrelError as e:
        print(format_error(e, source), file=sys.stderr)
        return 1
    _dump_ast(program)
    return 0


def run_file(
    path: str,
    *,
    headless: bool = False,
    frames: int = 60,
    svg_out: str = "out.svg",
    args: Optional[List[str]] = None,
) -> int:
    """Run a .vyr file.  Returns the process exit code.

    ``args`` are the program's command-line arguments; the program sees
    ``sys.argv == [path, *args]``.

    With ``headless=True`` graphics go to an in-memory SVG recorder instead of
    a window; the program "closes" after ``frames`` presented frames and the
    last frame is saved to ``svg_out``.
    """
    source = _read_source(path)
    if source is None:
        return 1

    try:
        program = parse(source)
    except VyrelError as e:
        print(format_error(e, source), file=sys.stderr)
        return 1

    backend = None
    if headless:
        from .gfx import use_svg_backend
        backend = use_svg_backend(max_frames=frames, svg_path=svg_out)

    status = 0
    try:
        Interpreter(argv=[path, *(args or [])]).run(program)
    except VyrelError as e:
        print(format_error(e, source), file=sys.stderr)
        status = 1
    except SystemExit as e:  # the program called sys.exit(...)
        status = e.code if isinstance(e.code, int) else 0
    except KeyboardInterrupt:
        print("\nvyrel: interrupted", file=sys.stderr)
        status = 130  # the shell convention: 128 + SIGINT
    except RecursionError:
        print("Error: stack overflow: the program nested too deeply",
              file=sys.stderr)
        status = 1
    except BrokenPipeError:
        raise  # handled quietly by main()
    except Exception as e:  # a bug in Vyrel itself, not in the program
        if os.environ.get("VYREL_DEBUG"):
            raise
        print(f"vyrel: internal error ({type(e).__name__}: {e}).\n"
              "This is a bug in Vyrel, not in your program. "
              "Set VYREL_DEBUG=1 to see the full traceback.",
              file=sys.stderr)
        status = 70

    if backend is not None:
        status = _finish_headless(backend, status)
    return status


def _finish_headless(backend: object, status: int) -> int:
    """Save the SVG for a headless run and report where it went."""
    if not backend.was_opened():  # type: ignore[attr-defined]
        print("vyrel: headless run finished (the program never opened a "
              "window, so no SVG was saved)", file=sys.stderr)
        return status
    try:
        target = backend.save()  # type: ignore[attr-defined]
    except OSError as e:
        print(f"error: cannot write SVG: {e}", file=sys.stderr)
        return 1
    n = backend.frames_presented()  # type: ignore[attr-defined]
    print(f"vyrel: saved {target} ({n} frame{'s' if n != 1 else ''})",
          file=sys.stderr)
    return status


USAGE = """\
usage: python3 -m vyrel [options] [file.vyr [args...]]

Run a Vyrel program, or start the REPL if no file is given.  Anything after
the file is passed to the program as sys.argv (options go before the file).

options:
  --tokens FILE    dump the token stream to stdout
  --ast FILE       dump the AST to stdout
  --headless       run graphics without a window; saves the last frame as SVG
  --frames N       (headless) stop after N frames (default 60); implies --headless
  --svg-out PATH   (headless) where to save the SVG (default out.svg);
                   implies --headless
  -V, --version    print the version and exit
  -h, --help       print this message and exit
"""


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point: run the CLI and return the process exit code."""
    if argv is None:
        argv = sys.argv[1:]
    _use_utf8_stdio()
    try:
        return _dispatch(argv)
    except BrokenPipeError:
        return _quiet_broken_pipe()


def _dispatch(argv: List[str]) -> int:
    if not argv:
        from .repl import run_repl
        return run_repl()

    if argv[0] in ("-h", "--help"):
        print(USAGE, end="")
        return 0

    if argv[0] in ("-V", "--version"):
        # The Python version is in the line so bug reports include it.
        print(f"vyrel {VERSION} (Python {sys.version.split()[0]})")
        return 0

    if argv[0] == "--tokens":
        if len(argv) != 2:
            print("error: --tokens needs exactly one file", file=sys.stderr)
            return 2
        source = _read_or_report(argv[1])
        if source is None:
            return 1
        return _print_tokens(source)

    if argv[0] == "--ast":
        if len(argv) != 2:
            print("error: --ast needs exactly one file", file=sys.stderr)
            return 2
        source = _read_or_report(argv[1])
        if source is None:
            return 1
        return _print_ast(source)

    return _run_with_options(argv)


def _run_with_options(argv: List[str]) -> int:
    """Parse ``[--headless] [--frames N] [--svg-out PATH] FILE [ARGS...]``
    and run it.  The first non-option word is the program file; every word
    after it (even one starting with ``-``) is an argument for the program.
    """
    headless = False
    frames = 60
    svg_out = "out.svg"
    file: Optional[str] = None
    program_args: List[str] = []

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--headless":
            headless = True
        elif arg in ("--frames", "--svg-out"):
            if i + 1 >= len(argv):
                print(f"error: {arg} needs a value", file=sys.stderr)
                return 2
            value = argv[i + 1]
            i += 1
            headless = True
            if arg == "--frames":
                try:
                    frames = int(value)
                except ValueError:
                    frames = 0
                if frames < 1:
                    print("error: --frames needs a whole number of at least 1",
                          file=sys.stderr)
                    return 2
            else:
                svg_out = value
        elif arg.startswith("-") and len(arg) > 1:
            print(f"error: unknown option {arg}", file=sys.stderr)
            print(USAGE, end="", file=sys.stderr)
            return 2
        else:
            file = arg
            program_args = argv[i + 1:]
            break
        i += 1

    if file is None:
        print("error: no program file given", file=sys.stderr)
        print(USAGE, end="", file=sys.stderr)
        return 2
    return run_file(file, headless=headless, frames=frames, svg_out=svg_out,
                    args=program_args)


def _read_or_report(path: str) -> Optional[str]:
    return _read_source(path)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
