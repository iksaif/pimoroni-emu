"""Main entry point for Pimoroni emulator."""

import argparse
import os
import sys

# Work around macOS Metal renderer crash with pygame/SDL2
# (IOGPUMetalCommandBuffer validate assertion failure)
if sys.platform == "darwin" and "SDL_RENDER_DRIVER" not in os.environ:
    os.environ["SDL_RENDER_DRIVER"] = "opengl"
import runpy
from pathlib import Path

from emulator import _emulator_state, get_state
from emulator.devices import DEVICES, get_device
from emulator.display import create_display
from emulator.hardware.buttons import ButtonManager
from emulator.hardware.sensors import SensorManager
from emulator.hardware.touch import TouchManager
from emulator.hardware.wifi import WiFiManager
from emulator.mocks import install_badgeware_mocks, install_inky_mocks, install_mocks, setup_vfs


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Pimoroni Device Emulator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m emulator --device tufty apps/tufty/badge.py
  python -m emulator --device presto --headless --autosave frames/ apps/presto/app.py
  python -m emulator --device blinky --trace apps/blinky/scroll.py
  python -m emulator --list-devices
  python -m emulator --device impression app.py -- photo.jpg 0.5   (args after -- go to the app)

Supported devices: tufty, blinky, presto, badger
        """,
    )

    parser.add_argument(
        "app",
        nargs="?",
        help="Path to MicroPython app to run, or the name of a demo app "
             "(see --list-apps)",
    )

    parser.add_argument(
        "--list-apps",
        action="store_true",
        help="List the demo apps (from the pimoroni-emulator-apps package "
             "or a git clone) and exit",
    )

    parser.add_argument(
        "-d", "--device",
        default="presto",
        help="Device to emulate (default: presto)",
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without display window (for CI/testing)",
    )

    parser.add_argument(
        "--autosave",
        metavar="DIR",
        help="Auto-save frames to directory on each update()",
    )

    parser.add_argument(
        "--trace",
        action="store_true",
        help="Enable API call tracing",
    )

    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Exit after N frames (0 = unlimited)",
    )

    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List available devices and exit",
    )

    parser.add_argument(
        "--text-output",
        metavar="FILE",
        default=None,
        help="Output frames as ASCII art to FILE (use '-' for stdout)",
    )

    parser.add_argument(
        "--scale",
        type=int,
        default=1,
        help="Display scale factor for window (default: 1)",
    )

    parser.add_argument(
        "--memory-tracking",
        action="store_true",
        help="Enable heap memory tracking (shows usage in UI)",
    )

    parser.add_argument(
        "--strict-memory",
        action="store_true",
        help="Raise MemoryError when emulated heap is exceeded (implies --memory-tracking)",
    )

    parser.add_argument(
        "--no-eink-animation",
        action="store_true",
        help="Disable slow e-ink refresh animation (instant updates)",
    )

    parser.add_argument(
        "--no-wifi",
        action="store_true",
        help="Simulate WiFi connection failure",
    )

    parser.add_argument(
        "--network-profile",
        choices=["real", "host", "healthy", "degraded", "down"],
        default="real",
        help=(
            "Network telemetry profile. real: pass through host net with drifting "
            "fake RSSI (default). host: also expose the host machine's real WiFi "
            "RSSI. healthy/degraded/down: simulated link state."
        ),
    )

    parser.add_argument(
        "--hardware",
        action="store_true",
        help="Output to real e-ink hardware (requires: pip install pimoroni-emulator[hardware])",
    )

    parser.add_argument(
        "--hardware-test",
        action="store_true",
        help="With --hardware: push a solid-colour test frame at startup "
             "and exit. Verifies the panel + wiring before running an app.",
    )

    # Everything after a bare "--" is passed to the app as sys.argv[1:]
    argv = sys.argv[1:]
    app_args: list = []
    if "--" in argv:
        i = argv.index("--")
        argv, app_args = argv[:i], argv[i + 1:]
    args = parser.parse_args(argv)
    args.app_args = app_args
    return args


def _print_device_table():
    """Print a formatted table of available devices."""
    # Group aliases by device class to deduplicate
    seen_classes = {}
    for name, device_cls in DEVICES.items():
        if device_cls not in seen_classes:
            seen_classes[device_cls] = {"primary": name, "aliases": [], "device": device_cls()}
        else:
            seen_classes[device_cls]["aliases"].append(name)

    # Build rows
    rows = []
    for info in seen_classes.values():
        dev = info["device"]
        aliases = info["aliases"]
        primary = info["primary"]

        # Determine Python runtime
        lib = getattr(dev, "library_type", "picographics")
        if lib == "inky":
            runtime = "CPython"
        else:
            runtime = "MicroPython"

        # Display type label
        dtype = dev.display_type
        if dtype == "tft":
            display_label = "TFT"
        elif dtype == "led_matrix":
            display_label = "LED matrix"
        elif dtype in ("eink", "eink_color"):
            display_label = f"e-ink ({dev.eink_colors}c)"
        else:
            display_label = dtype

        res = f"{dev.display_width}x{dev.display_height}"
        alias_str = ", ".join(aliases) if aliases else ""

        rows.append((primary, alias_str, display_label, res, runtime, dev.description))

    # Sort by primary name
    rows.sort(key=lambda r: r[0])

    # Calculate column widths
    headers = ("Device", "Aliases", "Display", "Resolution", "Runtime", "Description")
    widths = [len(h) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            widths[i] = max(widths[i], len(val))

    # Print table
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def main():
    """Main entry point."""
    args = parse_args()

    # Apps run straight out of vendor/ (read-only submodules); don't leave
    # __pycache__ directories behind in them.
    sys.dont_write_bytecode = True

    # List devices and exit
    if args.list_devices:
        _print_device_table()
        return 0

    if args.list_apps:
        from emulator.apps import list_apps
        names = list_apps()
        if not names:
            print("No demo apps found. Install them with:\n"
                  "  pip install pimoroni-emulator-apps", file=sys.stderr)
            return 1
        for name in names:
            print(name)
        return 0

    # Require app path (--hardware-test runs without an app)
    if not args.app and not args.hardware_test:
        print("Error: App path is required", file=sys.stderr)
        print("Usage: python -m emulator --device <device> <app.py>", file=sys.stderr)
        return 1

    if args.hardware_test and not args.hardware:
        print("Error: --hardware-test requires --hardware", file=sys.stderr)
        return 1

    # Check app exists and is a Python file (skipped for --hardware-test)
    if args.app:
        app_path = Path(args.app)
        if not app_path.exists():
            from emulator.apps import apps_root, resolve_app
            demo = resolve_app(args.app)
            if demo is None:
                print(f"Error: App not found: {app_path}", file=sys.stderr)
                if apps_root() is None:
                    print("  To run a demo app by name: pip install pimoroni-emulator-apps",
                          file=sys.stderr)
                else:
                    print("  See --list-apps for the demo apps.", file=sys.stderr)
                return 1
            app_path = demo

        if app_path.suffix.lower() != ".py":
            print(f"Error: App must be a Python file (.py), got: {app_path.suffix}",
                  file=sys.stderr)
            print(f"  Did you mean: {app_path.stem}.py?", file=sys.stderr)
            return 1
        # The app sees its own path (plus any args after "--") in sys.argv,
        # not the emulator's command line.
        sys.argv = [str(app_path)] + list(args.app_args)
    else:
        app_path = None

    # Auto-detect device from app path if using default
    device_name = args.device
    if device_name == "presto" and app_path is not None:  # Default - try to auto-detect
        app_path_str = str(app_path).lower()
        if "blinky" in app_path_str:
            device_name = "blinky"
            print("Auto-detected device: blinky (from path)")
        elif "tufty" in app_path_str:
            device_name = "tufty"
            print("Auto-detected device: tufty (from path)")
        elif "badger" in app_path_str:
            device_name = "badger"
            print("Auto-detected device: badger (from path)")
        elif "impression" in app_path_str or "inky_impression" in app_path_str:
            device_name = "inky_impression"
            print("Auto-detected device: inky_impression (from path)")
        elif "inky" in app_path_str:
            device_name = "inky_frame"
            print("Auto-detected device: inky_frame (from path)")

    # Get device
    try:
        device = get_device(device_name)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Apply display scale override
    if args.scale != 1:
        device.display_scale = args.scale

    print(f"Starting emulator for {device.name}")
    print(f"  Display: {device.display_width}x{device.display_height} {device.display_type}")
    if app_path is not None:
        print(f"  App: {app_path}")

    # Auto-headless when using --hardware without a display server (e.g. RPi over SSH)
    if args.hardware and not args.headless:
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            args.headless = True

    if not args.headless:
        print("  Screenshot: click the camera button (top-right) or press F12")
        print("  Sleep: click the moon button (top-right) or press F2; any input wakes")
    if args.headless:
        print("  Mode: Headless")
    if args.scale != 1:
        print(f"  Scale: {args.scale}x")
    if args.trace:
        print("  Tracing: Enabled")

    # Set up emulator state
    _emulator_state["device"] = device
    _emulator_state["running"] = True
    _emulator_state["headless"] = args.headless
    _emulator_state["trace"] = args.trace
    _emulator_state["max_frames"] = args.max_frames
    _emulator_state["app_dir"] = str(app_path.parent.absolute()) if app_path else ""
    _emulator_state["no_eink_animation"] = args.no_eink_animation
    _emulator_state["no_wifi"] = args.no_wifi
    _emulator_state["network_profile"] = args.network_profile
    _emulator_state["hardware"] = args.hardware

    # Expose the network profile to apps via env var so portable code can
    # detect emulator simulation without depending on emulator internals.
    os.environ["EMU_NETWORK_PROFILE"] = args.network_profile

    # Set up memory tracking (before mocks, so tracemalloc captures app allocations)
    memory_tracking = args.memory_tracking or args.strict_memory
    device_is_rpi = getattr(device, 'is_raspberry_pi', False)
    if memory_tracking and not device_is_rpi and device.heap_size > 0:
        from emulator.memory import MemoryTracker
        tracker = MemoryTracker(
            heap_size=device.heap_size,
            app_path=str(app_path),
            strict=args.strict_memory,
        )
        tracker.start()
        _emulator_state["memory_tracker"] = tracker
        print(f"  Memory: {device.heap_size // 1024}KB heap" +
              (" + 8MB PSRAM" if device.has_psram else "") +
              (" [strict]" if args.strict_memory else ""))

    # Import real inky library and resolve the panel driver BEFORE mocks
    # overwrite sys.modules. The real inky.auto() does deferred imports of
    # `inky.inky_*` driver submodules at call time; if install_inky_mocks
    # has already shadowed those sys.modules entries, the real auto()
    # silently returns a mock instance and the panel never refreshes.
    if args.hardware:
        try:
            import inky as _real_inky
            _emulator_state["real_inky"] = _real_inky
        except ImportError:
            print("Error: --hardware requires the inky library", file=sys.stderr)
            print("  Install with: pip install pimoroni-emulator[hardware]", file=sys.stderr)
            return 1
        try:
            _hw = _real_inky.auto(ask_user=True, verbose=True)
        except Exception as e:
            import traceback
            print(f"[Hardware] Failed to detect e-ink HAT: {e!r}", file=sys.stderr)
            traceback.print_exc()
            return 1
        # Wrap in a call tracer so every set_image/show/etc. shows up in
        # the log — invaluable when the panel "doesn't do anything".
        from emulator.hardware.tracer import HardwareTracer
        _emulator_state["real_inky_device"] = HardwareTracer(_hw)

    # Install mocks based on device type
    library_type = getattr(device, 'library_type', None)
    _dev_name = getattr(device, 'name', device_name or '')
    if library_type == 'inky':
        # Raspberry Pi device using inky library — also install picographics
        # so MicroPython-style apps (inky_frame, picographics) work too
        install_mocks(device_name=_dev_name)
        install_inky_mocks()
        print("  Library: inky + picographics (Raspberry Pi)")
    elif library_type == 'badgeware':
        # Blinky device using badgeware library
        install_badgeware_mocks()
        print("  Library: badgeware (Blinky)")
    else:
        # MicroPython device using picographics
        install_mocks(device_name=_dev_name)
        print("  Library: picographics (MicroPython)")

    # Set up virtual filesystem for badger/tufty/blinky badgeware apps.
    # Trigger on the device name (not just the app path) so that running
    # `main.py` or any app in a project that targets a badger device still
    # gets the /system/apps/* → host-filesystem VFS translation.
    if app_path is not None:
        _needs_vfs = (
            "badger" in device_name.lower()
            or "tufty" in device_name.lower()
            or "blinky" in device_name.lower()
            or "badger" in str(app_path).lower()
        )
        if _needs_vfs:
            setup_vfs(str(app_path))
            print("  VFS: enabled (badger_os filesystem)")

    # Create display
    display = create_display(device, headless=args.headless)
    _emulator_state["display"] = display

    # Set up autosave
    if args.autosave:
        display.set_autosave(args.autosave)
        print(f"  Autosave: {args.autosave}")

    # Set up text output
    if args.text_output:
        output_file = None if args.text_output == "-" else args.text_output
        display.set_text_output(True, output_file)
        print(f"  Text output: {args.text_output if args.text_output != '-' else 'stdout'}")

    # Initialize display
    display.init()

    # Initialize real e-ink hardware output
    if args.hardware:
        if hasattr(display, 'init_hardware'):
            display.init_hardware()
        print("  Hardware: enabled (real e-ink output)")

    # --hardware-test: push one test frame, then exit.
    if args.hardware_test:
        from emulator.hardware.self_test import run_hardware_self_test
        return run_hardware_self_test(display, device)

    # Set up hardware managers
    button_manager = ButtonManager(device)
    touch_manager = TouchManager(device)
    sensor_manager = SensorManager(device)
    WiFiManager(device)  # registers itself in emulator state

    # Run the app
    try:
        run_app(app_path, device, display, button_manager, touch_manager,
                sensor_manager, max_frames=args.max_frames)
    except KeyboardInterrupt:
        print("\nInterrupted")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1
    finally:
        display.close()
        _emulator_state["running"] = False
        tracker = _emulator_state.get("memory_tracker")
        if tracker:
            tracker.stop()

    print(f"Emulator finished. Rendered {display.get_frame_count()} frames.")
    return 0


def run_app(
    app_path: Path,
    device,
    display,
    button_manager: ButtonManager,
    touch_manager: TouchManager,
    sensor_manager: SensorManager,
    max_frames: int = 0,
):
    """Run the MicroPython app."""
    state = get_state()

    if state["headless"]:
        # Headless mode: just execute the app
        run_app_headless(app_path, max_frames)
    else:
        # Interactive mode with pygame event loop
        run_app_interactive(
            app_path, device, display, button_manager, touch_manager,
            sensor_manager, max_frames
        )


def run_app_headless(app_path: Path, max_frames: int = 0):
    """Run app in headless mode."""
    import threading
    import time

    state = get_state()

    # Run app in separate thread (loops on machine.reset())
    def app_thread():
        from emulator.mocks.machine import _MachineResetError
        while state["running"]:
            try:
                # Add app directory to path
                app_dir = str(app_path.parent.absolute())
                if app_dir not in sys.path:
                    sys.path.insert(0, app_dir)

                # Run the app
                runpy.run_path(str(app_path), run_name="__main__")
                break  # App exited normally
            except _MachineResetError:
                print("[emulator] Rebooting app...")
                state.pop("device_status", None)
                continue
            except SystemExit:
                break  # Device sleep/turn_off
            except Exception as e:
                print(f"App error: {e}")
                import traceback
                traceback.print_exc()
                break

        state["running"] = False

    thread = threading.Thread(target=app_thread, daemon=True)
    thread.start()

    # Wait for app to finish or max frames.
    # Also track idle time: if no new frame is rendered for 5 seconds,
    # the app is likely waiting for input that won't come in headless mode.
    idle_timeout = 5.0
    last_frame = state.get("frame_count", 0)
    last_frame_time = time.monotonic()

    while state["running"]:
        time.sleep(0.1)
        current_frame = state.get("frame_count", 0)

        if current_frame != last_frame:
            last_frame = current_frame
            last_frame_time = time.monotonic()

        if max_frames > 0 and current_frame >= max_frames:
            print(f"Reached max frames ({max_frames})")
            state["running"] = False
            break

        if max_frames > 0 and current_frame > 0 and time.monotonic() - last_frame_time > idle_timeout:
            print(f"Idle timeout after {current_frame} frames (no new frame for {idle_timeout}s)")
            state["running"] = False
            break

    thread.join(timeout=1.0)


def _save_screenshot(display):
    """Capture a clean screenshot of the current app frame and report it."""
    if not hasattr(display, "save_screenshot"):
        return
    path = display.save_screenshot()
    if path:
        print(f"[emulator] Screenshot saved: {path}")
        # Redraw so the button click registers visually right away.
        if hasattr(display, "refresh_ui"):
            display.refresh_ui()
    else:
        print("[emulator] Screenshot: nothing rendered yet")


def _set_sleep(display, sleeping: bool):
    """Put the emulated device to sleep or wake it, updating the UI."""
    state = get_state()
    if bool(state.get("sleeping")) == sleeping:
        return
    if sleeping:
        state["sleeping"] = True
        state["device_status"] = "Sleeping"
        print("[emulator] Device asleep — press any button to wake")
    else:
        state["sleeping"] = False
        state.pop("device_status", None)
        print("[emulator] Device woken")
    # Force a redraw so the overlay/button state updates immediately.
    if hasattr(display, "refresh_ui"):
        display.refresh_ui()


def _toggle_sleep(display):
    """Toggle the device between asleep and awake."""
    _set_sleep(display, not get_state().get("sleeping"))


def _handle_qwstpad_key(state: dict, key_name: str, pressed: bool):
    """Update QwSTPad button bitmask from keyboard input."""
    from emulator.mocks.qwstpad import KEY_TO_BUTTON
    mask = KEY_TO_BUTTON.get(key_name)
    if mask is None or "qwstpad" not in state:
        return
    buttons = state.get("qwstpad_buttons", 0)
    if pressed:
        state["qwstpad_buttons"] = buttons | mask
    else:
        state["qwstpad_buttons"] = buttons & ~mask


def run_app_interactive(
    app_path: Path,
    device,
    display,
    button_manager: ButtonManager,
    touch_manager: TouchManager,
    sensor_manager: SensorManager,
    max_frames: int = 0,
):
    """Run app with interactive pygame window."""
    import threading

    import pygame

    state = get_state()

    # Run app in separate thread (loops on machine.reset())
    def app_thread():
        from emulator.mocks.machine import _MachineResetError
        while state["running"]:
            try:
                # Add app directory to path
                app_dir = str(app_path.parent.absolute())
                if app_dir not in sys.path:
                    sys.path.insert(0, app_dir)

                # Run the app
                runpy.run_path(str(app_path), run_name="__main__")
                break  # App exited normally
            except _MachineResetError:
                # Simulated reboot — clear status and re-run the script
                print("[emulator] Rebooting app...")
                state.pop("device_status", None)
                continue
            except SystemExit:
                break  # Device sleep/turn_off — stop the loop
            except Exception as e:
                if state["running"]:  # Only print if not intentionally stopped
                    print(f"App error: {e}")
                    import traceback
                    traceback.print_exc()
                break

        # E-ink displays retain their image, so keep the window open
        device_obj = state.get("device")
        if not (device_obj and getattr(device_obj, "is_eink", False)):
            state["running"] = False

    thread = threading.Thread(target=app_thread, daemon=True)
    thread.start()

    # Main event loop
    clock = pygame.time.Clock()
    mouse_held_button = None  # Track button held by mouse click

    while state["running"]:
        # Handle pygame events
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                state["running"] = False
                break

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F12:
                    _save_screenshot(display)
                    continue
                # While asleep, any key wakes the device (except quitting).
                if state.get("sleeping"):
                    if event.key in (pygame.K_q, pygame.K_ESCAPE):
                        state["running"] = False
                        break
                    _set_sleep(display, False)
                    continue
                if event.key == pygame.K_F2:
                    _toggle_sleep(display)
                    continue
                key_name = button_manager.pygame_key_to_name(event.key)
                if key_name:
                    if key_name in ("q", "escape"):
                        state["running"] = False
                        break
                    elif key_name == "r":
                        state["reset_requested"] = True
                    else:
                        button_manager.handle_key_down(key_name)
                        _handle_qwstpad_key(state, key_name, pressed=True)

            elif event.type == pygame.KEYUP:
                key_name = button_manager.pygame_key_to_name(event.key)
                if key_name:
                    button_manager.handle_key_up(key_name)
                    _handle_qwstpad_key(state, key_name, pressed=False)

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # Left click
                    # Check if clicking a chrome button (screenshot / sleep)
                    chrome = (display.get_chrome_button_at(*event.pos)
                              if hasattr(display, 'get_chrome_button_at') else None)
                    if chrome == "screenshot":
                        _save_screenshot(display)
                        continue
                    if chrome == "sleep":
                        _toggle_sleep(display)
                        continue
                    # While asleep, any other click wakes the device.
                    if state.get("sleeping"):
                        _set_sleep(display, False)
                        continue
                    # Check if clicking a button indicator
                    btn_key = None
                    if hasattr(display, 'get_button_at'):
                        btn_key = display.get_button_at(*event.pos)
                    if btn_key:
                        mouse_held_button = btn_key
                        button_manager.handle_key_down(btn_key)
                        _handle_qwstpad_key(state, btn_key, pressed=True)
                        if hasattr(display, 'refresh_ui'):
                            display.refresh_ui()
                        continue
                    # Check QwSTPad gamepad widget
                    qwstpad_key = None
                    if hasattr(display, 'get_qwstpad_button_at'):
                        qwstpad_key = display.get_qwstpad_button_at(*event.pos)
                    if qwstpad_key:
                        mouse_held_button = qwstpad_key
                        _handle_qwstpad_key(state, qwstpad_key, pressed=True)
                        if hasattr(display, 'refresh_ui'):
                            display.refresh_ui()
                        continue
                    # Check if display UI wants to handle this
                    if hasattr(display, 'handle_mouse') and display.handle_mouse(*event.pos, True):
                        continue  # Event consumed by UI
                    touch_manager.handle_mouse_down(*event.pos)

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    # Release button held by mouse
                    if mouse_held_button:
                        button_manager.handle_key_up(mouse_held_button)
                        _handle_qwstpad_key(state, mouse_held_button, pressed=False)
                        mouse_held_button = None
                        if hasattr(display, 'refresh_ui'):
                            display.refresh_ui()
                        continue
                    # Check if display UI wants to handle this
                    if hasattr(display, 'handle_mouse') and display.handle_mouse(*event.pos, False):
                        continue  # Event consumed by UI
                    touch_manager.handle_mouse_up(*event.pos)

            elif event.type == pygame.MOUSEMOTION:
                if event.buttons[0]:  # Left button held
                    # Check if display UI wants to handle this
                    if hasattr(display, 'handle_mouse') and display.handle_mouse(*event.pos, True):
                        continue  # Event consumed by UI
                    touch_manager.handle_mouse_move(*event.pos)

        # Check max frames
        if max_frames > 0 and state.get("frame_count", 0) >= max_frames:
            print(f"Reached max frames ({max_frames})")
            state["running"] = False
            break

        # Redraw window if the app thread published a new frame
        if hasattr(display, 'tick'):
            display.tick()

        # Limit CPU usage
        clock.tick(60)

    # Wait for app thread to finish
    thread.join(timeout=1.0)


if __name__ == "__main__":
    sys.exit(main())
