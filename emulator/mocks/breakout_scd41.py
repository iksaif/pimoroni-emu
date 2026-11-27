"""Mock implementation of the SCD41 CO2/temperature/humidity breakout.

Upstream (pimoroni-pico >= v1.29) exposes a ``BreakoutSCD41`` class that
holds the I2C bus; the old module-level ``init()``/``start()``/... functions
were removed.
"""

from typing import Tuple

from emulator import get_state
from emulator.mocks.base import trace_log


class BreakoutSCD41:
    """Mock SCD41 sensor returning stable, plausible readings."""

    def __init__(self, i2c=None):
        self._i2c = i2c
        self._started = False
        self._co2 = 420
        self._temperature = 22.5
        self._humidity = 45.0
        self._temperature_offset = 4.0
        self._altitude = 0
        self._ambient_pressure = 0
        self._asc = True
        get_state()["scd41"] = self
        trace_log("SCD41", "Initialized on I2C")

    # Measurement control
    def start(self):
        """Start periodic measurement."""
        self._started = True
        trace_log("SCD41", "Started periodic measurement")

    def start_low_power(self):
        """Start low-power periodic measurement."""
        self._started = True
        trace_log("SCD41", "Started low-power periodic measurement")

    def stop(self):
        """Stop periodic measurement."""
        self._started = False

    def ready(self) -> bool:
        """Return True when a measurement is available."""
        return self._started

    def measure(self) -> Tuple[int, float, float]:
        """Return (co2_ppm, temperature_c, humidity_percent)."""
        return (self._co2, self._temperature, self._humidity)

    # Compensation
    def set_temperature_offset(self, offset: float):
        """Set temperature offset in degrees C (0.0 - 175.0)."""
        offset = float(offset)
        if not 0.0 <= offset <= 175.0:
            raise ValueError("offset out of range. Expected 0.0 to 175.0")
        self._temperature_offset = offset

    def get_temperature_offset(self) -> float:
        return self._temperature_offset

    def set_sensor_altitude(self, altitude: int):
        """Set sensor altitude in metres."""
        self._altitude = int(altitude)

    def set_ambient_pressure(self, pressure: int):
        """Set ambient pressure in hPa."""
        self._ambient_pressure = int(pressure)

    # Calibration
    def perform_forced_recalibration(self, target_co2: int) -> int:
        """Force recalibration to a known CO2 level; returns the correction."""
        correction = int(target_co2) - self._co2
        self._co2 = int(target_co2)
        return correction

    def set_automatic_self_calibration(self, enabled: bool):
        self._asc = bool(enabled)

    def get_automatic_self_calibration(self) -> bool:
        return self._asc
