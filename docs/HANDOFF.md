Vyrel — Complete Project Handoff
1. What Vyrel is

Vyrel (file extension .vyr) is a beginner-friendly but powerful programming language with built-in 2D graphics and software 3D. It is implemented as a tree-walking interpreter in pure Python 3.10+, standard library only, with the constraint that it must run unchanged on Arch-based Linux (EndeavourOS / CachyOS) and ChromeOS Crostini.

The single source of truth for language design was originally a spec the user provided. This document supersedes that spec where it conflicts, via the amendments and decisions below. Where this document is silent, the original spec remains authoritative.

The project is developed in phases (see §8). Each phase is delivered in whole, complete files, tested, committed, and pushed. The project has just finished Phase 6.
2. Rule 3 and its amendments

Original Rule 3: Standard library only; tkinter ONLY inside gfx/tk_backend.py and only imported lazily inside functions. No shells, no distro-specific calls, no 3.11+-only features.

Reason it exists: to guarantee ChromeOS Crostini compatibility (which is the actual, non-negotiable requirement).

Amendment A (approved 2026-11-27):

    The beginner version of Vyrel (vyrel/) will forever be pure Python, standard library only, Crostini-compatible. This is a hard invariant.

    A fork named vyrel-fs ("Vyrel Fast & Strong") may use any implementation technology — native C extensions, threads, subprocess, GPU bindings, third-party Python packages — as long as it delivers the fork's goals. vyrel-fs is NOT required to be Crostini-compatible. The beginner version is where beginners learn; the fork is where power users and performance-seeking users go.

Amendment B (approved 2026-11-27):

    Native extensions in vyrel-fs must ship as prebuilt wheels for x86_64 Linux where possible, with a pure-Python fallback that runs if the wheel fails to load. This is a quality-of-life choice, not a hard requirement.

3. Rules that continue to apply to the beginner version

    Follow the spec exactly, except where amended below. If you find a bug or ambiguity: STOP, explain it in 2–3 lines, propose a fix, wait for approval. Record approved changes in docs/DECISIONS.md.

    Work in phases. Deliver only the current phase, complete and runnable, then wait for "Phase N" before continuing.

    (Amended — see §2.) Beginner version: pure Python, stdlib only, Crostini-compatible, pathlib, UTF-8 everywhere, no shells, no distro-specific calls, from __future__ import annotations, no 3.11+-only features. Tkinter only inside gfx/tk_backend.py, imported lazily.

    Strict one-way dependencies: tokens → lexer → parser → interpreter → main/repl. ast_nodes.py is pure dataclasses. stdlib/* NEVER imports interpreter.py; callbacks come through a call_fn(fn_value, args) parameter.

    All errors subclass VyrelError and carry line (and column where available). Messages are plain-English and beginner-friendly.

    Every file: module docstring, type hints, comments on non-obvious logic, and a matching unittest file. Tests pass with python3 tests/run_tests.py. Tests never need a display, network, or root.

    Output format (this is what the user prefers): For each file, give ### path/to/file.py followed by ONE code block with the COMPLETE file — no ... elisions, no partial patches. When fixing a bug, resend the whole file, not just the changed lines. End each delivery with: (a) how to run the tests, (b) a coverage checklist, (c) known limitations, (d) a paste-ready HANDOFF.md block.

4. Language quick reference

    Blocks end with end; indentation is insignificant; a newline ends a statement (suppressed inside (), [], {}). Comments start with #.

    let x = 1 declares; x = 2 reassigns nearest binding (error if undefined); const locks the binding. Compound assign: += -= *= /= %=.

    Types: int float str bool nil list dict function class instance module native.

    Keywords: let const fn return if then elif else end while for in do break continue try catch finally throw and or not true false nil class extends self super import from as match case.

    Operators: + - * / // % ** == != < <= > >= and or not in. / yields float. ** is right-assoc. Slicing x[a:b]. Negative indices allowed.

    Strings: "..." or '...'; {expr} inside is interpolation (TEMPLATE token); \{ \} are literal braces. Escapes: \n \t \r \\ \" \' \0.

    Control: if c then ... elif c then ... else ... end; while c do ... end; for x in it do ... end, for k, v in dict do ... end; match v NL case a, b then ... else ... end; try ... catch e ... finally ... end; throw value.

    Functions: fn name(a, b = 2) ... end; fn(x) => expr (block-form fn expressions are NOT allowed as values — arrow form only). Closures capture the environment.

    Classes: class A extends B NL fn init(x) ... end NL fn m() ... end NL end; implicit self; super.m(); A(args) instantiates; optional to_string().

    Modules: import math, import gfx, from math import sqrt. File imports (import "file.vyr") are reserved for a future phase — currently raise "not yet supported".

    Truthiness: false nil 0 0.0 "" [] {} are falsy. and/or return operands. No implicit str↔number coercion. d.key == d["key"]. Max call depth 1000.

    / yields float; // yields int for ints, float for floats.

5. Current state (as of end of Phase 10, pending live verification) — superseded by the Phase 11 addendum at the end of this file

Tests passing: 520 (467 through Phase 8, +48 Phase 9, +5 Phase 10).

File tree (all .py files are complete, no partial pastes):
text

vyrel/
  __init__.py            re-exports VyrelError, LexError, format_error
  __main__.py            8-line shim for `python3 -m vyrel`
  main.py                CLI (file runner, --tokens, --ast, --version, --help, REPL dispatch)
  errors.py              VyrelError, LexError, ParseError, VyrelRuntimeError,
                         format_error, format_error_with_snippet
  tokens.py              TokenType enum, Token dataclass, InterpPart, KEYWORDS
  lexer.py               Lexer(source).tokenize() -> list[Token]
  ast_nodes.py           frozen dataclasses for all AST nodes
  parser.py              recursive-descent parser; ParseError defined here
  interpreter.py         tree-walking evaluator; Environment, VyrelFunction/Lambda/Class/Instance/Module
  repl.py                multi-line interactive REPL
  stdlib/
    __init__.py          load_module(name, call_fn=...) -> dict or None
    _util.py             StdlibError, as_int/as_number/as_str/as_list/as_dict, call(call_fn, fn, args)
    core.py              type checks, conversions, coalesce
    collections.py       len push pop first last slice reverse sort contains keys values items get has map filter each reduce
    strings.py           upper lower trim split join replace starts_with ends_with find slice repeat chars format
    files.py             read write append exists listdir mkdir remove read_lines write_lines size
    mathx.py             registered as "math"; pi e sqrt cos sin tan floor ceil round abs pow log exp clamp radians degrees lerp
    randomx.py           registered as "random"; seed random randint uniform choice shuffle sample
    timex.py             registered as "time"; now monotonic sleep format
    sysx.py              registered as "sys"; env has_env version platform env_all
    jsonx.py             registered as "json"; encode decode
    netx.py              registered as "net"; get post (urllib, file:// tests)
    vec.py               vec2 vec3 add sub scale dot cross length normalize dist
    gfx.py               facade over vyrel/gfx backend; open clear pixel line rect rect_outline circle circle_outline
                         polygon polygon_outline text present poll closed delay width height
                         + color helpers color rgb hsv mix brighten hex color_names
    gfx3d.py             facade over vyrel/gfx3d; cube sphere plane mesh camera; set_position set_rotation set_scale
                         move rotate set_color copy get_*; vertices faces edges normals bounds; camera_position
                         camera_look_at camera_fov camera_move camera_orbit; project wireframe draw_wireframe
                         + solid rendering: render light ambient background quality stats save_image
                         (all angles in DEGREES)
  gfx/
    __init__.py          get_backend / reset_backend / set_backend / use_svg_backend
    colors.py            parse_color, color_from_args, hsv_to_rgb, mix, ... (names, hex, [r,g,b])
    svg_backend.py       SvgBackend — headless; records frames, writes SVG (used by --headless); blit() embeds a PNG
    tk_backend.py        TkBackend — tkinter imported lazily inside methods; close button really closes; blit() via PPM PhotoImage
    png.py               encode_png (zlib + struct) — used by SvgBackend.blit and gfx3d.save_image
  gfx3d/                 3D engine on flat array('f')/array('I') buffers (radians internally)
    vec3.py              single-vector helpers on tuples
    matrix.py            4x4 matrices (flat 16-tuples), look_at, perspective, invert, BULK point transforms
    mesh.py              Mesh: local vertices + position/rotation/scale, cached world vertices, normals, edges
    primitives.py        cube, sphere, plane (with real wireframe edges)
    camera.py            Camera: position/target/fov, orbit, view/projection matrices
    projection.py        world -> screen: project_point/points/edges (near-plane clipping)
    renderer.py          Renderer + fill_triangle: z-buffer (per-span fast path), backface cull, near clip, flat Lambert, RGB bytearray
tests/
  __init__.py
  run_tests.py           discovers test_*.py under tests/, adds repo root to sys.path
  test_lexer.py          ~32 tests
  test_parser.py         ~49 tests
  test_interpreter.py    ~50 tests
  test_stdlib_batch_a.py ~50 tests
  test_stdlib_batch_b.py ~36 tests
  test_errors.py         ~13 tests
  test_repl.py           ~12 tests
  test_main.py           ~15 tests
  test_examples.py       runs every example (graphics ones headless -> validates the SVG)
  test_gfx_phase7.py     colors, SvgBackend, extended gfx facade, --headless CLI
  test_tk_backend.py     TkBackend against a fake tkinter (no display needed)
  test_gfx3d_math.py     vec3 + matrix math, bulk transforms
  test_gfx3d_mesh.py     meshes, primitives, camera, projection
  test_gfx3d_module.py   the Vyrel-facing gfx3d module, math additions
  test_phase10.py        examples documented + headless + fast enough
  test_gfx3d_render.py   Phase 9: rasterizer, renderer, PNG, backend blit, Vyrel render API
  test_review_fixes.py   31 tests (try/catch of runtime errors, index messages,
                         error positions, global helpers, Tk-missing, 0-based gfx)
examples/
  hello.vyr
  fizzbuzz.vyr
  classes.vyr
  json_demo.vyr
  spinning_hexagon.vyr   (2D graphics; opens Tk window)
  spin_3d.vyr            (fake-3D: 2D-projected cube done in pure Vyrel math)
  bouncing_ball.vyr      (2D physics, colors; runs live or --headless -> SVG)
  wireframe_cube.vyr     (gfx3d: cube + orbiting sphere + ground grid, camera)
  spinning_cube.vyr      (solid lit cube on a floor; gfx3d.render)
  solar_system.vyr       (sun, 4 planets, moon; one render call per frame)
  terrain.vyr            (height-map mesh, water, orbiting camera)
  README.md              (index of the examples)
docs/
  DECISIONS.md           full log of every interpretation call
  HANDOFF.md             this document
README.md
.gitignore

How to run:
bash

cd ~/vyrel
python3 -m py_compile vyrel/*.py tests/*.py
python3 tests/run_tests.py

To use the language:
bash

python3 -m vyrel examples/hello.vyr
python3 -m vyrel                       # REPL
python3 -m vyrel --tokens examples/fizzbuzz.vyr
python3 -m vyrel --ast examples/fizzbuzz.vyr
python3 -m vyrel --version
python3 -m vyrel --help

Graphics require sudo pacman -S tk on Arch-based systems. Tests never need a display.
6. Key interpretation calls and decisions (summary of docs/DECISIONS.md)

The full log is in the repo. Summary of the ones a new contributor must know:

    InterpPart shape: (text: str, line: int, column: int) — raw source text plus source position. Parser re-lexes and re-parses each InterpPart to build an expression.

    1. and .5 are lexer errors. 1. → "'.' must be followed by a digit". .5 → "a number cannot start with '.'".

    Unbalanced closers (), ], }) raise LexError immediately. Unclosed openers at EOF are allowed (parser handles the structural error). An unmatched { inside a template string IS a lexer error (the string can't be closed).

    and/or/not are emitted as KEYWORD tokens (single KEYWORD type + KEYWORDS frozenset). The enum reserves AND/OR/NOT names but the lexer never emits them.

    Multi-line strings are rejected (raw newline inside a string literal → LexError). Use \n.

    Block-form fn … end as a value is not supported. Only fn(x) => expr is allowed in expression position. Block-form fn is only valid as a top-level declaration.

    match uses then, not =>. The => arrow is reserved for fn(x) => expr.

    Operator precedence (high → low): ** (right-assoc), unary - and not, * / // %, + -, == != < <= > >= in, and, or. Matches Python. Note: not a == b parses as not (a == b), matching Python.

    Dict literal keys: bare identifiers become string keys ({a: 1} → {"a": 1}). Any other expression is evaluated normally.

    d.key falls back to d["key"] on plain dicts (spec mandates this).

    Implicit self: methods receive the instance as an implicit first argument. init is called on instantiation. super.m() resolves m on the superclass with the current self.

    to_string(): if a class defines it, it's used by str(), print, and template interpolation. Otherwise <ClassName instance>.

    StdlibError → VyrelRuntimeError conversion: _call_value catches StdlibError from stdlib functions and re-raises as VyrelRuntimeError with the call site's position. Stdlib never imports the interpreter (Rule 4).

    collections.map/filter/each/reduce take Vyrel callbacks via the call_fn closure. They do not use Python's callable() check (Vyrel fn values aren't Python-callable).

    random is seeded per module-load (random.Random(0)), so program runs are deterministic by default. random.seed(n) reseeds explicitly.

    net uses urllib.request. Tests use file:// URLs so they never touch the network.

    sys has no argv or exit — the CLI owns process control.

    files has no sandbox. The language runs with the user's permissions.

    math.round uses Python's banker's rounding. Not changed.

    spin_3d.vyr is a 2D-projected fake-3D cube done in pure Vyrel math. It is kept as the "what gfx3d does for you" teaching example; spinning_cube.vyr is the same idea using the real Phase 9 renderer.

7. Known limitations of the beginner version (by design)

These are not bugs — they're the boundaries of the beginner-friendly language:

    No import "file.vyr" (file-based modules). Raises "not yet supported". Planned for a later phase.

    No multi-line string literals.

    No list comprehensions, ternaries, format specs ({x:.2f}). Grammar doesn't have them. Planned for Phase 12 (or later as language amendments).

    No FFI, threads, subprocess, async. Forever — this is the beginner version.

    Single inheritance only (class A extends B, not multiple).

    No argv, no sys.exit, no input() yet. Planned for Phase 11.

    No os, re, csv, datetime in stdlib. Planned for Phase 11.

    REPL is one-line-per-statement for non-block expressions; multi-line blocks work via continuation prompt.

    --tokens and --ast output formats are internal (may change).

    Startup time ~100ms (Python import overhead).

For the performance-seeking and less-beginner-focused users, these limitations are addressed by vyrel-fs — see §9.
8. Roadmap
Phases 1–6 (complete)

    Lexer — tokens.py, errors.py, lexer.py, tests.

    Parser — ast_nodes.py, parser.py, tests.

    Interpreter — interpreter.py (tree-walking), errors.py + VyrelRuntimeError, tests.

    CLI + 2D graphics — main.py, __main__.py, gfx/, stdlib/, Tk backend, tests.

    Standard library — batch A: core, collections, strings, files, math. Batch B: random, time, sys, json, net, vec. Tests for all.

    Polish — CLI flags (--tokens, --ast, --version, --help), repl.py (multi-line), format_error_with_snippet, examples/, README.md, docs/HANDOFF.md.

Phases 7–9 (complete — see docs/DECISIONS.md)

    gfx 2D polish — done: SvgBackend + --headless/--frames/--svg-out, colors.py + gfx color helpers,
    circle/polygon/outline shapes, fractional coordinates, Tk close-button fix, bouncing_ball.vyr.

    gfx3d math — done: vec3, 4x4 matrices, flat-buffer Mesh, cube/sphere/plane, Camera, near-plane-clipped
    projection, Vyrel `gfx3d` module with wireframe drawing.

    gfx3d renderer (Phase 9) — done: true z-buffer (depth-tested per span, so it is fast), backface culling,
    near-plane clipping, flat Lambert lighting, backend.blit (Tk PPM / SVG PNG), gfx3d.render/light/ambient/
    background/quality/stats/save_image, spinning_cube.vyr, solar_system.vyr. Live Tk speed and Crostini
    NOT yet verified on real hardware (build machine had no display).

Phase 10 (complete in code; acceptance pending)

    Polish — done: terrain.vyr, rasterizer pass (small-span fast path), example/README guard tests,
    docs. OPEN: run all 11 examples live on Arch AND Crostini (see DECISIONS.md "Phase 10"); only then is
    the beginner version "done". Next is Phase 11 (usability) after the user reports the live results.

Phases 11–12 (beginner version, post-10 improvements)

    Usability — sys.argv, sys.exit(code), input() builtin, --version flag refinements, os module, csv, datetime, re (small), pyproject.toml, bin/vyrel wrapper, pip install -e . support, GitHub Actions CI, SPEC_EXTENSIONS.md.

    High-level language features — list comprehensions, ternaries, string format specs ({x:.2f}), slice-with-step. These are grammar amendments. Requires its own SPEC_EXTENSIONS.md update. Each addition needs lexer + parser + interpreter + tests.

Phase 13+ — vyrel-fs fork

See §9.
9. The vyrel-fs fork — future plan

vyrel-fs ("Vyrel Fast & Strong") is a sibling package vyrel_fs/ created from vyrel/ after Phase 10 (or after Phase 12, depending on how the beginner version develops).

Goals:

    3D capability (textures, lighting, shadows, procedural geometry, skinned animation)

    3D performance (native C renderer for the hot path, GPU path via OpenGL bindings if desired)

    Language diversity (comprehensions, ternaries, optional type annotations, pattern matching, async, generators)

    Ecosystem diversity (real FFI, threads, subprocess, import numpy, package manager, LSP)

    Not Crostini-compatible. That's the point — it's allowed to use native code.

Shared with vyrel/:

    tokens.py, lexer.py, ast_nodes.py, parser.py (identical, or with new grammar only in vyrel_fs/)

    stdlib/* (shared core; fork adds extras)

    tests/test_lexer.py, tests/test_parser.py, tests/test_stdlib_*.py (via test_compatibility.py)

Different in vyrel_fs/:

    interpreter.py → compiler.py + vm.py (bytecode VM, 5–20x faster)

    gfx/ → gfx/ (2D, same) + _native/renderer.c (C rasterizer, 10–50x faster on the hot path)

    stdlib/os.py, stdlib/re.py, stdlib/async.py, stdlib/threads.py — real system access

    Grammar extensions: comprehensions, ternaries, format specs, optional types

Compatibility contract:

    Any .vyr program in the shared subset runs identically under both interpreters.

    Verified by tests/test_compatibility.py — runs every test program through both interpreters and asserts identical output.

    Divergence is one-way: beginner programs run on the fork, but fork programs that use extensions may not run on the beginner version.

Roadmap for the fork (after Phase 10/12):
Fork phase	Effort	What ships
F1	1–2 weeks	Fork created: vyrel_fs/ with bytecode VM (compiler.py + vm.py), test_compatibility.py, shared tests. This is the "fork is 3–10x faster" milestone.
F2	1–2 weeks	Diverse stdlib: os, re, csv, datetime, argv, input, threads, subprocess. This is where "diversity" starts.
F3	1–2 weeks	Native 3D renderer (C). 500 lines of C for the rasterizer. GPU/OpenGL path optional. 3D goes from "modest" to "real".
F4	1–2 weeks	Language extensions: comprehensions, ternaries, optional types, async. Divergence is now substantial.

Total: ~6–10 weeks after Phase 10 for the fork to reach its full potential. Skipping F3 (native renderer) saves 1–2 weeks but loses 10–50x on 3D fill rate. Skipping F4 saves 1–2 weeks and leaves the fork closer to the beginner version.

What NOT to do:

    Do not rewrite in C++. That's a 6+ month restart that loses 267 passing tests and a working language. The vyrel-fs fork is a Python + optional C extension, not a C++ rewrite.

    Do not skip test_compatibility.py. It's the single most important piece of engineering discipline in the fork plan.

    Do not port the tree-walker to C++. A bytecode VM in Python gets you 3–10x. A C++ rewrite of the same tree-walker gets you 2x more at 100x the maintenance.

10. Recommended working style

    Phases are 1–3 messages each. Batch A + Batch B for large phases; single message for small.

    Always whole files, never partial patches. The user has explicitly asked for this multiple times.

    Every delivery ends with: (a) how to run, (b) coverage checklist, (c) known limitations, (d) paste-ready HANDOFF.md block.

    Every test suite has tests for every feature. ~270 tests currently. Every phase adds 30–50 tests.

    Git flow: after each phase, git add . && git commit -m "Phase N: ..." && git push. Two machines (PC and laptop), both pull before starting work.

    Bugs found in delivery get fixed immediately as whole files and re-delivered. Do not accumulate.

    Ambiguities get logged in docs/DECISIONS.md and approved before proceeding.

11. What the user wants next

The user's stated priorities, from the most recent conversation:

    3D creatability — the ability to make expressive 3D scenes.

    3D speed — 3D programs should run fast (60 fps for moderate scenes).

    Beginner-friendly core preserved — beginners use vyrel/, which stays pure Python, stdlib only, Crostini-compatible.

    Fork for advanced users — vyrel-fs gets to be fast, diverse, and not Crostini-compatible.

    No C++ rewrite — vyrel-fs is Python + optional C extension, not a language reimplementation.

    "Fast and high level while still being easy to use" — the fork's design philosophy.

The user is comfortable with the project being long. Each phase is a concrete, testable deliverable. Nothing is "almost done" — everything is either complete or planned.
12. Onboarding checklist for a new Claude session

When starting a new session on this project, do these in order:

    Read this document completely.

    cd ~/vyrel && python3 tests/run_tests.py 2>&1 | tail -6 — confirm tests are green before doing anything.

    Check git log --oneline -3 — confirm the commit history matches §8's phase log.

    Read docs/DECISIONS.md — it's the full log of every interpretation call. This document summarizes it; the file is the source of truth.

    Ask the user "Phase N" where N is the next phase in the roadmap. Wait for their answer before delivering anything.

    Deliver the phase as whole files, one code block per file, no elisions.

    End with: how to run, coverage checklist, known limitations, paste-ready HANDOFF.md block.

    Wait for the user to report test results before moving to the next phase.

13. What to never do

    Never rewrite the project in C++ or any other language. See §9.

    Never skip the compatibility tests for vyrel-fs. See §9.

    Never partial-paste a file ("find the method and change this line"). Always whole files.

    Never break the beginner version's Crostini compatibility. Test on both Arch and Crostini before declaring anything "done". See §2.

    Never add a language feature without logging it in docs/DECISIONS.md and updating SPEC_EXTENSIONS.md if it changes the grammar. See §3.

    Never assume the spec is the single source of truth when this document says otherwise. Where they conflict, this document wins (via the amendments in §2 and the decisions in §6).

    Never deliver a phase without tests. Every feature gets a unittest test that runs with python3 tests/run_tests.py. No display, no network, no root.

    Never deliver a phase that breaks existing tests. Regression tests stay green across every phase.

14. Files to check first

If a new contributor wants to orient themselves in the code, these are the files that matter most:

    vyrel/interpreter.py — the heart of the language; everything else supports it.

    vyrel/parser.py — where the grammar lives. Fix ambiguity here.

    vyrel/lexer.py — where tokens are made. Fix syntax here.

    vyrel/stdlib/__init__.py — the registry; adding a new stdlib module is one line here.

    docs/DECISIONS.md — the historical record; every design choice lives here.

    tests/run_tests.py — how to run tests; the entry point for verification.

15. Summary for a new contributor

You are joining an in-progress project to build a beginner-friendly programming language with graphics. The language is called Vyrel. It's written in pure Python. It runs on Arch and ChromeOS. It just finished Phase 6 of a 10-phase beginner roadmap, plus optional Phases 11–12, followed by a vyrel-fs fork for power users.

The codebase is 15 Python files, ~15 stdlib modules, ~10 test files, 6 example programs, and a full documentation set. Everything is complete, tested, and pushed to GitHub.

Your job is to help deliver the next phase, in whole files, with tests, one phase at a time. Do not overreach, do not rewrite, do not skip tests. Ask "Phase N" when ready.

The user is patient, engaged, and has clear priorities. Follow the rules in §3 and §13. Log every decision. Deliver working code. Everything else will follow.

End of handoff document. Welcome to Vyrel.

---

Addendum — post-review changes (2026-11-27)

See docs/DECISIONS.md, entry "Post-review fixes (Phase 6 audit)", for details.
Summary of what is different from the text above:

  - try/catch now also catches runtime errors (catch receives "line N: message").
  - All runtime errors carry a line/column; index errors are specific
    ("index 5 is out of range (list has 3 items)", 'key "k" not found in dict').
  - Builtins no longer leak Python tracebacks (converted to Vyrel errors).
  - gfx.open() without Tk raises a friendly, catchable error with install steps.
  - Graphics coordinates are 0-based, origin (0, 0) top-left (docs corrected).
  - Global (no import needed): push pop first last slice reverse sort contains
    keys values has map filter each reduce  (plus len, as before).
  - docs/decisions.md -> docs/DECISIONS.md; docs/HANDOFF.md is now a file.
  - Open owner decisions: function-level vs block-level scoping, `let`
    redeclaration, and the "a int" wording.


---

Addendum — Phase 11 (usability), 2026-11-28

State: tests passing: 701 (520 through Phase 10, +181 Phase 11). Version 0.2.0.
Phase 11 is complete in code. Acceptance still pending (see "Open" below).
No grammar changes. Judgement calls are logged in docs/DECISIONS.md
("Phase 11 - usability") as PROPOSED and need owner approval.

What changed (overrides the older text in §5/§7/§8 where they conflict):

  - input(prompt = "") is a global builtin; returns a string; end of input is a
    catchable runtime error (not nil).
  - sys gained argv (program path first, then arguments; REPL = [""]),
    exit(code) (int = code, str = print to stderr + exit 1, cannot be caught,
    finally still runs; ends the REPL too) and vyrel_version().
  - CLI: first non-option word is the program; every later word is a program
    argument (even "-x"). Options go BEFORE the file. "vyrel a.vyr b.vyr" is no
    longer a usage error (two old tests updated on purpose). -V/--version prints
    "vyrel 0.2.0 (Python 3.x.y)". Ctrl-C -> "vyrel: interrupted", exit 130.
  - Version is written once: vyrel/__init__.py (__version__); main.VERSION,
    pyproject.toml and sys.vyrel_version() read it.
  - New stdlib modules (files use an x suffix): os (osx.py), csv (csvx.py),
    datetime (datetimex.py), re (rex.py). os has NO shell access. datetime values
    are plain dicts {year, month, day, hour, minute, second}. re takes the TEXT
    FIRST, then the pattern; "{3}" in a Vyrel string is interpolation, so write
    regex quantifiers as \{3\}. csv cells are always strings.
  - Packaging: pyproject.toml (setuptools, no dependencies, dynamic version),
    `pip install -e .` gives a `vyrel` command, bin/vyrel launcher (needs
    chmod +x; follows symlinks), .github/workflows/ci.yml (Python 3.10-3.13 +
    install smoke test), .gitignore covers build output.
  - docs/SPEC_EXTENSIONS.md created: the checklist of everything beyond the
    original spec (grammar changes: none yet).
  - New examples: cli_args.vyr, guess_number.vyr (input/sys.exit; stops politely
    at end of input), text_tools.vyr (csv + re + datetime + os).
  - New tests: test_phase11_stdlib.py (116), test_phase11_cli.py,
    test_phase11_packaging.py (includes architecture guards: stdlib-only imports,
    tkinter only lazily in gfx/tk_backend.py, stdlib/* never imports the
    interpreter, __future__ annotations + docstring in every module).
    tests/test_examples.py now runs examples with an empty stdin.

Files added: pyproject.toml, bin/vyrel, .github/workflows/ci.yml,
  docs/SPEC_EXTENSIONS.md, vyrel/stdlib/{osx,csvx,datetimex,rex}.py,
  examples/{cli_args,guess_number,text_tools}.vyr, the three test files above.
Files changed: vyrel/__init__.py, main.py, interpreter.py (argv, input),
  repl.py (sys.exit), stdlib/__init__.py, stdlib/sysx.py, README.md,
  examples/README.md, docs/DECISIONS.md, .gitignore, tests/test_main.py,
  tests/test_gfx_phase7.py, tests/test_examples.py.

Limitations now (replaces the "No argv / sys.exit / input / os / re / csv /
datetime" bullets in §7): no month arithmetic or time zones in datetime; re has
no timeout; no recursive delete or shell in os; no keyword arguments anywhere
(hence add_days(dt, n) style names); REPL input() shares the REPL's stdin.

Found, NOT fixed (need owner decision - see DECISIONS "Found while building
Phase 11"): (1) print into a closed pipe (`| head`) reports a Vyrel "Broken
pipe" error; (2) escaped quotes inside a {...} interpolation inside a string
fail with "unmatched '{'"; (3) {...} in strings is interpolation (documented).

Open: (a) live runs of all examples on Arch AND Crostini (Phase 9-10 graphics
acceptance, unchanged); (b) GitHub Actions workflow never executed (written
blind); (c) pip's build-isolation path untested (no network here; editable
install verified with --no-build-isolation); (d) tests ran on Python 3.12 only.

Next: Phase 12 (language features: list comprehensions, ternaries, {x:.2f}
format specs, slice step - each needs lexer + parser + interpreter + tests and a
SPEC_EXTENSIONS.md entry). Wait for the owner to say "Phase 12".


---

Addendum - Phase 11 audit + Phase 12 (language features), 2026-11-28

State: tests passing: 821 (701 through Phase 11, +43 audit, +77 Phase 12).
Version 0.3.0. Judgement calls are in docs/DECISIONS.md ("Phase 11 audit and
Phase 12") as PROPOSED, awaiting owner approval.

Phase 11 audit (bugs fixed): Python tracebacks for 0 ** -1, float overflow,
complex results, huge ints, deep nesting, non-UTF-8 files; bool-vs-number
mixups (true < 2, [1] == [true], list[true]); functions printing as Python
reprs; unbounded range()/string repeat; broken pipe; UTF-8 stdio under LANG=C;
BOM; duplicate ParseError classes; run_tests.py name filter. Exit code 70 =
internal Vyrel error (VYREL_DEBUG=1 shows the traceback).

Phase 12 grammar (see docs/SPEC_EXTENSIONS.md):
  - if c then a else b end            (expression; elif ok; else required)
  - [e for x in xs if c], for k, v in d   (one for; no dict comprehensions)
  - x[a:b:step], x[::-1]
  - "{x:.2f}" format specs (new module vyrel/formatting.py); first top-level
    ':' starts the spec; "{a: 1}" is now a format spec, not a syntax error.
New: vyrel/formatting.py, tests/test_phase11_audit.py, tests/test_phase12.py,
examples/phase12_features.vyr. Changed: ast_nodes, tokens (InterpPart.spec),
lexer (interpolation scan), parser, interpreter, main, errors, stdlib/strings,
README, docs, tests/run_tests.py, version.

Limitations: no dict comprehensions or multiple for clauses; no nested {} in
specs; escaped quotes inside {...} still fail; block-level scoping undecided;
REPL treats a line starting with `if` as the statement.
Open: live Arch + Crostini runs; GitHub Actions never run; only Python 3.12
tested.
Next: owner approval of PROPOSED items, then vyrel-fs fork (F1) per section 9.


---

Addendum - Release 1.0 hardening, 2026-11-28

State: tests passing: 875.  Version 1.0.0.  Details: docs/DECISIONS.md,
"Release 1.0 hardening" (PROPOSED, awaiting owner approval).

Changed since 0.3.0: block-level scoping; parse-time checks for return/break/
continue; uncaught throw -> normal error; block-form `fn(x) ... end` values;
escaped quotes inside "{...}"; strict as_int/as_number (no text/bool); bool
dict keys rejected; sort(list, key_fn); "called from" error trail; builtin
arity messages; a/an grammar; `x++` hint; type(print) == "function".
New files: tests/test_release_hardening.py.  Parser gained _loop_depth /
_fn_depth; errors gained VyrelError.trace; ast gained FnExpr.

Limitations: no dict comprehensions or multiple `for` in comprehensions; no
nested {} in format specs; `let` redeclaration in one scope is allowed; no
LICENSE file yet; only Python 3.12 tested; live Arch/Crostini + GitHub Actions
never run.
Next: owner approval, add a LICENSE, then vyrel-fs fork (F1) per section 9.
