"""L'interface : écran de démarrage, cadeau, titre, barre d'étoiles, bulles, carte surprise.
"""
import math
import time

from . import env, sound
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
from .core import WIDTH, display, now_ms, pen, presto, rnd
from .gfx import (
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
    text_center,
    text_shadow,
    text_w,
    tri,
    wrap,
)
from .net import weather
from .particles import burst
from .sound import SND_ANSWER, play

CARD_PENS = {k: pen(*v[1]) for k, v in CARD_STYLES.items()}
_BOOT_RED = pen(215, 35, 45)
_BOOT_EDGE = pen(24, 16, 34)
_BOOT_TRACK = pen(40, 40, 75)


def boot_screen(msg, progress=None, color=WHITE, detail=None):
    """Écran de démarrage avec une barre de progression (0 à 1) en sucre d'orge."""
    display.set_pen(pen(12, 14, 45))
    display.clear()
    text_center("Le village", 58, 3, GOLD)
    text_center("de Noël", 88, 3, GOLD)
    if progress is not None:
        bw, bh = 176, 14
        bx, by = (WIDTH - bw) // 2, 128
        display.set_pen(_BOOT_EDGE)
        display.rectangle(bx - 2, by - 2, bw + 4, bh + 4)
        display.set_pen(_BOOT_TRACK)
        display.rectangle(bx, by, bw, bh)
        fill = int(bw * max(0.0, min(1.0, progress)))
        if fill > 0:
            display.set_pen(WHITE)
            display.rectangle(bx, by, fill, bh)
            # rayures rouges en biais, comme un sucre d'orge
            display.set_pen(_BOOT_RED)
            for row in range(bh):
                for x0 in range(-bh, fill, 10):
                    x = x0 + row
                    a, b = max(0, x), min(fill, x + 5)
                    if b > a:
                        display.rectangle(bx + a, by + row, b - a, 1)
            display.set_pen(GOLD)
            display.rectangle(bx, by, fill, 2)
    for i, line in enumerate(wrap(msg, 220, 2)):
        text_center(line, 158 + i * 20, 2, color)
    if detail:
        text_center(detail, 205, 1, GREY, shadow=False)
    presto.update()


BAR_Y = 231
BAR_STARS = [(5 + i * 10, BAR_Y) for i in range(24)]
GIFT_X, GIFT_Y, GIFT_W, GIFT_H = 108, 166, 28, 26


def draw_gift(day, available, t, lid_lift=0.0, shake=0.0):
    dy = -abs(math.sin(t * 2)) * 2 if available else 0
    dx = math.sin(t * 40) * shake * 3
    x = int(GIFT_X + dx)
    y = int(GIFT_Y + dy)
    body = RED if available else RED_DARK
    body_dark = RED_DARK if available else pen(90, 15, 25)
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
        sw = text_w(s, 2)
        lw = max(16, sw + 8)
        rounded(cx - lw // 2 - 1, cy - 10, lw + 2, 21, 4, OUTLINE)
        rounded(cx - lw // 2, cy - 9, lw, 19, 4, CREAM)
        display.set_pen(INK)
        display.text(s, cx - sw // 2, cy - 7, -1, 2)
    else:
        rounded(cx - 9, cy - 10, 18, 21, 4, OUTLINE)
        rounded(cx - 8, cy - 9, 16, 19, 4, CREAM)
        circ(cx, cy - 2, 4, GOLD_DIM)
        circ(cx, cy - 2, 2, CREAM)
        rect(cx - 5, cy - 1, 11, 8, GOLD_DIM)
        rect(cx - 1, cy + 1, 2, 3, INK)
        if day == 1:
            text_center("le 1er décembre", GIFT_Y + GIFT_H + 5, 1, INK, shadow=False, cx=GIFT_X + GIFT_W // 2)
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


def gift_hit(x, y):
    return GIFT_X - 12 <= x <= GIFT_X + GIFT_W + 12 and GIFT_Y - 24 <= y <= GIFT_Y + GIFT_H + 6


NOTE_SPRITE = sprite_runs((
    "...kk.",
    "...kgk",
    "...k.k",
    "...k..",
    ".kkk..",
    "kgggk.",
    ".kkk..",
))
FLOATING_NOTES = []
_note_seen = 0


def draw_song(t):
    """Pendant une chanson : son titre, et des notes qui s'envolent en rythme."""
    global _note_seen
    if sound.song_name and sound.note_count != _note_seen:
        _note_seen = sound.note_count
        FLOATING_NOTES.append([40 + rnd() * 160, 150 + rnd() * 30, now_ms(), rnd() * 6.28])
    pal = {"k": OUTLINE, "g": GOLD}
    for n in FLOATING_NOTES[:]:
        age = time.ticks_diff(now_ms(), n[2]) / 1000
        if age > 2.5:
            FLOATING_NOTES.remove(n)
            continue
        draw_sprite(NOTE_SPRITE, n[0] + math.sin(n[3] + age * 3) * 6, n[1] - age * 40, pal)
    if sound.song_name and time.ticks_diff(now_ms(), sound.song_t0) < 4000:
        w = text_w(sound.song_name, 1) + 26
        rounded(WIDTH // 2 - w // 2, 54, w, 14, 4, CREAM)
        draw_sprite(NOTE_SPRITE, WIDTH // 2 - w // 2 + 4, 57, pal)
        display.set_pen(INK)
        display.text(sound.song_name, WIDTH // 2 - w // 2 + 14, 57, -1, 1)


JOURS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
MOIS = ("janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
INFO_PEN = pen(205, 212, 235)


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
        text_center(s, 38, 1, INFO_PEN)
        return
    for i, s in enumerate(lines):
        x = WIDTH - 5 - text_w(s, 1)
        display.set_pen(SHADOW)
        display.text(s, x + 1, 7 + i * 11, -1, 1)
        display.set_pen(INFO_PEN)
        display.text(s, x, 6 + i * 11, -1, 1)


def draw_title(days, party, t, info):
    draw_info(info, party)
    if party:
        bounce = int(math.sin(t * 3) * 3)
        msg = "Joyeux Noël !"
        x = WIDTH // 2 - text_w(msg, 3) // 2
        for i, ch in enumerate(msg):
            c = CONFETTI_COLORS[(i + int(t * 4)) % 5]
            text_shadow(ch, x, 8 + bounce + int(math.sin(t * 5 + i * 0.6) * 2), 3, c)
            x += text_w(ch, 3) + 3
        return
    # Un gros chiffre doré, lisible depuis l'autre bout de la pièce
    num = str(days)
    line1 = "jour" if days == 1 else "jours"
    line2 = "avant Noël !"
    wn = text_w(num, 5)
    x = 7          # calé à gauche : la date et l'heure sont à droite
    y = 4
    display.set_pen(SHADOW)
    display.text(num, x + 3, y + 3, -1, 5)
    display.set_pen(NUMBER_EDGE)
    for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, -2), (-2, 2), (2, 2)):
        display.text(num, x + ox, y + oy, -1, 5)
    display.set_pen(GOLD)
    display.text(num, x, y, -1, 5)
    rx = x + wn + 8
    text_shadow(line1, rx, y + 3, 2, GOLD)
    text_shadow(line2, rx, y + 22, 2)


def draw_bar(opened, avail_days):
    rect(0, 221, WIDTH, 19, BAR)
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


def bar_hit(x, y):
    if y < 218:
        return None
    i = int((x - 5 + 5) // 10)
    return i + 1 if 0 <= i < 24 else None


def draw_bubble(msg, t):
    lines = wrap(msg, 190, 2)
    h = len(lines) * 20 + 12
    y = 70
    rounded(20, y, 200, h, 8, CREAM)
    tri(112, y + h - 1, 128, y + h - 1, 122, y + h + 10, CREAM)
    for i, line in enumerate(lines):
        text_center(line, y + 9 + i * 20, 2, INK, shadow=False)


def draw_sky_label(text, x, y):
    """Petite étiquette avec le nom d'un astre touché, juste à côté de lui."""
    w = text_w(text, 1) + 8
    lx = max(2, min(WIDTH - w - 2, x - w // 2))
    ly = y + 9 if y < 80 else y - 21
    rounded(lx - 1, ly - 1, w + 2, 14, 4, OUTLINE)
    rounded(lx, ly, w, 12, 4, CREAM)
    display.set_pen(INK)
    display.text(text, lx + 4, ly + 2, -1, 1)


class Card:
    def __init__(self, day, is_new):
        self.day = day
        self.is_new = is_new
        kind, body, answer = SURPRISES[day - 1]
        self.kind = kind
        self.title, _ = CARD_STYLES.get(kind, CARD_STYLES["defi"])
        self.color = CARD_PENS.get(kind, CARD_PENS["defi"])
        self.lines = wrap(body, 204, 2)
        self.answer_lines = wrap(answer, 204, 2) if answer else []
        self.show_answer = False
        self.t0 = now_ms()

    def tap(self):
        """True s'il faut fermer la carte."""
        if self.answer_lines and not self.show_answer:
            self.show_answer = True
            play(SND_ANSWER)
            burst(120, 170, 20, CONFETTI_COLORS, gravity=0.08)
            return False
        return True

    def draw(self, t):
        age = time.ticks_diff(now_ms(), self.t0) / 1000
        p = min(1.0, age / 0.35)
        off = int((1 - p) * (1 - p) * 240)
        x, y, w, h = 8, 8 + off, 224, 210
        rounded(x + 2, y + 3, w, h, 10, SHADOW)
        rounded(x, y, w, h, 10, CREAM)
        rounded(x, y, w, 34, 10, self.color)
        rect(x, y + 24, w, 10, self.color)
        text_shadow(self.title, x + 10, y + 9, 2)
        jour = "Jour " + str(self.day)
        display.set_pen(WHITE)
        display.text(jour, x + w - 10 - text_w(jour, 1), y + 13, -1, 1)
        name = ELEMENTS[self.day - 1][0]
        display.set_pen(TREE)
        label = "Nouveau dans le village :" if self.is_new else "Dans le village :"
        display.text(label, x + 10, y + 40, -1, 1)
        display.set_pen(RED_DARK)
        display.text(name, x + 10, y + 50, -1, 1)
        ly = y + 66
        display.set_pen(INK)
        for line in self.lines:
            display.text(line, x + 10, ly, -1, 2)
            ly += 20
        if self.answer_lines:
            ly += 6
            if self.show_answer:
                display.set_pen(self.color)
                for line in self.answer_lines:
                    display.text(line, x + 10, ly, -1, 2)
                    ly += 20
            else:
                display.set_pen(self.color)
                display.text("?", x + w // 2 - 4, ly + int(math.sin(t * 4) * 2), -1, 3)
        if p >= 1.0 and math.sin(t * 3) > -0.5:
            if self.answer_lines and not self.show_answer:
                hint = "Touche pour voir la réponse"
            else:
                hint = "Touche pour fermer"
            display.set_pen(GREY)
            display.text(hint, x + w // 2 - text_w(hint, 1) // 2, y + h - 14, -1, 1)
