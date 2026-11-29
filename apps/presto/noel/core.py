"""Le matériel (Presto, écran, buzzer, horloge) et quelques outils de base.

Tout le reste du programme importe l'écran d'ici : il n'y a qu'un seul Presto.
"""
import math
import time

import machine
from presto import Buzzer, Presto

try:
    from micropython import native  # compile en code machine les fonctions appelées à chaque image
except ImportError:
    def native(fn):
        return fn


presto = Presto()                     # 2 calques en 240x240 (agrandi en 480x480 par l'écran)
display = presto.display
WIDTH, HEIGHT = display.get_bounds()
display.set_font("bitmap8")
buzzer = Buzzer(43)
rtc = machine.RTC()


def pen(r, g, b):
    return display.create_pen(r, g, b)


def mix(a, b, f):
    """Mélange de deux couleurs (r, g, b) : f = 0 donne a, f = 1 donne b."""
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


# ─── Hasard (pas de module random sur certains firmwares) ────────
_seed = 20261225
_iseed = 12345


def rnd():
    """Nombre aléatoire entre 0 et 1."""
    global _seed
    _seed = (_seed * 1103515245 + 12345) & 0x7FFFFFFF
    return (_seed >> 8) / 8388608.0


def irnd(n):
    """Entier aléatoire 0..n-1, sans flottant (rapide en MicroPython)."""
    global _iseed
    _iseed = (_iseed * 1103515245 + 12345) & 0x7FFFFFFF
    return (_iseed >> 8) % n


# ─── Temps ───────────────────────────────────────────────────────
# sin(i * 2π / 256) * 256 : pour animer sans calcul flottant à chaque image
SIN256 = [int(math.sin(i * math.pi / 128) * 256) for i in range(256)]

# Horloge de l'image en cours, mise à jour par la boucle principale.
# Les animations s'en servent au lieu de compter les images.
T_MS = 0        # millisecondes depuis le démarrage (entier)
STEP = 1.0      # temps écoulé depuis l'image précédente (1 = 1/30 s)
STEP16 = 16     # idem, en 1/16 (pour les calculs en entiers)


def now_ms():
    return time.ticks_ms()
