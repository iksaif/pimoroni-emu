# Changelog

All notable changes to `pimoroni-emulator` are listed here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project uses [Semantic Versioning](https://semver.org/) (pre-1.0: minor
versions may change behaviour).

## [0.8.1] - 2026-12-08

First release of `pimoroni-emulator-apps` on PyPI (its 0.8.0 upload was
refused). `pimoroni-emulator` is unchanged from 0.8.0.

## [0.8.0] - 2026-12-07

### Added
- **`pimoroni-emulator-apps`**: the demo apps from `apps/` are a second
  PyPI package, released with the same version (`pip install
  pimoroni-emulator-apps`, or `pimoroni-emulator[apps]`). The emulator
  stays small and does not include them.
- `pimoroni-emulator --list-apps`, and demo apps run by name:
  `pimoroni-emulator --device tufty tufty/hello_badge`. Works from the
  installed package or from a clone.
- Village de Noël, a French advent calendar app, for the Presto
  (`apps/presto/village_noel.py`) and the Tufty 2350
  (`apps/village_noel_tufty/`, clone only: it uses the ROM fonts).
- Presto: PicoGraphics layers, composited like the Presto display driver;
  accented Latin-1 text and the degree sign in bitmap fonts.
- Website: <https://iksaif.github.io/pimoroni-emu/>.

### Fixed
- The sensor panel starts collapsed in the title bar instead of covering
  the device screen; the frame counter no longer overlaps the window
  buttons; the QwSTPad widget's d-pad no longer overlaps the "-" key.

### Notes
- Demo apps that use badgeware ROM fonts (`stock_ticker`,
  `village_noel_tufty`, `wifi_health_tufty`) are not in the apps package:
  the fonts come from Pimoroni's firmware submodules, so run those from a
  clone.

## [0.7.0] - 2026-11-28

The badge release: the 2350-family badges (Tufty, Badger, Blinky) now track
**badgeware v3 / PicoVector 3.1**, and nearly every upstream app and demo
runs and renders like the device. Includes everything from the unpublished
0.6.0 tag below.

### Added
- **Badgeware v3 API** (Tufty 2350, Badger 2350, Blinky 2350), matching
  `vendor/picovector-micropython` v3.1.0:
  - `font.<name>` / `font.load()` / `dir(font)`, integer-scale pixel fonts,
    vector fonts;
  - word-wrapped `screen.text(s, rect, align=..., overflow=ELLIPSES)`,
    caret mode, `[pen:r,g,b]` / `[sprite:name]` markup and `add_glyph()`;
  - v3 shapes, strokes with align/join/cap flags, even-odd and non-zero
    fill rules;
  - `color` with `rgb`/`hsv`/`oklch`, palette (including Tufty's tinted
    black and white), `lighten`/`darken`/`mix`/`harmony`/...;
  - `brush.pattern`, linear/radial/conical `brush.gradient`, `brush.image`,
    `brush.fractal`, `brush.erase`;
  - `image.spritesheet()`, `window()` views, `clip`, global `alpha`,
    `tween`, `algorithm` (`clip_line`, `dda`, `raycast`), `text.scroll`,
    `State`;
  - Blinky supersampling (`SS_X2`/`SS_X4`, `display.SCALE`).
- **All PicoVector pixel effects** render, as brushes and as image filters:
  blur, bloom, edgeglow, wave, zoom, dither, palette dither, CRT, grid,
  vignette, noise, glitch, oil paint, chromatic aberration, pixelate,
  phosphor, night vision, duotone, threshold, saturation, contrast, and the
  gameboy/CGA/C64/synthwave presets.
- **Raw framebuffer access**: on Python 3.12+ `memoryview(image)` shares the
  image's RGBA pixels (PicoVector byte order), and `@micropython.viper`
  functions treat `ptr8`/`ptr16`/`ptr32` arguments as element views.
- **MicroPython import semantics** on badge devices: `__import__` of slash
  paths and string package `__path__`, so the upstream `demos` launcher runs.
- `powman` mock with the full upstream API and wake constants.
- Mocks for packages used by upstream examples: Pimoroni's firmware
  `qrcode` API, `gpiod` / `gpiodevice` wired to the emulator's buttons,
  `hitherdither`, stand-ins for the `font-*` packages, and `inky_helper`
  loaded from the vendored Inky Frame launcher.
- Presto `rotate` support, `psram.mkramfs()`, `BreakoutSCD41` class API,
  `pimoroni_i2c`, `pcf85063a`, `urequest`, `u*` module aliases, and missing
  PicoGraphics display constants and methods.
- Inky: Spectra 6 refresh speed, partial refresh and border; new
  `InkySSD2683` driver; `.resolution` and `.eeprom`; Inky Impression
  buttons A–D.
- `--` separates emulator options from app arguments; the app sees its own
  `sys.argv`.
- `vendor/picovector-micropython` submodule (pinned to the firmware's
  PicoVector version) as the badgeware API reference.
- `examples` extra with the real font packages used by Inky examples.
- `CHANGELOG.md`.

### Changed
- Vendor submodules updated: tufty2350 / badger2350 / blinky2350 v3.1.1,
  presto v2.0.0, inky 2.7.0, latest pimoroni-pico and inky-frame.
- Badgeware images are numpy RGBA arrays and all brushes/filters are
  vectorised; **numpy is now a required dependency**, as is `qrcode`.
- `run()` clears every frame with upstream's boot defaults (black on Tufty
  and Blinky, white on Badger).
- Pie, arc and star shapes start at 12 o'clock like the device (they were
  rotated by 90°); `mat3.rotate()` takes degrees.
- Minimum dependency versions raised (pygame 2.6.1, Pillow 12.3,
  requests 2.34, watchdog 6.0, pytest 9.0) and GitHub Actions updated to
  checkout/setup-python v7, upload-artifact v7, download-artifact v8.
- `set_font()` validates names like upstream; the Hershey fonts are
  accepted (drawn with bitmap8).
- The emulator no longer writes `__pycache__` into `vendor/`.
- Python 3.12 is the recommended interpreter (3.10+ still supported).

### Fixed
- `dir(font)` was always empty: `/rom/fonts` itself wasn't mapped to the
  vendor romfs.
- `shape.regular_polygon(c, r, sides)` argument order.
- Lint failure that had kept CI red since July.

### Kept for compatibility
- v2-era badgeware names still work: `rom_font`, `pixel_font.load()`,
  `SpriteSheet`, `AnimatedSprite`, `scroll_text`, `load_font`, `mode`.

## [0.6.0] - 2026-05-19 (tagged, not published to PyPI)

### Added
- Badgeware emulation for the 2350-family badges (Tufty 2350, Badger 2350,
  Blinky 2350): `screen`, `display`, `badge`, `shape`, `color`, `vec2`,
  `mat3`, `rom_font`, `SpriteSheet`; Tufty LORES framebuffers are scaled 2×
  to the panel.
- VFS mapping of `/system/apps`, `/system/assets` and `/rom/fonts` onto the
  active device's vendor tree, with the local `apps/` tree layered on top.
- `scripts/smoke.sh` to run every upstream badge app headless.
- `apps/wifi_health_tufty/`, a badgeware-native WiFi health monitor;
  `apps/wifi_health/` is now Presto-only.

### Changed
- Blinky 2350 uses the post-v2.0.1 `badge` API, with the legacy `io` shim
  kept for the in-tree examples.

### Since the 0.6.0 tag (shipped in 0.7.0)
- Badger 2350 fixes: real 264×176 panel, button layout, no e-ink LORES
  upscale, `badge.update()` clears `first_update`, press edges no longer
  lost ([#2](https://github.com/iksaif/pimoroni-emu/pull/2), thanks
  @InsiderPhD).
- Real `.ppf` pixel fonts and `brush.pattern` for badgeware (#2).
- Presto API matches the hardware SDK: removed LED helpers that don't exist
  on the device, honoured `full_res` so touch coordinates line up
  ([#1](https://github.com/iksaif/pimoroni-emu/pull/1), thanks @tcjr).
- Bitmap-font fallback for window chrome on Python 3.14; screenshot and
  sleep buttons in the emulator window.
- A user's own `apps/` and `assets/` take precedence over same-named
  vendor apps.
- Fixed a headless hang in `wait_for_button_or_alarm`.
- New stock ticker app for Tufty 2350 and `.af` vector-font support.

## [0.5.1] - 2026-05-15

### Fixed
- `--hardware`: the real Inky driver is resolved before mocks shadow
  `sys.modules`, so the panel actually refreshes.
- Pen-index buffers are converted to RGB before being pushed to hardware.

### Added
- `--hardware-test` to push one test frame and check the panel refreshed.
- `HardwareTracer`: with `--trace`, logs every call to the real Inky device.
- Full tracebacks instead of swallowed errors in hardware and mock code.
- README section on running on a Raspberry Pi with `--hardware`, including
  the Bookworm `dtoverlay=spi0-0cs` requirement.

## [0.5.0] - 2026-05-14

### Added
- WiFi Health Monitor app (Presto, also Tufty 2350), On This Day and
  Birthday Countdown apps.
- Display compatibility layer for Tufty 2350 badgeware apps.
- Network-profile flag with drifting, host-aware RSSI.

### Changed
- E-ink: better colours, skipped boot refreshes, dedicated WiFi LED.
- Dependencies bumped to current stable versions.

### Fixed
- E-ink window not rendering.
- MicroPython compatibility: guarded `os.environ`, boot crash, `ticks_ms`
  timing.

## [0.4.0] - 2026-03-08

### Added
- `--hardware` output to real Inky e-ink HATs on a Raspberry Pi
  (`pip install pimoroni-emulator[hardware]`), with auto-headless detection.
- 7-colour vs 6-colour Spectra Inky panels; Inky pHAT, wHAT, Impression
  7.3" and 4.0" Spectra devices; `InkySpectra6` mock.
- `--no-wifi`, `--no-eink-animation`, and a table view for
  `--list-devices`.

### Fixed
- E-ink display thread safety; SD card mapping and MicroPython path
  translation; `os.mount`/`umount`/`sync`; `uasyncio.sleep_ms`.

## [0.3.0] - 2026-03-07

### Added
- QwSTPad keyboard/mouse input for Blinky, with a gamepad widget and a
  snake demo.
- Battery emulation (VSYS ADC, VBUS detect) with a voltage slider.
- Inky Frame reboot loop for `inky_helper` apps, sleep countdown, expanded
  7-colour palette, accented characters in bitmap fonts.
- CI: ruff, build check, smoke tests for all five device families;
  headless idle timeout.

### Fixed
- Presto touch demo uses the real `touch_poll()` / `touch_a` API.

## [0.2.0] - 2026-02-11

### Added
- `Polygon.from_svg()` for PicoVector (via `svgelements`).
- `.af` (Alright Fonts) vector-font rendering with alignment and spacing.
- E-ink refresh animation; e-ink window stays open after the app exits;
  clickable button indicators.

### Changed
- Sockets always pass through to the host (removed `--real-network`).

### Fixed
- `apps/inky_impression/` auto-detection; Pin IRQ wiring for TFT/LED
  devices.

## [0.1.0] - 2026-02-07

- First release: desktop emulator for Pimoroni devices (Tufty, Presto,
  Badger, Blinky, Inky) using mock MicroPython modules.

[0.8.1]: https://github.com/iksaif/pimoroni-emu/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.5.1...v0.7.0
[0.6.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/iksaif/pimoroni-emu/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/iksaif/pimoroni-emu/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/iksaif/pimoroni-emu/releases/tag/v0.1.0
