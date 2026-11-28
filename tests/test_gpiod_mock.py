"""Tests for the gpiod / gpiodevice mocks used by the Inky button examples."""

import threading
from datetime import timedelta

import pytest

from emulator import _emulator_state
from emulator.devices import get_device
from emulator.hardware.buttons import ButtonManager
from emulator.mocks import gpiod, gpiodevice
from emulator.mocks.gpiod import Bias, Direction, Edge, Value


@pytest.fixture(autouse=True)
def _isolate_state():
    saved = dict(_emulator_state)
    _emulator_state.clear()
    _emulator_state["running"] = True
    yield
    gpiod._reset()
    _emulator_state.clear()
    _emulator_state.update(saved)


@pytest.fixture
def buttons():
    """A ButtonManager for the Impression Spectra (A/B/C/D on GPIO 5/6/16/24)."""
    device = get_device("impression_73_spectra")
    _emulator_state["device"] = device
    return ButtonManager(device)


BUTTON_SETTINGS = gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_UP, edge_detection=Edge.FALLING)


def _request_buttons(consumer="test"):
    chip = gpiodevice.find_chip_by_platform()
    offsets = [chip.line_offset_from_id(pin) for pin in (5, 6, 16, 24)]
    return offsets, chip.request_lines(consumer=consumer, config=dict.fromkeys(offsets, BUTTON_SETTINGS))


def test_impression_devices_have_buttons():
    assert [b.pin for b in get_device("impression_73_spectra").buttons] == [5, 6, 16, 24]
    assert [b.pin for b in get_device("impression_133").buttons] == [5, 6, 25, 24]


def test_line_offset_from_id():
    chip = gpiod.Chip("/dev/gpiochip0")
    assert chip.line_offset_from_id(5) == 5
    assert chip.line_offset_from_id("GPIO24") == 24
    assert chip.line_offset_from_id("PIN29") == 5  # header pin 29 = BCM5
    with pytest.raises(OSError):
        chip.line_offset_from_id("NOPE")


def test_button_press_generates_falling_edge(buttons):
    offsets, request = _request_buttons()
    assert request.get_value(6) == Value.ACTIVE  # pulled up, not pressed
    assert not request.wait_edge_events(0)

    buttons.handle_key_down("b")
    assert request.get_value(6) == Value.INACTIVE
    assert request.wait_edge_events(timedelta(seconds=0))
    events = request.read_edge_events()
    assert len(events) == 1
    assert events[0].line_offset == 6
    assert events[0].event_type == gpiod.EdgeEvent.Type.FALLING_EDGE

    # Release = rising edge, filtered out by Edge.FALLING
    buttons.handle_key_up("b")
    assert not request.wait_edge_events(0)


def test_read_edge_events_blocks_until_press(buttons):
    _, request = _request_buttons()
    result = []
    t = threading.Thread(target=lambda: result.extend(request.read_edge_events()))
    t.start()
    buttons.handle_key_down("d")
    t.join(timeout=2)
    assert not t.is_alive()
    assert [e.line_offset for e in result] == [24]


def test_read_edge_events_exits_when_emulator_stops(buttons):
    _, request = _request_buttons()
    _emulator_state["running"] = False
    with pytest.raises(SystemExit):
        request.read_edge_events()


def test_both_edges_and_line_busy(buttons):
    chip = gpiod.Chip()
    request = chip.request_lines(
        consumer="both",
        config={5: gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_UP, edge_detection=Edge.BOTH)},
    )
    assert chip.get_line_info(5).used
    with pytest.raises(OSError):
        chip.request_lines(consumer="other", config={5: None})
    buttons.handle_key_down("a")
    buttons.handle_key_up("a")
    types_ = [e.event_type for e in request.read_edge_events()]
    assert types_ == [gpiod.EdgeEvent.Type.FALLING_EDGE, gpiod.EdgeEvent.Type.RISING_EDGE]
    request.release()
    assert not chip.get_line_info(5).used


def test_output_line_set_value():
    chip = gpiodevice.find_chip_by_platform()
    led = chip.line_offset_from_id(13)
    request = chip.request_lines(
        consumer="led", config={led: gpiod.LineSettings(direction=Direction.OUTPUT, bias=Bias.DISABLED)}
    )
    assert request.get_value(led) == Value.INACTIVE
    request.set_value(led, Value.ACTIVE)
    assert request.get_value(led) == Value.ACTIVE
    with pytest.raises(ValueError):
        request.set_value(12, Value.ACTIVE)  # not requested


def test_gpiodevice_wait_for_edge(buttons):
    request, offset = gpiodevice.get_pin(16, "c", BUTTON_SETTINGS)
    assert gpiodevice.wait_for_edge(request, timeout=0) is None
    buttons.handle_key_down("c")
    event = gpiodevice.wait_for_edge(request, line=offset, timeout=1)
    assert event is not None and event.line_offset == 16


def test_register_installs_submodules():
    modules = {}
    gpiod.register(modules)
    gpiodevice.register(modules)
    assert modules["gpiod.line"].Edge is Edge
    assert modules["gpiodevice"] is gpiodevice
    assert modules["gpiodevice.platform"].get_gpiochip_labels()
