"""Les sprites en pixel art.

Les personnages sont dessinés à la main ("." = transparent, "k" = contour) ;
les sapins et la maison sont générés à l'import, ce qui prend une ou deux
secondes sur le Tufty (d'où l'import tardif dans app.py).
"""
import math

from .colors import (
    BLUE,
    BOW_RED,
    DOOR,
    GOLD,
    GREEN,
    ICE,
    LOG_SHADOW,
    OUTLINE,
    PINK,
    RED,
    RED_DARK,
    SHUTTER,
    SNOWY_TREE,
    SNOWY_TREE_DARK,
    TREE,
    TREE_DARK,
    TREE_LIGHT,
    TRUNK,
    WALL,
    WALL_DARK,
    WARM,
    WHITE,
    WINDOW_OFF,
)
from .gfx import Grid, sprite_runs

GARLAND = [(62, 136), (72, 140), (82, 144), (54, 160), (64, 163), (74, 166), (85, 169),
           (48, 184), (59, 187), (70, 189), (81, 189), (92, 187)]
BAUBLES = [(259, 165, RED), (267, 171, GOLD), (253, 183, BLUE), (265, 186, RED), (274, 191, GOLD), (248, 192, PINK)]
STRING_LIGHTS = []
for _i in range(9):
    _f = _i / 8
    STRING_LIGHTS.append((int(148 + 34 * _f), int(151 - 15 * _f + math.sin(_f * math.pi) * 6)))


BIG_TREE_TIERS = ((142, 197, 32), (125, 176, 27), (108, 154, 21))
TINSEL = []
for _top, _bot, _hw in BIG_TREE_TIERS:
    for _k in range(0, 31):
        _f = _k / 30
        TINSEL.append((int(72 - _hw * 0.75 + _f * _hw * 1.5),
                       int(_top + (_bot - _top) * 0.72 - _f * 7 + math.sin(_f * math.pi) * 4)))


CANDY_CANES = [(58, 148), (86, 160), (66, 178), (90, 183)]


def make_pine(tiers, cx, x0, y0, w, h, snow=True):
    """Un sapin à étages, ombré en tramage, avec de la neige qui goutte."""
    g = Grid(w, h)
    c = cx - x0
    bt = tiers[0][1] - y0
    g.rect(c - 4, bt - 6, 8, 9, "t")
    g.rect(c + 1, bt - 6, 3, 9, "T")
    for i, (top, bottom, hw) in enumerate(tiers):
        t, b = top - y0, bottom - y0

        def shade(x, y, hw=hw):
            rel = (x + 0.5 - c) / hw
            if rel > 0.3:
                return "G"
            if rel > 0.15:      # tramage étroit à la frontière ombre / lumière
                return "G" if (x + y) % 2 else "g"
            if rel < -0.5 and (x * 3 + y) % 5 == 0:
                return "l"
            return "g"
        if i:
            # ombre de cet étage sur celui du dessous
            for x in range(int(c - hw), int(c + hw) + 1):
                for y in (b - 1, b, b + 1, b + 2):
                    if g.get(x, y) in (103, 108):  # g, l
                        g.px(x, y, "G")
        g.tri(c, t, c - hw, b - 2, c + hw, b - 2, shade)
        n = max(3, int(hw / 4))
        step = (2 * hw - 8) / (n - 1)
        for k in range(n):
            sx = int(c - hw + 4 + k * step)
            for dy in range(0, 5):
                ww = int(math.sqrt(16 - dy * dy) + 0.4)
                for x in range(sx - ww, sx + ww + 1):
                    g.px(x, b - 2 + dy, shade(x, b - 2 + dy))
        if snow:
            hgt = (b - t) * 0.4
            ww = hw * 0.42

            def sshade(x, y):
                return "S" if x + 0.5 > c + 1 else "w"
            g.tri(c, t - 1, c - ww, t + hgt, c + ww, t + hgt, sshade)
            for x in range(int(c - ww) + 1, int(c + ww)):
                drip = 1 + (2 if (x * 7) % 5 == 0 else 0) + (1 if x % 3 == 0 else 0)
                for d in range(drip):
                    g.px(x, int(t + hgt) + d, sshade(x, 0))
    g.outline()
    return g.runs()


def make_house(lit):
    """La maison en rondins (origine à l'écran : 94, 118)."""
    g = Grid(66, 82)
    g.tri(32, 2, 0, 38, 64, 38, lambda x, y: "S" if x > 32 else "w")

    def roof(x, y):
        r = (y - 10) // 4
        if (y - 10) % 4 == 3:
            return "q"
        if (y - 10) % 4 == 1 and (x + r * 3) % 6 == 0:
            return "q"
        return "Q" if x > 32 else "r"
    g.tri(32, 9, 6, 37, 58, 37, roof)
    for y in range(34, 79):
        for x in range(12, 53):
            if (y - 34) % 5 == 4:
                ch = "B" if x < 42 else "D"
            elif (y - 34) % 5 == 0 and (x * 7 + y) % 11 == 0:
                ch = "B"
            else:
                ch = "b" if x < 42 else "B"
            g.px(x, y, ch)
    for k in range(9):
        g.circle(int(3 + k * 7.3), 39, 3, "w" if k < 5 else "S")
    for k, ln in enumerate((3, 5, 2, 4, 6, 3, 2, 5, 4)):
        x = 7 + k * 6
        g.px(x + 1, 42, "i")
        for d in range(ln):
            g.px(x, 42 + d, "i")
    # lucarne ronde
    g.circle(32, 24, 5, "k")
    g.circle(32, 24, 4, "y" if lit else "n")
    if lit:
        g.rect(29, 21, 2, 2, "Y")
    g.rect(32, 19, 1, 11, "k")
    g.rect(27, 24, 11, 1, "k")
    # fenêtres avec volets
    for wx in (15, 41):
        g.rect(wx - 4, 41, 17, 11, "k")
        for y in range(42, 51):
            g.rect(wx - 3, y, 2, 1, "V" if y % 2 else "v")
            g.rect(wx + 10, y, 2, 1, "V" if y % 2 else "v")
        g.rect(wx, 42, 9, 9, "y" if lit else "n")
        if lit:
            g.rect(wx, 42, 3, 3, "Y")
            g.px(wx + 6, 47, "Y")
        g.rect(wx + 4, 42, 1, 9, "k")
        g.rect(wx, 46, 9, 1, "k")
        g.rect(wx - 3, 51, 15, 2, "w")
        g.px(wx + 1, 53, "i")
        g.px(wx + 1, 54, "i")
        g.px(wx + 7, 53, "i")
    # porte
    g.rect(25, 55, 14, 24, "k")
    g.rect(26, 56, 12, 23, "d")
    for x in (29, 32, 35):
        g.rect(x, 57, 1, 21, "D")
    g.rect(26, 56, 12, 1, "D")
    g.px(35, 67, "y")
    g.outline()
    return g.runs()


SNOWMAN_SPRITE = (
    "..........kkkkkkk.........",
    "..........khhhhgk.........",
    "..........khhhhgk.........",
    "..........khhhhgk.........",
    "..........krrrrqk.........",
    "........kkkkkkkkkkk.......",
    "........khhhhhhhhgk.......",
    ".........kkwwwwwkk........",
    "........kwwwwwwwwsk.......",
    "........kwewwwewwsk.......",
    "........kwwwwooook........",
    "........kpwwwwwwpsk.......",
    "........kwwekekwwsk.......",
    ".........kkwwwwskk........",
    "........krrrrrrrrqk.......",
    "........kqrrrrrqrrk.......",
    ".......kwwwwwwkrrqsk......",
    "......kwwwwwwwkrqwssk.....",
    ".....kwwwwewwwkrqwwssk....",
    "....kwwwwwwwwwkkkwwssk....",
    "....kwwwwwewwwwwwwwsssk...",
    "....kwwwwwwwwwwwwwwssk....",
    ".....kwwwwewwwwwwwssk.....",
    "......kkwwwwwwwwwsskk.....",
    ".....kwwwwwwwwwwwwwsskk...",
    "....kwwwwwwwwwwwwwwwsssk..",
    "...kwwwwwwwwewwwwwwwssssk.",
    "..kwwwwwwwwwwwwwwwwwwsssk.",
    "..kwwwwwwwwwwwwwwwwwwsssk.",
    "..kwwwwwwwwwewwwwwwwssssk.",
    "..kswwwwwwwwwwwwwwwwssssk.",
    "...kswwwwwwwwwwwwwwssssk..",
    "....kssswwwwwwwwsssssskk..",
    ".....kkssssssssssssskk....",
    ".......kkkkkkkkkkkkk......",
)


def _undress(rows):
    """Le bonhomme sans chapeau ni écharpe (avant le jour 12)."""
    out = []
    for i, r in enumerate(rows):
        if i < 7:
            out.append("." * len(r))
        elif i in (14, 15):
            out.append(r.replace("r", "w").replace("q", "s"))
        else:
            out.append(r.replace("rq", "ws").replace("r", "w").replace("q", "s"))
    return out


FOX_SIT = (
    "...........k...k.....",
    "..........kdk.kdk....",
    "..........kdokkodk...",
    ".........kooooooook..",
    ".........kolooboook..",
    ".........kooowwwwwbk.",
    "....kkk..kkowwwwwkk..",
    "...koook..kowwwwk....",
    "..kolooooookooooook..",
    "..kooooooookooooook..",
    "..kooddooookowwoodk..",
    "...kwwddookoowwwodk..",
    "...kwwwkkkooowwwodk..",
    "....kkk..koowwwoodk..",
    ".........kdnnkknndk..",
    ".........knnk..knnk..",
    "..........kk....kk...",
)
FOX_RUN = ((
    "..................k...k.",
    ".................kdk.kdk",
    "..kkkk...........kooooo.",
    ".kwwook.........kolooobk",
    "kwwoooookkkkkkkkoooowwwk",
    ".kkoooooooooooooooowwwkk",
    "...kooolllllloooooowwk..",
    "....kooooooooooooook....",
    "....kowwwoooooowwok.....",
    "...knnk.kkkkkkk.knnk....",
    "..knnk...........knnk...",
    "..kk..............kk....",
), (
    "..................k...k.",
    ".................kdk.kdk",
    ".................kooooo.",
    "..kkkk..........kolooobk",
    ".kwwookkkkkkkkkkoooowwwk",
    "kwwooooooooooooooooowwkk",
    ".kkoooolllllloooooowwk..",
    "....kooooooooooooook....",
    "....kowwwoooooowwok.....",
    ".....knnk.kkkk.knnk.....",
    "......knnk....knnk......",
    ".......kk......kk.......",
))
RABBIT_SPRITE = (
    "......kk.kk...",
    ".....kbpkbpk..",
    ".....kbpkbpk..",
    ".....kbpkbpk..",
    ".....kbbkbbk..",
    "....kbbbbbbbk.",
    "....kbbbbebbk.",
    "....klbbbbbpk.",
    "..kkkbbbbbbk..",
    ".kbbbbbbbbk...",
    "kwbbllbbbbbk..",
    "kwwbllbbbbbk..",
    ".kwbbbbbddbk..",
    "..kbbbbbddk...",
    "..kddkkkddk...",
    "...kk...kk....",
)
OWL_OPEN = (
    ".kk.......kk.",
    ".kbk.....kbk.",
    ".kbbkkkkkbbk.",
    "kbbbbbbbbbbbk",
    "kbwwwbbbwwwbk",
    "kwyeywbwyeywk",
    "kwyyywowyyywk",
    "kbwwwbobwwwbk",
    "kbblllllllbbk",
    "kbdlldlldldbk",
    "kbllldllldlbk",
    ".kbdlllllldk.",
    "..kkokkkokk..",
    "...ko...ko...",
)
OWL_BLINK = tuple(r.replace("yey", "kkk").replace("yyy", "www") for r in OWL_OPEN)
OWL_LOOK = tuple(r.replace("yey", "yye") for r in OWL_OPEN)
CAT_SIT = (
    ".k...k.......",
    "kck.kck......",
    "kcckcck......",
    "kcccccck.....",
    "kcyccyck.....",
    "kcccpcck.....",
    ".kcccck......",
    ".kcccck..kk..",
    "kcccccck.kck.",
    "kcccccck..kck",
    "kccccccck.kck",
    "kccccccckkck.",
    ".kkkkkkkkkk..",
)
CAT_SWISH = (
    ".k...k.......",
    "kck.kck......",
    "kcckcck......",
    "kcccccck.....",
    "kcyccyck..kk.",
    "kcccpcck.kck.",
    ".kcccck..kck.",
    ".kcccck.kck..",
    "kcccccckkck..",
    "kccccccckk...",
    "kccccccck....",
    "kccccccck....",
    ".kkkkkkkk....",
)
SLED_SPRITE = (
    "..kkkkkkkkkkkkkkkkkkkkkkkkkk....",
    ".kwwwwwwwwwwwwwwwwwwwwwwwwwwk...",
    ".kllllllllllllllllllllllllllk...",
    ".krrrrrrrrrrrrrrrrrrrrrrrrrrk...",
    ".kqqqqqqqqqqqqqqqqqqqqqqqqqqk...",
    "..kkkkkkkkkkkkkkkkkkkkkkkkkk....",
    "....kuk..............kuk........",
    "....kuk..............kuk.....k..",
    "kkkkkukkkkkkkkkkkkkkkkukkkkkkuk.",
    "kuuuuuuuuuuuuuuuuuuuuuuuuuuuuk..",
    ".kkkkkkkkkkkkkkkkkkkkkkkkkkkk...",
)
GIFT_SPRITE = (
    "...kk..kk....",
    "..kyykkyyk...",
    "...kyykyyk...",
    "kkkkkkykkkkkk",
    "krrrrryrrrqqk",
    "kyyyyyyyyyzzk",
    "krrwrryrrrqqk",
    "krrrrryrrrqqk",
    "krrrrryrrwqqk",
    "krrrrryrrrqqk",
    "kkkkkkkkkkkkk",
)
LOCO_SPRITE = (
    "..............kkk...",
    "..kkkkkk......kbk...",
    "..krrrrk.....kkbkk..",
    "..krwwrk.....kgbgk..",
    "..krwwrkkkkkkkkkkk..",
    "..krrrrkbbbbbbbbbbk.",
    "..krrrrkbggggggggbbk",
    "..kyyyykbbbbbbbbbbbk",
    "..krrrrkyyyyyyyyyyyk",
    ".kkkkkkkkkkkkkkkkkkk",
    ".kek.kcek...kcek.kyk",
    "..k...kk.....kk..kk.",
)
WAGON_SPRITE = (
    ".ksssssssssssk.",
    ".krrrrrrrrrrrk.",
    ".krwwrrwwrrwwk.",
    ".krwwrrwwrrwwk.",
    ".krrrrrrrrrrrk.",
    ".kqqqqqqqqqqqk.",
    "kkkkkkkkkkkkkkk",
    "..kcek...kcek..",
    "...kk.....kk...",
)
SLEIGH_SPRITE = (
    "...........kk...........",
    "..........kwrk..........",
    ".........krrrk...kkk....",
    "........krrrrk..kgbyk...",
    "........kwwwwwk.kbygnk..",
    "........kppepk.knnnnnnk.",
    "......kkwwwwwwkknnnnnnk.",
    ".....krrkwwwwkrrknnnnk..",
    "kk..krrrrrkkrrrrrkkkk.kk",
    "kyk.kyyyyyyyyyyyyyyyykyk",
    ".kykrrrrrrrrrrrrrrrrrkk.",
    "..kykrrrrrrrrrrrrrrqqk..",
    "...kkkkkkkkkkkkkkkkkk...",
    "..kyyyyyyyyyyyyyyyyyyyk.",
    "...kkkkkkkkkkkkkkkkkkk..",
)
REINDEER = ((
    "kt.kt.........",
    ".ktkt.........",
    "..knnk........",
    ".rnenk........",
    "..knnkkkkkkk..",
    "...knnnnnnnnk.",
    "...knllllllnk.",
    "....knnnnnnk..",
    "...knk...knk..",
    "..knk.....knk.",
    "..kk.......kk.",
), (
    "kt.kt.........",
    ".ktkt.........",
    "..knnk........",
    ".rnenk........",
    "..knnkkkkkkk..",
    "...knnnnnnnnk.",
    "...knllllllnk.",
    "....knnnnnnk..",
    "....knk.knk...",
    "....knk.knk...",
    "....kk..kk....",
))
# Palettes (les couleurs de neige changent avec l'heure : complétées au dessin)
P_FOX = {"k": OUTLINE, "o": color.rgb(240, 125, 30), "d": color.rgb(190, 80, 20), "l": color.rgb(255, 170, 80),
         "w": color.rgb(250, 248, 240), "n": color.rgb(110, 60, 35), "b": color.rgb(20, 15, 20)}
P_RABBIT = {"k": OUTLINE, "b": color.rgb(175, 130, 95), "d": color.rgb(135, 95, 65), "l": color.rgb(215, 180, 145),
            "w": color.rgb(250, 248, 240), "p": color.rgb(245, 150, 175), "e": color.rgb(20, 15, 20)}
P_OWL = {"k": OUTLINE, "b": color.rgb(140, 90, 55), "d": color.rgb(100, 62, 38), "l": color.rgb(205, 160, 110),
         "w": color.rgb(250, 248, 235), "y": color.rgb(255, 200, 40), "e": color.rgb(20, 15, 20),
         "o": color.rgb(240, 130, 30)}
P_CAT = {"k": color.rgb(10, 8, 16), "c": color.rgb(35, 32, 48), "y": color.rgb(255, 215, 60),
         "p": color.rgb(240, 150, 170)}
P_SLED = {"k": OUTLINE, "r": color.rgb(215, 40, 50), "q": color.rgb(150, 25, 35), "l": color.rgb(255, 120, 120),
          "w": color.rgb(245, 248, 255), "u": color.rgb(165, 110, 70)}
P_LOCO = {"k": OUTLINE, "b": color.rgb(45, 45, 60), "g": color.rgb(90, 90, 110), "r": color.rgb(210, 40, 50),
          "y": color.rgb(255, 200, 40), "w": WARM, "e": color.rgb(20, 15, 20), "c": color.rgb(200, 200, 215)}
P_SLEIGH = {"k": OUTLINE, "r": color.rgb(215, 40, 50), "q": color.rgb(150, 25, 35), "y": color.rgb(255, 200, 40),
            "w": color.rgb(250, 250, 255), "p": color.rgb(250, 190, 160), "n": color.rgb(130, 85, 50),
            "g": color.rgb(40, 160, 70), "b": color.rgb(40, 90, 210), "e": color.rgb(20, 15, 20)}
P_DEER = {"k": OUTLINE, "n": color.rgb(140, 90, 55), "l": color.rgb(205, 160, 110), "t": color.rgb(190, 150, 100),
          "r": color.rgb(240, 30, 40), "e": color.rgb(20, 15, 20)}
P_SNOWMAN = {"k": OUTLINE, "h": color.rgb(35, 32, 45), "g": color.rgb(80, 78, 95), "r": color.rgb(220, 40, 50),
             "q": color.rgb(150, 25, 35), "o": color.rgb(245, 130, 30), "e": color.rgb(20, 15, 20),
             "p": color.rgb(255, 150, 160)}
P_TREE = {"k": OUTLINE, "g": TREE, "G": TREE_DARK, "l": TREE_LIGHT, "t": TRUNK, "T": color.rgb(75, 45, 25)}
P_WHITE_TREE = {"k": OUTLINE, "g": SNOWY_TREE, "G": SNOWY_TREE_DARK, "l": WHITE, "t": TRUNK, "T": color.rgb(75, 45, 25)}
P_HOUSE = {"k": OUTLINE, "r": color.rgb(185, 32, 42), "Q": color.rgb(130, 18, 28), "q": color.rgb(95, 10, 20),
           "b": WALL, "B": WALL_DARK, "D": LOG_SHADOW, "d": DOOR, "y": WARM, "Y": color.rgb(255, 240, 180),
           "n": WINDOW_OFF, "v": SHUTTER, "V": color.rgb(25, 85, 50), "i": ICE}
GIFT_COLORS = (
    {"r": RED, "q": RED_DARK, "y": GOLD, "z": color.rgb(200, 150, 20)},
    {"r": BLUE, "q": color.rgb(25, 60, 160), "y": WHITE, "z": color.rgb(200, 210, 230)},
    {"r": GREEN, "q": color.rgb(25, 120, 50), "y": BOW_RED, "z": color.rgb(160, 25, 35)},
)
WAGON_COLORS = ((BLUE, color.rgb(25, 60, 160)), (GREEN, color.rgb(25, 120, 50)), (RED, RED_DARK))
GIFT_PALS = []
for _c in GIFT_COLORS:
    _p = {"k": OUTLINE, "w": WHITE}
    _p.update(_c)
    GIFT_PALS.append(_p)


RUNS_SNOWMAN = sprite_runs(SNOWMAN_SPRITE)
RUNS_SNOWMAN_BARE = sprite_runs(_undress(SNOWMAN_SPRITE))
RUNS_FOX_SIT = sprite_runs(FOX_SIT)
RUNS_FOX_RUN = [sprite_runs(f) for f in FOX_RUN]
RUNS_RABBIT = sprite_runs(RABBIT_SPRITE)
RUNS_OWL = {"open": sprite_runs(OWL_OPEN), "blink": sprite_runs(OWL_BLINK), "look": sprite_runs(OWL_LOOK)}
RUNS_CAT = sprite_runs(CAT_SIT)
RUNS_CAT_SWISH = sprite_runs(CAT_SWISH)
RUNS_SLED = sprite_runs(SLED_SPRITE)
RUNS_GIFT = sprite_runs(GIFT_SPRITE)
RUNS_LOCO = sprite_runs(LOCO_SPRITE)
RUNS_WAGON = sprite_runs(WAGON_SPRITE)
RUNS_SLEIGH = sprite_runs(SLEIGH_SPRITE)
RUNS_DEER = [sprite_runs(f) for f in REINDEER]
BIG_TREE_X0, BIG_TREE_Y0 = 37, 104
SMALL_TREE_X0, SMALL_TREE_Y0 = 238, 144
RUNS_BIG_TREE = make_pine(((142, 197, 32), (125, 176, 27), (108, 154, 21)), 72, BIG_TREE_X0, BIG_TREE_Y0, 72, 100)
RUNS_SMALL_TREE = make_pine(((163, 196, 20), (148, 178, 15)), 262, SMALL_TREE_X0, SMALL_TREE_Y0, 50, 58, snow=False)
RUNS_HOUSE = {True: make_house(True), False: make_house(False)}
