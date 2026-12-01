"""Tests for apps/presto/village_noel (the Presto advent calendar).

The app is run for real in the emulator (headless), in a temporary copy whose
noel/config.py is set to a preview date, hour and weather, so every scenario
is reproducible and needs no network.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parent.parent / "apps" / "presto"


def make_app(tmp_path, date, hour, weather, opened=(), taps=None, save_in_preview=False, save=True):
    """Copy the app into tmp_path with a preview config; returns the entry script."""
    shutil.copy(APP_DIR / "village_noel.py", tmp_path)
    shutil.copytree(APP_DIR / "noel", tmp_path / "noel")
    state = tmp_path / "state.json"
    season = date[0] if date[1] > 1 else date[0] - 1
    state.write_text(json.dumps({"season": season, "opened": list(opened)}))

    cfg = tmp_path / "noel" / "config.py"
    s = cfg.read_text()
    s = s.replace("PREVIEW_DATE = None", "PREVIEW_DATE = %r" % (tuple(date),))
    s = s.replace("PREVIEW_HOUR = None", "PREVIEW_HOUR = %r" % hour)
    s = s.replace("PREVIEW_WEATHER = None", "PREVIEW_WEATHER = %r" % weather)
    s = s.replace('STATE_FILE = "noel_state.json"', "STATE_FILE = %r" % str(state))
    s = s.replace("SKY_API = True", "SKY_API = False")      # no network in tests
    if not save:
        s = s.replace("SAVE_PROGRESS = True", "SAVE_PROGRESS = False")
    cfg.write_text(s)

    if taps:
        # replace the touch screen with scripted taps: {frame: (x, y)}
        app = tmp_path / "noel" / "app.py"
        s = app.read_text()
        s = s.replace(
            "        touch = presto.touch_a\n",
            "        _tp = %r.get(self.frame)\n"
            "        touch = type('T', (), dict(touched=bool(_tp), x=_tp[0] if _tp else 0, y=_tp[1] if _tp else 0))\n"
            % (taps,),
        )
        app.write_text(s)
    if save_in_preview:
        storage = tmp_path / "noel" / "storage.py"
        guard = "    if not path or config.PREVIEW_DATE:\n"
        storage.write_text(storage.read_text().replace(guard, "    if not path:\n"))
    return tmp_path / "village_noel.py"


def emulate(script, frames):
    cmd = [sys.executable, "-m", "emulator", "--device", "presto", "--headless", "--max-frames", str(frames)]
    result = subprocess.run(cmd + [str(script)], cwd=APP_DIR.parent.parent, capture_output=True, text=True,
                            timeout=180)
    return result.stdout + result.stderr


def run_emulator(script, frames):
    out = emulate(script, frames)
    assert "Traceback" not in out and "App error" not in out, out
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


def test_open_present_then_read_card_and_sing(tmp_path):
    # frame 20: tap the present; frame 50: tap the card (shows the answer), frame 60: close it;
    # frames 70 and 72: double tap on the sky starts a Christmas song
    taps = {20: (122, 178), 50: (120, 120), 60: (120, 120), 70: (60, 90), 72: (60, 90)}
    script = make_app(tmp_path, (2026, 12, 10), 11, "clair", range(1, 10), taps=taps, save_in_preview=True)
    run_emulator(script, 90)
    saved = json.loads((tmp_path / "state.json").read_text())
    assert 10 in saved["opened"]


def test_without_saving_past_days_are_open(tmp_path):
    # SAVE_PROGRESS = False (or no microSD card): on the 10th, days 1..9 count as opened
    taps = {20: (122, 178), 50: (120, 120)}
    script = make_app(tmp_path, (2026, 12, 10), 11, "clair", (), taps=taps, save=False)
    run_emulator(script, 70)
    assert json.loads((tmp_path / "state.json").read_text())["opened"] == []      # nothing written


def test_pure_functions(tmp_path):
    """Astronomy, dates, text wrapping and sprite run merging, checked inside the emulator."""
    make_app(tmp_path, (2026, 11, 28), 12, "clair")
    (tmp_path / "check.py").write_text('''
from noel import astro, dates, gfx

# Saturn seen from Paris on 2026-11-28 16:25:18 UTC: 24.51 deg high, azimuth 119.82 (visibleplanets.dev)
from noel import config
config.LATITUDE, config.LONGITUDE = 48.8566, 2.3522
n = astro.days_j2000(2026, 11, 28, 16 + 25 / 60 + 18 / 3600)
alt, az = astro.altaz(0.5604987877 * 15 * astro.RAD, 0.84345205 * astro.RAD, n)
assert abs(alt - 24.51) < 0.05 and abs(az - 119.82) < 0.05, (alt, az)

# MicroPython on the Presto uses 32-bit floats: time must stay precise to the minute there
import struct
def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]
n = astro.days_j2000(2026, 11, 29, 15.5)
assert abs(n) < 20000 and abs(f32(n) - n) * 1440 < 2, n
assert abs((astro.sidereal_deg(f32(n)) - astro.sidereal_deg(n) + 180) % 360 - 180) < 0.5

assert dates.days_until_christmas(2026, 11, 28) == 27
assert dates.days_until_christmas(2026, 12, 26) == 364
assert dates.is_party(12, 25) and dates.is_party(1, 6) and not dates.is_party(1, 7)
assert dates.season_of(2027, 1, 3) == 2026
assert dates.paris_offset(2026, 7, 1) == 2 and dates.paris_offset(2026, 12, 1) == 1

lines = gfx.wrap("Qu'est-ce qui monte toujours et ne redescend jamais ?", 120, 2)
assert all(gfx.text_w(line, 2) <= 120 for line in lines) and not lines[-1].startswith("?")

runs = gfx.sprite_runs(("kk", "kk", ".w"))
assert (0, 0, 2, 2, "k") in runs and (1, 2, 1, 1, "w") in runs     # same span on 2 rows -> one rectangle
print("CHECKS OK")
''')
    out = emulate(tmp_path / "check.py", 1)
    assert "CHECKS OK" in out, out
