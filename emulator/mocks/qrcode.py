"""Mock of Pimoroni's built-in MicroPython ``qrcode`` module.

Pimoroni firmware ships a C ``qrcode`` module with a tiny API::

    code = qrcode.QRCode()
    code.set_text("https://pimoroni.com")
    w, h = code.get_size()
    if code.get_module(x, y): ...

On desktop, ``import qrcode`` would otherwise find the PyPI ``qrcode``
package (a core dependency, also used by the badgeware ``image.qr`` mock),
which has a different API. :func:`load` returns a wrapper module that
proxies everything to the PyPI package and whose ``QRCode`` class is a
subclass adding the MicroPython methods, so both styles work.
"""

from __future__ import annotations

import importlib
import sys
import types

from emulator.mocks.base import trace_log


def _make_qrcode_class(base):
    class QRCode(base):
        """PyPI ``qrcode.QRCode`` plus Pimoroni's MicroPython methods."""

        def set_text(self, text: str) -> None:
            trace_log("qrcode", f"set_text({text!r})")
            self.clear()
            self.add_data(text)
            self.make(fit=True)

        def get_size(self) -> tuple[int, int]:
            n = self.modules_count
            return (n, n)

        def get_module(self, x: int, y: int) -> bool:
            n = self.modules_count
            if not (0 <= x < n and 0 <= y < n):
                return False
            return bool(self.modules[y][x])

    return QRCode


def load() -> types.ModuleType | None:
    """Import the PyPI ``qrcode`` package and return the wrapper module.

    Returns None if the PyPI package isn't installed.
    """
    current = sys.modules.get("qrcode")
    if current is not None and getattr(current, "__emulator_wrapper__", False):
        return current
    try:
        real = importlib.import_module("qrcode") if current is None else current
    except ImportError:
        return None

    wrapper = types.ModuleType("qrcode")
    wrapper.__doc__ = __doc__
    wrapper.__emulator_wrapper__ = True
    wrapper.__real__ = real
    wrapper.__path__ = getattr(real, "__path__", [])  # keep `qrcode.image.pil` etc. importable
    wrapper.__file__ = getattr(real, "__file__", None)
    wrapper.__getattr__ = lambda name: getattr(real, name)
    wrapper.QRCode = _make_qrcode_class(real.QRCode)
    return wrapper


def register(modules: dict | None = None) -> bool:
    """Register the wrapper as ``qrcode`` in ``sys.modules`` (if available)."""
    modules = sys.modules if modules is None else modules
    wrapper = load()
    if wrapper is None:
        return False
    modules["qrcode"] = wrapper
    return True
