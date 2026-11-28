"""Tests for the firmware-style qrcode wrapper over the PyPI package."""

import sys

import pytest

pytest.importorskip("qrcode")

from emulator.mocks import qrcode as mock_qrcode  # noqa: E402


def test_micropython_api():
    mod = mock_qrcode.load()
    code = mod.QRCode()
    code.set_text("https://pimoroni.com")
    w, h = code.get_size()
    assert w == h == 25  # version 2
    # Finder pattern: top-left 7x7 has a dark border and a light ring
    assert code.get_module(0, 0) and code.get_module(6, 0) and code.get_module(0, 6)
    assert not code.get_module(1, 1)
    assert not code.get_module(-1, 0) and not code.get_module(w, 0)


def test_pypi_api_still_works():
    mod = mock_qrcode.load()
    code = mod.QRCode(border=1, error_correction=mod.constants.ERROR_CORRECT_L)
    code.add_data("hello")
    code.make(fit=True)
    assert code.modules_count == 21


def test_register_is_idempotent():
    saved = sys.modules.get("qrcode")
    try:
        assert mock_qrcode.register()
        first = sys.modules["qrcode"]
        assert mock_qrcode.register()
        assert sys.modules["qrcode"] is first
        assert hasattr(first.QRCode, "set_text")
    finally:
        if saved is None:
            sys.modules.pop("qrcode", None)
        else:
            sys.modules["qrcode"] = saved
