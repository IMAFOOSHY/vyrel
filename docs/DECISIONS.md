# Decisions log

This file records every interpretation call, ambiguity resolution, or
spec deviation approved by the project owner. Per the project rules, these
are *not* applied silently — each entry explains what was ambiguous, what
was chosen, and why.

---

## 2026-11-26 — `InterpPart` shape (Phase 1)

**Spec text:** "`Token.value` … parsed Python value for INT/FLOAT/STRING;
list of `str | InterpPart` for TEMPLATE; raw text otherwise."

**Ambiguity:** The spec does not define `InterpPart`'s fields.

**Chosen shape:**

```python
@dataclass(frozen=True)
class InterpPart:
    text: str     # raw source of the interpolated expression
    line: int     # 1-based line of its first non-space char
    column: int   # 1-based column of its first non-space char

---

## 2026-11-26 — Interpreter semantics (Phase 3)

The following semantics are not fully pinned by the spec and are hereby
recorded.

### `d.key` fallback on dicts

`d.key` first tries instance/module attribute lookup; on a plain `dict` it
falls back to `d["key"]`.  Rationale: the spec explicitly says
`d.key == d["key"]`.

### Bare-ident dict keys

In a dict literal `{a: 1, b: 2}`, a key that is a bare `Ident` evaluates to
the **string** of its name (`"a"`, `"b"`).  Any other key expression is
evaluated normally.  This matches the spec's `{a: 1, b: 2}` syntax tour.

### Implicit `self`

Every method receives the instance as an implicit first argument; user
signatures do not list `self`.  `init` is called automatically on
instantiation; if absent, calling `Class(args)` with non-empty `args`
raises.

### `super.m()`

`super` inside a method resolves to the superclass's method `m` and calls
it with the current `self`.  Only single inheritance is supported (per
spec).

### `/` always float; `//` preserves int-ness

`7 / 2` is `3.5` (float); `7 // 2` is `3` (int); `7.0 // 2` is `3.0`
(float).  Matches spec.

### `and` / `or` return operands

Short-circuit; return the actual operand, not a coerced bool.  Matches
spec ("and/or return operands").

### `for` semantics

* `for x in list/str` → `x` is the element.
* `for x in dict` → `x` is the key.
* `for k, v in dict` → `k, v` are the key/value pair.
* `for i, v in list/str` → `i` is the index, `v` is the element.

**Note:** the spec only explicitly says `for x in it` and
`for k, v in dict`.  Iterating a list with two variables (`for i, v in
[10, 20]`) is an extension adopted here for convenience; documented so it
isn't a surprise.  If unwanted, restrict in Phase 4.

### Call-depth limit

`MAX_CALL_DEPTH = 1000`.  Exceeding it raises `VyrelRuntimeError` with a
plain-English message, not Python's `RecursionError`.

### Exceptions

`throw value` can throw any Vyrel value.  `catch e` binds `e` to the
thrown value directly (no wrapper).  `finally` always runs, even when the
try/catch body returns or throws further.

### `to_string()`

If a class defines `to_string()`, it is used by `str()`, `print`, and
template interpolation.  Otherwise instance display is
`<ClassName instance>`.

### `import` in Phase 3

Only `math` is available.  `import gfx` raises "not available until
Phase 4".  Importing `.vyr` files raises "not yet supported (Phase 4+)".

### `ParseError` duplication

`vyrel/parser.py` defines its own `ParseError` while
`vyrel/errors.py` also defines one.  They are distinct classes; both are
subclasses of `VyrelError`.  Tests import from `vyrel.parser`.  A Phase 4
cleanup can collapse them into one.

**Status:** All awaiting project-owner confirmation.

---

## 2026-11-26 — `gfx` API surface (Phase 4)

**Spec text:** shows `gfx.clear`, `gfx.line`, `gfx.present`, and pixel
coordinates. Does not enumerate the full API.

**Chosen API:**
- `gfx.open(title, width, height)` — create the window (idempotent)
- `gfx.clear(r, g, b)` — clear to a color
- `gfx.pixel(x, y, r, g, b)` — set a pixel
- `gfx.line(x1, y1, x2, y2, r, g, b)` — line segment
- `gfx.rect(x, y, w, h, r, g, b, fill=True)` — rectangle
- `gfx.text(x, y, text, r, g, b)` — text, top-left anchored
- `gfx.present()` — flush + pump events (typically called once per frame)
- `gfx.poll()` — pump events without drawing
- `gfx.closed()` — whether the window was closed
- `gfx.delay(ms)` — sleep while pumping events (frame pacing)
- `gfx.width()` / `gfx.height()` — window size

**Coordinates:** 0-based pixel coordinates, origin `(0, 0)` at the
top-left pixel (a 640x480 window spans x = 0..639, y = 0..479).
*Corrected 2026-11-27: this entry originally said "1-based", but the
implementation and the module docstring were always 0-based. The text now
matches the code, and a test pins it down.*
**Colors:** 3-tuples `(r, g, b)` each `0..255`; clamped by the backend.

**Status:** Awaiting confirmation; expandable in a later phase.

---

## 2026-11-26 — The `gfx` loop is driven by user code (Phase 4)

Tkinter owns the event loop when a window is open. Therefore the interpreter
does **not** call `mainloop()`. Instead:

* `gfx.present()` schedules `update_idletasks()` + `update()`, so drawing
  appears immediately.
* `gfx.poll()` / `gfx.delay(ms)` pump events.
* User programs use `while true do … gfx.present() … end` (as in the
  spec's spinning-cube example) to drive the loop.

`gfx.closed()` is expected to be checked by the user to break out when the
window is closed; the interpreter does not forcibly abort the program.

**Status:** Awaiting confirmation.

---

## 2026-11-26 — tkinter imports are lazy (Phase 4)

`vyrel/gfx/tk_backend.py` imports `tkinter` **inside methods**, never at
module import time. This is required by the spec and lets the full test
suite run with **no display** (the tests install a headless stub backend).
It also means `import vyrel.gfx` works on machines without tkinter.

**Status:** Per spec.

---

## 2026-11-26 — REPL evaluation model (Phase 4)

The REPL keeps a single :class:`Interpreter` across lines (so `let x = 1`
persists). Each line is lexed/parsed as one program. Statements run in
order; if the last statement is an expression statement, its value is
printed. Multi-line blocks must be entered on one line in Phase 4 (a
multi-line mode can be added later).

**Status:** Awaiting confirmation.

---

## 2026-11-26 — CLI error reporting (Phase 4)

Any `VyrelError` (Lex, Parse, Runtime) is rendered with the source line and
a caret via :func:`vyrel.errors.format_error`, printed to **stderr**, and
causes exit code **1**. File-not-found and usage errors also return 1 / 2
respectively. Successful runs return 0.

**Status:** Standard Unix convention; documented for clarity.

---

## 2026-11-26 — `vyrel-fs` fork planned (Phase 13+)

After Phase 10 completes the beginner version, a fork named **`vyrel-fs`**
("Vyrel Fast & Strong") will be created as a sibling package `vyrel_fs/`.
The beginner version (`vyrel/`) remains pure Python, stdlib only, and
Crostini-compatible forever. `vyrel-fs`:

* Shares lexer/parser/ast_nodes/stdlib with `vyrel/` where identical.
* Adds a bytecode VM (`compiler.py` + `vm.py`) for 3–10x speed.
* Adds diverse stdlib (os, re, async, subprocess, threads).
* Adds a native C renderer (`_native/renderer.c`) — no pure-Python fallback
  required, because Crostini compatibility is explicitly waived for the fork.
* Adds language extensions (comprehensions, ternaries, optional types).
* Ships as `python3 -m vyrel_fs` alongside `python3 -m vyrel`.

Compatibility contract: any `.vyr` program in the *shared subset* runs
identically under both interpreters, verified by `tests/test_compatibility.py`.
Divergence (extra features) is one-way: beginner programs run on the fork,
but fork programs that use extensions may not run on the beginner version.

**Status:** Confirmed by project owner. To be built after Phase 10.


---

## 2026-11-27 — Post-review fixes (Phase 6 audit)

Approved by the project owner after an architecture review of the Phase 6
snapshot.  All 267 existing tests still pass; 34 new tests were added
(`tests/test_review_fixes.py`, `tests/test_examples.py`).

### `try/catch` catches runtime errors, not only `throw`

**Spec text (1.3):** "`throw expr` throws any value, and `catch err` receives
it. Runtime errors arrive as strings like `"line 7: cannot add str and int"`."

**Bug:** `_exec_try` only caught values raised by `throw`; division by zero,
bad indexes, missing files, type errors, undefined names and stack overflow
crashed the program straight through `catch`.

**Fix:** `catch` now also receives runtime errors as a string
`"line N: message"` (just the message if no line is known).  `throw`ed values
are still passed through unchanged (they can be dicts, numbers, ...).
`finally` still always runs.  A Python `RecursionError` is converted into a
catchable "stack overflow" error.

### Every runtime error carries a line and column

Errors raised deep in helpers (`Environment.get/assign`, stdlib) had no
position (`Error: undefined variable 'x'`).  The interpreter now attaches the
position of the identifier, assignment target, or enclosing statement as the
error travels up.  An error that already has a position is never overwritten.
Assigning to an undefined name now says `(did you forget 'let'?)`.

### Specific index messages

`xs[5]` -> `index 5 is out of range (list has 3 items)`;
`d["k"]` -> `key "k" not found in dict`; wrong index types and string item
assignment each get their own explanation (previously all said
"cannot index list with int").

### Stray Python errors from builtins become Vyrel errors

`abs("x")`, `min([])`, `round("x")` etc. used to leak a raw Python traceback.
`_call_value` now converts any non-Vyrel exception from a builtin into a
`VyrelRuntimeError` ("min() could not do that: ...").  Internal control-flow
signals and `VyrelError`s pass through untouched.

### Friendly error when Tk is missing

`gfx.open()` with no `tkinter` (or no display) raises a catchable Vyrel
error with the install commands (`sudo pacman -S tk` / `sudo apt install
python3-tk`) instead of a Python traceback.  `tkinter` is still imported only
inside `tk_backend.py` methods.

### Common collection helpers are global

`push pop first last slice reverse sort contains keys values has map filter
each reduce` are available without an import (`len` already was).  `get` and
`items` stay in `import collections` because they are very common variable
names.  `import collections` / `from collections import ...` still work, and
user code may shadow any of these names with `let`.

### Docs/packaging

* `docs/decisions.md` renamed to `docs/DECISIONS.md` (the handoff doc and
  project rules refer to that name; it matters on case-sensitive Linux).
* `docs/HANDOFF.md` was an empty *directory*; it is now the handoff document.
* `tests/test_examples.py` (listed in the handoff but missing) now exists.
* Root `README.md` (promised for Phase 6) now exists.

### Known deviations from the spec (not changed; owner decision needed)

* **[RESOLVED in 1.0 - now block-level, as the spec says]** ~~Scoping is
  function-level, not block-level.~~  `if`/`while`/`for`/`try`/`match` bodies
  now get their own scope; see "Release 1.0" below.
* **Redeclaring** a name with `let` in the same scope silently replaces it
  (spec 1.3 says it is an error).  Builtins rely on this being allowed.
* ~~Error text says "a int"~~ - fixed in 1.0 ("an int").


---

## 2026-11-28 — Phases 7 and 8 (built together)

Phase 7 (gfx 2D polish) and Phase 8 (gfx3d math) share no code, so they were
built in one pass.  Suite: 301 -> 467 tests, all runnable with no display.

### Phase 7 - gfx 2D polish

* **Graphics backend interface** (implemented by `TkBackend` and `SvgBackend`):
  `open close closed width height clear pixel line rect circle polygon text
  present poll delay`.  `rect`, `circle`, `polygon` take a keyword-only
  `fill=True`.  Backends receive plain `(r, g, b)` ints and numeric
  coordinates; all argument checking and color parsing lives in the facade.
* **Colors** (`vyrel/gfx/colors.py`): a color is `r, g, b` (three numbers), a
  name (`"orange"`, CSS names, 24 of them), a hex string (`"#f80"`,
  `"#ff8800"`) or a `[r, g, b]` list; numbers are rounded and clamped to
  0..255.  The color is always the *trailing* argument(s) of a drawing call.
  Helpers return `[r, g, b]` lists: `gfx.color rgb hsv mix brighten hex
  color_names`.  Old `r, g, b` call style still works.
* **Shapes:** added `circle`, `polygon`, `rect_outline`, `circle_outline`,
  `polygon_outline` (Vyrel has no keyword arguments, so outline = separate
  functions).  Coordinates may be fractional (previously truncated to int).
* **Headless mode:** `--headless` installs `SvgBackend`.  `clear()` resets the
  frame, `present()` counts frames, and `closed()` becomes true after
  `--frames N` (default 60) so `while not gfx.closed()` loops end by
  themselves; `delay()` never sleeps.  The last frame is written to
  `--svg-out` (default `out.svg`), also if the program fails.  `--frames` and
  `--svg-out` imply `--headless`.  A program that never opens a window saves
  nothing and says so.  Status messages go to stderr so program output stays
  clean.
* **Tk backend fixes:** the window's close button now really closes the
  window, and drawing calls after a close are ignored (before, they silently
  re-created a window).  `gfx.open` after a close does nothing.  Verified
  against a fake `tkinter` (tests/test_tk_backend.py) since CI has no display.
* **Friendly errors:** the missing-Tk message also suggests `--headless`.

### Phase 8 - gfx3d math

* **Layout:** engine in `vyrel/gfx3d/` (`vec3 matrix mesh primitives camera
  projection`); Vyrel-facing module in `vyrel/stdlib/gfx3d.py`.  The engine
  is imported lazily, so programs that don't use 3D pay nothing at startup.
* **Flat buffers from day one:** mesh vertices are `array('f')`
  `[x0,y0,z0,x1,...]`, triangles `array('I')`; there is no per-vertex object.
  Bulk transforms slice the buffer into columns (C speed) and run one list
  comprehension per output column.  Measured: a 762-vertex / 1560-edge
  sphere transforms *and* projects in about 0.6 ms.
* **Local vertices are immutable.**  A mesh stores position / rotation /
  scale and derives world vertices on demand (cached until the transform
  changes), so spinning a mesh forever never accumulates float32 drift.
* **Conventions:** right-handed, +Y up, camera looks down -Z (default camera
  at (0, 0, 5) looking at the origin), triangles counter-clockwise seen from
  outside, matrices are row-major 16-tuples on column vectors, Euler order is
  X then Y then Z, model matrix is `T @ R @ S`.  Screen space is the 2D
  convention (0-based pixels, y down).
* **Angles:** the Python engine uses radians; the Vyrel `gfx3d` module uses
  **degrees** (rotations, camera fov, orbit) because they are friendlier for
  beginners.  `math.radians`, `math.degrees` and `math.lerp` were added.
* **Shapes:** `cube`, `sphere(radius, detail)` (detail = segments around the
  equator, 3..128), `plane(width, depth, divisions)`, `mesh(vertices,
  faces[, edges])`.  Shapes carry their *real* wireframe edges (cube: 12, not
  18 with diagonals).  Tests prove outward-facing normals and watertightness
  (every edge borders exactly two triangles).
* **Camera:** `camera`, `camera_position`, `camera_look_at`, `camera_fov`,
  `camera_move` (pan), `camera_orbit(yaw, pitch[, distance])` (pitch clamped
  to +-89 degrees so the view never flips).
* **Projection:** edges that cross the near plane are clipped there; edges
  wholly behind the camera or beyond the far plane are dropped.
* **Drawing preview:** `draw_wireframe(mesh, camera[, color])` and
  `wireframe(mesh, camera, w, h)` (returns screen segments) are included so
  the camera/math can be seen working now.  Filled/shaded rendering is still
  Phase 9.
* **Opaque handles:** meshes and cameras are native Python objects exposed to
  Vyrel as values with friendly type names (`type(m)` is `"mesh"`); `print`
  shows e.g. `<cube: 8 vertices, 12 triangles>`.  Output rounds to 6 places
  and never shows `-0.0`.

### Notes for Phase 9 (renderer) - RESOLVED, see the Phase 9 section below

The roadmap says "software renderer with z-buffer".  A per-pixel z-buffer in
pure Python cannot reach 30-60 fps (Tk has no fast pixel buffer either).
Recommended instead: reuse the Phase 8 pipeline, sort triangles back to front
(painter's algorithm) and draw them as Tk polygons through `backend.polygon`,
with flat Lambert shading from `Mesh.face_normals()`.  Keep the true z-buffer
for the native-code `vyrel-fs` fork.

### Phase 9 - gfx3d renderer

* **Decision (resolves the open painter's-algorithm question):** the
  renderer has a **real z-buffer**, as the roadmap asked, and it is still fast
  enough.  The trick is to depth-test **per span, not per pixel**: depth is
  stored as inverse depth (`1/w`, linear across a triangle's screen area), a
  span's depths come from one `itertools.accumulate`, and when the whole span
  is in front of what is already there (the usual case) one slice assignment
  writes the depths and one writes the colors - no Python loop per pixel.
  Only partly-hidden spans (where objects intersect or overlap) fall back to
  a per-pixel loop.  Result: correct intersecting geometry and no sorting.
  Painter's algorithm + Tk polygons was the alternative; it was rejected
  because it cannot draw interpenetrating meshes and Tk polygons are slow.
* **Output path:** the renderer writes into a flat `bytearray` of RGB triples
  and the frame is handed to the backend with a new
  `backend.blit(rgb, width, height, scale)`.  Tk decodes it as a binary PPM
  `PhotoImage` (C speed) and `zoom`s it; the SVG backend embeds it as a PNG
  `<image>` (new stdlib-only `gfx/png.py`, encoded lazily - only the saved
  frame is ever compressed).  The SVG root now declares `xmlns:xlink`.
* **Resolution:** `gfx3d.quality(n)` is the on-screen size of one rendered
  pixel (1..8).  **Default 2**, i.e. a 640x480 window renders 320x240 and is
  shown enlarged; `quality(1)` is full resolution (about 3-4x slower).
* **Pipeline per mesh:** bulk view-space transform and bulk projection (list
  comprehensions over flat buffers), then per triangle: view-space normal ->
  **backface cull** (`n . p >= 0` means facing away; exact for perspective)
  -> lighting -> trivial reject (behind camera, beyond far plane, off
  screen) -> fill.  Triangles that straddle the near plane are clipped there
  (Sutherland-Hodgman, one plane) and fan-triangulated; far-plane clipping
  is whole-triangle rejection only.
* **Shading:** flat Lambert.  One global directional light
  (`gfx3d.light(x, y, z)` = direction *toward* the light, default
  (0.5, 1, 0.7)) plus `gfx3d.ambient(0..1)` (default 0.25).  Intensity picks
  one of 256 pre-shaded colors per mesh color, so lighting costs one lookup
  per triangle.  Per-mesh materials, several lights, smooth shading and
  shadows are out of scope for the beginner version (vyrel-fs).
* **One-sided surfaces:** faces are culled by winding, so a `plane` is
  invisible from below and a closed shape seen from inside draws nothing.
  This follows the winding convention fixed in Phase 8.
* **Vyrel API:** `render(mesh_or_list, camera)` (clears the picture to
  `background`, draws, blits - call it once per frame after `gfx.clear` and
  before 2D overlays), `light`, `ambient`, `background(color)`,
  `quality(n)`, `stats()` (`meshes triangles culled clipped drawn ms`; `ms`
  is the engine time of the last render), `save_image(path)` (PNG of the last
  frame).  `render` is an opaque blit: it replaces what is under the 3D
  picture, so draw 2D backgrounds *with* `gfx3d.background`, not before.
  `draw_wireframe` is unchanged and draws on top of a solid render
  (no depth test against it).
* **Measured (CPython 3.12, this build machine, engine only, per frame):**
  cube + floor 2.8 ms at 320x240, 10 ms at 640x480; 7 spheres (1,568
  triangles) 10 ms at 320x240, 28 ms at 640x480; a 3,200-triangle terrain
  plane 18 ms at 320x240.  Through the interpreter, `spinning_cube.vyr` and
  `solar_system.vyr` ran at about 5 ms/frame headless.  **Not measured:** the
  live Tk path (no display on the build machine), nor Crostini hardware - run
  the examples live on both machines before calling Phase 9 accepted.

### Phase 10 - polish

* **terrain.vyr:** a height-map landscape using `gfx3d.mesh` (one shared
  vertex list, triangles split by height into sand / grass / rock meshes),
  a water plane and `camera_orbit`.  Quad winding copies `plane` so faces
  point up.  About 1,570 land triangles.
* **Rasterizer pass:** `fill_triangle` now uses `int()` instead of
  `math.floor()` (they differ only for negative values, which are clamped
  away anyway - results are identical) and a plain loop for spans of 4 pixels
  or fewer, which is what small triangles produce.  A 3,200-triangle terrain
  plane went from 18.1 ms to 16.9 ms at 320x240.  Profiling shows
  `fill_triangle` is ~80% of the time on meshes with many small triangles;
  per-row Python overhead is the floor for pure Python.  Further speed-ups
  need native code, which is the vyrel-fs plan (F3), not this version.
* **Measured end to end** (interpreter + engine, headless, ms/frame, 120
  frames, build machine): spinning_cube 3.9, solar_system 3.2, terrain 20.5,
  wireframe_cube 1.9, bouncing_ball 1.1, spinning_hexagon 0.9, spin_3d 1.1.
  Terrain is ~50 fps by this measure, before Tk's own display cost.
* **Guard tests (tests/test_phase10.py):** every example has a header
  comment and is listed in `examples/README.md`; solid 3D examples document
  `--headless`; they must average under 150 ms/frame headless (a loose
  regression guard, not a benchmark).
* **Acceptance still open:** the roadmap's criterion - every example runs on
  both Arch and Crostini - can only be confirmed by running them live on
  those machines.  The build machine had no display and no `tkinter`.
  Checklist: `python3 -m vyrel examples/<name>.vyr` for all 11 examples on
  each machine; confirm the window opens, animates, and closes cleanly.


## 2026-11-28 — Phase 11 (usability)

**Status:** all judgement calls below are *proposed* and await owner approval;
each lists the alternative so any of them is a small change.  No grammar
changed (see `docs/SPEC_EXTENSIONS.md`).

### Phase 11 - usability

* **`sys.argv` layout:** Python's layout - `argv[0]` is the program path,
  arguments follow (`python3 -m vyrel prog.vyr a b` -> `[prog.vyr, a, b]`).
  The REPL shows `[""]`, as Python's does.  Always strings.  Beginners can use
  the global `slice(sys.argv, 1)` for "just the arguments".  *Alternative:*
  arguments only (no program path) - simpler, but differs from Python.
* **CLI parsing:** the first non-option word is the program file and **all
  later words belong to the program**, even ones that start with `-`.
  Options (`--headless`, `--frames`, `--svg-out`) must come before the file.
  This **replaces** the old "too many arguments" usage error (exit 2) for
  `vyrel a.vyr b.vyr`; two existing tests that asserted the old behaviour
  (`test_main.test_too_many_args`, `test_gfx_phase7...test_bad_option_usage`)
  were updated on purpose.  `--tokens` / `--ast` still take exactly one file.
* **`sys.exit(code)`:** implemented by raising Python's `SystemExit`
  (a `BaseException`), so neither Vyrel's `catch` nor the builtin-error
  conversion can swallow it, while `finally` blocks run - the same as Python.
  No argument = 0; a whole number = that code; a string is printed to stderr
  and exits 1; `true`/`false` and other types are errors (`sys.exit(true)` is
  almost surely a mistake).  In the REPL it ends the session with that code.
  The CLI/REPL turn it into the process exit code.
* **`input(prompt)` is a global builtin** (like `print`), always returns a
  string.  **End of input is a catchable runtime error**, not `nil`: a
  beginner's `"Hi " + input()` then fails with a clear message instead of
  "cannot add str and nil".  Loops that read until the end use `try`/`catch`
  (`examples/guess_number.vyr`).  *Alternative:* return `nil` at the end.
  Programs may still use `input` as a variable name (user code can shadow
  builtins, as before).  The prompt goes to standard output, as in Python.
* **Version:** written once in `vyrel/__init__.py` (it was `0.1.0` in
  `main.py` and `0.1.0-phase1` in `__init__.py`), bumped to **0.2.0**.
  `--version` prints `vyrel 0.2.0 (Python 3.12.3)`; `-V` is an alias;
  `sys.vyrel_version()` exposes it.  `vyrel.main.VERSION` still exists.
* **Ctrl-C** while a program runs prints `vyrel: interrupted` and exits 130
  instead of showing a Python traceback.
* **`os` module** (file `osx.py`): paths and folders only - no `system` /
  `popen` / `exec` (Rule 3) and no recursive delete.  `dirname("a.txt")` is
  `"."` (pathlib convention).  `walk` returns files only, sorted, so output is
  deterministic.  Content I/O stays in `files`.
* **`csv` module** (`csvx.py`): every cell is a string; blank lines skipped;
  short rows padded with `""`, over-long rows and duplicate header names are
  errors (with row numbers); files read as `utf-8-sig` so Excel's byte-order
  mark is harmless; written files use `\n` line endings.  Lists/dicts as cells
  are refused rather than guessed at.
* **`datetime` module** (`datetimex.py`): a date-time is a **plain dict** with
  six whole-number fields, so `d.year` works through the existing dict
  fallback and `==` works with no new value type.  Naive (no time zone).
  Vyrel has no keyword arguments, so arithmetic is
  `add_seconds/minutes/hours/days(dt, n)` and the UTC choice is a positional
  `utc` flag.  `parse` with no format tries a fixed list of ISO shapes (not
  `fromisoformat`, whose accepted text differs between Python 3.10 and 3.13).
  No month arithmetic (months differ in length) - listed as a limitation.
* **`re` module** (`rex.py`): **text first, then the pattern**, matching
  Vyrel's `strings` functions (`strings.replace(text, old, new)`) rather than
  Python's pattern-first `re`.  *Alternative:* pattern first, like Python.
  `find_all` returns whole matches, never the groups; `search` returns a dict
  `text start end groups named`; `flags` is a string of `i m s x`.
  **Gotcha, documented:** inside a Vyrel string `{3}` is interpolation, so a
  quantifier must be written `\{3\}`.
* **Stdlib files use an `x` suffix** (`osx`, `csvx`, `datetimex`, `rex`) like
  `mathx`/`timex`, so they never shadow Python's modules.
* **Packaging:** `pyproject.toml` with setuptools; `dependencies = []`;
  `dynamic = ["version"]` read from `vyrel.__version__`; console script
  `vyrel = vyrel.main:main`; only the `vyrel*` packages are shipped.
  `bin/vyrel` is a plain Python launcher that finds the project from its own
  *resolved* path, so a symlink in `~/.local/bin` works from anywhere.
  `.gitignore` gained `*.egg-info/ build/ dist/ .venv/`.
* **CI:** `.github/workflows/ci.yml` runs the suite on Python 3.10-3.13 and
  a second job installs the package and runs `vyrel --version` and an example.
* **Guard tests:** `tests/test_phase11_packaging.py` now enforces Rules 3-4
  mechanically: only standard-library imports anywhere in `vyrel/`, `tkinter`
  only in `gfx/tk_backend.py` and only inside functions, `stdlib/*` never
  imports the interpreter/repl/main, every module has a docstring and
  `from __future__ import annotations`, and the new modules never mention a
  shell.
* **Test harness:** `tests/test_examples.py` now starts every example with an
  empty stdin (`subprocess.DEVNULL`) so an example that calls `input()` can
  never wait on a terminal.

### Found while building Phase 11 - NOT changed, needs a decision

1. **`print` into a closed pipe** (`vyrel prog.vyr | head -1`) is reported as
   a Vyrel error, `print() could not do that: [Errno 32] Broken pipe`, because
   the generic builtin-error conversion catches `BrokenPipeError`.  Proposed
   fix: treat `BrokenPipeError` as a quiet, successful exit (as `head`-style
   pipelines expect).
2. **A string literal inside `{...}` inside a string** fails when it contains
   escaped quotes: `"{f(\"x\")}"` -> `unmatched '{' in string template`.
   Workaround (used in `examples/text_tools.vyr`): compute into a variable
   first.  Proposed: either lex nested escapes inside interpolations, or
   document it as a limit.
3. **`{...}` in an ordinary-looking string is interpolation** - correct per
   the spec, but surprising for regex quantifiers and JSON; now documented in
   the `re` module and `SPEC_EXTENSIONS.md`.

### Not verified here

* The GitHub Actions workflow was written but **could not be run** (no GitHub
  in the build environment); `actions/checkout@v4` and `actions/setup-python@v5`
  are the versions used - bump them if GitHub warns.
* `pip install -e .` was verified with `--no-build-isolation --no-deps` in a
  virtualenv (setuptools 68, Python 3.12); the build-isolation path needs
  network access to fetch setuptools and was not exercised.
* Python 3.10/3.11/3.13 were not available locally (tests ran on 3.12.3).
  `bin/vyrel` must keep its executable bit (`chmod +x bin/vyrel`; a test
  checks it).
* Live Arch and Crostini runs of the 11 Phase 9-10 graphics examples remain the
  open acceptance item from Phase 10.

## 2026-11-28 — Phase 11 audit and Phase 12 (language features)

All entries below are **PROPOSED** and need owner approval.

### Phase 11 audit - bugs fixed

Found by probing the Phase 11 code beyond the existing tests.

* **Python errors escaping as tracebacks:** `0 ** -1`, `2.0 ** 10000`,
  `10**400 / 1`, `(-8) ** 0.5` (returned a *complex* number), `{[1]: 2}`,
  deeply nested brackets (parser `RecursionError`), non-UTF-8 source files.
  All are now ordinary Vyrel errors (catchable where they happen at run time).
  Last-resort net in `run_file`: any other Python exception prints
  `vyrel: internal error (...)` and exits **70**; `VYREL_DEBUG=1` re-raises.
* **Behaviour changes (please confirm):** `true < 2` is an error (bool is not
  a number); `==` and `in` no longer treat `true` as `1` inside lists/dicts;
  `list[true]` / `"s"[true]` are errors; `"a" * true` is an error;
  `int("1_000")` / `float("1_0")` are errors; `range()` is limited to 10
  million items, `"x" * n` / `strings.repeat` to 50 million characters,
  `int ** int` to ~1,000,000 bits; `strings.repeat` now uses `as_int`.
* **Printing:** functions, builtins, classes, modules, bound methods print as
  `<fn f>`, `<builtin print>`, `<class A>`, `<module math>`, `<method m>`
  instead of Python's repr. Builtin error messages say `int()` not `to_int()`.
* **CLI:** stdin/stdout/stderr forced to UTF-8 (`errors="replace"`) so output
  works under `LANG=C`; `sys.set_int_max_str_digits(0)` when it exists (Python
  3.11+ otherwise refuses to print big ints); a UTF-8 byte-order mark in a
  source file is ignored; a non-UTF-8 file gives a friendly message;
  **broken pipe** (`| head`) ends quietly with exit 0 (this resolves item 1 of
  "Found while building Phase 11").
* `parser.ParseError` and `errors.ParseError` were two different classes; the
  parser now imports the one from `errors.py` (old imports still work).
* Long source lines in error snippets are cut to ~100 characters.
* `tests/run_tests.py <name>` ran no tests when the name started with
  `test_` (inverted `.py` logic); fixed.

### Phase 12 - language features (version 0.3.0)

* **Ternary = `if c then a else b end`** (an expression; `elif` allowed; `else`
  required). *Why:* reuses existing keywords, no new tokens, reads like the
  statement. *Alternatives:* Python's `a if c else b`; C's `c ? a : b`.
* **List comprehension = `[e for x in xs if c]`**, also `for k, v in d`.
  One `for` only (a second gives a clear error); no dict comprehensions.
  Each item runs in a fresh child scope (nothing leaks, closures capture their
  own value) - deliberately different from the `for` *statement*, whose
  scoping is still the open owner decision.
* **Slice step** `x[a:b:s]` (lists, strings); step 0 / non-int are errors.
* **Format specs** `{x:spec}` using the Python-style mini-language
  (`vyrel/formatting.py`, delegating to Python's `format()` after validation).
  Split rule: first `:` outside `()`, `[]`, `{}` and quotes. Non-numbers are
  formatted as their printed text; bool is rejected for numeric types.
  *Gotcha:* `"{a: 1}"` used to be a syntax error and now formats `a`.
  Nested `{}` in a spec and escaped quotes inside `{...}` are not supported.
* AST: `IfExpr`, `ListComp`, `FormatPart`, `Slice.step`; `InterpPart.spec`.

### Still open (not changed)

* Escaped quotes inside `{...}` in a string (`"{f(\"x\")}"`) - still fails.
* Function-level vs block-level scoping (`let` in an `if` overwrites the outer
  variable; closures in `for` loops share the loop variable).
* stdlib `as_int` accepts strings and bools; `random.randint(5, 1)` swaps.
* Not tested: Python 3.10/3.11/3.13, live Arch/Crostini runs, GitHub Actions.


## 2026-11-28 — Release 1.0 hardening

All entries are **PROPOSED** (owner approval pending) unless stated.  Version
is now **1.0.0** (`vyrel/__init__.py`).

### Behaviour changes

* **Block-level scoping** (matches spec 1.3, supersedes the Phase 5 "function
  level" deviation).  Bodies of `if`/`elif`/`else`, `while`, `for`, `try`,
  `catch`, `finally` and `match` arms run in a child scope; the `for`
  variable(s) are fresh on every pass.  Effects: a `let` inside a block
  shadows instead of overwriting and is gone afterwards; closures made in a
  loop keep their own loop value.  Assignment (`x = 1`, `x += 1`) still
  updates the nearest existing variable.  Redeclaring a name with `let` in the
  *same* scope still silently replaces it (kept lenient for the REPL).
* **`return` / `break` / `continue` are checked at parse time**:
  `return` outside a function and `break`/`continue` outside a loop are syntax
  errors; a function body cannot `break` out of a loop around it.  (Before,
  they crashed with an internal error, and a `break` in a function called from
  a loop silently ended the *caller's* loop.)
* **Uncaught `throw`** ends the program with
  `Error (line N): uncaught error: <value>` (exit 1).  Before this, it crashed
  with a raw Python traceback.
* **Block-form anonymous functions**: `let f = fn(x) ... end` and
  `map(xs, fn(x) ... end)`.  `fn(x) => expr` is unchanged.  A block function
  prints as `<fn>`.
* **Escaped quotes inside `{...}`** in a template string now work:
  `"{f(\"x\")}"`, `'{f(\'y\')}'`.  An escaped quote inside the braces opens
  a string; the backslashes are removed before the expression is parsed.
* **Strict numeric arguments in the stdlib**: `as_int` / `as_number` no longer
  accept text or bools (`strings.repeat("a", "3")` is an error; use
  `int("3")`).  Integral floats such as `3.0` are still accepted.  The
  conversion functions `core.to_int` / `core.to_float` still parse text and
  follow the same rules as the builtins `int` / `float`.
* **Bool dict keys are rejected** (`{true: 1}`, `d[false] = 1`), and `d[true]`
  never finds the key `1` (Python would).
* `sort(list, key_fn)` - optional key function; the list is still copied.
* `type()` of a builtin function (`print`) is `"function"` (was `"native"`).

### Error messages

* Runtime errors inside user functions end with a trail:
  `called from inner() at line 5`, innermost first; recursion is folded
  (`(repeated 1000 times)`); at most 8 distinct frames are shown.  Callbacks
  invoked by builtins (`map`, `filter`, ...) add no frame because they have no
  call line.
* Wrong argument counts to builtins read `len() takes 1 argument but 0 were
  given` instead of leaking Python function names.
* Anonymous functions say "this anonymous function ..." in arity errors.
* `x++` / `x--` get a hint (`write x += 1`); `strings.join(list, sep)` gets a
  hint about the argument order.

### Not changed / for the owner

* There is **no LICENSE file** in the project; choose one before publishing.
* Redeclaring with `let` in one scope is allowed (spec says error).
* Dict comprehensions, several `for` clauses in a comprehension, nested `{}`
  in format specs and a Python 3.10/3.11/3.13 test run remain open.
