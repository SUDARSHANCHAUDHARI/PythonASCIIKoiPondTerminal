# PythonASCIIKoiPondTerminal Repository Instructions

## Scope

PythonASCIIKoiPondTerminal is a single Python 3 script, `koi_pond.py`, that draws a pond in the terminal with 24-bit ANSI colour. It uses the standard library only and has no build step. Do not add third-party packages, a framework, a backend or analytics unless the project owner explicitly asks.

## Behavior contracts

- Standard library only. `termios` and `tty` are optional: without them (non-POSIX) the pond plays without keyboard or mouse controls.
- The simulation (from `TAU` down to `make_pads`) is a line-for-line port of the `SIM-START` ... `SIM-END` block in the three.js page (`ThreeJSASCIIKoiPond/index.html`): same constants, same mulberry32 `Rng`, same `hash2` and `vnoise`, same step order, so the same seed gives the same pond in both. Keep the two in step. The only difference is `koi_template`, which caches each koi's body colours because the pattern never changes.
- Four animals: `koi`, `butterfly`, `dragonfly`, `firefly`. Default and maximum counts are `DEFAULT_COUNT` and `MAX_COUNT`.
- The pond is `WORLD_H` = 80 units tall and as wide as the terminal's shape allows; a terminal cell counts as twice as tall as it is wide.
- Koi: five patterns (kohaku, sanke, showa, ogon, chagoi) in turn. Each koi is a chain of `KOI_SEGS` dots; the head leads and the body follows. A pellet within `PELLET_RANGE` (28) pulls the nearest koi at 1.7× speed; otherwise it follows its slow course with a sine wobble. A koi eats a pellet within `EAT_DIST`.
- A left click (or `F`, at a random spot) is `poke`: on the koi pond it drops 5 pellets (at most `MAX_PELLETS` = 40 on the water); for the other animals everything within `SCARE_RADIUS` flees for `SCARE_TIME` seconds.
- Backdrop per animal through `BACKDROP`, the same as the three.js page: 0 open water (koi), 1 meadow (butterfly, no lily pads), 2 reeds and cattails along the left, right and bottom banks (dragonfly, firefly; no pads on the bank). `Canvas` builds it once per terminal size and animal, so changing the animal rebuilds the `Canvas`.
- Draw order: water and ripples, backdrop, layer 0 (koi), lily pads, layer 1 (pellets and flying animals), layer 2 (soft additive firefly glow). Koi swim under the pads.
- The glyph comes from the brightest channel over the 17-glyph ramp ` .,:-~=+*vxo%#&W@`, the same rule as the ASCII Christmas tree.
- `--at T` runs the pond from 0 to T seconds in 1/30 s steps and prints one plain-text frame (no escape codes) plus the status line, sized to the terminal (`COLUMNS` and `LINES` win), and exits 0.
- The live view needs at least 40 × 16; below that it shows "Make the terminal at least 40x16." instead of drawing. A resize starts the pond again at the new size.
- On every exit (`Q`, `Esc`, Ctrl+C or an error) the terminal is restored: input mode, mouse reporting off, cursor shown, alternate screen left.
- Change the look only when the project owner asks, one part at a time.

## Verification

Byte-compile the script and print snapshots before committing:

```sh
python3 -m py_compile koi_pond.py
COLUMNS=100 LINES=34 python3 koi_pond.py --at 6                       # exit 0: 33 pond rows of 100 characters, then the status line "koi pond · koi x 12 · pellets 0  eaten 0 ..."
COLUMNS=100 LINES=34 python3 koi_pond.py --animal firefly --at 6      # exit 0: the night pond with fireflies
COLUMNS=30 LINES=10 python3 koi_pond.py --at 1                        # exit 0: "Make the terminal at least 40x16."
```

`py_compile` writes `__pycache__/`, which Git ignores. If the simulation changes, make the same change in the three.js page and compare the two: build `make_sim(animal, 6, 1.5, 1)` here and `makeSim(animal, 6, 1.5, 1)` there, step both 90 times at 1/30 s with a `poke(50, 40)` after step 30, and the positions must agree to about 1e-12.

The live view, colours, keys and mouse only show in a real terminal, so ask the owner to run `python3 koi_pond.py` and confirm. Do not use screenshots or recordings unless the project owner explicitly authorizes that exact action in the current request.

## Repository safety

- Use `SUDARSHANCHAUDHARI <sunny.sudarshan@gmail.com>` for Git operations.
- Stage files explicitly; do not use `git add .`.
- Never commit `.env*`, credentials, private keys, host-local state, or generated caches.
- This repository is **public**: the project owner approved public visibility on 2026-12-05. Everything committed here is world-readable, so never add anything that should not be.
- Do not add GitHub Actions workflows.
