"""Tests for apps/village_noel_tufty (the advent calendar ported to the Tufty 2350).

As for the Presto version, the app runs for real in the emulator (headless), in
a temporary copy whose noel/config.py is set to a preview date, hour and
weather, so every scenario is reproducible and needs no network. Button
presses are scripted by replacing core.pressed() with a {frame: [buttons]} table.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "apps" / "village_noel_tufty"


def make_app(tmp_path, date, hour, weather, opened=(), presses=None, save_in_preview=False, save=True):
    """Copy the app into tmp_path/app with a preview config; returns the entry script."""
    app = tmp_path / "app"
    shutil.copytree(APP_DIR, app, ignore=shutil.ignore_patterns("__pycache__"))
    entry = app / "__init__.py"         # it finds its own folder (the copy) through __file__
    state = tmp_path / "state.json"
    season = date[0] if date[1] > 1 else date[0] - 1
    state.write_text(json.dumps({"season": season, "opened": list(opened)}))

    cfg = app / "noel" / "config.py"
    s = cfg.read_text()
    s = s.replace("PREVIEW_DATE = None", "PREVIEW_DATE = %r" % (tuple(date),))
    s = s.replace("PREVIEW_HOUR = None", "PREVIEW_HOUR = %r" % hour)
    s = s.replace("PREVIEW_WEATHER = None", "PREVIEW_WEATHER = %r" % weather)
    s = s.replace('STATE_FILE = "noel_state.json"', "STATE_FILE = %r" % str(state))
    s = s.replace("SKY_API = True", "SKY_API = False")      # no network in tests
    if not save:
        s = s.replace("SAVE_PROGRESS = True", "SAVE_PROGRESS = False")
    cfg.write_text(s)

    if presses:
        core = app / "noel" / "core.py"
        s = core.read_text()
        old = "    return {name for name, b in BUTTONS if badge.pressed(b)}     # noqa: F821\n"
        assert old in s
        s = s.replace(old, "    global _n\n    _n += 1\n    return set(%r.get(_n, ()))\n" % (presses,))
        s = s.replace("def pressed():", "_n = 0\n\n\ndef pressed():")
        core.write_text(s)
    if save_in_preview:
        storage = app / "noel" / "storage.py"
        guard = "    if not path or config.PREVIEW_DATE:\n"
        storage.write_text(storage.read_text().replace(guard, "    if not path:\n"))
    return entry


def emulate(script, frames, autosave=None):
    cmd = [sys.executable, "-m", "emulator", "--device", "tufty", "--headless", "--max-frames", str(frames)]
    if autosave:
        cmd += ["--autosave", str(autosave)]
    result = subprocess.run(cmd + [str(script)], cwd=ROOT, capture_output=True, text=True, timeout=180)
    return result.stdout + result.stderr


def run_emulator(script, frames, autosave=None):
    out = emulate(script, frames, autosave)
    assert "Traceback" not in out and "App error" not in out and "ERROR" not in out, out
    rendered = re.search(r"Rendered (\d+) frames", out)
    assert rendered and int(rendered.group(1)) >= frames, out
    return out


@pytest.mark.parametrize("date,hour,weather,opened", [
    ((2026, 12, 24), 22, "clair", range(1, 25)),        # full village, clear night: stars, moon, aurora
    ((2026, 12, 10), 11, "neige", range(1, 10)),        # snowy day, a present waiting
    ((2026, 11, 28), 17, "brouillard", ()),             # before December: locked present, fog, dusk
    ((2026, 12, 25), 21, "orage", range(1, 25)),        # Christmas party under a storm
    ((2026, 12, 15), 8.6, "pluie", range(1, 15)),       # sunrise in the rain
])
def test_scenarios_run_without_errors(tmp_path, date, hour, weather, opened):
    run_emulator(make_app(tmp_path, date, hour, weather, opened), 30)


def test_open_present_read_card_and_reread_with_cursor(tmp_path):
    # A opens the present; day 10 is a challenge (no answer to reveal), so the next A closes the card.
    # UP twice selects day 9 in the star bar, A re-reads it, B closes it; then B (sky) and C (sparkles).
    presses = {10: ["A"], 40: ["A"], 50: ["UP"], 53: ["UP"], 56: ["A"], 70: ["B"], 75: ["B"], 80: ["C"], 82: ["C"]}
    script = make_app(tmp_path, (2026, 12, 10), 11, "clair", range(1, 10), presses=presses, save_in_preview=True)
    run_emulator(script, 90)
    saved = json.loads((tmp_path / "state.json").read_text())
    assert 10 in saved["opened"]


def test_locked_present_before_december(tmp_path):
    script = make_app(tmp_path, (2026, 11, 28), 12, "clair", presses={10: ["A"], 20: ["UP"], 25: ["A"]},
                      save_in_preview=True)
    run_emulator(script, 40)
    assert json.loads((tmp_path / "state.json").read_text())["opened"] == []


def test_without_saving_past_days_are_open(tmp_path):
    # SAVE_PROGRESS = False: on the 10th, days 1..9 count as opened, nothing is written
    script = make_app(tmp_path, (2026, 12, 10), 11, "clair", (), presses={10: ["A"], 40: ["A"]}, save=False)
    run_emulator(script, 50)
    assert json.loads((tmp_path / "state.json").read_text())["opened"] == []


def test_village_fills_the_wide_screen(tmp_path):
    """The Tufty is 320 px wide: sky, mountains and snow must reach both edges (no black bands)."""
    from PIL import Image

    frames = tmp_path / "frames"
    run_emulator(make_app(tmp_path, (2026, 12, 24), 12, "clair", range(1, 25)), 20, autosave=frames)
    im = Image.open(sorted(frames.glob("frame_*.png"))[-1]).convert("RGB")
    assert im.size == (320, 240)
    for x in (0, 1, 318, 319):
        for y in (60, 150, 200):          # sky, mountains, snow
            assert sum(im.getpixel((x, y))) > 60, (x, y, im.getpixel((x, y)))


def test_pure_functions(tmp_path):
    """Astronomy, dates, text wrapping and sprite run merging, checked inside the emulator."""
    script = make_app(tmp_path, (2026, 11, 28), 12, "clair")
    check = script.parent / "check.py"
    check.write_text('''
import sys
sys.path.insert(0, %r)
from noel import astro, dates, gfx, config

config.LATITUDE, config.LONGITUDE = 48.8566, 2.3522
n = astro.days_j2000(2026, 11, 28, 16 + 25 / 60 + 18 / 3600)
alt, az = astro.altaz(0.5604987877 * 15 * astro.RAD, 0.84345205 * astro.RAD, n)
assert abs(alt - 24.51) < 0.05 and abs(az - 119.82) < 0.05, (alt, az)

assert dates.days_until_christmas(2026, 11, 28) == 27
assert dates.season_of(2027, 1, 3) == 2026

# the badge fonts have no non-breaking space: wrap() must give back plain spaces
lines = gfx.wrap("Qu'est-ce qui monte toujours et ne redescend jamais ?", 120, gfx.MEDIUM)
assert all(gfx.text_w(line, gfx.MEDIUM) <= 120 for line in lines), lines
assert not lines[-1].startswith("?") and all("\\u00a0" not in line for line in lines), lines

# the sky is projected across the whole 320 px screen, centred on it
assert astro.sky_xy(30, 180)[0] == 160
assert astro.sky_xy(30, 180 - 140)[0] < 40 and astro.sky_xy(30, 180 + 140)[0] > 280
print("CHECKS OK")
''' % str(script.parent))
    out = emulate(check, 1)
    assert "CHECKS OK" in out, out
