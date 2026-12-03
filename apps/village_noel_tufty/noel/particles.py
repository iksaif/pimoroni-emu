"""Particules : neige, pluie, étincelles et confettis.

Neige et pluie en entiers (1/16 de pixel) : pas de flottant à chaque image,
c'est beaucoup plus rapide en MicroPython.
"""
import math

from . import core, env
from .colors import GOLD, WHITE, YELLOW
from .core import SCREEN_W, irnd, native, rnd

# flocons : x, y (en 1/16 de pixel), vitesse (1/16 px), balancement, taille
SNOWFLAKES = [[irnd(SCREEN_W) * 16, irnd(240) * 16, 4 + irnd(9), irnd(1024), 1 if irnd(10) < 7 else 2]
              for _ in range(120)]
RAIN = [[irnd(SCREEN_W + 20) * 16, irnd(230) * 16, 64 + irnd(40)] for _ in range(94)]   # x, y, vitesse en 1/16 px


class Sparkle:
    __slots__ = ("x", "y", "vx", "vy", "life", "c", "g")

    def __init__(self):
        self.life = 0


SPARKLES = [Sparkle() for _ in range(60)]


def burst(x, y, n, colors=None, gravity=0.12, speed=2.5):
    colors = colors or [GOLD, YELLOW, WHITE]
    for s in SPARKLES:
        if n <= 0:
            break
        if s.life <= 0:
            a = rnd() * 6.28
            v = 0.5 + rnd() * speed
            s.x, s.y = x, y
            s.vx, s.vy = math.cos(a) * v, math.sin(a) * v - 1.5
            s.life = 25 + int(rnd() * 30)
            s.c = colors[int(rnd() * len(colors))]
            s.g = gravity
            n -= 1


@native
def update_sparkles():
    step = core.STEP
    img = core.img
    rect_ = img.rectangle
    for s in SPARKLES:
        if s.life > 0:
            s.x += s.vx * step
            s.y += s.vy * step
            s.vy += s.g * step
            s.life -= step
            img.pen = s.c
            sz = 2 if s.life > 10 else 1
            rect_(int(s.x), int(s.y), sz, sz)


WOBBLE = [int(math.sin(i * math.pi / 32) * 3) for i in range(64)]   # balancement des flocons


@native
def draw_precip():
    kind = env.FX["precip"]
    if not kind:
        return
    amount = env.FX["amount"]
    step = core.STEP16
    drift16 = int(min(2.5, env.FX["wind"] / 15) * 16)
    if kind == "neige":
        img = core.img
        img.pen = WHITE
        rect_ = img.rectangle
        fall = (11 + int(amount * 13)) * step >> 4      # vitesse de chute selon la quantité
        side = drift16 * 3 * step // 160
        turn = 5 * step >> 4
        wobble = WOBBLE
        flakes = SNOWFLAKES
        for i in range(int(len(flakes) * amount)):
            f = flakes[i]
            f[1] += f[2] * fall >> 4
            f[0] += side
            f[3] += turn
            if f[1] > 3552 or f[0] > 5200:                # 222 et 325 pixels
                f[1] = -32
                f[0] = (irnd(SCREEN_W + 20) - 20) * 16
            sz = f[4]
            rect_((f[0] >> 4) + wobble[(f[3] >> 4) & 63], f[1] >> 4, sz, sz)
    elif kind == "pluie":
        img = core.img
        img.pen = env.RAIN_PEN
        line = img.line
        dx = drift16 * step >> 4
        tail = drift16 >> 3
        drops = RAIN
        for i in range(int(len(drops) * amount)):
            r = drops[i]
            r[1] += r[2] * step >> 4
            r[0] += dx
            if r[1] > 3552:
                r[1] = -96
                r[0] = (irnd(SCREEN_W + 20) - 20) * 16
            x, y = r[0] >> 4, r[1] >> 4
            line(x, y, x - tail, y - 5)
