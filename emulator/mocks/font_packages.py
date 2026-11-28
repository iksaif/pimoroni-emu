"""Fallbacks for Pimoroni's ``font-*`` PyPI packages.

The Inky examples do things like ``from font_fredoka_one import FredokaOne``
and pass the constant (a path to a TTF/OTF file) to
``PIL.ImageFont.truetype``. The real packages are tiny and can be installed
with ``pip install pimoroni-emulator[examples]``; they are always preferred.

When a package isn't installed, :func:`install_font_fallbacks` registers a
stand-in module exposing the same constant names, each pointing to a
similar-looking font found on the host (DejaVu/Liberation on Linux, Arial /
Helvetica on macOS, Arial/Georgia on Windows). If no host font is found the
import still works but the path doesn't exist, so ``ImageFont.truetype``
raises a clear ``OSError``.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path

from emulator.mocks.base import trace_log

# Host font candidates, by style. First existing file wins.
_WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
_HOST_FONTS: dict[str, list[str]] = {
    "sans": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        str(_WIN_FONTS / "arial.ttf"),
        str(_WIN_FONTS / "segoeui.ttf"),
    ],
    "sans-bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        str(_WIN_FONTS / "arialbd.ttf"),
        str(_WIN_FONTS / "segoeuib.ttf"),
    ],
    "rounded": [
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/Library/Fonts/Arial Rounded Bold.ttf",
        str(_WIN_FONTS / "ARLRDBD.TTF"),
    ],
    "serif": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif.ttf",
        "/usr/share/fonts/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/dejavu-serif-fonts/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/liberation-serif/LiberationSerif-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/System/Library/Fonts/Times.ttc",
        str(_WIN_FONTS / "georgia.ttf"),
        str(_WIN_FONTS / "times.ttf"),
    ],
    "serif-bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/dejavu-serif-fonts/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/liberation-serif/LiberationSerif-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
        str(_WIN_FONTS / "georgiab.ttf"),
        str(_WIN_FONTS / "timesbd.ttf"),
    ],
}

# Style fallback chain when nothing matches the preferred style.
_STYLE_CHAIN = {
    "rounded": ["rounded", "sans-bold", "sans"],
    "sans-bold": ["sans-bold", "sans"],
    "sans": ["sans", "sans-bold"],
    "serif-bold": ["serif-bold", "serif", "sans-bold", "sans"],
    "serif": ["serif", "sans"],
}


def _bold(weight: str) -> bool:
    return weight in ("Bold", "Black", "Semibold", "SemiBold", "ExtraBold", "Heavy")


def _source_family(prefix: str, style: str) -> dict[str, str]:
    """Constant names for Source Sans/Serif Pro (e.g. SourceSansProBoldIt)."""
    out = {}
    for w in ["", "Black", "Bold", "ExtraLight", "Light", "Semibold"]:
        for italic in ("", "It"):
            out[prefix + w + italic] = style + ("-bold" if _bold(w) else "")
    return out


def _hanken() -> dict[str, str]:
    out = {}
    for w in ["", "Bold", "Light", "Medium", "SemiBold"]:
        for italic in ("", "Italic"):
            out["HankenGrotesk" + w + italic] = "sans-bold" if _bold(w) else "sans"
    return out


# package name -> {constant name: style}
FONT_PACKAGES: dict[str, dict[str, str]] = {
    "font_fredoka_one": {"FredokaOne": "rounded"},
    "font_intuitive": {"Intuitive": "sans"},
    "font_hanken_grotesk": _hanken(),
    "font_source_sans_pro": _source_family("SourceSansPro", "sans"),
    "font_source_serif_pro": _source_family("SourceSerifPro", "serif"),
}

# Path used when no host font exists (import works, truetype() fails clearly)
_MISSING = os.path.join(os.path.dirname(__file__), "_missing_host_font.ttf")


def find_host_font(style: str = "sans") -> str | None:
    """Return the path of a host font matching ``style``, or None."""
    for s in _STYLE_CHAIN.get(style, [style, "sans"]):
        for candidate in _HOST_FONTS.get(s, []):
            if os.path.isfile(candidate):
                return candidate
    # Last resort: matplotlib ships DejaVu (don't import it, just locate it)
    try:
        spec = importlib.util.find_spec("matplotlib")
    except (ImportError, ValueError):
        spec = None
    if spec and spec.origin:
        bold = style.endswith("-bold") or style == "rounded"
        fname = ("DejaVuSerif" if style.startswith("serif") else "DejaVuSans") + ("-Bold" if bold else "")
        p = Path(spec.origin).parent / "mpl-data" / "fonts" / "ttf" / f"{fname}.ttf"
        if p.is_file():
            return str(p)
    return None


def make_fallback_module(package: str) -> types.ModuleType:
    """Build a stand-in module for one of the Pimoroni font packages."""
    constants = FONT_PACKAGES[package]
    mod = types.ModuleType(package)
    mod.__doc__ = f"Emulator fallback for the '{package}' package (host font substitute)."
    mod.__emulator_fallback__ = True
    files = {}
    for name, style in constants.items():
        path = find_host_font(style) or _MISSING
        setattr(mod, name, path)
        files[name] = path
    mod.font_files = files
    mod.font_files_ttf = files
    mod.font_files_otf = files
    mod.font_directory = os.path.dirname(next(iter(files.values())))
    return mod


def _real_package_available(package: str) -> bool:
    if package in sys.modules:
        return True
    try:
        return importlib.util.find_spec(package) is not None
    except (ImportError, ValueError):
        return False


def install_font_fallbacks(modules: dict | None = None) -> list[str]:
    """Register fallback modules for font packages that aren't installed.

    Returns the list of package names that got a fallback.
    """
    modules = sys.modules if modules is None else modules
    installed = []
    for package in FONT_PACKAGES:
        if _real_package_available(package):
            continue
        modules[package] = make_fallback_module(package)
        installed.append(package)
    if installed:
        trace_log("fonts", f"host-font fallbacks for: {', '.join(installed)}")
    return installed
