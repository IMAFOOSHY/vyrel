# Vyrel examples

Run any example from the project folder:

```bash
python3 -m vyrel examples/hello.vyr
```

## Language basics (no window needed)

| File | Shows |
|---|---|
| `hello.vyr` | printing, variables, string interpolation |
| `fizzbuzz.vyr` | loops, `if`/`elif`, `%` |
| `classes.vyr` | classes, methods, `extends`, `super` |
| `json_demo.vyr` | the `json` module, dicts and lists |

## Programs that talk to you (arguments, input, data)

| File | Shows |
|---|---|
| `cli_args.vyr` | `sys.argv`: `python3 -m vyrel examples/cli_args.vyr Ada Grace` |
| `guess_number.vyr` | `input()`, `random`, `try`/`catch` and `sys.exit()` (a small game) |
| `text_tools.vyr` | `csv`, `re`, `datetime` and `os` working together |
| `functions_and_scope.vyr` | block scope, `fn ... end` values, `sort` with a key, `throw`/`catch` |
| `phase12_features.vyr` | `if` as a value, list comprehensions, slice steps, `{x:.2f}` format specs |

Everything after the program file on the command line goes to the program as
`sys.argv`.  `guess_number.vyr` reads from the keyboard; if the input runs out
(Ctrl-D, or `< /dev/null`) it says goodbye instead of crashing.

## Graphics (need Tk, or use `--headless`)

| File | Shows |
|---|---|
| `spinning_hexagon.vyr` | 2D lines and pixels, animation loop |
| `bouncing_ball.vyr` | circles, colors (`gfx.mix`), physics, a fading trail |
| `spin_3d.vyr` | a 3D cube done by hand with plain math (shows what `gfx3d` does for you) |
| `wireframe_cube.vyr` | the `gfx3d` module: cube, sphere and ground grid, camera, wireframes |
| `spinning_cube.vyr` | solid 3D: `gfx3d.render`, light, colors, `gfx3d.stats()` |
| `solar_system.vyr` | many meshes in one `render` call: sun, planets, a moon |
| `terrain.vyr` | your own mesh from a height map (`gfx3d.mesh`), water, an orbiting camera |

Graphics programs open a window, so they need Tk:

* Arch / EndeavourOS / CachyOS: `sudo pacman -S tk`
* ChromeOS (Linux) / Debian / Ubuntu: `sudo apt install python3-tk`

### Speed

3D examples render at half resolution by default (a 640x480 window is drawn
at 320x240 and enlarged).  Call `gfx3d.quality(1)` for full sharpness, or
`gfx3d.quality(4)` if a big scene is slow.  `gfx3d.stats().ms` shows how long
the last `render` took.

### Running without a window

`--headless` records the drawing instead of showing it, runs a fixed number of
frames, and saves the last frame as an SVG picture you can open in any browser:

```bash
python3 -m vyrel --headless --frames 120 --svg-out ball.svg examples/bouncing_ball.vyr
```

This also works over SSH, in CI, or on a machine without Tk.  Without
`--frames` it runs 60 frames; without `--svg-out` it writes `out.svg`.
