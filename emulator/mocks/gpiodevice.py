"""Mock implementation of Pimoroni's ``gpiodevice`` helper library.

``gpiodevice`` finds the right ``/dev/gpiochip*`` for the current board and
wraps common ``gpiod`` patterns. Here it always returns the emulated chip
from :mod:`emulator.mocks.gpiod` and reports a Raspberry Pi 5 platform.
"""

from __future__ import annotations

import sys
import threading
import time as _time
import types
from datetime import timedelta
from pathlib import Path

from emulator.mocks import gpiod
from emulator.mocks.base import trace_log

__version__ = "0.1.0"

# Deprecated upstream, kept for compatibility (inky sets it to True)
friendly_errors: bool = False

PLATFORM_NAME = "Raspberry Pi 5 Model B Rev 1.0 (emulated)"


# ---------------------------------------------------------------------------
# Submodules: gpiodevice.platform / gpiodevice.errors
# ---------------------------------------------------------------------------

platform = types.ModuleType("gpiodevice.platform")
platform.get_name = lambda: PLATFORM_NAME
platform.get_gpiochip_labels = lambda: (gpiod.CHIP_LABEL,)

errors = types.ModuleType("gpiodevice.errors")


class ErrorDigest(RuntimeError):
    pass


class GPIOBaseError:
    icon = " "

    def __init__(self, message: str, icon: str | None = None):
        self.message = message
        if icon is not None:
            self.icon = icon

    def __str__(self):
        return f"{self.icon} {self.message}"

    __repr__ = __str__


class GPIONotFound(GPIOBaseError):
    icon = "⚠️ "


class GPIOError(GPIOBaseError):
    icon = "❌"


class GPIOFound(GPIOBaseError):
    icon = "✅"


for _cls in (ErrorDigest, GPIOBaseError, GPIONotFound, GPIOError, GPIOFound):
    setattr(errors, _cls.__name__, _cls)


# ---------------------------------------------------------------------------
# Chip discovery
# ---------------------------------------------------------------------------

def _pins_list(pins):
    if pins is None:
        return []
    if isinstance(pins, dict):
        return list(pins.values())
    if isinstance(pins, (int, str)):
        if isinstance(pins, str) and "," in pins:
            return [p.strip() for p in pins.split(",")]
        return [pins]
    return list(pins)


def check_pins_available(chip, pins, fatal: bool = True) -> bool:
    """Return True if none of ``pins`` ({label: pin}) are already claimed."""
    if pins is None:
        return True
    used = []
    for label, pin in (pins.items() if isinstance(pins, dict) else enumerate(_pins_list(pins))):
        try:
            info = chip.get_line_info(pin)
        except OSError:
            used.append(f"{label}: (line {pin}) not found!")
            continue
        if info.used:
            used.append(f"{label}: (line {info.offset}) currently claimed by {info.consumer}")
    if used:
        for msg in used:
            print(GPIOError(msg))
        if fatal:
            raise ErrorDigest("some pins we need are in use!")
    return not used


def find_chip_by_label(labels, pins=None, fatal: bool = True):
    chip = gpiod.Chip(gpiod.CHIP_PATH)
    trace_log("gpiodevice", f"find_chip_by_label({labels!r}) -> {gpiod.CHIP_PATH}")
    if check_pins_available(chip, pins, fatal=fatal):
        return chip
    return None


def find_chip_by_pins(pins, ignore_claimed: bool = False, fatal: bool = True):
    chip = gpiod.Chip(gpiod.CHIP_PATH)
    for pin in _pins_list(pins):
        try:
            offset = chip.line_offset_from_id(pin)
        except (OSError, ValueError):
            if fatal:
                raise ErrorDigest("suitable gpiochip not found!") from None
            return None
        if not ignore_claimed and chip.get_line_info(offset).used:
            if fatal:
                raise ErrorDigest("suitable gpiochip not found!")
            return None
    return chip


def find_chip_by_platform():
    return find_chip_by_label(platform.get_gpiochip_labels())


def get_pin(pin, label, settings):
    if isinstance(pin, tuple):
        return pin
    if isinstance(pin, int):
        chip = find_chip_by_platform()
        offset = pin
    else:
        chip = find_chip_by_pins(pin)
        offset = chip.line_offset_from_id(pin)
    consumer = Path(sys.argv[0]).stem if sys.argv and sys.argv[0] else "emulator"
    request = chip.request_lines(consumer=f"{consumer}-{label}", config={offset: settings})
    return request, offset


def get_pins_for_platform(platforms):
    name = platform.get_name()
    result = []
    for check_platform, pins in platforms.items():
        if name.startswith(check_platform):
            for user_label, (pin, settings) in pins.items():
                result.append(get_pin(pin, user_label, settings))
    return result


# ---------------------------------------------------------------------------
# Edge helpers
# ---------------------------------------------------------------------------

def _as_timedelta(value):
    if value is None or isinstance(value, timedelta):
        return value
    return timedelta(seconds=value)


def wait_for_edge(request, line=None, timeout=None, raise_on_timeout=False):
    """Block until an edge event arrives on ``request`` and return it (or None)."""
    td = _as_timedelta(timeout)
    end = None if td is None else _time.monotonic() + td.total_seconds()
    while True:
        remaining = None if end is None else max(0.0, end - _time.monotonic())
        if not request.wait_edge_events(remaining):
            break
        for event in request.read_edge_events():
            if line is None or event.line_offset == line:
                return event
        if end is not None and _time.monotonic() >= end:
            break
    if raise_on_timeout:
        raise TimeoutError("Timed out waiting for edge event")
    return None


class Watch:
    """Dispatch edge events from a LineRequest to callbacks on a background thread."""

    def __init__(self, request, handlers, poll_interval=0.1, manage_request=False):
        self._request = request
        if callable(handlers):
            self._default, self._handlers = handlers, {}
        else:
            self._default, self._handlers = None, dict(handlers)
        self._poll_interval = poll_interval
        self._manage_request = manage_request
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gpiodevice-watch", daemon=True)
        self._thread.start()
        return self

    def _run(self):
        while not self._stop.is_set():
            try:
                if not self._request.wait_edge_events(self._poll_interval):
                    continue
                events = self._request.read_edge_events()
            except (SystemExit, gpiod.RequestReleasedError):
                return
            for event in events:
                handler = self._default or self._handlers.get(event.line_offset)
                if handler is not None:
                    handler(event)

    def stop(self, timeout=1.0):
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        return self

    def close(self):
        self.stop()
        if self._manage_request:
            try:
                self._request.release()
            except Exception:
                pass

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()
        return False


def watch_pin(pin, edge=gpiod.Edge.FALLING, bias=gpiod.Bias.AS_IS, debounce=None, callback=None, consumer="watch"):
    settings = gpiod.LineSettings(
        edge_detection=edge,
        bias=bias,
        debounce_period=_as_timedelta(debounce) or timedelta(0),
    )
    request, offset = get_pin(pin, consumer, settings)
    return Watch(request, {offset: callback}, manage_request=True).start()


def register(modules: dict | None = None) -> None:
    """Register ``gpiodevice`` and its submodules in ``sys.modules``."""
    modules = sys.modules if modules is None else modules
    modules["gpiodevice"] = sys.modules[__name__]
    modules["gpiodevice.platform"] = platform
    modules["gpiodevice.errors"] = errors
