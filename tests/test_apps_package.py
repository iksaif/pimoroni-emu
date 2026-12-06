"""Demo apps by name (emulator.apps): the lookup used by --list-apps and by
the pimoroni-emulator-apps package."""

import subprocess
import sys
from pathlib import Path

from emulator import apps

REPO_APPS = Path(__file__).resolve().parents[1] / "apps"


def test_apps_root_is_repo_apps_in_a_clone():
    assert apps.apps_root() == REPO_APPS


def test_resolve_file_dir_and_main_entry_points():
    assert apps.resolve_app("tufty/hello_badge") == REPO_APPS / "tufty/hello_badge.py"
    assert apps.resolve_app("tufty/hello_badge.py") == REPO_APPS / "tufty/hello_badge.py"
    assert apps.resolve_app("wifi_health_tufty") == REPO_APPS / "wifi_health_tufty/__init__.py"
    assert apps.resolve_app("on_this_day") == REPO_APPS / "on_this_day/main.py"


def test_resolve_rejects_unknown_and_paths():
    assert apps.resolve_app("nope") is None
    assert apps.resolve_app("") is None
    assert apps.resolve_app("/etc/passwd") is None
    assert apps.resolve_app("../README") is None


def test_list_apps_lists_apps_once_and_skips_helpers():
    names = apps.list_apps()
    assert "tufty/hello_badge" in names
    assert "wifi_health_tufty" in names
    assert names.count("wifi_health") == 1
    assert "presto/icons" not in names  # imported by presto/on_this_day.py
    assert not any(n.startswith("wifi_health/") or "/noel" in n for n in names)
    assert all(apps.resolve_app(n) is not None for n in names)


def test_cli_list_apps():
    out = subprocess.run([sys.executable, "-m", "emulator", "--list-apps"],
                         capture_output=True, text=True, check=True).stdout
    assert "presto/touch_demo" in out.split()
