"""Outils de dessin : texte, formes, sprites en pixel art et grille de génération.
"""
import math

from .colors import GOLD, OUTLINE, SHADOW, WHITE
from .core import WIDTH, display, native, pen


def text_w(s, scale):
    return display.measure_text(s, scale=scale)


def text_shadow(s, x, y, scale, color=WHITE):
    display.set_pen(SHADOW)
    display.text(s, x + 1, y + 1, -1, scale)
    display.set_pen(color)
    display.text(s, x, y, -1, scale)


def text_center(s, y, scale, color=WHITE, shadow=True, cx=None):
    if cx is None:
        cx = WIDTH // 2
    x = cx - text_w(s, scale) // 2
    if shadow:
        text_shadow(s, x, y, scale, color)
    else:
        display.set_pen(color)
        display.text(s, x, y, -1, scale)


def wrap(s, width, scale):
    """Coupe le texte en lignes par mots (identique sur l'appareil et l'émulateur)."""
    # Espace insécable devant ? ! : pour ne jamais les laisser seuls en début de ligne
    for p in "?!:":
        s = s.replace(" " + p, "\u00a0" + p)
    lines = []
    line = ""
    for word in s.split(" "):
        cand = word if not line else line + " " + word
        if text_w(cand, scale) <= width or not line:
            line = cand
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def star_points(cx, cy, r_out, r_in, rot=0.0):
    pts = []
    for i in range(10):
        a = rot - math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append((int(cx + math.cos(a) * r), int(cy + math.sin(a) * r)))
    return pts


def draw_star(cx, cy, r, color, rot=0.0):
    display.set_pen(color)
    display.polygon(star_points(cx, cy, r, r * 0.45, rot))


@native
def tri(x1, y1, x2, y2, x3, y3, color):
    display.set_pen(color)
    display.triangle(int(x1), int(y1), int(x2), int(y2), int(x3), int(y3))


@native
def rect(x, y, w, h, color):
    display.set_pen(color)
    display.rectangle(int(x), int(y), int(w), int(h))


@native
def circ(x, y, r, color):
    display.set_pen(color)
    display.circle(int(x), int(y), int(r))


def rounded(x, y, w, h, r, color):
    display.set_pen(color)
    display.rectangle(x + r, y, w - 2 * r, h)
    display.rectangle(x, y + r, w, h - 2 * r)
    for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                   (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
        display.circle(cx, cy, r)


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
PAL_GOLD = {"d": pen(170, 110, 20), "y": GOLD, "w": pen(255, 250, 200)}
PAL_BRIGHT = {"d": GOLD, "y": pen(255, 235, 120), "w": WHITE}
PAL_DIM = {"d": pen(40, 45, 75), "y": pen(65, 70, 105), "w": pen(65, 70, 105)}
PAL_SPARK = {"s": pen(255, 225, 120), "w": WHITE}
PAL_SKY = [
    {"s": pen(120, 140, 200), "w": WHITE},        # blanc bleuté
    {"s": pen(170, 150, 90), "w": pen(255, 245, 200)},  # jaune pâle
    {"s": pen(110, 160, 200), "w": pen(210, 240, 255)},  # bleu glacier
]


@native
def draw_sprite(runs, x, y, palette):
    x = int(x)
    y = int(y)
    last = None
    set_pen = display.set_pen
    rect_ = display.rectangle
    for dx, dy, w, h, ch in runs:
        if ch != last:
            set_pen(palette[ch])
            last = ch
        rect_(x + dx, y + dy, w, h)


def draw_spark(cx, cy, palette=PAL_SPARK):
    draw_sprite(SPARK_RUNS, cx - 3, cy - 3, palette)


def ellipse(cx, cy, rx, ry, color):
    display.set_pen(color)
    for dy in range(-ry, ry + 1):
        w = int(rx * math.sqrt(max(0.0, 1 - (dy / (ry + 0.5)) ** 2)))
        display.rectangle(int(cx - w), int(cy + dy), 2 * w + 1, 1)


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
