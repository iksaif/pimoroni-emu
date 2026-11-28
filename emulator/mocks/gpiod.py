"""Mock implementation of the libgpiod v2 Python bindings (``gpiod``).

The real ``gpiod`` package talks to ``/dev/gpiochip*`` character devices and
only exists on Linux. The Inky examples use it (usually via ``gpiodevice``)
to read the HAT's A/B/C/D buttons and to drive the activity LED.

This mock emulates a single Raspberry Pi 5 style GPIO chip where the line
offset equals the BCM GPIO number. Input lines read the emulated button
state: when a button configured on the active device (``device.buttons``)
is pressed in the UI, its line goes low and an edge event is queued on every
``LineRequest`` that watches that line with edge detection.

Only the subset of the API used by the upstream examples (and by
``gpiodevice``) is implemented: ``Chip``, ``request_lines``,
``LineSettings``, ``LineRequest`` (get/set values, edge events),
``EdgeEvent``, ``ChipInfo``, ``LineInfo`` and the ``gpiod.line`` enums.
"""

from __future__ import annotations

import collections
import enum
import re
import sys
import threading
import time as _time
import types
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Iterable, Optional

from emulator import get_state
from emulator.mocks.base import trace_log

__version__ = "2.6.0"
api_version = "2.6.0"

CHIP_PATH = "/dev/gpiochip0"
CHIP_NAME = "gpiochip0"
CHIP_LABEL = "pinctrl-rp1"
NUM_LINES = 54


# ---------------------------------------------------------------------------
# gpiod.line enums
# ---------------------------------------------------------------------------

class Value(enum.Enum):
    """Logical line state."""

    INACTIVE = 0
    ACTIVE = 1

    def __bool__(self) -> bool:
        return self is Value.ACTIVE


class Direction(enum.Enum):
    AS_IS = 1
    INPUT = 2
    OUTPUT = 3


class Bias(enum.Enum):
    AS_IS = 1
    UNKNOWN = 2
    DISABLED = 3
    PULL_UP = 4
    PULL_DOWN = 5


class Drive(enum.Enum):
    PUSH_PULL = 1
    OPEN_DRAIN = 2
    OPEN_SOURCE = 3


class Edge(enum.Enum):
    NONE = 1
    RISING = 2
    FALLING = 3
    BOTH = 4


class Clock(enum.Enum):
    MONOTONIC = 1
    REALTIME = 2
    HTE = 3


line = types.ModuleType("gpiod.line")
line.__doc__ = "Line setting enums (mock of gpiod.line)."
for _enum in (Value, Direction, Bias, Drive, Edge, Clock):
    setattr(line, _enum.__name__, _enum)
line.__all__ = ["Bias", "Clock", "Direction", "Drive", "Edge", "Value"]


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ChipClosedError(Exception):
    def __init__(self):
        super().__init__("I/O operation on closed chip")


class RequestReleasedError(Exception):
    def __init__(self):
        super().__init__("GPIO lines have been released")


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(repr=False)
class LineSettings:
    """Settings applied to requested lines."""

    direction: Direction = Direction.AS_IS
    edge_detection: Edge = Edge.NONE
    bias: Bias = Bias.AS_IS
    drive: Drive = Drive.PUSH_PULL
    active_low: bool = False
    debounce_period: timedelta = field(default_factory=timedelta)
    event_clock: Clock = Clock.MONOTONIC
    output_value: Value = Value.INACTIVE

    def __repr__(self) -> str:
        return (
            f"gpiod.LineSettings(direction={self.direction}, edge_detection={self.edge_detection}, "
            f"bias={self.bias}, drive={self.drive}, active_low={self.active_low}, "
            f"debounce_period={self.debounce_period!r}, event_clock={self.event_clock}, "
            f"output_value={self.output_value})"
        )


@dataclass(frozen=True)
class ChipInfo:
    name: str
    label: str
    num_lines: int


@dataclass(frozen=True)
class LineInfo:
    offset: int
    name: str
    used: bool
    consumer: str
    direction: Direction
    active_low: bool
    bias: Bias
    drive: Drive
    edge_detection: Edge
    event_clock: Clock
    debounced: bool
    debounce_period: timedelta


@dataclass(frozen=True)
class EdgeEvent:
    """An edge event read from a ``LineRequest``."""

    class Type(enum.Enum):
        RISING_EDGE = 1
        FALLING_EDGE = 2

    event_type: Type
    timestamp_ns: int
    line_offset: int
    global_seqno: int
    line_seqno: int


# ---------------------------------------------------------------------------
# Emulated GPIO bus
# ---------------------------------------------------------------------------

_lock = threading.RLock()
_requests: list = []          # active LineRequest objects
_output_levels: dict = {}     # offset -> physical level driven by an output
_global_seqno = 0


def _button_pressed(offset: int) -> bool:
    """True if an emulated device button wired to this GPIO is held down."""
    btn = get_state().get("buttons", {}).get(offset)
    return bool(btn and getattr(btn, "_pressed", False))


def _input_level(offset: int, settings: Optional[LineSettings]) -> int:
    """Physical level (0/1) seen on an input line.

    Buttons are wired active-low (they short the line to ground), so a held
    button reads 0. Otherwise the level follows the line's bias.
    """
    if _button_pressed(offset):
        return 0
    if offset in _output_levels:
        return _output_levels[offset]
    if settings is not None and settings.bias == Bias.PULL_DOWN:
        return 0
    if settings is not None and settings.bias == Bias.PULL_UP:
        return 1
    # Floating / as-is: assume pulled up, like the Pi's default for buttons
    return 1


def _on_gpio_change(pin: int, level: int) -> None:
    """Listener called by the emulator when a button changes physical level."""
    with _lock:
        requests = list(_requests)
    for req in requests:
        req._handle_level_change(pin, level)


def _ensure_listener() -> None:
    listeners = get_state().setdefault("gpio_listeners", [])
    if _on_gpio_change not in listeners:
        listeners.append(_on_gpio_change)


def _next_global_seqno() -> int:
    global _global_seqno
    with _lock:
        _global_seqno += 1
        return _global_seqno


# ---------------------------------------------------------------------------
# Header pin names -> BCM numbers (for line_offset_from_id("PIN29"))
# ---------------------------------------------------------------------------

_HEADER_TO_BCM = {
    3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23,
    18: 24, 19: 10, 21: 9, 22: 25, 23: 11, 24: 8, 26: 7, 27: 0, 28: 1, 29: 5,
    31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21,
}


def _resolve_offset(line_id) -> int:
    if isinstance(line_id, bool):
        raise TypeError("line id must be an int or str")
    if isinstance(line_id, int):
        if not 0 <= line_id < NUM_LINES:
            raise ValueError(f"line offset {line_id} out of range")
        return line_id
    if isinstance(line_id, str):
        m = re.fullmatch(r"(?:GPIO|BCM)?(\d+)", line_id.strip(), re.IGNORECASE)
        if m:
            return _resolve_offset(int(m.group(1)))
        m = re.fullmatch(r"PIN(\d+)", line_id.strip(), re.IGNORECASE)
        if m and int(m.group(1)) in _HEADER_TO_BCM:
            return _HEADER_TO_BCM[int(m.group(1))]
        raise OSError(f"line '{line_id}' not found")
    raise TypeError("line id must be an int or str")


def _as_seconds(timeout) -> Optional[float]:
    if timeout is None:
        return None
    if isinstance(timeout, timedelta):
        return max(0.0, timeout.total_seconds())
    return max(0.0, float(timeout))


# ---------------------------------------------------------------------------
# LineRequest
# ---------------------------------------------------------------------------

class LineRequest:
    """A set of requested lines (returned by ``Chip.request_lines``)."""

    def __init__(self, chip_name: str, consumer: str, settings: dict,
                 lines: list, event_buffer_size: Optional[int] = None):
        self._chip_name = chip_name
        self._consumer = consumer
        self._settings: dict = settings          # offset -> LineSettings
        self._lines = lines                      # ids as passed by the caller
        self._offsets = list(settings.keys())
        self._values: dict = {}                  # offset -> Value (outputs)
        self._levels: dict = {}                  # offset -> last physical level (inputs)
        self._events: collections.deque = collections.deque(maxlen=event_buffer_size or 1024)
        self._line_seqno: dict = collections.defaultdict(int)
        self._cond = threading.Condition()
        self._released = False

        for offset, s in settings.items():
            if s.direction == Direction.OUTPUT:
                self._values[offset] = s.output_value
                _output_levels[offset] = self._physical(offset, s.output_value)
            else:
                self._levels[offset] = _input_level(offset, s)

    # -- helpers ----------------------------------------------------------

    def _check(self):
        if self._released:
            raise RequestReleasedError()

    def _offset(self, line_id) -> int:
        offset = _resolve_offset(line_id)
        if offset not in self._settings:
            raise ValueError(f"line {line_id!r} was not requested")
        return offset

    def _physical(self, offset: int, value: Value) -> int:
        active_low = self._settings[offset].active_low
        return int(bool(value)) ^ int(active_low)

    def _logical(self, offset: int, level: int) -> Value:
        active_low = self._settings[offset].active_low
        return Value.ACTIVE if (level ^ int(active_low)) else Value.INACTIVE

    def _handle_level_change(self, pin: int, level: int) -> None:
        with self._cond:
            if self._released or pin not in self._settings:
                return
            s = self._settings[pin]
            if s.direction == Direction.OUTPUT:
                return
            prev = self._levels.get(pin, 1)
            self._levels[pin] = level
            if prev == level:
                return
            rising = level == 1
            edge = s.edge_detection
            want = (
                edge == Edge.BOTH
                or (edge == Edge.RISING and rising)
                or (edge == Edge.FALLING and not rising)
            )
            if not want:
                return
            # Edge type is reported in logical terms (inverted when active-low)
            logical_rising = rising != s.active_low
            self._line_seqno[pin] += 1
            event = EdgeEvent(
                event_type=EdgeEvent.Type.RISING_EDGE if logical_rising else EdgeEvent.Type.FALLING_EDGE,
                timestamp_ns=_time.monotonic_ns(),
                line_offset=pin,
                global_seqno=_next_global_seqno(),
                line_seqno=self._line_seqno[pin],
            )
            self._events.append(event)
            trace_log("gpiod", f"edge event {event.event_type.name} on line {pin}")
            self._cond.notify_all()

    # -- public API -------------------------------------------------------

    def release(self) -> None:
        with _lock:
            if self in _requests:
                _requests.remove(self)
            for offset, s in self._settings.items():
                if s.direction == Direction.OUTPUT:
                    _output_levels.pop(offset, None)
        with self._cond:
            self._released = True
            self._cond.notify_all()

    def __enter__(self):
        self._check()
        return self

    def __exit__(self, *exc):
        self.release()
        return False

    def __del__(self):
        try:
            if not self._released:
                self.release()
        except Exception:
            pass

    def get_value(self, line) -> Value:
        self._check()
        offset = self._offset(line)
        s = self._settings[offset]
        if s.direction == Direction.OUTPUT:
            return self._values[offset]
        return self._logical(offset, _input_level(offset, s))

    def get_values(self, lines: Optional[Iterable] = None) -> list:
        self._check()
        lines = self._lines if lines is None else lines
        return [self.get_value(x) for x in lines]

    def set_value(self, line, value: Value) -> None:
        self._check()
        offset = self._offset(line)
        value = Value.ACTIVE if bool(value) else Value.INACTIVE
        self._values[offset] = value
        _output_levels[offset] = self._physical(offset, value)
        trace_log("gpiod", f"set line {offset} -> {value.name}")

    def set_values(self, values: dict) -> None:
        for k, v in values.items():
            self.set_value(k, v)

    def reconfigure_lines(self, config: dict) -> None:
        self._check()
        for offsets, settings in _expand_config(config).items():
            offset = self._offset(offsets)
            self._settings[offset] = settings or LineSettings()

    def wait_edge_events(self, timeout=None) -> bool:
        """Wait for edge events. ``timeout`` is seconds or a timedelta; None blocks."""
        self._check()
        seconds = _as_seconds(timeout)
        deadline = None if seconds is None else _time.monotonic() + seconds
        state = get_state()
        with self._cond:
            while not self._events:
                if self._released:
                    raise RequestReleasedError()
                if not state.get("running", True):
                    # Emulator shutting down: unblock the app thread.
                    raise SystemExit(0)
                if deadline is None:
                    self._cond.wait(0.1)
                else:
                    remaining = deadline - _time.monotonic()
                    if remaining <= 0:
                        return False
                    self._cond.wait(min(remaining, 0.1))
            return True

    def read_edge_events(self, max_events: Optional[int] = None) -> list:
        """Read pending edge events, blocking until at least one is available."""
        self.wait_edge_events(None)
        with self._cond:
            out = []
            while self._events and (max_events is None or len(out) < max_events):
                out.append(self._events.popleft())
            return out

    def fileno(self) -> int:
        raise OSError("emulated gpiod LineRequest has no file descriptor")

    @property
    def fd(self) -> int:
        return self.fileno()

    @property
    def chip_name(self) -> str:
        return self._chip_name

    @property
    def num_lines(self) -> int:
        return len(self._offsets)

    @property
    def offsets(self) -> list:
        return list(self._offsets)

    @property
    def lines(self) -> list:
        return list(self._lines)

    def __repr__(self) -> str:
        if self._released:
            return "<LineRequest RELEASED>"
        return f"<LineRequest chip=\"{self._chip_name}\" num_lines={self.num_lines} offsets={self._offsets}>"


def _expand_config(config: dict) -> dict:
    """Flatten ``{(a, b): settings, c: settings}`` into ``{a: s, b: s, c: s}``."""
    out = {}
    for key, settings in config.items():
        if isinstance(key, (int, str)):
            out[key] = settings
        else:
            for k in key:
                out[k] = settings
    return out


# ---------------------------------------------------------------------------
# Chip
# ---------------------------------------------------------------------------

class Chip:
    """An emulated GPIO chip (offset == BCM GPIO number)."""

    def __init__(self, path: str = CHIP_PATH):
        self._path = path
        self._closed = False
        _ensure_listener()
        trace_log("gpiod", f"Chip({path!r}) opened")

    def _check(self):
        if self._closed:
            raise ChipClosedError()

    def __enter__(self):
        self._check()
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __bool__(self) -> bool:
        return not self._closed

    def close(self) -> None:
        self._closed = True

    def get_info(self) -> ChipInfo:
        self._check()
        return ChipInfo(name=CHIP_NAME, label=CHIP_LABEL, num_lines=NUM_LINES)

    def line_offset_from_id(self, id) -> int:
        self._check()
        return _resolve_offset(id)

    def get_line_info(self, line) -> LineInfo:
        self._check()
        offset = _resolve_offset(line)
        with _lock:
            owner = next((r for r in _requests if offset in r._settings), None)
        s = owner._settings[offset] if owner else LineSettings(direction=Direction.INPUT)
        return LineInfo(
            offset=offset,
            name=f"GPIO{offset}",
            used=owner is not None,
            consumer=owner._consumer if owner else "",
            direction=s.direction if s.direction != Direction.AS_IS else Direction.INPUT,
            active_low=s.active_low,
            bias=s.bias,
            drive=s.drive,
            edge_detection=s.edge_detection,
            event_clock=s.event_clock,
            debounced=s.debounce_period > timedelta(0),
            debounce_period=s.debounce_period,
        )

    def watch_line_info(self, line) -> LineInfo:
        return self.get_line_info(line)

    def unwatch_line_info(self, line) -> None:
        self._check()

    def wait_info_event(self, timeout=None) -> bool:
        self._check()
        seconds = _as_seconds(timeout)
        if seconds:
            _time.sleep(min(seconds, 0.1))
        return False

    def read_info_event(self):
        raise OSError("no line info events in the emulator")

    def request_lines(self, config: dict, consumer: Optional[str] = None,
                      event_buffer_size: Optional[int] = None,
                      output_values: Optional[dict] = None) -> LineRequest:
        self._check()
        flat = _expand_config(config)
        settings: dict = {}
        for line_id, s in flat.items():
            offset = _resolve_offset(line_id)
            s = LineSettings(**vars(s)) if s is not None else LineSettings()
            settings[offset] = s
        for line_id, value in (output_values or {}).items():
            offset = _resolve_offset(line_id)
            if offset in settings:
                settings[offset].output_value = value
        with _lock:
            for offset in settings:
                for r in _requests:
                    if offset in r._settings:
                        raise OSError(16, f"line {offset} busy (claimed by {r._consumer})")
            req = LineRequest(CHIP_NAME, consumer or "?", settings, list(flat.keys()), event_buffer_size)
            _requests.append(req)
        trace_log("gpiod", f"request_lines consumer={consumer!r} offsets={list(settings)}")
        return req

    def fileno(self) -> int:
        raise OSError("emulated gpiod Chip has no file descriptor")

    @property
    def path(self) -> str:
        return self._path

    @property
    def fd(self) -> int:
        return self.fileno()

    def __repr__(self) -> str:
        if self._closed:
            return "<Chip CLOSED>"
        return f"<Chip path=\"{self._path}\" fd=-1 info={self.get_info()}>"


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def is_gpiochip_device(path: str) -> bool:
    return str(path).startswith("/dev/gpiochip")


def request_lines(path: str, config: dict, consumer: Optional[str] = None,
                  event_buffer_size: Optional[int] = None,
                  output_values: Optional[dict] = None) -> LineRequest:
    return Chip(path).request_lines(config, consumer=consumer,
                                    event_buffer_size=event_buffer_size,
                                    output_values=output_values)


def _reset() -> None:
    """Release all requests (used by tests)."""
    with _lock:
        reqs = list(_requests)
    for r in reqs:
        r.release()
    _output_levels.clear()


def register(modules: Optional[dict] = None) -> None:
    """Register ``gpiod`` and ``gpiod.line`` in ``sys.modules``."""
    modules = sys.modules if modules is None else modules
    this = sys.modules[__name__]
    modules["gpiod"] = this
    modules["gpiod.line"] = line
    _ensure_listener()


__all__ = [
    "Chip", "ChipInfo", "EdgeEvent", "LineInfo", "LineRequest", "LineSettings",
    "ChipClosedError", "RequestReleasedError", "is_gpiochip_device",
    "request_lines", "line", "api_version",
]
