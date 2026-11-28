"""Resolve helper modules that upstream ships as example files.

Some upstream examples import helpers that, on a real device, the user
copies to the board's root filesystem (e.g. Inky Frame's ``inky_helper.py``
from ``vendor/inky-frame/examples/inkylauncher/``). Rather than copying that
code into ``emulator/``, a meta-path finder loads the module straight from
the read-only vendor tree.

The finder is appended to the *end* of ``sys.meta_path`` so that a module
of the same name next to the app (or anywhere on ``sys.path``) still wins.
"""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import sys
from pathlib import Path

from emulator.mocks.base import trace_log

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# device family -> {module name: path relative to the repo root}
VENDOR_MODULES: dict[str, dict[str, str]] = {
    "inky_frame": {
        "inky_helper": "vendor/inky-frame/examples/inkylauncher/inky_helper.py",
    },
}


class VendorModuleFinder(importlib.abc.MetaPathFinder):
    """Meta-path finder mapping top-level module names to vendor files."""

    def __init__(self, modules: dict[str, Path]):
        self.modules = dict(modules)

    def find_spec(self, fullname, path=None, target=None):
        file = self.modules.get(fullname)
        if file is None or not file.is_file():
            return None
        # Don't write __pycache__ into the read-only vendor tree.
        loader = _NoBytecodeLoader(fullname, str(file))
        trace_log("vendor", f"import {fullname} -> {file}")
        return importlib.util.spec_from_file_location(fullname, str(file), loader=loader)


class _NoBytecodeLoader(importlib.machinery.SourceFileLoader):
    def set_data(self, path, data, *, _mode=0o666):
        return  # never cache bytecode next to vendor sources


def install_vendor_modules(family: str) -> VendorModuleFinder | None:
    """Install a finder for the vendor helper modules of ``family``."""
    entries = VENDOR_MODULES.get(family)
    if not entries:
        return None
    for finder in sys.meta_path:
        if isinstance(finder, VendorModuleFinder):
            sys.meta_path.remove(finder)
            break
    finder = VendorModuleFinder({name: REPO_ROOT / rel for name, rel in entries.items()})
    sys.meta_path.append(finder)
    return finder
