"""L'ambiance du moment : couleurs du ciel et du paysage selon l'heure et la météo.

update_env() recalcule tout (toutes les 30 s) ; les autres modules lisent
les valeurs via le module (env.SNOW, env.LIGHT...) pour avoir la dernière.
"""
import math

from .astro import altaz, days_j2000, moon_spans, sky_xy, sun_and_moon, update_sky_points
from .colors import BAR
from .core import SCREEN_W, mix
from .dates import paris_offset
from .net import sky_bodies, sky_fresh, weather, weather_effects

SNOW = color.rgb(235, 242, 255)
SNOW_SHADE = color.rgb(200, 214, 240)
MOUNT_FAR = color.rgb(44, 52, 108)
MOUNT_FAR_DARK = color.rgb(34, 41, 90)
MOUNT_CAP = color.rgb(175, 185, 225)
MOUNT_CAP_DARK = color.rgb(135, 145, 195)
HILLS = color.rgb(26, 33, 74)
FOREST = color.rgb(14, 36, 54)
# Valeurs de départ, remplacées par update_env() dès la première image.
SKY = [BAR] * 24
MOON_POS = None
MOON_LIT = 1.0
MOON_WAXING = True
SUN_ALT = 0.0
MOON_ALT = 0.0
HORIZON_GLOW = None   # (x, [6 couleurs]) au lever / coucher
# Halo du lever / coucher : anneaux du plus large (presque le ciel) au plus vif
GLOW_RINGS = ((118, 44), (98, 36), (80, 29), (63, 22), (47, 16), (32, 11))
GLOW_Y = 140          # centre des anneaux (derrière les montagnes)
VEIL = 0.0          # 0 = ciel dégagé, ~0.85 = soleil/lune à peine devinés
LIGHT = 0.0        # 0 = nuit noire, 1 = plein jour
GOLDEN = 0.0       # lueur dorée du lever / coucher de soleil
SUN_POS = None
FX = {"precip": "neige", "amount": 0.3, "storm": False, "fog": False, "cloud": 0.45, "wind": 6.0}
NIGHT_SKY = ((5, 7, 28), (20, 28, 78), (72, 56, 118))
DAY_SKY = ((62, 118, 200), (118, 170, 228), (200, 222, 246))
MOUNT_HAZE = MOUNT_HAZE_CAP = MOUNT_LIT = FOREST_SNOW = BAR
CLOUD_PEN = CLOUD_SHADE = FOG_PEN = RAIN_PEN = SUN_CORE = SUN_GLOW = MOON_PEN = MOON_CRATER = MOON_SHADOW = BAR


def update_env(y, m, d, hour, minute):
    """Recalcule le ciel et les couleurs du paysage pour l'heure et la météo."""
    global LIGHT, GOLDEN, SUN_POS, SKY, MOUNT_FAR, MOUNT_FAR_DARK, MOUNT_CAP, MOUNT_CAP_DARK
    global HILLS, FOREST, SNOW, SNOW_SHADE, CLOUD_PEN, CLOUD_SHADE, FOG_PEN, RAIN_PEN
    global MOUNT_HAZE, MOUNT_HAZE_CAP, MOUNT_LIT, FOREST_SNOW
    global SUN_CORE, SUN_GLOW, MOON_PEN, MOON_CRATER, MOON_POS, MOON_LIT, MOON_WAXING, SUN_ALT, MOON_SHADOW
    global MOON_ALT, VEIL, HORIZON_GLOW
    hours_utc = hour + minute / 60 - paris_offset(y, m, d)
    (sun_alt, sun_az), (moon_alt, moon_az), MOON_LIT, MOON_WAXING = sun_and_moon(y, m, d, hours_utc)
    n = days_j2000(y, m, d, hours_utc)
    if sky_fresh():
        # plus précis que notre calcul simplifié (surtout pour la lune)
        if "Sun" in sky_bodies:
            sun_alt, sun_az = altaz(sky_bodies["Sun"][0], sky_bodies["Sun"][1], n)
        if "Moon" in sky_bodies:
            mb = sky_bodies["Moon"]
            moon_alt, moon_az = altaz(mb[0], mb[1], n)
            if mb[3] is not None:
                # "phase" = position dans le cycle lunaire (0 nouvelle, 50 pleine, 100 nouvelle)
                cycle = mb[3] / 100
                MOON_LIT = (1 - math.cos(cycle * 2 * math.pi)) / 2
                MOON_WAXING = cycle < 0.5
    SUN_ALT = sun_alt
    MOON_ALT = moon_alt
    MOON_SPANS[:] = moon_spans(MOON_LIT, MOON_WAXING)
    # Comme dehors : nuit noire sous -10° (aube nautique), déjà assez clair à -6°
    # (aube civile), plein jour dès que le soleil se lève.
    light = max(0.0, min(1.0, (sun_alt + 10) / 10))
    light = light * light * (3 - 2 * light)     # transition douce
    # heure dorée courte : de -4° à +5°, au plus fort juste au lever / coucher
    golden = max(0.0, 1 - abs(sun_alt - 0.5) / 4.5)
    precip, amount, storm, fog = weather_effects()
    cloud = weather["cloud"] / 100
    FX.update(precip=precip, amount=amount, storm=storm, fog=fog, cloud=cloud, wind=weather["wind"])

    grey = min(0.75, cloud * 0.5 + (0.25 if precip else 0) + (0.2 if storm else 0))
    if fog:
        grey = max(grey, 0.6)
    VEIL = min(0.85, cloud * 0.9 + (0.3 if precip else 0) + (0.4 if fog else 0) + (0.2 if storm else 0))
    # Lever / coucher : heure bleue (soleil juste sous l'horizon) puis heure dorée.
    # Les nuages épais éteignent les couleurs.
    twilight = max(0.0, 1 - abs(sun_alt + 3.5) / 4.5) * (1 - VEIL * 0.7)   # de -8° à +1°
    golden *= 1 - VEIL * 0.7
    warm = max(golden, twilight * 0.9)
    g = mix((28, 30, 44), (150, 158, 172), light)
    top = mix(mix(mix(NIGHT_SKY[0], DAY_SKY[0], light), (45, 40, 115), twilight * 0.6), g, grey)
    mid = mix(mix(mix(NIGHT_SKY[1], DAY_SKY[1], light), (195, 95, 150), warm * 0.65), g, grey)
    horizon = mix((255, 165, 80), (235, 95, 85), twilight)      # orange, puis rouge après le coucher
    low = mix(mix(mix(NIGHT_SKY[2], DAY_SKY[2], light), horizon, warm * 0.85), g, grey * 0.8)
    sky = []
    for i in range(24):
        f = i / 23
        c = mix(top, mid, f / 0.6) if f < 0.6 else mix(mid, low, (f - 0.6) / 0.4)
        sky.append(color.rgb(*c))
    SKY = sky

    def lit(night, day):
        return color.rgb(*mix(night, day, light))
    MOUNT_FAR = lit((44, 52, 108), (120, 142, 192))
    MOUNT_FAR_DARK = lit((34, 41, 90), (96, 116, 168))
    MOUNT_CAP = lit((175, 185, 225), (248, 250, 255))
    MOUNT_CAP_DARK = lit((135, 145, 195), (208, 218, 238))
    HILLS = lit((26, 33, 74), (82, 112, 152))
    MOUNT_HAZE = color.rgb(*mix(mix((44, 52, 108), (120, 142, 192), light), low, 0.45))
    MOUNT_HAZE_CAP = color.rgb(*mix(mix((175, 185, 225), (248, 250, 255), light), low, 0.35))
    MOUNT_LIT = lit((54, 63, 122), (140, 160, 205))
    FOREST_SNOW = lit((60, 80, 110), (200, 215, 230))
    FOREST = lit((14, 36, 54), (36, 82, 78))
    SNOW = lit((214, 224, 250), (246, 249, 255))
    SNOW_SHADE = lit((165, 180, 225), (205, 218, 240))
    FOG_PEN = lit((70, 76, 105), (214, 219, 230))
    if fog:
        fc = mix((70, 76, 105), (214, 219, 230), light)

        def foggy(night, day, k):
            return color.rgb(*mix(mix(night, day, light), fc, k))
        MOUNT_FAR = foggy((44, 52, 108), (120, 142, 192), 0.8)
        MOUNT_FAR_DARK = foggy((34, 41, 90), (96, 116, 168), 0.8)
        MOUNT_CAP = foggy((175, 185, 225), (248, 250, 255), 0.7)
        MOUNT_CAP_DARK = foggy((135, 145, 195), (208, 218, 238), 0.7)
        HILLS = foggy((26, 33, 74), (82, 112, 152), 0.6)
        FOREST = foggy((14, 36, 54), (36, 82, 78), 0.45)
    if warm > 0.05 and not fog:
        def glow(night, day, tint, k):
            return color.rgb(*mix(mix(night, day, light), tint, warm * k))
        # alpenglow : le sommet des montagnes rosit
        MOUNT_CAP = glow((175, 185, 225), (248, 250, 255), (255, 175, 185), 0.65)
        MOUNT_CAP_DARK = glow((135, 145, 195), (208, 218, 238), (205, 125, 170), 0.6)
        MOUNT_LIT = glow((54, 63, 122), (140, 160, 205), (190, 120, 150), 0.5)
        MOUNT_FAR = glow((44, 52, 108), (120, 142, 192), (110, 70, 130), 0.35)
        haze = mix(mix((44, 52, 108), (120, 142, 192), light), low, 0.45)
        MOUNT_HAZE = color.rgb(*mix(haze, (170, 100, 140), warm * 0.4))
        # neige dorée, ombres violettes
        SNOW = glow((214, 224, 250), (246, 249, 255), (255, 214, 195), 0.45)
        SNOW_SHADE = glow((165, 180, 225), (205, 218, 240), (185, 150, 205), 0.55)
    RAIN_PEN = lit((105, 120, 170), (160, 180, 215))
    cl = mix((52, 57, 88), (246, 248, 252), light)
    if precip or storm:
        cl = mix(cl, mix((34, 37, 54), (120, 125, 140), light), 0.55)
    cl = mix(cl, (255, 160, 130), warm * 0.6)
    CLOUD_PEN = color.rgb(*cl)
    CLOUD_SHADE = color.rgb(*mix(mix(cl, (0, 0, 20), 0.22), (175, 95, 140), warm * 0.4))
    # grande lueur chaude sur l'horizon, du côté du soleil
    def sky_at(y):
        f = y / 190
        return mix(top, mid, f / 0.6) if f < 0.6 else mix(mid, low, (f - 0.6) / 0.4)

    HORIZON_GLOW = None
    if warm > 0.15 and -9 < sun_alt < 8:
        gx = int(SCREEN_W // 2 + ((sun_az - 180 + 180) % 360 - 180) * 1.05)
        gx = max(-20, min(SCREEN_W + 20, gx))
        # chaque anneau part de la couleur du ciel à la hauteur de son bord : il s'y fond
        HORIZON_GLOW = (gx, [color.rgb(*mix(sky_at(GLOW_Y - ry), horizon, k * warm))
                             for (rx, ry), k in zip(GLOW_RINGS, (0.14, 0.28, 0.42, 0.56, 0.71, 0.86))])
    SUN_POS = sky_xy(sun_alt, sun_az)
    MOON_POS = sky_xy(moon_alt, moon_az)
    # Derrière les nuages, le soleil et la lune se fondent dans la couleur du ciel
    sc = sky_at(SUN_POS[1] if SUN_POS else 80)
    sun = mix((255, 242, 175), (255, 150, 60), max(golden, twilight))
    SUN_CORE = color.rgb(*mix(sun, sc, VEIL * 0.7))
    SUN_GLOW = color.rgb(*mix(mix(sun, sc, 0.55), sc, VEIL * 0.6))
    mc = sky_at(MOON_POS[1] if MOON_POS else 80)
    moon = mix((250, 240, 200), (226, 232, 244), light)
    MOON_PEN = color.rgb(*mix(moon, mc, VEIL * 0.65))
    MOON_CRATER = color.rgb(*mix(mix((220, 210, 175), (200, 208, 228), light), mc, VEIL * 0.65))
    MOON_SHADOW = color.rgb(*mix(mix(mix((30, 34, 70), mix(top, mid, 0.7), light), (0, 0, 0), 0.1), mc, VEIL * 0.7))
    LIGHT, GOLDEN = light, golden
    update_sky_points(n, LIGHT, VEIL)


MOON_SPANS = []     # ombre de la phase : (dx, dy, largeur), recalculée avec le ciel
