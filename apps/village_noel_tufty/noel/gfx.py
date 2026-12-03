"""Outils de dessin : texte, formes, sprites en pixel art et grille de génération.

Tout se dessine dans core.img (le décor hors écran, ou l'écran).
"""
import math

from . import core
from .colors import GOLD, OUTLINE, SHADOW, WHITE
from .core import SCREEN_W, native

# le rect de badgeware, gardé avant que notre fonction rect() ci-dessous ne le cache
bw_rect = rect                  # noqa: F821

# Les polices de la ROM du Tufty (pixel fonts, avec les accents) : (police, agrandissement)
try:
    _ROM = rom_font             # noqa: F821  firmware du Tufty (bw-1.27)
except NameError:
    _ROM = font                 # noqa: F821  badgeware plus récent
SMALL = (_ROM.sins, 1)          # date, étiquettes, astuces
MEDIUM = (_ROM.nope, 1)         # textes des cartes, bulles
BIG = (_ROM.futile, 1)          # titres
HUGE = (_ROM.futile, 2)         # le compte à rebours


def text(s, x, y, style, color):
    img = core.img
    img.font, k = style
    img.pen = color
    if k == 1:
        img.text(s, x, y)
    else:
        img.text(s, x, y, font_size=k)


def text_w(s, style):
    img = core.img
    img.font, k = style
    if k == 1:
        return int(img.measure_text(s)[0])
    return int(img.measure_text(s, font_size=k)[0])


def text_shadow(s, x, y, style, color=WHITE):
    text(s, x + 1, y + 1, style, SHADOW)
    text(s, x, y, style, color)


def text_center(s, y, style, color=WHITE, shadow=True, cx=SCREEN_W // 2):
    x = cx - text_w(s, style) // 2
    if shadow:
        text_shadow(s, x, y, style, color)
    else:
        text(s, x, y, style, color)


def wrap(s, width, style):
    """Coupe le texte en lignes par mots (identique sur l'appareil et l'émulateur)."""
    # Espace insécable devant ? ! : pour ne jamais les laisser seuls en début de ligne
    for p in "?!:":
        s = s.replace(" " + p, "\u00a0" + p)
    lines = []
    line = ""
    for word in s.split(" "):
        cand = word if not line else line + " " + word
        if text_w(cand.replace("\u00a0", " "), style) <= width or not line:
            line = cand
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    # les polices du Tufty n'ont pas d'espace insécable : on remet une espace normale
    return [line.replace("\u00a0", " ") for line in lines]


def draw_star(cx, cy, r, color, rot=0.0):
    pts = []
    for i in range(10):
        a = rot - math.pi / 2 + i * math.pi / 5
        k = r if i % 2 == 0 else r * 0.45
        pts.append(vec2(int(cx + math.cos(a) * k), int(cy + math.sin(a) * k)))    # noqa: F821
    img = core.img
    img.pen = color
    img.shape(shape.custom(pts))                                                   # noqa: F821


@native
def tri(x1, y1, x2, y2, x3, y3, color):
    img = core.img
    img.pen = color
    img.triangle(int(x1), int(y1), int(x2), int(y2), int(x3), int(y3))


@native
def rect(x, y, w, h, color):
    if w >= 1 and h >= 1:
        img = core.img
        img.pen = color
        img.rectangle(int(x), int(y), int(w), int(h))


@native
def circ(x, y, r, color):
    img = core.img
    img.pen = color
    img.circle(int(x), int(y), int(r))


def rounded(x, y, w, h, r, color):
    img = core.img
    img.pen = color
    img.rectangle(x + r, y, w - 2 * r, h)
    img.rectangle(x, y + r, w, h - 2 * r)
    for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                   (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
        img.circle(cx, cy, r)


def clip(x, y, w, h):
    core.img.clip = bw_rect(x, y, w, h)


def unclip():
    core.img.clip = bw_rect(0, 0, core.SCREEN_W, core.SCREEN_H)


# Chaque sprite est découpé une fois en segments horizontaux
# (dx, dy, largeur, lettre) pour être dessiné avec peu de rectangles.
STAR_SPRITE = (
    ".....d.....",
    "....dyd....",
    "....ywy....",
    "...dywyd...",
    "dddyywyyddd",
    ".dyyyyyyyd.",
    "..dyyyyyd..",
    "...yyyyy...",
    "..dyyyyyd..",
    "..yyd.dyy..",
    ".dyd...dyd.",
)
SPARK_SPRITE = (
    "...s...",
    "...s...",
    "..sws..",
    "sswwwss",
    "..sws..",
    "...s...",
    "...s...",
)
TWINKLE_MID = (
    ".s.",
    "sws",
    ".s.",
)


def sprite_runs(rows):
    """Découpe un sprite en rectangles (dx, dy, l, h, lettre), triés par couleur.

    Les segments identiques sur des lignes successives sont fusionnés en un
    seul rectangle, et le tri par couleur évite de changer de crayon sans
    arrêt : beaucoup moins d'appels de dessin.
    """
    open_runs = {}      # (dx, l, lettre) -> [dx, dy, l, h, lettre]
    runs = []
    for dy, row in enumerate(rows):
        dx = 0
        while dx < len(row):
            ch = row[dx]
            if ch == ".":
                dx += 1
                continue
            start = dx
            while dx < len(row) and row[dx] == ch:
                dx += 1
            key = (start, dx - start, ch)
            r = open_runs.get(key)
            if r and r[1] + r[3] == dy:
                r[3] += 1
            else:
                r = [start, dy, dx - start, 1, ch]
                open_runs[key] = r
                runs.append(r)
    runs.sort(key=lambda r: r[4])
    return [tuple(r) for r in runs]


STAR_RUNS = sprite_runs(STAR_SPRITE)
SPARK_RUNS = sprite_runs(SPARK_SPRITE)
TWINKLE_MID_RUNS = sprite_runs(TWINKLE_MID)
PAL_GOLD = {"d": color.rgb(170, 110, 20), "y": GOLD, "w": color.rgb(255, 250, 200)}
PAL_BRIGHT = {"d": GOLD, "y": color.rgb(255, 235, 120), "w": WHITE}
PAL_DIM = {"d": color.rgb(40, 45, 75), "y": color.rgb(65, 70, 105), "w": color.rgb(65, 70, 105)}
PAL_SPARK = {"s": color.rgb(255, 225, 120), "w": WHITE}
PAL_SKY = [
    {"s": color.rgb(120, 140, 200), "w": WHITE},        # blanc bleuté
    {"s": color.rgb(170, 150, 90), "w": color.rgb(255, 245, 200)},  # jaune pâle
    {"s": color.rgb(110, 160, 200), "w": color.rgb(210, 240, 255)},  # bleu glacier
]


@native
def draw_sprite(runs, x, y, palette):
    img = core.img
    x = int(x)
    y = int(y)
    last = None
    rect_ = img.rectangle
    for dx, dy, w, h, ch in runs:
        if ch != last:
            img.pen = palette[ch]
            last = ch
        rect_(x + dx, y + dy, w, h)


def draw_spark(cx, cy, palette=PAL_SPARK):
    draw_sprite(SPARK_RUNS, cx - 3, cy - 3, palette)


def ellipse(cx, cy, rx, ry, color):
    img = core.img
    img.pen = color
    for dy in range(-ry, ry + 1):
        w = int(rx * math.sqrt(max(0.0, 1 - (dy / (ry + 0.5)) ** 2)))
        img.rectangle(int(cx - w), int(cy + dy), 2 * w + 1, 1)


def box(x, y, w, h, body, body_dark, ribbon, bow=True):
    """Un paquet cadeau : contour, côté ombré, ruban et noeud à deux boucles."""
    x, y, w, h = int(x), int(y), int(w), int(h)
    rect(x - 1, y - 1, w + 2, h + 2, OUTLINE)
    rect(x, y, w, h, body)
    rect(x + w * 2 // 3, y, w - w * 2 // 3, h, body_dark)
    rib = max(2, w // 6)
    rect(x + w // 2 - rib // 2, y, rib, h, ribbon)
    rect(x, y + h // 3, w, rib, ribbon)
    if bow:
        bx = x + w // 2
        k = max(3, w // 4)
        tri(bx, y, bx - k - 1, y - k + 1, bx - k - 1, y + 1, OUTLINE)
        tri(bx, y, bx + k + 1, y - k + 1, bx + k + 1, y + 1, OUTLINE)
        tri(bx, y, bx - k, y - k + 2, bx - k, y, ribbon)
        tri(bx, y, bx + k, y - k + 2, bx + k, y, ribbon)
        rect(bx - 1, y - 2, 3, 3, ribbon)


class Grid:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.rows = [bytearray(b"." * w) for _ in range(h)]

    def px(self, x, y, ch):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.rows[y][x] = ord(ch)

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.rows[y][x]
        return 46

    def rect(self, x, y, w, h, ch):
        c = ord(ch)
        for yy in range(max(0, y), min(self.h, y + h)):
            row = self.rows[yy]
            for xx in range(max(0, x), min(self.w, x + w)):
                row[xx] = c

    def circle(self, cx, cy, r, ch):
        for dy in range(-r, r + 1):
            w = int(math.sqrt(r * r - dy * dy) + 0.4)
            self.rect(cx - w, cy + dy, 2 * w + 1, 1, ch)

    def tri(self, x1, y1, x2, y2, x3, y3, shade):
        """Remplit un triangle ; shade est une lettre ou une fonction (x, y) -> lettre."""
        def edge(ax, ay, bx, by, px_, py_):
            return (bx - ax) * (py_ - ay) - (by - ay) * (px_ - ax)
        area = edge(x1, y1, x2, y2, x3, y3)
        fn = shade if callable(shade) else None
        for y in range(max(0, int(min(y1, y2, y3))), min(self.h, int(max(y1, y2, y3)) + 1)):
            for x in range(max(0, int(min(x1, x2, x3))), min(self.w, int(max(x1, x2, x3)) + 1)):
                cx, cy = x + 0.5, y + 0.5
                w0 = edge(x2, y2, x3, y3, cx, cy)
                w1 = edge(x3, y3, x1, y1, cx, cy)
                w2 = edge(x1, y1, x2, y2, cx, cy)
                inside = (w0 >= 0 and w1 >= 0 and w2 >= 0) if area > 0 else (w0 <= 0 and w1 <= 0 and w2 <= 0)
                if inside:
                    self.rows[y][x] = ord(fn(x, y) if fn else shade)

    def outline(self):
        k, dot = ord("k"), 46
        todo = []
        for y in range(self.h):
            for x in range(self.w):
                if self.rows[y][x] != dot:
                    continue
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    v = self.get(nx, ny)
                    if v != dot and v != k:
                        todo.append((x, y))
                        break
        for x, y in todo:
            self.rows[y][x] = k

    def runs(self):
        return sprite_runs([bytes(r).decode() for r in self.rows])
