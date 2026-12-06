# CLAUDE.md

## Project overview

Desktop emulator for Pimoroni devices. Runs MicroPython and Raspberry Pi Python apps on desktop by injecting mock modules into `sys.modules`.

## Quick reference

```bash
# Python 3.12 venv (needed for memoryview(image) / some upstream apps)
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"

# Run an app
python -m emulator --device tufty apps/tufty/hello_badge.py

# Run tests
pytest tests/ -v

# Install in dev mode
pip install -e ".[dev]"

# List devices
python -m emulator --list-devices
```

## Repository structure

- `emulator/` - Main package
  - `mocks/` - Mock implementations of MicroPython modules (~38 files)
  - `devices/` - Device configuration dataclasses
  - `display/` - Display renderers (TFT via pygame, LED matrix, e-ink via PIL)
  - `hardware/` - Button, touch, sensor simulation
  - `testing/` - Test harness (DeviceTest base class)
- `vendor/` - **Read-only** git submodules of upstream Pimoroni SDKs
- `apps/` - Demo/test applications. Also published as the separate PyPI package
  `pimoroni-emulator-apps` (`apps/pyproject.toml`, hatchling, installed as
  `pimoroni_emulator_apps`; apps that need ROM fonts are excluded there).
  `emulator/apps.py` finds them (clone first, then the package) for
  `--list-apps` and running a demo by name. Both packages share a version:
  bump `pyproject.toml`, `apps/pyproject.toml` and `emulator/__init__.py` together.
- `tests/` - Pytest test suites

## Two graphics stacks: PicoGraphics vs badgeware

The Pimoroni device family splits into two distinct graphics APIs and the
emulator supports both, transparently for the same `--device` flag:

- **PicoGraphics** (`from picographics import PicoGraphics`): used by
  Tufty 2040, Presto, Inky Frame, and pre-badgeware Blinky apps.
  `display.set_pen(p)`, `display.text(s, x, y, scale=N)`,
  `display.measure_text(s)` → int. Lives in `emulator/mocks/picographics.py`.
- **Badgeware** (globals `screen`, `display`, `badge`, `color`, `brush`,
  `shape`, `image`, `vec2`, `rect`, `mat3`, `font`, `tween`, `text`,
  `BUTTON_*`): used by the **2350-family** badges — Tufty 2350, Badger 2350,
  Blinky 2350. Targets badgeware v3 / PicoVector 3.1: `screen.pen = p`,
  `screen.text(s, x, y)` or `screen.text(s, rect, align=...)`,
  `screen.measure_text(s)` → `(w, h)`, fonts via `font.<name>` /
  `font.load(...)`. Rendering (fonts, shapes, `image`, display/badge) lives
  in `emulator/mocks/badgeware_tufty.py` (despite the name, it's
  device-agnostic — reads dimensions from `state["device"]`); value types
  (`vec2`, `rect`, `mat3`, `color`, `brush`, `tween`, `algorithm`) live in
  `emulator/mocks/badgeware_pv.py`; brush rendering and pixel filters
  (numpy, vectorised, ported from upstream `picovector/{brushes,filters}`)
  live in `emulator/mocks/badgeware_fx.py`. Images are `(H, W, 4)` uint8
  RGBA numpy arrays in PicoVector's memory order; `window()`/sprites are
  views. v2-era names (`rom_font`, `pixel_font.load`, `SpriteSheet`,
  `scroll_text`) are kept as aliases. Badge installs also add a
  `sys.meta_path` hook for MicroPython import semantics (slash-path
  `__import__`, string package `__path__`).

When `--device tufty` (or `badger`/`blinky`) is passed, the emulator
installs **both** picographics and badgeware mocks so legacy `apps/tufty/`
examples keep working alongside upstream-style `vendor/<board>/firmware/apps/`.

### /system/ filesystem mapping

Badgeware apps boot with `os.chdir("/system/apps/<name>")` and read assets
from `/system/assets/`, `/rom/fonts/`. The emulator translates these in
`emulator/mocks/__init__.py:_translate_path` to the active device's
vendor tree:

| Real-device path     | Resolves to (Tufty)                         |
|----------------------|---------------------------------------------|
| `/system/apps/foo`   | `vendor/tufty2350/firmware/apps/foo` then `apps/foo` |
| `/system/assets/`    | `vendor/tufty2350/firmware/assets/`         |
| `/rom/fonts/`        | `vendor/tufty2350/romfs/fonts/`             |

For `--device badger` and `--device blinky` the vendor root is
`vendor/badger2350/` and `vendor/blinky2350/` respectively. `os.chdir`,
`os.listdir`, `os.path.exists` etc. are monkey-patched to be VFS-aware.

### Smoke-testing both stacks

`scripts/smoke.sh` runs every app under the active device's vendor tree
through the emulator and reports pass/fail. Always re-run after touching
`badgeware_tufty.py` or `__init__.py`:

```bash
scripts/smoke.sh                   # default: --device tufty
scripts/smoke.sh --device badger   # all upstream Badger apps
scripts/smoke.sh --device blinky   # all upstream Blinky apps
scripts/smoke.sh --autosave        # also save frame_00003.png per app
PYTHON=.venv/bin/python scripts/smoke.sh   # run under another interpreter
```

## Keeping mocks in sync with upstream

The `vendor/` directory contains git submodules of the real Pimoroni firmware repos. Our mocks in `emulator/mocks/` must stay compatible with these upstream APIs.

### Workflow for syncing mocks

1. **Update submodules** to latest upstream:
   ```bash
   git submodule update --remote
   ```

2. **Check for API changes** in the upstream MicroPython modules. Key source files:
   - PicoGraphics: `vendor/pimoroni-pico/micropython/modules/picographics/`
   - Presto: `vendor/presto/modules/`
   - Badger 2040 (legacy): `vendor/badger2040/badger_os/`
   - PicoVector 3 (badgeware drawing API — `image`, `shape`, `brush`,
     `color`, fonts): `vendor/picovector-micropython/api/*.py` (readable
     Python stubs of the whole API), `native/*.cpp` for text/blit/font
     behaviour, and the `picovector/` core submodule. Track the
     `PIMORONI_PICOVECTOR_VERSION` pinned in `vendor/*2350/ci/micropython.sh`
     (`git submodule set-branch -b <version> vendor/picovector-micropython`)
   - Badgeware (Tufty 2350): `vendor/tufty2350/modules/common/badgeware/`
   - Badgeware (Badger 2350): `vendor/badger2350/modules/common/badgeware/`
   - Badgeware (Blinky 2350): `vendor/blinky2350/modules/`
   - Inky (Python): `vendor/inky/inky/`
   - Canonical badgeware API docs: `https://badgewa.re/docs` (use `curl -A "Mozilla/5.0"` to bypass WebFetch's 403)

3. **Diff the APIs** against our mocks:
   ```bash
   # Example: check what PicoGraphics methods exist upstream
   grep -r "def " vendor/pimoroni-pico/micropython/modules/picographics/ | sort
   # Compare with our mock
   grep -r "def " emulator/mocks/picographics.py | sort
   ```

4. **Update mocks** to match new/changed upstream APIs. The mock should:
   - Accept the same arguments as upstream
   - Return reasonable default values
   - Call into `emulator.display` for any rendering operations
   - Use `trace_log()` from `emulator.mocks.base` for debug tracing

5. **Validate with upstream examples**:
   ```bash
   # Run upstream examples through the emulator
   python -m emulator --device presto vendor/presto/examples/<example>.py
   python -m emulator --device badger vendor/badger2040/examples/<example>.py
   python -m emulator --device tufty vendor/pimoroni-pico/micropython/examples/tufty2350/<example>.py
   ```

### Common sync issues

- **New constants/enums** - PicoGraphics frequently adds display type constants. Check `picographics.py` for `DISPLAY_*` and `PEN_*` values.
- **New drawing methods** - Upstream may add new primitives. Our mock should stub them even if not fully rendered.
- **Import structure changes** - If upstream moves modules around, the mock registration in `emulator/mocks/__init__.py` must match.
- **Blinky dual API** - Blinky apps may use either Badgeware (builtins-based) or PicoGraphics. Both must be installed; see `install_badgeware_mocks()`.

## Validating upstream examples

Not all upstream examples will work because some depend on hardware features we don't emulate (JPEG/PNG decoding, real WiFi, sensors). Test systematically:

```bash
# Quick smoke test: run headless for a few frames
python -m emulator --device <device> --headless --max-frames 5 <example.py>

# Check for import errors (most common failure mode)
python -m emulator --device <device> --headless --max-frames 1 <example.py> 2>&1 | grep -i error

# Batch test all examples for a device
for f in vendor/presto/examples/*.py; do
  echo "=== $f ==="
  timeout 10 python -m emulator --device presto --headless --max-frames 3 "$f" 2>&1 | tail -3
done
```

When an upstream example fails:
1. Check if it's a missing mock module (add stub to `emulator/mocks/` and register in `__init__.py`)
2. Check if it's a missing method on an existing mock (add method stub)
3. Check if it requires real hardware (document as unsupported)

## Adding a new device

1. Create `emulator/devices/<device>.py` with a `BaseDevice` subclass
2. Register it in `emulator/devices/__init__.py`
3. Add any device-specific mock modules in `emulator/mocks/`
4. Register mocks in the appropriate `install_*_mocks()` function
5. Add a demo app in `apps/<device>/`
6. Add device auto-detection in `main.py` (path-based)
7. Update README.md compatibility matrix

## Adding a new mock module

1. Create `emulator/mocks/<module>.py`
2. Implement the public API surface (methods, classes, constants)
3. Register in `emulator/mocks/__init__.py` under the correct `install_*_mocks()` function
4. Use `trace_log("module", "method called")` for tracing support
5. For display-related mocks, call `emulator.get_display()` to access the renderer

## Code conventions

- Python 3.10+ (3.12 recommended: `__buffer__` / newer f-string syntax), type hints on public APIs
- Dataclasses for device configs
- No upstream code is copied into `emulator/` - mocks reimplement APIs from scratch
- `vendor/` is read-only reference material, never modify it
- Tests use the `DeviceTest` base class from `emulator/testing/`

## Dependencies

- `pygame` - Display rendering, input events (interactive mode)
- `numpy` - Badgeware image buffers, brushes and pixel filters
- `qrcode` - `image.qr()` and upstream QR examples
- `pillow` - Image manipulation (e-ink dithering, screenshots)
- `requests` - HTTP bridging for `--real-network`
- `watchdog` - File watching (future: live reload)
