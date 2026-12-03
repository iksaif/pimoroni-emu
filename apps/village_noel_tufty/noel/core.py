"""Le matériel (Tufty 2350 : écran, boutons, lumières, horloge) et quelques outils de base.

On dessine avec badgeware : `img.pen = couleur`, puis `img.rectangle(...)`,
`img.circle(...)`, `img.text(...)`... dans une `image`.

Deux images :
- BACK, hors écran : le décor fixe, redessiné seulement quand il change ;
- screen, l'écran : à chaque image, on y recopie BACK puis on dessine par-dessus
  ce qui bouge.
`img` est l'image où dessinent en ce moment les fonctions du village (app.py
choisit l'une ou l'autre) : elles la lisent par `core.img`.

Coordonnées de l'écran, 320x240. Le village (maison, sapins, lampadaire...) est
au milieu ; le ciel, les montagnes, la forêt et la neige vont d'un bord à l'autre.
"""
import math
import time

import machine

try:
    from micropython import native  # compile en code machine les fonctions appelées à chaque image
except ImportError:
    def native(fn):
        return fn


badge.mode(HIRES | VSYNC)       # noqa: F821  (builtins badgeware) : 320x240
badge.default_clear = None      # noqa: F821  on redessine tout l'écran à chaque image

SCREEN_W, SCREEN_H = 320, 240
SCENE_H = 221                   # sous cette ligne : la barre d'étoiles

BACK = image(SCREEN_W, SCREEN_H)    # noqa: F821  le décor fixe
img = screen                        # noqa: F821  l'image où l'on dessine en ce moment
machine_rtc = machine.RTC()     # l'horloge du RP2350 (l'horloge à pile, c'est `rtc`, de badgeware)


def set_brightness(value):
    try:
        display.backlight(value)    # noqa: F821
    except Exception:
        pass


def mix(a, b, f):
    """Mélange de deux couleurs (r, g, b) : f = 0 donne a, f = 1 donne b."""
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


# ─── Boutons ─────────────────────────────────────────────────────
# A, B, C sous l'écran ; UP et DOWN sur le côté. HOME ramène au menu (géré
# par le firmware). badge.poll() est appelé par la boucle de badgeware.
BUTTONS = (("A", BUTTON_A), ("B", BUTTON_B), ("C", BUTTON_C),     # noqa: F821
           ("UP", BUTTON_UP), ("DOWN", BUTTON_DOWN))              # noqa: F821


def pressed():
    """Les boutons qui viennent d'être enfoncés : ensemble de "A", "B", "C", "UP", "DOWN"."""
    return {name for name, b in BUTTONS if badge.pressed(b)}     # noqa: F821


def poll():
    badge.poll()                                                  # noqa: F821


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
