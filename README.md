# Vyrel

A small, readable programming language with `end`-terminated blocks, classes,
string interpolation, modules, and built-in graphics, written in pure Python 3
(standard library only).

```vyrel
class Animal
  fn init(name)
    self.name = name
  end
  fn speak()
    return "{self.name} makes a sound"
  end
end

let pets = [Animal("Rex"), Animal("Tweety")]
for pet in pets do
  print(pet.speak())
end

try
  print([1, 2, 3][10])
catch e
  print("Oops: {e}")
end
```

## Requirements

* Python 3.10 or newer (developed on Arch-based Linux, runs on ChromeOS Linux).
* No pip packages.  Graphics additionally need Tk:
  * Arch / EndeavourOS / CachyOS: `sudo pacman -S tk`
  * ChromeOS (Linux) / Debian / Ubuntu: `sudo apt install python3-tk`

## Run

```bash
python3 -m vyrel examples/hello.vyr     # run a file
python3 -m vyrel prog.vyr Ada 3         # ... with arguments (see sys.argv below)
python3 -m vyrel                        # interactive REPL
python3 -m vyrel --headless examples/bouncing_ball.vyr   # graphics, no window -> out.svg
python3 -m vyrel --tokens file.vyr      # debug: show tokens
python3 -m vyrel --ast file.vyr         # debug: show the syntax tree
python3 -m vyrel --version              # also: -V
```

### Install as a `vyrel` command (optional)

```bash
pip install -e .          # from the project folder; then:  vyrel file.vyr
```

or, with no install at all, use the launcher (it works from any folder, and
through a symlink):

```bash
chmod +x bin/vyrel
ln -s "$PWD/bin/vyrel" ~/.local/bin/vyrel
```

The package has no dependencies; `pip install -e .` only needs `setuptools`
to build it.

## Arguments, input and exit codes

```vyrel
import sys
import strings

let names = slice(sys.argv, 1)          # sys.argv[0] is the program's path
if len(names) == 0 then
  sys.exit("usage: greet NAME...")      # message -> stderr, exit code 1
end
let answer = input("Shout? (y/n) ")     # always a string; ends with an error at end of input
for n in names do
  print(answer == "y" and strings.upper(n) or n)
end
sys.exit(0)                             # sys.exit(3) picks the exit code; try/catch can't stop it
```

Everything after the program file belongs to the program; options such as
`--headless` go before the file.  Ctrl-C stops a program with exit code 130.

## Newer language features (1.0)

```
let label = if n == 1 then "item" else "items" end      # if as a value
let evens = [x for x in range(10) if x % 2 == 0]        # list comprehension
let pairs = [k for k, v in {a: 1, b: 2} if v > 1]       # key, value form
print(letters[::2], letters[::-1])                      # slice with a step
print("{price:>8.2f} {count:05d} {total:,.2f} {0.25:.0%}")  # format specs
```

* `if ... then ... else ... end` as a value needs `else`; `elif` is allowed.
  A line that *starts* with `if` is still the ordinary `if` statement.
* A comprehension has one `for` and an optional `if`; its variable does not
  leak out of the brackets.
* Variables are **block-scoped**: a `let` inside `if`/`for`/`while`/`try`
  stays inside it.  `fn(x) ... end` works as a value (`map(xs, fn(x) ... end)`),
  `sort(xs, fn(x) => x.score)` sorts by a key, and errors inside functions end
  with a `called from ...` trail.
* Format specs: `[[fill]align][sign][0][width][,][.precision][type]` with
  types `d b o x X f F e E g G % s` (see `docs/SPEC_EXTENSIONS.md`).  To print
  a literal brace in a string, write `\{` and `\}`.

## More modules

`import os` (paths and folders; no shell commands), `import csv` (tables),
`import datetime` (dates as plain dicts), `import re` (small regexes; the
text comes first, then the pattern).  See `docs/SPEC_EXTENSIONS.md` for every
function, and `examples/text_tools.vyr` for a tour.

## Graphics and 3D

```vyrel
import gfx
import gfx3d

gfx.open("Spinning cube", 640, 480)
let cube = gfx3d.cube(2)
let cam = gfx3d.camera(0, 2, 6)
gfx3d.camera_look_at(cam, 0, 0, 0)

while not gfx.closed() do
  gfx3d.rotate(cube, 1, 2, 0)          # degrees
  gfx.clear("black")
  gfx3d.render([cube], cam)            # solid, lit, depth-correct
  gfx.present()
  gfx.delay(16)
end
```

* `gfx` - windows, lines, rectangles, circles, polygons, text, colors
  (names like `"orange"`, hex like `"#ff8800"`, or `r, g, b`).
  Coordinates are 0-based pixels, origin top-left.
* `gfx3d` - cube / sphere / plane / custom meshes, a camera, wireframe
  drawing, and a solid software renderer (`render`, `light`, `ambient`,
  `background`, `quality`, `stats`, `save_image`).  Angles are in degrees.
  `gfx3d.quality(1)` is sharpest; the default (2) renders at half
  resolution for speed.
* `--headless` renders to an SVG file instead of a window (`--frames N`,
  `--svg-out FILE`), so graphics work over SSH and in tests.

Try `examples/spinning_cube.vyr`, `solar_system.vyr` and `terrain.vyr` for solid 3D.

## Test

```bash
python3 tests/run_tests.py
```

Tests never need a display, network, or root.

## Learn more

* `docs/HANDOFF.md` - full project handoff (architecture, rules, roadmap)
* `docs/DECISIONS.md` - log of every design decision
* `examples/README.md` - what each example shows
