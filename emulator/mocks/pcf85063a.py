"""Mock of the ``pcf85063a`` RTC module used by Inky Frame.

Time comes from the (emulated) system clock (plus any offset set via ``datetime()``);
alarms and timers are tracked but never fire.
"""

import datetime as _dt
import time as _time  # may be the emulator's MicroPython time mock
from typing import Optional, Tuple

from emulator.mocks.base import trace_log

MONDAY = 0
TUESDAY = 1
WEDNESDAY = 2
THURSDAY = 3
FRIDAY = 4
SATURDAY = 5
SUNDAY = 6


class PCF85063A:
    """Mock PCF85063A real-time clock."""

    CLOCK_OUT_32768HZ = 0
    CLOCK_OUT_16384HZ = 1
    CLOCK_OUT_8192HZ = 2
    CLOCK_OUT_4096HZ = 3
    CLOCK_OUT_2048HZ = 4
    CLOCK_OUT_1024HZ = 5
    CLOCK_OUT_1HZ = 6
    CLOCK_OUT_OFF = 7

    TIMER_TICK_4096HZ = 0b00
    TIMER_TICK_64HZ = 0b01
    TIMER_TICK_1HZ = 0b10
    TIMER_TICK_1_OVER_60HZ = 0b11

    def __init__(self, i2c=None, interrupt: Optional[int] = None):
        self._i2c = i2c
        self._offset = 0.0
        self._alarm = None
        self._alarm_int = False
        self._timer = None
        self._timer_int = False
        self._byte = 0
        trace_log("PCF85063A", "Initialized")

    def reset(self):
        self._offset = 0.0
        self.unset_alarm()
        self.unset_timer()

    def datetime(self, dt=None) -> Optional[Tuple[int, ...]]:
        """Get (year, month, day, hour, minute, second, weekday) or set from a tuple."""
        if dt is None:
            t = _dt.datetime.fromtimestamp(_time.time() + self._offset)
            return (t.year, t.month, t.day, t.hour, t.minute, t.second, t.weekday())
        year, month, day, hour, minute, second = (list(dt) + [0] * 6)[:6]
        target = _dt.datetime(year, month, day, hour, minute, second).timestamp()
        self._offset = target - _time.time()
        return None

    # Alarms
    def set_alarm(self, second=-1, minute=-1, hour=-1, day=-1):
        self._alarm = (second, minute, hour, day)

    def set_weekday_alarm(self, second=-1, minute=-1, hour=-1, day=-1):
        self._alarm = (second, minute, hour, day)

    def enable_alarm_interrupt(self, enable: bool):
        self._alarm_int = bool(enable)

    def read_alarm_flag(self) -> bool:
        return False

    def clear_alarm_flag(self):
        pass

    def unset_alarm(self):
        self._alarm = None

    # Timer
    def set_timer(self, ticks: int, ttp: int = TIMER_TICK_1HZ):
        self._timer = (ticks, ttp)

    def enable_timer_interrupt(self, enable: bool, flag_only: bool = False):
        self._timer_int = bool(enable)

    def read_timer_flag(self) -> bool:
        return False

    def clear_timer_flag(self):
        pass

    def unset_timer(self):
        self._timer = None

    # Misc
    def set_clock_output(self, mode: int):
        pass

    def set_byte(self, value: int):
        self._byte = value & 0xFF

    def get_byte(self) -> int:
        return self._byte
