"""Le buzzer : petits sons et chansons de Noël (C deux fois de suite).

Le Tufty n'a pas de haut-parleur : sans buzzer piézo branché (config.BUZZER_PIN),
tout ce module est silencieux et les chansons ne se lancent pas.
Séquenceur non bloquant : update_sound() est appelé à chaque image.
"""
import time

from . import config
from .content import SONGS
from .core import now_ms, rnd


class _Buzzer:
    """Un buzzer piézo sur une broche PWM (même idée que pimoroni.Buzzer)."""

    def __init__(self, pin):
        from machine import PWM, Pin
        self.pwm = PWM(Pin(pin))

    def set_tone(self, freq, duty=0.5):
        if freq < 50:
            self.pwm.duty_u16(0)
            return
        self.pwm.freq(int(freq))
        self.pwm.duty_u16(int(65535 * duty))


buzzer = None
if config.BUZZER_PIN is not None:
    try:
        buzzer = _Buzzer(config.BUZZER_PIN)
    except Exception as e:
        print("Pas de buzzer:", e)


def available():
    return buzzer is not None and config.SOUND

_notes = []
_note_end = 0
song_name = None        # titre de la chanson en cours, ou None
song_t0 = 0
note_count = 0          # nombre de notes jouées (pour les LEDs et les notes qui s'envolent)
note_at = 0


def play(seq, name=None):
    global _notes, _note_end, song_name, song_t0
    song_name = name
    song_t0 = now_ms()
    if not available():
        song_name = None
        return
    _notes = []
    for freq, ms in seq:
        _notes.append((freq, ms - 25))
        _notes.append((0, 25))
    _note_end = 0


def stop_sound():
    global _notes, _note_end, song_name
    _notes = []
    _note_end = 0
    song_name = None
    if buzzer:
        buzzer.set_tone(0)


def update_sound():
    global _note_end, song_name, note_count, note_at
    if not _notes and _note_end == 0:
        return
    t = now_ms()
    if time.ticks_diff(t, _note_end) < 0:
        return
    if _notes:
        freq, ms = _notes.pop(0)
        buzzer.set_tone(freq if freq else 0, 0.3)  # (seulement avec un buzzer : voir play())
        _note_end = time.ticks_add(t, ms)
        if freq and song_name:
            note_count += 1
            note_at = t
    else:
        buzzer.set_tone(0)
        _note_end = 0
        song_name = None


# Airs traditionnels, du domaine public. Notation : NOTE:durée (en temps).
def _freq(note):
    n = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[note[0]]
    i = 1
    if note[1] == "#":
        n, i = n + 1, 2
    elif note[1] == "b":
        n, i = n - 1, 2
    midi = 12 * (int(note[i:]) + 1) + n
    return int(440 * 2 ** ((midi - 69) / 12))


def score(text, beat_ms):
    seq = []
    for tok in text.split():
        name, beats = tok.split(":")
        seq.append((0 if name == "-" else _freq(name), int(float(beats) * beat_ms)))
    return seq


_last_song = -1


def toggle_song():
    """C deux fois : une chanson au hasard (jamais deux fois la même), ou stop."""
    global _last_song
    if not available():
        return
    if song_name:
        stop_sound()
        return
    i = int(rnd() * len(SONGS))
    if i == _last_song:
        i = (i + 1) % len(SONGS)
    _last_song = i
    name, beat, notes = SONGS[i]
    play(score(notes, beat), name)


SND_OPEN = [(784, 90), (988, 90), (1175, 90), (1568, 220)]
SND_ANSWER = [(1047, 90), (1319, 180)]
SND_TAP = [(1319, 60)]
SND_PATIENCE = [(523, 120), (392, 200)]
