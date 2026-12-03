"""Les 4 lumières du boîtier du Tufty (blanches, réglables en intensité).

Sur le Presto, 7 LEDs de couleur éclairaient le mur ; ici on garde les mêmes
ambiances, mais en intensité seulement : guirlande qui ondule, battement quand
un cadeau attend, flash à l'ouverture, veilleuse douce le soir.
"""
import math
import time

from . import config, sound
from .core import now_ms, rnd

N = 4
_now = [0.0] * N
led_event = None        # (genre, fin en ms, couleur)


def led_event_set(kind, ms, color=None):
    global led_event
    led_event = (kind, time.ticks_add(now_ms(), ms), color)


def update_leds(t, party, night, waiting, card_color):
    global led_event
    if config.CASE_LIGHTS <= 0:
        return
    event = None
    if led_event and time.ticks_diff(led_event[1], now_ms()) > 0:
        event = led_event
    else:
        led_event = None
    targets = []
    for i in range(N):
        if event and event[0] == "flash":
            v = 1.0
        elif event and event[0] == "calm":
            v = 0.15
        elif sound.song_name:
            # chaque note allume une lumière de plus
            beat = max(0.0, 1 - time.ticks_diff(now_ms(), sound.note_at) / 300)
            v = 0.2 + 0.8 * beat if (sound.note_count + i) % N == 0 else 0.2
        elif card_color:
            v = 0.55 + 0.2 * math.sin(t * 2 + i * 0.8)
        elif party:
            # fête : une vague rapide, avec des scintillements
            v = 0.5 + 0.5 * math.sin(t * 4 - i * 1.6)
            if rnd() < 0.03:
                v = 1.0
        elif night:
            v = 0.06 + 0.02 * math.sin(t * 0.7 + i)
        else:
            # guirlande : une onde lente qui passe d'une lumière à l'autre
            v = 0.3 + 0.2 * math.sin(t * 0.9 - i * 1.3) + 0.04 * (rnd() - 0.5)
            if waiting:
                # battement de coeur : « une surprise t'attend ! »
                beat = max(0.0, math.sin(t * 2.2)) ** 6
                v = max(v, 0.3 + 0.7 * beat)
        targets.append(max(0.0, min(1.0, v)))
    speed = 0.7 if event and event[0] == "flash" else 0.3
    for i in range(N):
        _now[i] += (targets[i] - _now[i]) * speed
    k = config.CASE_LIGHTS
    badge.caselights(_now[0] * k, _now[1] * k, _now[2] * k, _now[3] * k)   # noqa: F821
