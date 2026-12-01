"""Le paysage : ciel, soleil, lune, étoiles, nuages, montagnes, forêt et sol.
"""
import math
import time

from . import core, env
from .astro import PLANET_POINTS, SKY_POINTS
from .colors import (
    AURORA_1,
    AURORA_2,
    AURORA_3,
    ICE,
    ICE_DARK,
    MOON_GLOW,
    OUTLINE,
    SKY_FLASH,
    STONE,
    WARM,
    WHITE,
    YELLOW,
)
from .core import SIN256, WIDTH, display, mix, native, now_ms, pen, rnd
from .env import NIGHT_SKY
from .gfx import PAL_SKY, TWINKLE_MID_RUNS, circ, draw_sprite, ellipse, rect, tri

# Montagnes au loin : (sommet x, sommet y, demi-largeur)
MOUNTAINS = [(15, 140, 50), (70, 126, 48), (128, 146, 44), (180, 122, 50), (235, 136, 46)]
HILL_PEAKS = [(40, 166, 62), (140, 170, 72), (222, 163, 56)]
PINES = []
_x = -4
while _x < 244:
    PINES.append((_x, 8 + int(rnd() * 9)))
    _x += 6 + int(rnd() * 6)
GLINTS = [(int(rnd() * 240), 193 + int(rnd() * 26), rnd() * 6.28) for _ in range(26)]
SUN_RAYS = [(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)) for i in range(8)]
CLOUDS = [[rnd() * 280 - 40, 54 + rnd() * 26, 0.7 + rnd() * 0.5, 0.08 + rnd() * 0.12] for _ in range(7)]
_flash_until = 0
_next_flash = 0


def veiled(alt):
    """Derrière les nuages : on le dessine par-dessus, comme une tache claire."""
    return env.VEIL > 0.45 and alt > 4


def draw_sun(t):
    if not env.SUN_POS or env.LIGHT <= 0.02:
        return
    x, y = env.SUN_POS
    if env.VEIL > 0.45:
        # soleil voilé : un disque pâle et diffus, sans rayons
        circ(x, y, 12, env.SUN_GLOW)
        circ(x, y, 8, env.SUN_CORE)
        return
    circ(x, y, 13, env.SUN_GLOW)
    display.set_pen(env.SUN_CORE)
    a = t * 0.05
    ray = 16 - int(env.VEIL * 8)        # rayons plus courts quand c'est un peu nuageux
    for cx, cy in SUN_RAYS:
        ca, sa = math.cos(a), math.sin(a)
        dx, dy = cx * ca - cy * sa, cx * sa + cy * ca
        display.line(int(x + dx * 11), int(y + dy * 11), int(x + dx * ray), int(y + dy * ray))
    circ(x, y, 8, env.SUN_CORE)


def cloud_count():
    n = int(env.FX["cloud"] * len(CLOUDS) + 0.5)
    if env.FX["precip"] or env.FX["storm"]:
        n = max(n, 5)
    return n


CLOUD_SPEED = [0] * 7      # vitesse de chaque nuage, en millièmes de pixel par ms


def set_wind(wind):
    """Vitesse des nuages selon le vent (km/h), en millièmes de pixel par ms."""
    for i, c in enumerate(CLOUDS):
        CLOUD_SPEED[i] = int(c[3] * 4 * (0.5 + wind / 20) * 1000)


def cloud_x(i):
    return (int(CLOUDS[i][0]) + core.T_MS * CLOUD_SPEED[i] // 1000000 + 60) % 320 - 60


def _cloud_shape(c):
    k, y = c[2], int(c[1])
    return (tuple((int(dx * k), y + int(dy * k), int(r * k)) for dx, dy, r in ((8, 0, 7), (18, -5, 9), (29, 0, 7))),
            (int(6 * k), y, int(25 * k), int(7 * k)))


CLOUD_SHAPES = [_cloud_shape(c) for c in CLOUDS]


@native
def draw_clouds(t):
    set_pen = display.set_pen
    circle = display.circle
    rect_ = display.rectangle
    for i in range(cloud_count()):
        x = cloud_x(i)
        circles, (rx, ry, rw, rh) = CLOUD_SHAPES[i]
        for pen_, off in ((env.CLOUD_SHADE, 2), (env.CLOUD_PEN, 0)):
            set_pen(pen_)
            for dx, cy, r in circles:
                circle(x + dx, cy + off, r)
            rect_(x + rx, ry + off, rw, rh)


def draw_lightning(t):
    global _flash_until, _next_flash
    now = now_ms()
    if time.ticks_diff(now, _next_flash) > 0:
        _flash_until = time.ticks_add(now, 160)
        _next_flash = time.ticks_add(now, 6000 + int(rnd() * 9000))
    if time.ticks_diff(_flash_until, now) > 0:
        c = CLOUDS[0]
        x, y = int(cloud_x(0) + 18 * c[2]), int(c[1] + 6)
        rect(0, 0, WIDTH, 116, SKY_FLASH)
        display.set_pen(YELLOW)
        for dx, dy in ((-6, 12), (8, 10), (-7, 14), (6, 12)):
            display.line(x, y, x + dx, y + dy)
            x, y = x + dx, y + dy


FOG_BANKS = [[rnd() * 240, 176 + rnd() * 14, 30 + rnd() * 30, 0.05 + rnd() * 0.08] for _ in range(6)]


def draw_fog(t):
    # Nappes de brume qui glissent lentement devant la forêt
    for b in FOG_BANKS:
        x = (b[0] + t * b[3] * 4 + b[2]) % (240 + 2 * b[2]) - b[2]
        ellipse(x, b[1], int(b[2]), 5, env.FOG_PEN)


FAR_RANGE = [(-5, 136, 42), (45, 128, 40), (100, 118, 46), (152, 132, 40), (205, 124, 44), (250, 134, 40)]
VILLAGE_LIGHTS = [(58, 186), (63, 184), (98, 188), (124, 185), (129, 187),
                  (176, 183), (182, 186), (203, 188), (226, 185)]


def _round_peak(py, hw, base, r):
    """Géométrie d'un sommet arrondi : (pente, haut du tronc, centre du cercle).

    Le cercle de rayon r est tangent aux deux flancs ; on coupe la pointe
    au point de tangence, ce qui donne un sommet tout rond.
    """
    sl = hw / (base - py)
    k2 = 1 + sl * sl
    yc = r * math.sqrt(k2) / sl
    return sl, py + yc / k2, py + yc


def _trapeze(xl, xr, y0, xbl, xbr, y1, color):
    tri(xl, y0, xbl, y1, xbr, y1, color)
    tri(xl, y0, xbr, y1, xr, y0, color)


SCENE_H = 221           # sous cette ligne : la barre d'étoiles


def _cap_circle(px, cy, r, left, right):
    display.set_clip(0, 0, px, SCENE_H)
    circ(px, cy, r, left)
    display.set_clip(px, 0, WIDTH - px, SCENE_H)
    circ(px, cy, r, right)
    display.set_clip(0, 0, WIDTH, SCENE_H)


def draw_backdrop():
    base = 192
    # chaîne lointaine, plus pâle (la brume des montagnes)
    for px, py, hw in FAR_RANGE:
        sl, yt, yc = _round_peak(py, hw, base, 3)
        w = sl * (yt - py)
        _trapeze(px - w, px + w, yt, px - hw, px + hw, base, env.MOUNT_HAZE)
        cw = sl * 10
        _trapeze(px - w, px + w, yt, px - cw, px + cw, py + 10, env.MOUNT_HAZE_CAP)
        circ(px, yc, 3, env.MOUNT_HAZE_CAP)
    for px, py, hw in MOUNTAINS:
        sl, yt, yc = _round_peak(py, hw, base, 5)
        w = sl * (yt - py)
        _trapeze(px - w, px, yt, px - hw, px, base, env.MOUNT_FAR)
        tri(px - hw * 0.55, base, px - 1, yt + 2, px - hw * 0.25, base, env.MOUNT_LIT)
        _trapeze(px, px + w, yt, px, px + hw, base, env.MOUNT_FAR_DARK)
        cw = sl * 13
        _trapeze(px - w, px, yt, px - cw, px, py + 13, env.MOUNT_CAP)
        _trapeze(px, px + w, yt, px, px + cw, py + 13, env.MOUNT_CAP_DARK)
        _cap_circle(px, yc, 5, env.MOUNT_CAP, env.MOUNT_CAP_DARK)
        # bord dentelé de la neige
        tri(px - cw, py + 13, px - cw * 0.5, py + 13, px - cw * 0.75, py + 16, env.MOUNT_CAP)
        tri(px + cw * 0.2, py + 13, px + cw * 0.7, py + 13, px + cw * 0.45, py + 16, env.MOUNT_CAP_DARK)
        # coulées de neige dans les ravines
        tri(px - cw * 0.3, py + 13, px - cw * 0.1, py + 13, px - cw * 0.35, py + 24, env.MOUNT_CAP)
        tri(px + cw * 0.35, py + 13, px + cw * 0.55, py + 13, px + cw * 0.7, py + 21, env.MOUNT_CAP_DARK)
    for px, py, hw in HILL_PEAKS:
        tri(px - hw, base, px, py, px + hw, base, env.HILLS)


def draw_forest(t):
    for x, h in PINES:
        tri(x - 4, 192, x, 192 - h, x + 4, 192, env.FOREST)
        tri(x - 3, 192 - h * 0.45, x, 192 - h - 3, x + 3, 192 - h * 0.45, env.FOREST)
        tri(x - 1, 192 - h * 0.45 - 1, x, 192 - h - 3, x + 1, 192 - h * 0.45 - 1, env.FOREST_SNOW)
    # les fenêtres des maisons au loin, quand la nuit tombe
    if env.LIGHT < 0.5:
        for i, (x, y) in enumerate(VILLAGE_LIGHTS):
            if math.sin(t * 0.3 + i * 2.3) > -0.7:
                rect(x, y, 2, 1, WARM)


def draw_glints(t):
    for x, y, ph in GLINTS:
        b = math.sin(ph + t * 0.5)
        if b > 0.85:
            draw_sprite(TWINKLE_MID_RUNS, x - 1, y - 1, PAL_SKY[0])
        elif b > 0.4:
            display.set_pen(WHITE)
            display.pixel(x, y)


def draw_sky(t):
    band = 190 // len(env.SKY) + 1
    for i, c in enumerate(env.SKY):
        rect(0, i * band, WIDTH, band, c)
    if env.HORIZON_GLOW:
        gx, pens = env.HORIZON_GLOW
        for (rx, ry), p in zip(env.GLOW_RINGS, pens):
            soft_ellipse(gx, env.GLOW_Y, rx, ry, p)


@native
def soft_ellipse(cx, cy, rx, ry, color):
    """Ellipse pleine au bord tramé (un pixel sur deux) : un dégradé plus doux."""
    display.set_pen(color)
    rect_ = display.rectangle
    pixel = display.pixel
    for dy in range(-ry, ry + 1):
        y = cy + dy
        w = int(rx * math.sqrt(max(0.0, 1 - (dy / (ry + 0.5)) ** 2)))
        if w <= 2 or dy <= -ry + 1:
            # haut de l'ellipse : uniquement le tramage
            for x in range(cx - w + ((cx - w + y) & 1), cx + w + 1, 2):
                pixel(x, y)
            continue
        rect_(cx - w + 3, y, 2 * w - 5, 1)
        for x in (cx - w, cx - w + 2, cx + w - 2, cx + w):
            pixel(x + ((x + y) & 1), y)


# Le catalogue (etoiles.csv, à côté de l'app) donne la position fixe de chaque
# étoile ; on calcule une fois par minute où elle se trouve dans notre ciel.
STAR_TINTS = ((185, 205, 255), (235, 240, 255), (255, 250, 225), (255, 225, 170), (255, 190, 140))
STAR_LEVELS = [[pen(*mix(NIGHT_SKY[1], tint, k)) for k in (0.45, 0.65, 0.85, 1.0)] for tint in STAR_TINTS]
PLANET_COLORS = {"Venus": (255, 255, 235), "Jupiter": (255, 230, 185), "Mars": (255, 115, 55),
                 "Saturn": (240, 220, 160), "Mercury": (220, 215, 205)}
PLANET_PENS = {k: (pen(*mix(NIGHT_SKY[1], c, 0.55)), pen(*c)) for k, c in PLANET_COLORS.items()}


@native
def draw_stars(t, tree=False, lamp=False):
    """Étoiles (qui scintillent) puis planètes (pastilles fixes, plus grosses et colorées).

    tree / lamp : le grand sapin et le lampadaire sont dessinés, on ne passe pas devant.
    """
    now = core.T_MS
    sin256 = SIN256
    set_pen = display.set_pen
    rect_ = display.rectangle
    pixel = display.pixel
    mx, my = env.MOON_POS if env.MOON_POS else (-99, -99)
    for x, y, level, tint, phase, twinkle, big, label in SKY_POINTS:
        if -19 < x - mx < 19 and -19 < y - my < 19:
            continue
        if (tree and x < 56 and y > 88) or (lamp and 134 < x < 164 and y > 102):
            continue
        # scintillement : l'éclat varie doucement (plus fort près de l'horizon)
        lv = level + (sin256[((now >> 3) + phase * 7) & 255] * twinkle >> 14)
        if lv <= 0:
            continue
        pens = STAR_LEVELS[tint]
        if lv >= 4 and big:
            set_pen(pens[1])
            rect_(x - 1, y, 3, 1)
            rect_(x, y - 1, 1, 3)
            set_pen(pens[3])
            pixel(x, y)
        else:
            set_pen(pens[min(3, lv - 1)])
            pixel(x, y)
    # les planètes ne scintillent pas : une pastille ronde et colorée, avec un halo
    for x, y, name, big in PLANET_POINTS:
        if -19 < x - mx < 19 and -19 < y - my < 19:
            continue
        if (tree and x < 56 and y > 88) or (lamp and 134 < x < 164 and y > 102):
            continue
        halo, center = PLANET_PENS[name]
        if name == "Saturn":                       # ses anneaux, un peu penchés
            set_pen(halo)
            rect_(x - 4, y, 3, 1)
            rect_(x + 2, y - 1, 3, 1)
        set_pen(halo)
        if big:                                    # Vénus, Jupiter : les plus brillantes
            rect_(x - 1, y - 2, 3, 5)
            rect_(x - 2, y - 1, 5, 3)
            set_pen(center)
            rect_(x - 1, y - 1, 3, 3)
        else:
            rect_(x - 1, y - 1, 3, 3)
            set_pen(center)
            rect_(x - 1, y, 3, 1)
            rect_(x, y - 1, 1, 3)


def draw_aurora(t):
    # Un rideau de fins rayons qui ondule lentement
    for x in range(0, WIDTH, 3):
        y = 64 + math.sin(x * 0.025 + t * 0.15) * 9 + math.sin(x * 0.009 - t * 0.1) * 6
        h = 6 + 10 * (0.5 + 0.5 * math.sin(x * 0.11 + t * 0.3)) * (0.5 + 0.5 * math.sin(x * 0.031 - t * 0.2))
        if h < 5:
            continue
        rect(x, y - h * 0.6, 2, h * 0.35, AURORA_3)
        rect(x, y - h * 0.25, 2, h * 0.5, AURORA_1)
        rect(x, y + h * 0.25, 2, h * 0.5, AURORA_2)


@native
def draw_moon(force=False):
    """La lune à sa vraie place, avec sa vraie phase (croissant, gibbeuse...)."""
    pos = env.MOON_POS or ((205, 66) if force else None)
    if not pos:
        return
    x, y = pos
    r = 12
    if env.LIGHT < 0.5 and env.MOON_LIT > 0.3 and env.VEIL < 0.45:
        circ(x, y, 17, MOON_GLOW)
    circ(x, y, r + 1, OUTLINE if env.LIGHT < 0.5 and env.VEIL < 0.45 else env.MOON_SHADOW)
    circ(x, y, r, env.MOON_PEN)
    circ(x - 4, y - 4, 3, env.MOON_CRATER)
    circ(x + 5, y + 4, 2, env.MOON_CRATER)
    circ(x + 3, y - 6, 1, env.MOON_CRATER)
    circ(x - 3, y + 6, 2, env.MOON_CRATER)
    # partie dans l'ombre : à gauche quand elle grandit, à droite quand elle décroît
    display.set_pen(env.MOON_SHADOW)
    rect_ = display.rectangle
    for dx, dy, w in env.MOON_SPANS:
        rect_(x + dx, y + dy, w, 1)


def draw_church():
    rect(158, 162, 18, 30, STONE)
    tri(156, 163, 167, 152, 178, 163, STONE)
    rect(163, 140, 8, 16, STONE)
    tri(162, 141, 167, 126, 172, 141, STONE)
    rect(165, 146, 3, 4, WARM)
    rect(164, 170, 6, 8, WARM)


FOOTPRINTS = [(int(88 + i * 2.2 + (2 if i % 2 else -1)), 198 + i * 3) for i in range(8)]
DRIFTS = [(26, 217, 28), (118, 219, 22), (200, 216, 30), (70, 222, 20)]


def draw_ground():
    circ(40, 232, 52, env.SNOW_SHADE)
    circ(200, 236, 56, env.SNOW_SHADE)
    rect(0, 190, WIDTH, 32, env.SNOW)
    circ(120, 260, 72, env.SNOW)
    rect(0, 190, WIDTH, 1, env.SNOW_SHADE)
    for x, y, w in DRIFTS:
        ellipse(x, y, w, 2, env.SNOW_SHADE)
        ellipse(x - 2, y - 1, w - 3, 1, env.SNOW)


def draw_pond():
    ellipse(126, 214, 15, 4, ICE_DARK)
    ellipse(125, 213, 13, 3, ICE)
    rect(118, 212, 5, 1, WHITE)
    rect(130, 215, 3, 1, WHITE)


def draw_footprints():
    for x, y in FOOTPRINTS:
        rect(x, y, 2, 1, env.SNOW_SHADE)
        rect(x, y + 1, 1, 1, env.SNOW_SHADE)
