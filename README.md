<p align="center">
  <img src="logo.svg" width="160" alt="pimoroni-emu logo"/>
</p>

<h1 align="center">pimoroni-emu</h1>

<p align="center">
  <a href="https://github.com/iksaif/pimoroni-emu/actions/workflows/ci.yml"><img src="https://github.com/iksaif/pimoroni-emu/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/pimoroni-emulator/"><img src="https://img.shields.io/pypi/v/pimoroni-emulator" alt="PyPI"></a>
  <a href="https://github.com/iksaif/pimoroni-emu/blob/main/LICENSE"><img src="https://img.shields.io/github/license/iksaif/pimoroni-emu" alt="License"></a>
  <img src="https://img.shields.io/pypi/pyversions/pimoroni-emulator" alt="Python">
</p>

<p align="center">
Desktop emulator for <a href="https://shop.pimoroni.com/">Pimoroni</a> devices. Run MicroPython and Raspberry Pi apps on your desktop with simulated displays, buttons, and touch input.
</p>

<p align="center"><a href="https://iksaif.github.io/pimoroni-emu/"><b>Website</b></a></p>

> **Note:** This is an unofficial community project and is not affiliated with or endorsed by [Pimoroni](https://shop.pimoroni.com/).

> **Note:** Apps run under **CPython** on your desktop, not MicroPython — the
> emulator mocks the MicroPython-specific modules (`machine`, `picographics`,
> etc.) but the interpreter underneath is regular Python. Most app code is
> unaffected, but be aware of the [differences between MicroPython and
> CPython](https://docs.micropython.org/en/latest/genrst/index.html)
> (int overflow/bignum behaviour, some stdlib gaps, etc.) if something
> behaves subtly differently on real hardware.

## Screenshots

### Badges & displays

| Tufty 2350 | Badger 2350 |
|:-:|:-:|
| ![Tufty 2350](screenshots/tufty.png) | ![Badger 2350](screenshots/badger.png) |

### Badgeware (LED matrix)

| Blinky 2350 |
|:-:|
| ![Blinky 2350](screenshots/blinky.png) |

### Inky

| Inky Frame 7.3" | Inky Impression 5.7" |
|:-:|:-:|
| ![Inky Frame](screenshots/inky_frame.png) | ![Inky Impression](screenshots/inky_impression.png) |

### Presto

| Presto |
|:-:|
| ![Presto](screenshots/presto.png) |

## Quick start

Two PyPI packages, released together:

| Package | Contents |
|---|---|
| `pimoroni-emulator` | The emulator. |
| `pimoroni-emulator-apps` | This repository's demo apps (`apps/`), run by name. |

**Your own app:**

```bash
pip install pimoroni-emulator
pimoroni-emulator --device tufty main.py
```

**The demo apps:**

```bash
pip install pimoroni-emulator-apps      # pulls in pimoroni-emulator
pimoroni-emulator --list-apps
pimoroni-emulator --device tufty tufty/hello_badge
pimoroni-emulator --device presto presto/touch_demo
```

Neither package includes Pimoroni's firmware trees (`vendor/`). Most
PicoGraphics, Presto, Inky and badgeware code doesn't need them, but these
do: the badgeware ROM fonts (`font.sins`, `rom_font.nope`, ...),
`/system/assets`, and Pimoroni's own launcher apps. The demos that use ROM
fonts (`stock_ticker`, `village_noel_tufty`, `wifi_health_tufty`) are left
out of `pimoroni-emulator-apps` for that reason.

**Upstream apps, ROM fonts and every demo:** clone the repository with
its submodules and install it from there:

```bash
git clone --recurse-submodules https://github.com/iksaif/pimoroni-emu
cd pimoroni-emu
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pimoroni-emulator vendor/tufty2350/firmware/apps/tennis/__init__.py
```

If you already cloned without `--recurse-submodules`, run
`git submodule update --init`.

The examples in [Usage](#usage) below use paths from the clone.

Some upstream Inky examples import Pimoroni's `font-*` packages (e.g.
`from font_fredoka_one import FredokaOne`). Install them with the
`examples` extra; without it the emulator substitutes a similar font from
the host system:

```bash
pip install 'pimoroni-emulator[examples]'
```

## Usage

```bash
# Run an app on a specific device
pimoroni-emulator --device tufty apps/tufty/hello_badge.py
pimoroni-emulator --device presto apps/presto/touch_demo.py
pimoroni-emulator --device badger apps/badger/hello_badge.py
pimoroni-emulator --device inky_frame apps/inky_frame/hello_inky.py
pimoroni-emulator --device inky_impression apps/inky_impression/hello_impression.py

# Run Blinky apps (auto-detected from path)
pimoroni-emulator apps/blinky/snake.py

# Device is auto-detected from app path
pimoroni-emulator apps/tufty/hello_badge.py

# List all supported devices
pimoroni-emulator --list-devices

# Pass arguments to the app (its sys.argv) after "--"
pimoroni-emulator --device impression vendor/inky/examples/7color/advanced/dither.py -- photo.jpg 0.5

# Headless mode (for CI/testing)
pimoroni-emulator --device tufty --headless --max-frames 5 app.py

# Save frames to disk
pimoroni-emulator --device presto --autosave frames/ app.py

# Enable API call tracing
pimoroni-emulator --device tufty --trace app.py

# Scale display window
pimoroni-emulator --device tufty --scale 3 app.py
```

### Keyboard controls

- **Q / Escape** - Quit
- **A, S, D, F, G** - Buttons A-E (device-dependent)
- **Up / Down** - UP/DOWN buttons (Tufty, Badger)
- **Mouse click** - Touch input (Presto)

#### QwSTPad gamepad (Presto, Blinky)

When an app creates a QwSTPad instance, a clickable gamepad widget appears below the display:

- **Arrow keys** - D-pad (U/D/L/R)
- **Z / X / C / V** - Face buttons (A/B/X/Y)
- **= / -** - Plus/Minus buttons

### Running on a real Raspberry Pi with `--hardware`

For Inky HATs on a real Raspberry Pi, `--hardware` routes the emulator's
framebuffer to the physical panel via the upstream `inky` library:

```bash
pip install 'pimoroni-emulator[hardware]'
pimoroni-emulator --device inky_impression_73 --hardware --headless main.py
```

`--headless` is recommended (and auto-enabled when no display server is
available); add `--trace` to see every call to the real HAT (entry, args,
return value, elapsed time).

#### Bookworm: the SPI overlay

On Raspberry Pi OS **Bookworm**, the default device tree reserves the
SPI0 CE0/CE1 GPIOs as hardware chip-selects. On 7.3" Impression HATs
that GPIO is also the BUSY pin `inky.show()` polls — so `show()` blocks
forever (or returns silently with no flicker) until you free the pins.

Add `dtoverlay=spi0-0cs` to `/boot/firmware/config.txt` and reboot:

```bash
sudo cp /boot/firmware/config.txt /boot/firmware/config.txt.bak
echo "dtoverlay=spi0-0cs" | sudo tee -a /boot/firmware/config.txt
sudo reboot
```

Symptom if missing: with `--trace`, you'll see `[Hardware] -> show()`
followed by no `<- show` line for minutes. The wiring on our side is
fine — userspace just can't read BUSY.

## Compatibility matrix

### Devices

| Family | Device | Display | Resolution | Library | Status |
|--------|--------|---------|------------|---------|--------|
| **Tufty** | Tufty 2350 | TFT IPS | 320x240 | PicoGraphics | Working |
| **Blinky** | Blinky 2350 | LED matrix | 39x26 | Badgeware | Working |
| **Presto** | Presto | TFT IPS touch | 480x480 | PicoGraphics | Working |
| **Badger** | Badger 2350 | E-ink mono | 264x176 | Badgeware | Working |
| **Inky Frame** | 7.3" | E-ink 6-color | 800x480 | PicoGraphics | Working |
| | 5.8" | E-ink 7-color | 600x448 | PicoGraphics | Working |
| | 4.0" | E-ink 7-color | 640x400 | PicoGraphics | Working |
| **Inky Impression** | 7.3" | E-ink 6-color | 800x480 | inky (RPi) | Working |
| | 5.7" | E-ink 7-color | 600x448 | inky (RPi) | Working |
| | 4.0" | E-ink 7-color | 640x400 | inky (RPi) | Working |
| | 13.3" | E-ink 6-color | 1600x1200 | inky (RPi) | Working |
| | 7.3" / 4.0" Spectra | E-ink 6-color | 800x480 / 600x400 | inky (RPi) | Working |
| **Inky pHAT / wHAT** | 2.13" / 4.2" | E-ink, black and white + red or yellow | 250x122 / 400x300 | inky (RPi) | Working |

### Mock modules

| Module | Coverage | Notes |
|--------|----------|-------|
| `picographics` | Good | Drawing primitives, text, fonts, framebuffer |
| `pimoroni` | Good | Button class, RGBLED |
| `machine` | Partial | Pin, PWM, I2C, SPI stubs |
| `presto` | Good | Presto class, touch |
| `badger2040` | Good | Badger2040 class |
| `badgeware` | Good | Badgeware v3 / PicoVector 3.1 (Tufty, Badger, Blinky 2350): shapes, strokes, brushes, fonts, text layout, sprites, all pixel filters and effect brushes (blur, bloom, dither, crt, glitch, ...). `memoryview(image)` / viper `ptr32` framebuffer access needs Python 3.12+. No anti-aliasing |
| `inky` | Good | Inky, InkyImpression, auto-detect |
| `inky_frame` | Good | InkyFrame class |
| `network` / `socket` | Good | WiFi connect, sockets pass through to host |
| `jpegdec` / `pngdec` | Good | Decode via Pillow, render to framebuffer |
| `picovector` | Good | Vectors, polygons, .af fonts, SVG loading |
| `qwstpad` | Good | Gamepad input via keyboard/mouse, LED indicators |
| `qrcode` | Good | Firmware API (`set_text`/`get_size`/`get_module`) on top of the PyPI `qrcode` package |
| `gpiod` / `gpiodevice` | Partial | libgpiod v2 subset for Inky Impression buttons (A/B/C/D = keys `a`-`d`, edge events) and LED; real ones are used under `--hardware` |
| `hitherdither` | Partial | Palette, Bayer / cluster-dot / error-diffusion dithering (Yliluoma approximated with Bayer) |
| `font_*` | Fallback | Real packages via the `examples` extra, otherwise a host font |
| `inky_helper` | Vendor | Loaded from `vendor/inky-frame/examples/inkylauncher/` on Inky Frame |
| Sensors | Stubs | BME280, LTR559, LSM6DS3 |

## Not yet working

### Upstream examples needing unsupported packages

- `vendor/inky/examples/7color/graph.py` needs `seaborn` (and matplotlib/pandas), which is too heavy to depend on or mock. `pip install seaborn` makes it run.
- `vendor/inky/examples/spectra6/system_stats.py` needs `psutil` with `psutil.sensors_temperatures()`, which only exists on Linux.
- Inky Frame network examples parse live web content and can break when the upstream site changes (e.g. `inky_frame_quote_of_the_day.py` currently fails parsing Wikiquote, on real hardware too).
- Hershey vector fonts (`set_font("sans")`, `"cursive"`, ...) are accepted but drawn with `bitmap8`.

### Hard

- **Memory constraints** - Basic heap tracking exists (`--memory-tracking`) via `tracemalloc` with CPython-to-MicroPython scaling, but it's approximate. True byte-accurate simulation would need a custom allocator.
- **I2C/SPI peripherals** - Stubs return zeros. Full simulation would require modeling each breakout board's register map. An alternative to simulating them is bridging to *real* hardware: [u2if](https://github.com/execuc/u2if) turns an RP2040 board into a USB adapter that mimics MicroPython's `machine` module (`Pin`, `I2C`, `SPI`, ...) from a desktop Python process, so a real breakout board plugged into a Pico could stand in for our `machine` mock. Not wired up yet — tracked as a future direction, not a current feature.

## Testing

```bash
pytest tests/ -v
```

The test harness supports headless execution, screenshot capture, button simulation, and touch input:

```python
from emulator.testing import DeviceTest

class TestMyApp(DeviceTest):
    device = "tufty"
    app = "apps/tufty/hello_badge.py"

    def test_display(self):
        self.run_frames(5)
        self.screenshot("output.png")

    def test_button(self):
        self.click_button("A")
        self.run_frames(3)
```

## Architecture

```
emulator/
  __main__.py          # CLI entry point
  main.py              # App runner, event loop
  devices/             # Device configs (resolution, buttons, features)
  display/             # Renderers (TFT, LED matrix, e-ink)
  hardware/            # Input simulation (buttons, touch, sensors)
  mocks/               # MicroPython module replacements (~38 modules)
  testing/             # Test harness and screenshot comparison
vendor/                # Upstream submodules (read-only reference)
apps/                  # Demo applications
```

The emulator injects mock modules into `sys.modules` before running your app. Three mock profiles exist:
- **PicoGraphics** - For Tufty, Presto, Badger, Inky Frame
- **Badgeware** - For Blinky 2350
- **inky** - For Inky Impression (Raspberry Pi)

## License

MIT. See [LICENSE](LICENSE).

Vendor submodules under `vendor/` are all MIT-licensed (Pimoroni Ltd).
