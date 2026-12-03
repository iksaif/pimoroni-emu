"""Les habitants du village : sapins, maison, lampadaire, animaux, train, traîneau.
"""
import math

from . import core, env
from .colors import (
    BOW_RED,
    CANDY,
    DOOR,
    GLOW,
    GOLD,
    GREY,
    LAMP,
    LIGHT_COLORS,
    OUTLINE,
    RAIL,
    RAIL_SLEEPER,
    SMOKE,
    SMOKE_LIGHT,
    TREE,
    TREE_LIGHT,
    TRUNK,
    WARM,
    WHITE,
    YELLOW,
)
from .core import SCREEN_W, SIN256, native
from .events import EV, ev
from .gfx import circ, draw_spark, draw_sprite, draw_star, rect, tri
from .sprites import (
    BAUBLES,
    BIG_TREE_X0,
    BIG_TREE_Y0,
    CANDY_CANES,
    GARLAND,
    GIFT_PALS,
    P_CAT,
    P_DEER,
    P_FOX,
    P_HOUSE,
    P_LOCO,
    P_OWL,
    P_RABBIT,
    P_SLED,
    P_SLEIGH,
    P_SNOWMAN,
    P_TREE,
    P_WHITE_TREE,
    RUNS_BIG_TREE,
    RUNS_CAT,
    RUNS_CAT_SWISH,
    RUNS_DEER,
    RUNS_FOX_RUN,
    RUNS_FOX_SIT,
    RUNS_GIFT,
    RUNS_HOUSE,
    RUNS_LOCO,
    RUNS_OWL,
    RUNS_RABBIT,
    RUNS_SLED,
    RUNS_SLEIGH,
    RUNS_SMALL_TREE,
    RUNS_SNOWMAN,
    RUNS_SNOWMAN_BARE,
    RUNS_WAGON,
    SMALL_TREE_X0,
    SMALL_TREE_Y0,
    STRING_LIGHTS,
    TINSEL,
    WAGON_COLORS,
)


def draw_shooting_star(p):
    img = core.img
    k = EV["seed"]
    sx = 70 + (k * 73) % 140
    sy = 52 + (k * 37) % 28
    x = sx + p * 70
    y = sy + p * 25
    for i in range(8):
        f = i / 8
        img.pen = WHITE if i < 2 else (env.SNOW_SHADE if i < 5 else GREY)
        img.put(int(x - f * 24), int(y - f * 8.5))
    rect(x - 1, y - 1, 2, 2, WHITE)


def draw_sleigh(p, t):
    img = core.img
    x = int(SCREEN_W + 30 - p * (SCREEN_W + 120))
    y = int(86 + math.sin(t * 2) * 4)
    frame = int(t * 6) % 2
    for i, dx in enumerate((0, 16)):
        draw_sprite(RUNS_DEER[(frame + i) % 2], x + dx, y + 3 + (frame if i else 1 - frame), P_DEER)
    img.pen = GOLD
    img.line(x + 10, y + 9, x + 34, y + 11)
    draw_sprite(RUNS_SLEIGH, x + 32, y, P_SLEIGH)


def draw_big_tree(have, t):
    img = core.img
    P_TREE["w"], P_TREE["S"] = env.SNOW, env.SNOW_SHADE
    draw_sprite(RUNS_BIG_TREE, BIG_TREE_X0, BIG_TREE_Y0, P_TREE)
    if have(7):
        # guirlandes dorées en festons
        img.pen = GOLD
        for x, y in TINSEL:
            img.put(x, y)
        # sucres d'orge
        for cx, cy in CANDY_CANES:
            rect(cx, cy, 1, 5, WHITE)
            rect(cx, cy + 1, 1, 1, CANDY)
            rect(cx, cy + 3, 1, 1, CANDY)
            rect(cx + 1, cy - 1, 1, 1, CANDY)
            rect(cx + 2, cy, 1, 1, WHITE)
        for i, (x, y) in enumerate(GARLAND):
            c = LIGHT_COLORS[i % len(LIGHT_COLORS)]
            circ(x, y, 3, OUTLINE)
            circ(x, y, 2, c)
            img.pen = WHITE
            img.put(x - 1, y - 1)
    if have(10):
        draw_star(72, 104, 10, OUTLINE)
        draw_star(72, 104, 8, GOLD)
        draw_star(71, 102, 3, color.rgb(255, 245, 190))
    if have(23):
        for (gx, gy), pal in zip(((85, 199), (41, 200), (62, 206)), GIFT_PALS):
            draw_sprite(RUNS_GIFT, gx, gy, pal)


def draw_house(have, t):
    img = core.img
    if have(9):
        rect(135, 127, 10, 20, OUTLINE)
        rect(136, 128, 8, 18, color.rgb(150, 70, 55))
        for by in (131, 136, 141):
            rect(136, by, 8, 1, color.rgb(110, 50, 40))
            rect(139 + (by % 2) * 2, by - 4, 1, 4, color.rgb(110, 50, 40))
        rect(134, 125, 12, 4, env.SNOW)
    P_HOUSE["w"], P_HOUSE["S"] = env.SNOW, env.SNOW_SHADE
    draw_sprite(RUNS_HOUSE[bool(have(3))], 94, 118, P_HOUSE)
    if have(15):
        circ(126, 180, 6, OUTLINE)
        circ(126, 180, 5, TREE)
        circ(124, 178, 2, TREE_LIGHT)
        circ(126, 180, 2, DOOR)
        tri(123, 183, 129, 183, 126, 187, BOW_RED)
        for bx, by in ((122, 177), (130, 178), (126, 175)):
            img.pen = BOW_RED
            img.put(bx, by)


def draw_cat(t):
    # le chat noir, assis sur la pente du toit
    draw_sprite(RUNS_CAT_SWISH if ev("chat") is not None and int(t * 4) % 2 else RUNS_CAT, 109, 119, P_CAT)


@native
def draw_smoke(t):
    img = core.img
    circle = img.circle
    sin256 = SIN256
    base = core.T_MS * 256 // 4545            # un tour toutes les ~4,5 s
    for i in range(4):
        p = (base + i * 64) & 255         # 0..255 : de la cheminée jusqu'en haut
        sx = 140 + (sin256[(p * 4 + i * 40) & 255] * 4 >> 8) + (p * 10 >> 8)
        sy = 121 - (p * 40 >> 8)
        sr = 2 + (p * 4 >> 8)
        img.pen = SMOKE
        circle(sx, sy, sr)
        img.pen = SMOKE_LIGHT
        circle(sx - sr * 3 // 10, sy - sr * 3 // 10, sr >> 1)


def draw_tree_twinkle(have, t):
    """Une seule ampoule du sapin scintille, et l'étoile brille de temps en temps."""
    if have(7):
        x, y = GARLAND[int(t * 0.8) % len(GARLAND)]
        circ(x, y, 2, WHITE)
    if have(10) and (t % 9.0) < 0.5:
        draw_spark(79, 97)


def draw_string_lights(t):
    img = core.img
    img.pen = OUTLINE
    for i in range(len(STRING_LIGHTS) - 1):
        a, b = STRING_LIGHTS[i], STRING_LIGHTS[i + 1]
        img.line(a[0], a[1], b[0], b[1])
    for i, (x, y) in enumerate(STRING_LIGHTS):
        on = True
        c = LIGHT_COLORS[i % len(LIGHT_COLORS)] if on else GREY
        rect(x - 2, y + 1, 4, 5, OUTLINE)
        rect(x - 1, y + 2, 2, 3, c)
        if on:
            img.pen = WHITE
            img.put(x - 1, y + 2)


def draw_lamp(have, t):
    if env.LIGHT < 0.7:
        circ(188, 136, 11, GLOW)
    rect(186, 138, 5, 57, OUTLINE)
    rect(187, 138, 3, 56, LAMP)
    rect(182, 193, 13, 5, OUTLINE)
    rect(183, 194, 11, 3, LAMP)
    rect(182, 130, 13, 11, OUTLINE)
    rect(183, 131, 11, 9, LAMP)
    rect(185, 132, 7, 7, YELLOW)
    rect(185, 132, 2, 2, WHITE)
    tri(178, 132, 188, 124, 199, 132, OUTLINE)
    tri(180, 131, 188, 125, 197, 131, LAMP)
    rect(181, 129, 15, 2, env.SNOW)
    # un petit noeud rouge sur le poteau
    tri(188, 160, 183, 157, 183, 163, BOW_RED)
    tri(188, 160, 193, 157, 193, 163, BOW_RED)
    if have(14):
        draw_sprite(RUNS_OWL["open"], 182, 111, P_OWL)


def draw_owl_event():
    op = ev("chouette")
    if op is None:
        return
    face = "open"
    if 0.1 < op < 0.2 or 0.75 < op < 0.85:
        face = "blink"
    elif 0.3 < op < 0.6:
        face = "look"
    draw_sprite(RUNS_OWL[face], 182, 111, P_OWL)


def draw_snowman(have, t):
    img = core.img
    x0, y0 = 213, 164
    cp = ev("coucou")
    wave = int(math.sin(cp * math.pi * 6) * 4) if cp is not None else 0
    img.pen = TRUNK
    img.line(x0 + 5, y0 + 19, x0 - 5, y0 + 12)
    img.line(x0 - 2, y0 + 14, x0 - 5, y0 + 16)
    img.line(x0 + 21, y0 + 19, x0 + 31, y0 + 12 + wave)
    img.line(x0 + 28, y0 + 14 + wave, x0 + 31, y0 + 16 + wave)
    P_SNOWMAN["w"], P_SNOWMAN["s"] = WHITE, env.SNOW_SHADE
    draw_sprite(RUNS_SNOWMAN if have(12) else RUNS_SNOWMAN_BARE, x0, y0, P_SNOWMAN)


def draw_small_tree(have, t):
    # un sapin tout blanc de neige, pour changer du grand
    img = core.img
    draw_sprite(RUNS_SMALL_TREE, SMALL_TREE_X0, SMALL_TREE_Y0, P_WHITE_TREE)
    if have(17):
        for x, y, c in BAUBLES:
            circ(x, y, 3, OUTLINE)
            circ(x, y, 2, c)
            img.pen = WHITE
            img.put(x - 1, y - 1)


def draw_fox(t):
    fp = ev("renard")
    if fp is None or fp > 0.97:
        draw_sprite(RUNS_FOX_SIT, 242, 201, P_FOX)
        return
    if fp < 0.35:
        x = int(240 + fp / 0.35 * (SCREEN_W + 20 - 240))
    elif fp < 0.6:
        return
    else:
        x = int(-26 + (fp - 0.6) / 0.37 * 268)
    draw_sprite(RUNS_FOX_RUN[int(t * 8) % 2], x, 205, P_FOX)


def draw_sled():
    P_SLED["w"] = env.SNOW
    draw_sprite(RUNS_SLED, 98, 203, P_SLED)


def draw_rabbit(t):
    rp = ev("lapin")
    hop = abs(math.sin(rp * 3 * math.pi)) * 5 if rp is not None else 0
    dx = math.sin(rp * math.pi) * 10 if rp is not None else 0
    draw_sprite(RUNS_RABBIT, int(185 + dx), int(200 - hop), P_RABBIT)


TRACK_Y = 218


def draw_track():
    # la voie du petit train jouet, au premier plan
    for x in range(1, SCREEN_W, 5):
        rect(x, TRACK_Y + 1, 3, 2, RAIL_SLEEPER)
    rect(0, TRACK_Y, SCREEN_W, 1, RAIL)


def draw_train(p, t):
    x = int(-90 + p * (SCREEN_W + 110))
    win = WARM if env.LIGHT < 0.55 else color.rgb(170, 210, 240)
    for i, (c, cd) in enumerate(WAGON_COLORS):
        pal = {"k": OUTLINE, "r": c, "q": cd, "w": win, "s": env.SNOW, "e": P_LOCO["e"], "c": P_LOCO["c"]}
        draw_sprite(RUNS_WAGON, x - 15 * (i + 1), TRACK_Y - 8, pal)
    P_LOCO["w"] = win
    draw_sprite(RUNS_LOCO, x, TRACK_Y - 11, P_LOCO)
    for i in range(4):
        q = (t * 1.2 + i / 4) % 1.0
        circ(x + 15 - q * 22, TRACK_Y - 13 - q * 14, 1 + q * 3, SMOKE)


def draw_birds(p, t):
    img = core.img
    flap = int(t * 6) % 2
    img.pen = OUTLINE if env.LIGHT > 0.5 else env.SNOW_SHADE
    for i, (dx, dy) in enumerate(((0, 0), (-9, 4), (-16, -3), (-24, 6), (-30, 1))):
        x = int(-10 + p * (SCREEN_W + 40) + dx)
        y = int(78 + dy + math.sin(t * 2 + i) * 2 + (EV["seed"] % 30))
        wing = -2 if (flap + i) % 2 else 0
        img.line(x - 3, y + wing, x, y + 1)
        img.line(x, y + 1, x + 3, y + wing)
