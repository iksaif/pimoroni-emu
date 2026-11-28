"""Mocks for third-party packages used by Raspberry Pi (Inky) examples.

Registered by ``install_inky_mocks()``:

- ``gpiod`` / ``gpiodevice``: emulated GPIO wired to the device buttons.
  Skipped under ``--hardware`` when the real ``gpiod`` is importable, so
  examples drive the real HAT buttons/LED on a Pi.
- ``hitherdither``: only if the real (git-only) package isn't installed.
- Pimoroni ``font_*`` packages: host-font fallbacks for any not installed
  (``pip install pimoroni-emulator[examples]`` gets the real ones).
"""

from __future__ import annotations

import importlib.util
import sys

from emulator import get_state


def _importable(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def install_rpi_extras() -> None:
    from emulator.mocks import font_packages

    if get_state().get("hardware") and _importable("gpiod"):
        pass  # --hardware on a Pi: let examples use the real GPIO
    else:
        from emulator.mocks import gpiod, gpiodevice
        gpiod.register()
        gpiodevice.register()

    if not _importable("hitherdither"):
        from emulator.mocks import hitherdither
        hitherdither.register()

    font_packages.install_font_fallbacks()
