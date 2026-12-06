"""Demo apps shipped separately in the `pimoroni-emulator-apps` package.

The PyPI package `pimoroni-emulator-apps` installs the repository's `apps/`
directory as `pimoroni_emulator_apps` (no `__init__.py`: it is data, not a
library). From a git clone, `apps/` next to the `emulator/` package is used
instead. Either way the CLI can run a demo by name:

    pimoroni-emulator --list-apps
    pimoroni-emulator tufty/hello_badge
    pimoroni-emulator wifi_health_tufty
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

PACKAGE = "pimoroni_emulator_apps"

# Entry point tried, in order, when a name points at an app directory.
_ENTRY_POINTS = ("__init__.py", "main.py")


def apps_root() -> Path | None:
    """Directory holding the demo apps, or None if they are not available."""
    repo_apps = Path(__file__).resolve().parents[1] / "apps"
    if repo_apps.is_dir():
        return repo_apps
    try:
        spec = importlib.util.find_spec(PACKAGE)
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.submodule_search_locations:
        return None
    return Path(next(iter(spec.submodule_search_locations)))


def resolve_app(name: str) -> Path | None:
    """Resolve a demo app name (`tufty/hello_badge`, `wifi_health_tufty`)
    to the file to run, or None."""
    root = apps_root()
    if root is None or not name or name.startswith(("/", ".")):
        return None
    base = root / name
    if base.suffix == ".py" and base.is_file():
        return base
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if base.is_dir():
        for entry in _ENTRY_POINTS:
            if (base / entry).is_file():
                return base / entry
    return None


def list_apps() -> list[str]:
    """Names accepted by `resolve_app`, sorted."""
    root = apps_root()
    if root is None:
        return []
    names = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if "__pycache__" in rel.parts:
            continue
        parent = p.parent
        if parent != root and any((parent / e).is_file() for e in _ENTRY_POINTS):
            # A file inside an app directory: list the directory once.
            if p.name == next(e for e in _ENTRY_POINTS if (parent / e).is_file()) \
                    and parent.parent == root:
                names.append(parent.relative_to(root).as_posix())
            continue
        if _imported_by_sibling(p):
            continue  # helper module (e.g. presto/icons.py), not an app
        names.append(rel.with_suffix("").as_posix())
    return names


def _imported_by_sibling(path: Path) -> bool:
    mod = path.stem
    needles = (f"import {mod}\n", f"from {mod} import")
    for other in path.parent.glob("*.py"):
        if other != path:
            text = other.read_text(encoding="utf-8", errors="replace")
            if any(n in text for n in needles):
                return True
    return False
