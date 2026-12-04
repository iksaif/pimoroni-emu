"""L'interface : écran de démarrage, cadeau, titre, barre d'étoiles, bulles, carte surprise.

Tout est en coordonnées de l'écran (320x240).
"""
import math
import time

from . import core, env, sound
from .colors import (
    BAR,
    CONFETTI_COLORS,
    CREAM,
    GOLD,
    GOLD_DIM,
    GREY,
    INK,
    NUMBER_EDGE,
    OUTLINE,
    RED,
    RED_DARK,
    SHADOW,
    TREE,
    WHITE,
    YELLOW,
)
from .content import CARD_STYLES, ELEMENTS, SURPRISES
from .core import SCREEN_W, now_ms, rnd
from .gfx import (
    BIG,
    HUGE,
    MEDIUM,
    SMALL,
    PAL_BRIGHT,
    PAL_DIM,
    PAL_GOLD,
    STAR_RUNS,
    box,
    circ,
    draw_spark,
    draw_sprite,
    ellipse,
    rect,
    rounded,
    sprite_runs,
    text,
    text_center,
    text_shadow,
    text_w,
    tri,
    wrap,
)
from .net import weather
from .particles import burst
from .sound import SND_ANSWER, play

CARD_PENS = {k: color.rgb(*v[1]) for k, v in CARD_STYLES.items()}
_BOOT_SKY = color.rgb(12, 14, 45)
_BOOT_RED = color.rgb(215, 35, 45)
_BOOT_EDGE = color.rgb(24, 16, 34)
_BOOT_TRACK = color.rgb(40, 40, 75)


def boot_screen(msg, progress=None, ink=WHITE, detail=None):
    """Écran de démarrage avec une barre de progression (0 à 1) en sucre d'orge."""
    img = core.img = screen     # noqa: F821
    img.pen = _BOOT_SKY
    img.clear()
    text_center("Le village", 58, BIG, GOLD)
    text_center("de Noël", 88, BIG, GOLD)
    if progress is not None:
        bw, bh = 220, 14
        bx, by = (SCREEN_W - bw) // 2, 128
        img.pen = _BOOT_EDGE
        img.rectangle(bx - 2, by - 2, bw + 4, bh + 4)
        img.pen = _BOOT_TRACK
        img.rectangle(bx, by, bw, bh)
        fill = int(bw * max(0.0, min(1.0, progress)))
        if fill > 0:
            img.pen = WHITE
            img.rectangle(bx, by, fill, bh)
            # rayures rouges en biais, comme un sucre d'orge
            img.pen = _BOOT_RED
            for row in range(bh):
                for x0 in range(-bh, fill, 10):
                    x = x0 + row
                    a, b = max(0, x), min(fill, x + 5)
                    if b > a:
                        img.rectangle(bx + a, by + row, b - a, 1)
            img.pen = GOLD
            img.rectangle(bx, by, fill, 2)
    for i, line in enumerate(wrap(msg, 290, MEDIUM)):
        text_center(line, 158 + i * 20, MEDIUM, ink)
    if detail:
        for i, line in enumerate(wrap(detail, 300, SMALL)):
            text_center(line, 202 + i * 13, SMALL, GREY, shadow=False)
    display.update()            # noqa: F821  (l'écran du Tufty, badgeware)


BAR_Y = 231
BAR_STARS = [(10 + i * 13, BAR_Y) for i in range(24)]     # coordonnées de l'écran
GIFT_X, GIFT_Y, GIFT_W, GIFT_H = 148, 166, 28, 26


def draw_gift(day, available, t, lid_lift=0.0, shake=0.0):
    dy = -abs(math.sin(t * 2)) * 2 if available else 0
    dx = math.sin(t * 40) * shake * 3
    x = int(GIFT_X + dx)
    y = int(GIFT_Y + dy)
    body = RED if available else RED_DARK
    body_dark = RED_DARK if available else color.rgb(90, 15, 25)
    rib = GOLD if available else GOLD_DIM
    ellipse(GIFT_X + GIFT_W // 2, GIFT_Y + GIFT_H + 1, GIFT_W // 2 + 3, 2, env.SNOW_SHADE)
    box(x, y, GIFT_W, GIFT_H, body, body_dark, rib, bow=False)
    # pois dorés
    for px, py in ((x + 4, y + 18), (x + 22, y + 4), (x + 5, y + 4), (x + 22, y + 20)):
        rect(px, py, 2, 2, rib)
    # Étiquette crème au centre : le numéro du jour, ou un cadenas
    cx, cy = x + GIFT_W // 2, y + GIFT_H // 2 + 2
    if available:
        s = str(day)
        sw = text_w(s, MEDIUM)
        lw = max(16, sw + 8)
        rounded(cx - lw // 2 - 1, cy - 10, lw + 2, 21, 4, OUTLINE)
        rounded(cx - lw // 2, cy - 9, lw, 19, 4, CREAM)
        text(s, cx - sw // 2, cy - 7, MEDIUM, INK)
    else:
        rounded(cx - 9, cy - 10, 18, 21, 4, OUTLINE)
        rounded(cx - 8, cy - 9, 16, 19, 4, CREAM)
        circ(cx, cy - 2, 4, GOLD_DIM)
        circ(cx, cy - 2, 2, CREAM)
        rect(cx - 5, cy - 1, 11, 8, GOLD_DIM)
        rect(cx - 1, cy + 1, 2, 3, INK)
        if day == 1:
            text_center("le 1er décembre", GIFT_Y + GIFT_H + 5, SMALL, INK, shadow=False, cx=GIFT_X + GIFT_W // 2)
    if lid_lift < 1.0:
        ly = int(y - 7 - lid_lift * 40)
        lx = int(x - 3 + lid_lift * 10)
        cx = lx + GIFT_W // 2 + 3
        rect(lx - 1, ly - 1, GIFT_W + 8, 9, OUTLINE)
        rect(lx, ly, GIFT_W + 6, 7, body)
        rect(lx + (GIFT_W + 6) * 2 // 3, ly, (GIFT_W + 6) // 3, 7, body_dark)
        rect(cx - 2, ly, 4, 7, rib)
        # gros noeud à deux boucles
        tri(cx, ly, cx - 11, ly - 9, cx - 11, ly + 1, OUTLINE)
        tri(cx, ly, cx + 11, ly - 9, cx + 11, ly + 1, OUTLINE)
        tri(cx, ly, cx - 10, ly - 7, cx - 10, ly, rib)
        tri(cx, ly, cx + 10, ly - 7, cx + 10, ly, rib)
        rect(cx - 2, ly - 3, 5, 4, OUTLINE)
        rect(cx - 1, ly - 2, 3, 2, YELLOW)
    if available and lid_lift == 0:
        for i in range(3):
            a = t * 2 + i * 2.1
            sx = x + GIFT_W // 2 + math.cos(a) * 22
            sy = y + GIFT_H // 2 - 4 + math.sin(a) * 18
            if math.sin(t * 5 + i) > 0:
                draw_spark(sx, sy)


NOTE_ART = (
    "...kk.",
    "...kgk",
    "...k.k",
    "...k..",
    ".kkk..",
    "kgggk.",
    ".kkk..",
)
NOTE_SPRITE = sprite_runs(NOTE_ART)
# la même, deux fois plus grande : celles qui s'envolent pendant une chanson
NOTE_BIG = sprite_runs([r.replace(".", "..").replace("k", "kk").replace("g", "gg") for r in NOTE_ART for _ in (0, 1)])
FLOATING_NOTES = []
_note_seen = 0


def draw_song(t):
    """Pendant une chanson : son titre, et de grosses notes qui s'envolent en rythme."""
    global _note_seen
    if sound.song_name and sound.note_count != _note_seen:
        _note_seen = sound.note_count
        FLOATING_NOTES.append([80 + rnd() * 160, 150 + rnd() * 30, now_ms(), rnd() * 6.28])
    pal = {"k": OUTLINE, "g": GOLD}
    for n in FLOATING_NOTES[:]:
        age = time.ticks_diff(now_ms(), n[2]) / 1000
        if age > 2.5:
            FLOATING_NOTES.remove(n)
            continue
        draw_sprite(NOTE_BIG, n[0] + math.sin(n[3] + age * 3) * 8, n[1] - age * 40, pal)
    if sound.song_name:             # le titre reste tant que la chanson joue
        w = text_w(sound.song_name, SMALL) + 26
        rounded(SCREEN_W // 2 - w // 2, 54, w, 14, 4, CREAM)
        draw_sprite(NOTE_SPRITE, SCREEN_W // 2 - w // 2 + 4, 57, pal)
        text(sound.song_name, SCREEN_W // 2 - w // 2 + 14, 57, SMALL, INK)


JOURS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
MOIS = ("janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
INFO_PEN = color.rgb(205, 212, 235)


def info_lines(y, m, d, hour, minute):
    wd = time.localtime(time.mktime((y, m, d, 12, 0, 0, 0, 0)))[6]
    lines = ["{} {} {}".format(JOURS[wd], d, MOIS[m - 1]), "{}h{:02d}".format(hour, minute)]
    if weather.get("ok"):
        lines.append("{}°C".format(int(round(weather["temp"]))))
    return lines


def draw_info(lines, party):
    """Date, heure et température en petit, sans voler la vedette."""
    if party:
        s = "  ".join(lines)
        text_center(s, 38, SMALL, INFO_PEN)
        return
    for i, s in enumerate(lines):
        x = SCREEN_W - 6 - text_w(s, SMALL)
        text(s, x + 1, 5 + i * 12, SMALL, SHADOW)
        text(s, x, 4 + i * 12, SMALL, INFO_PEN)


def draw_title(days, party, t, info):
    draw_info(info, party)
    if party:
        bounce = int(math.sin(t * 3) * 3)
        msg = "Joyeux Noël !"
        x = SCREEN_W // 2 - (text_w(msg, BIG) + 3 * len(msg)) // 2
        for i, ch in enumerate(msg):
            c = CONFETTI_COLORS[(i + int(t * 4)) % 5]
            text_shadow(ch, x, 8 + bounce + int(math.sin(t * 5 + i * 0.6) * 2), BIG, c)
            x += text_w(ch, BIG) + 3
        return
    # Un gros chiffre doré, lisible depuis l'autre bout de la pièce
    num = str(days)
    line1 = "jour" if days == 1 else "jours"
    line2 = "avant Noël !"
    wn = text_w(num, HUGE)
    x = 8          # calé à gauche : la date et l'heure sont à droite
    y = 2
    text(num, x + 3, y + 3, HUGE, SHADOW)
    for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, -2), (-2, 2), (2, 2)):
        text(num, x + ox, y + oy, HUGE, NUMBER_EDGE)
    text(num, x, y, HUGE, GOLD)
    rx = x + wn + 8
    text_shadow(line1, rx, y + 6, MEDIUM, GOLD)
    text_shadow(line2, rx, y + 24, MEDIUM)


def draw_bar(opened, avail_days):
    rect(0, 221, SCREEN_W, 19, BAR)
    for i in range(24):
        d = i + 1
        x, y = BAR_STARS[i]
        draw_sprite(STAR_RUNS, x - 5, y - 6, PAL_GOLD if d in opened or d in avail_days else PAL_DIM)


def draw_bar_moving(opened, avail_days, t):
    # Une étoile dorée à la fois fait un petit clin d'oeil ; celles à ouvrir clignotent
    wink = int(t / 6) % 24 + 1
    if wink in opened and t % 6 < 0.5:
        x, y = BAR_STARS[wink - 1]
        draw_spark(x + 3, y - 4)
    if math.sin(t * 5) > 0:
        for d in avail_days:
            x, y = BAR_STARS[d - 1]
            draw_sprite(STAR_RUNS, x - 5, y - 7, PAL_BRIGHT)


def draw_cursor(day, opened, avail_days, t):
    """Le curseur de la barre (UP / DOWN) : un cadre autour d'une étoile et une étiquette."""
    x, y = BAR_STARS[day - 1]
    if math.sin(t * 6) > -0.6:
        rect(x - 7, y - 9, 15, 1, WHITE)
        rect(x - 7, 239, 15, 1, WHITE)
        rect(x - 7, y - 9, 1, 18, WHITE)
        rect(x + 7, y - 9, 1, 18, WHITE)
    if day in opened:
        label = "Jour {} : A pour relire".format(day)
    elif day in avail_days:
        label = "Jour {} : A pour ouvrir".format(day)
    else:
        label = "Jour {} : pas encore !".format(day)
    w = text_w(label, SMALL) + 10
    lx = max(2, min(SCREEN_W - w - 2, x - w // 2))
    rounded(lx - 1, 203, w + 2, 16, 4, OUTLINE)
    rounded(lx, 204, w, 14, 4, CREAM)
    text(label, lx + 5, 205, SMALL, GREY if day not in opened and day not in avail_days else INK)


def draw_bubble(msg, t):
    """Une bulle au milieu de l'écran (coordonnées de l'écran)."""
    lines = wrap(msg, 250, MEDIUM)
    h = len(lines) * 20 + 12
    y = 70
    x, w = (SCREEN_W - 270) // 2, 270
    rounded(x, y, w, h, 8, CREAM)
    cx = SCREEN_W // 2
    tri(cx - 8, y + h - 1, cx + 8, y + h - 1, cx + 2, y + h + 10, CREAM)
    for i, line in enumerate(lines):
        text_center(line, y + 9 + i * 20, MEDIUM, INK, shadow=False)


RING = [(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)) for i in range(8)]


def draw_sky_label(name, x, y, r=6, t=0.0):
    """Petite étiquette avec le nom d'un astre, juste à côté de lui, et un anneau qui clignote autour."""
    if math.sin(t * 8) > -0.4:
        for dx, dy in RING:
            rect(x + dx * r - 1, y + dy * r - 1, 2, 2, YELLOW)
    w = text_w(name, SMALL) + 10
    lx = max(2, min(SCREEN_W - w - 2, x - w // 2))
    ly = y + 10 if y < 80 else y - 23
    rounded(lx - 1, ly - 1, w + 2, 16, 4, OUTLINE)
    rounded(lx, ly, w, 14, 4, CREAM)
    text(name, lx + 5, ly + 1, SMALL, INK)


CARD_TEXT_W = 280


class Card:
    """La carte surprise, en coordonnées de l'écran."""

    def __init__(self, day, is_new):
        self.day = day
        self.is_new = is_new
        kind, body, answer = SURPRISES[day - 1]
        self.kind = kind
        self.title, _ = CARD_STYLES.get(kind, CARD_STYLES["defi"])
        self.color = CARD_PENS.get(kind, CARD_PENS["defi"])
        self.lines = wrap(body, CARD_TEXT_W, MEDIUM)
        self.answer_lines = wrap(answer, CARD_TEXT_W, MEDIUM) if answer else []
        self.show_answer = False
        self.t0 = now_ms()

    def tap(self):
        """True s'il faut fermer la carte."""
        if self.answer_lines and not self.show_answer:
            self.show_answer = True
            play(SND_ANSWER)
            burst(160, 170, 20, CONFETTI_COLORS, gravity=0.08)
            return False
        return True

    def draw(self, t):
        age = time.ticks_diff(now_ms(), self.t0) / 1000
        p = min(1.0, age / 0.35)
        off = int((1 - p) * (1 - p) * 240)
        x, y, w, h = 6, 6 + off, SCREEN_W - 12, 212
        rounded(x + 2, y + 3, w, h, 10, SHADOW)
        rounded(x, y, w, h, 10, CREAM)
        rounded(x, y, w, 34, 10, self.color)
        rect(x, y + 24, w, 10, self.color)
        text_shadow(self.title, x + 10, y + 9, MEDIUM)
        jour = "Jour " + str(self.day)
        text(jour, x + w - 10 - text_w(jour, SMALL), y + 13, SMALL, WHITE)
        name = ELEMENTS[self.day - 1][0]
        label = "Nouveau dans le village :" if self.is_new else "Dans le village :"
        text(label, x + 10, y + 40, SMALL, TREE)
        text(name, x + 10, y + 50, SMALL, RED_DARK)
        ly = y + 66
        for line in self.lines:
            text(line, x + 10, ly, MEDIUM, INK)
            ly += 20
        if self.answer_lines:
            ly += 6
            if self.show_answer:
                for line in self.answer_lines:
                    text(line, x + 10, ly, MEDIUM, self.color)
                    ly += 20
            else:
                text("?", x + w // 2 - text_w("?", BIG) // 2, ly + int(math.sin(t * 4) * 2), BIG, self.color)
        if p >= 1.0 and math.sin(t * 3) > -0.5:
            if self.answer_lines and not self.show_answer:
                hint = "A : voir la réponse"
            else:
                hint = "A : fermer"
            text(hint, x + w // 2 - text_w(hint, SMALL) // 2, y + h - 14, SMALL, GREY)
