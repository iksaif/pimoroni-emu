"""Mock of the badge firmware's `powman` power-management C module.

Mirrors vendor/<board>2350/modules/c/powman/bindings.c: sleep/dormant
entry points, wake-reason reporting and `reset_into_msc()`.
"""

from emulator import get_state
from emulator.mocks.base import trace_log

# Wake reasons (bindings.c enum)
WAKE_BUTTON_A = 0x00
WAKE_BUTTON_B = 0x01
WAKE_BUTTON_C = 0x02
WAKE_BUTTON_UP = 0x03
WAKE_BUTTON_DOWN = 0x04
WAKE_DOUBLETAP = 0x05
WAKE_USER_SW = 0x06
WAKE_VBUS_DETECT = 0x07
WAKE_RTC = 0x08
WAKE_ALARM = 0xF0
WAKE_RESET = 0xF1
WAKE_WATCHDOG = 0xF2
WAKE_UNKNOWN = 0xFF


def get_wake_reason():
    """Why the board last woke. The emulator always cold-boots."""
    return get_state().get("powman_wake_reason", WAKE_RESET)


def get_wake_buttons():
    """Bitmask of user switches held at wake (none in the emulator)."""
    return 0


def _wait(timeout_ms=None):
    # Reuse the badgeware idle wait so the UI keeps processing input.
    from emulator.mocks.badgeware_tufty import wait_for_button_or_alarm
    wait_for_button_or_alarm(timeout=timeout_ms if timeout_ms is not None else 30_000)


def sleep(timeout=None):
    """Power off until a button / RTC wake (or `timeout` ms)."""
    trace_log("powman", f"sleep({timeout})")
    _wait(timeout)


def goto_dormant_for(duration_ms):
    trace_log("powman", f"goto_dormant_for({duration_ms})")
    _wait(duration_ms)


def goto_dormant_until(*args):
    trace_log("powman", f"goto_dormant_until{args}")
    _wait(None)


def shipping_mode():
    """Cut power entirely; the emulator just stops the app."""
    trace_log("powman", "shipping_mode()")
    get_state()["running"] = False


def reset_into_msc():
    """Reboot into USB mass-storage mode. Not emulated: stop the app the
    way a reboot would, without entering MSC."""
    print("[powman] reset_into_msc() - USB mass storage is not emulated; stopping app")
    get_state()["running"] = False
    from emulator.mocks.machine import _MachineResetError
    raise _MachineResetError(0)


def _test_psram_cs():
    """PSRAM chip-select pull-up check (hardware test)."""
    return True
