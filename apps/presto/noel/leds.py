"""Les 7 LEDs à l'arrière, qui projettent une lueur sur le mur.
"""
import math
import time

from . import config, sound
from .core import mix, now_ms, presto, rnd

# Elles projettent une lueur sur le mur : couleurs douces, transitions lentes.
GARLAND_COLORS = [(255, 25, 15), (255, 150, 10), (30, 255, 50), (255, 150, 10)]
NIGHT_COLOR = (255, 90, 15)
FLASH_COLOR = (255, 220, 120)
CALM_COLOR = (40, 80, 255)
_led_now = [[0.0, 0.0, 0.0] for _ in range(7)]
led_event = None        # (genre, fin en ms, couleur)


def led_event_set(kind, ms, color=None):
    global led_event
    led_event = (kind, time.ticks_add(now_ms(), ms), color)


def _garland(pos):
    pos = pos % 1.0 * len(GARLAND_COLORS)
    i = int(pos)
    return mix(GARLAND_COLORS[i], GARLAND_COLORS[(i + 1) % len(GARLAND_COLORS)], pos - i)


def _hsv(h, s, v):
    i = int(h * 6) % 6
    f = h * 6 - int(h * 6)
    p, q, u = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r, g, b = ((v, u, p), (q, v, p), (p, v, u), (p, q, v), (u, p, v), (v, p, q))[i]
    return (r * 255, g * 255, b * 255)


def update_leds(t, party, night, waiting, card_color):
    global led_event
    event = None
    if led_event and time.ticks_diff(led_event[1], now_ms()) > 0:
        event = led_event
    else:
        led_event = None
    targets = []
    for i in range(7):
        if event and event[0] == "flash":
            c, v = FLASH_COLOR, 1.0
        elif event and event[0] == "calm":
            c, v = CALM_COLOR, 0.6
        elif sound.song_name:
            # chaque note allume la guirlande d'un cran
            beat = max(0.0, 1 - time.ticks_diff(now_ms(), sound.note_at) / 300)
            c = _garland((i + sound.note_count) / 7)
            v = 0.35 + 0.65 * beat
        elif card_color:
            c, v = card_color, 0.75 + 0.25 * math.sin(t * 2 + i * 0.5)
        elif party:
            c = _hsv((i / 7 + t * 0.15) % 1.0, 1.0, 1.0)
            v = 1.0
            if rnd() < 0.02:
                c = (255, 255, 255)
        elif night:
            c, v = NIGHT_COLOR, 0.25 + 0.05 * math.sin(t * 0.7 + i)
        else:
            c = _garland(i / 7 + t * 0.04)
            v = 0.6 + 0.15 * math.sin(t * 0.9 + i * 1.3) + 0.08 * (rnd() - 0.5)
            if waiting:
                # battement de coeur doré : « une surprise t'attend ! »
                beat = max(0.0, math.sin(t * 2.2)) ** 6
                c = mix(c, FLASH_COLOR, beat)
                v = max(v, 0.4 + 0.6 * beat)
        targets.append((c[0] * v, c[1] * v, c[2] * v))
    speed = 0.7 if event and event[0] == "flash" else 0.3
    for i in range(7):
        cur = _led_now[i]
        for k in range(3):
            cur[k] += (targets[i][k] - cur[k]) * speed
        presto.set_led_rgb(i, int(cur[0] * config.LED_BRIGHTNESS), int(cur[1] * config.LED_BRIGHTNESS),
                           int(cur[2] * config.LED_BRIGHTNESS))
