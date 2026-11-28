"""Tests for the Pimoroni font-* package fallbacks."""

import os

from emulator.mocks import font_packages


def test_fallback_modules_expose_upstream_constants():
    fredoka = font_packages.make_fallback_module("font_fredoka_one")
    assert isinstance(fredoka.FredokaOne, str)
    hanken = font_packages.make_fallback_module("font_hanken_grotesk")
    assert hanken.HankenGroteskBold and hanken.HankenGroteskMedium
    sans = font_packages.make_fallback_module("font_source_sans_pro")
    assert sans.SourceSansProSemibold
    serif = font_packages.make_fallback_module("font_source_serif_pro")
    assert serif.SourceSerifProSemibold
    assert font_packages.make_fallback_module("font_intuitive").Intuitive


def test_fallback_paths_are_host_fonts_or_missing():
    mod = font_packages.make_fallback_module("font_fredoka_one")
    host = font_packages.find_host_font("rounded")
    if host:
        assert mod.FredokaOne == host and os.path.isfile(host)
    else:
        assert not os.path.exists(mod.FredokaOne)


def test_install_skips_real_packages(monkeypatch):
    monkeypatch.setattr(font_packages, "_real_package_available", lambda name: name == "font_intuitive")
    modules = {}
    installed = font_packages.install_font_fallbacks(modules)
    assert "font_intuitive" not in modules and "font_intuitive" not in installed
    assert modules["font_fredoka_one"].__emulator_fallback__
