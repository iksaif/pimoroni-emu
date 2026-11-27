"""Mock implementation of LTR559 light and proximity sensor."""

from emulator.mocks.base import I2CSensorMock

PIN_UNUSED = 0xFFFFFFFF


class BreakoutLTR559(I2CSensorMock):
    """LTR559 light and proximity sensor."""

    # Index constants for tuple returned by get_reading()
    LUX = 0
    PROXIMITY = 1

    _component_name = "LTR559"
    _default_address = 0x23

    def __init__(self, i2c=None, interrupt=None, address=0x23):
        # Upstream (pimoroni-pico >= v1.29) rejects an out-of-range interrupt pin.
        if interrupt not in (None, -1, PIN_UNUSED) and not 0 <= interrupt < 48:
            raise ValueError("interrupt out of range. Expected a GPIO pin number or PIN_UNUSED")
        self._interrupt = interrupt
        super().__init__(i2c, address)
        # Default mock values
        self._lux = 100.0
        self._proximity = 0
        # Register with emulator state for sensor panel
        self._register("ltr559")

    def get_lux(self):
        """Get light level in lux."""
        return self._lux

    def get_proximity(self):
        """Get proximity value (0-65535)."""
        return self._proximity

    def part_id(self):
        return 0x09

    def revision_id(self):
        return 0x02

    def manufacturer_id(self):
        return 0x05

    # Configuration (accepted, no effect in the emulator)
    def interrupts(self, light: bool, proximity: bool):
        pass

    def proximity_led(self, current: int, duty_cycle: int, pulse_freq: int, num_pulses: int):
        pass

    def light_control(self, active: bool, gain: int):
        pass

    def proximity_control(self, active: bool, saturation_indicator: bool):
        pass

    def light_threshold(self, lower: int, upper: int):
        pass

    def proximity_threshold(self, lower: int, upper: int):
        pass

    def light_measurement_rate(self, integration_time: int, rate: int):
        pass

    def proximity_measurement_rate(self, rate: int):
        pass

    def proximity_offset(self, offset: int):
        pass

    def get_reading(self):
        """Get both lux and proximity."""
        return (self._lux, self._proximity)

    def _set_values(self, lux=None, proximity=None):
        """Set mock sensor values for testing."""
        if lux is not None:
            self._lux = lux
        if proximity is not None:
            self._proximity = proximity
