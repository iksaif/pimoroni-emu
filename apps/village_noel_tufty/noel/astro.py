"""Le ciel réel : soleil, lune, étoiles et planètes vus depuis config.LATITUDE / LONGITUDE.

Calculs simplifiés (précision ~1°) et projection grand angle vers l'écran :
l'horizon est la crête des montagnes, le zénith le haut du ciel.
"""
import math

from . import config
from .core import SCREEN_W
from .net import sky_bodies, sky_fresh

# Petit calcul astronomique (précision ~1°) : hauteur et direction du soleil
# et de la lune vus depuis config.LATITUDE/config.LONGITUDE, et phase de la lune.
# L'écran regarde vers le sud : l'est est à gauche, l'ouest à droite.
RAD = math.pi / 180


def days_j2000(y, m, d, hours_utc):
    """Jours écoulés depuis le 1er janvier 2000 à midi (UTC), fraction comprise.

    Attention : MicroPython calcule en flottants 32 bits (~7 chiffres). Le jour
    julien (~2 461 000) n'y est précis qu'au quart de jour près (6 heures !) :
    on compte donc les jours en entiers exacts, et on n'ajoute la fraction de
    jour qu'à la fin, sur un petit nombre (~9 800, précis à la minute).
    """
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    days = (36525 * (y + 4716)) // 100 + (306001 * (m + 1)) // 10000 + d + b - 1524 - 2451545
    return days + (hours_utc / 24 - 0.5)


def sidereal_deg(n):
    """Heure sidérale de Greenwich (degrés) pour n jours depuis J2000.

    360,98...° par jour : on sépare les jours entiers (qui ne comptent que pour
    0,9856° chacun) de la fraction de jour, pour garder la précision en 32 bits.
    """
    whole = int(n // 1)
    return (280.46061837 + 0.98564736629 * whole + 360.98564736629 * (n - whole)) % 360


def altaz(ra, dec, n):
    ha = (sidereal_deg(n) + config.LONGITUDE - ra / RAD) * RAD
    sl, cl = math.sin(config.LATITUDE * RAD), math.cos(config.LATITUDE * RAD)
    alt = math.asin(sl * math.sin(dec) + cl * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.cos(dec) * math.sin(ha), math.sin(dec) * cl - math.cos(dec) * math.cos(ha) * sl)
    return alt / RAD, (az / RAD) % 360


def sun_and_moon(y, m, d, hours_utc):
    """((hauteur, azimut) du soleil, idem lune, fraction éclairée, croissante ?)"""
    n = days_j2000(y, m, d, hours_utc)
    eps = (23.439 - 0.0000004 * n) * RAD
    g = ((357.528 + 0.9856003 * n) % 360) * RAD
    ls = ((280.460 + 0.9856474 * n) % 360 + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * RAD
    sun = altaz(math.atan2(math.cos(eps) * math.sin(ls), math.cos(ls)),
                 math.asin(math.sin(eps) * math.sin(ls)), n)
    mm = (134.963 + 13.064993 * n) * RAD
    f = (93.272 + 13.229350 * n) * RAD
    lm = (218.316 + 13.176396 * n + 6.289 * math.sin(mm)) * RAD
    bm = 5.128 * math.sin(f) * RAD
    moon = altaz(math.atan2(math.sin(lm) * math.cos(eps) - math.tan(bm) * math.sin(eps), math.cos(lm)),
                  math.asin(math.sin(bm) * math.cos(eps) + math.cos(bm) * math.sin(eps) * math.sin(lm)), n)
    elong = lm - ls
    return sun, moon, (1 - math.cos(elong)) / 2, math.sin(elong) > 0


def sky_proj(alt, az):
    """Projection grand angle : (x, y) écran d'un point du ciel, horizon = crête.

    De l'est à l'ouest (~230°) en largeur, de l'horizon au zénith en hauteur.
    """
    rel = (az - config.ORIENTATION + 180) % 360 - 180      # 0 = droit devant
    x = SCREEN_W // 2 + rel * 1.05
    y = 117 - 71 * math.sin(alt * RAD) if alt > 0 else 117 - alt * 10
    return x, y


def sky_xy(alt, az):
    """Position à l'écran du soleil ou de la lune, ou None sous l'horizon.

    Hors du champ de vision, il reste au bord de l'écran, du bon côté.
    """
    if alt < -2:
        return None
    x, y = sky_proj(alt, az)
    return (int(max(16, min(SCREEN_W - 16, x))), int(max(58, y)))


def _tint(kelvin):
    for i, limit in enumerate((10000, 7500, 6000, 4500)):
        if kelvin >= limit:
            return i
    return 4


def load_stars():
    path = __file__.rsplit("/", 1)[0] + "/etoiles.csv" if "/" in __file__ else "etoiles.csv"
    stars = []
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                ra, dec, mag, kelvin, name, const = (line.strip().split(",") + ["", ""])[:6]
                dec = float(dec) * RAD
                stars.append((float(ra) * 15 * RAD, math.sin(dec), math.cos(dec), float(mag), _tint(int(kelvin)),
                              star_label(name, const) if float(mag) < 2.0 else None))
    except OSError as e:
        print("Pas de catalogue d'étoiles:", e)
    return stars


# Noms affichés quand on touche un astre (pour les enfants : en français,
# avec la constellation pour le retrouver dans le vrai ciel).
FRENCH_STARS = {"Betelgeuse": "Bételgeuse", "Aldebaran": "Aldébaran", "Vega": "Véga", "Altair": "Altaïr",
                "Regulus": "Régulus", "Antares": "Antarès", "Polaris": "L'étoile Polaire", "Spica": "L'Épi"}
CONSTELLATIONS = {
    "And": "Andromède", "Aql": "l'Aigle", "Aqr": "le Verseau", "Ari": "le Bélier", "Aur": "le Cocher",
    "Boo": "le Bouvier", "CMa": "le Grand Chien", "CMi": "le Petit Chien", "CVn": "les Chiens de chasse",
    "Cap": "le Capricorne", "Cas": "Cassiopée", "Cen": "le Centaure", "Cep": "Céphée", "Cet": "la Baleine",
    "Col": "la Colombe", "CrB": "la Couronne", "Crv": "le Corbeau", "Cyg": "le Cygne", "Dra": "le Dragon",
    "Eri": "l'Éridan", "Gem": "les Gémeaux", "Her": "Hercule", "Hya": "l'Hydre", "Leo": "le Lion",
    "Lep": "le Lièvre", "Lib": "la Balance", "Lup": "le Loup", "Lyr": "la Lyre", "Oph": "Ophiuchus",
    "Ori": "Orion", "Peg": "Pégase", "Per": "Persée", "Phe": "le Phénix", "PsA": "le Poisson austral",
    "Pup": "la Poupe", "Sco": "le Scorpion", "Ser": "le Serpent", "Sgr": "le Sagittaire", "Tau": "le Taureau",
    "Tri": "le Triangle", "UMa": "la Grande Ourse", "UMi": "la Petite Ourse", "Vel": "les Voiles",
    "Vir": "la Vierge",
}
PLANET_NAMES = {"Venus": "Vénus", "Jupiter": "Jupiter", "Mars": "Mars", "Saturn": "Saturne", "Mercury": "Mercure"}


def star_label(name, const):
    """« Bételgeuse - Orion », ou juste la constellation pour une étoile sans nom."""
    c = CONSTELLATIONS.get(const, "")
    if not name:
        return "Une étoile de " + c if c else None
    return FRENCH_STARS.get(name, name) + (" - " + c if c else "")


STARS = load_stars()
SKY_POINTS = []     # étoiles visibles : (x, y, niveau, teinte, phase, scintillement, brillante ?, nom)
PLANET_POINTS = []  # planètes visibles : (x, y, nom, grosse ?)


def _on_screen(x, y):
    return 2 <= x <= SCREEN_W - 3 and y >= 46


def update_sky_points(n, light, veil):
    """Calcule les étoiles et planètes visibles (appelé à chaque mise à jour du ciel).

    light : 0 nuit noire .. 1 plein jour ; veil : 0 ciel dégagé .. ~0.85 couvert.
    """
    darkness = 1 - light
    limit = -1.5 + 4.6 * darkness * darkness - veil * 3.5   # magnitude la plus faible visible
    pts = []
    if limit > -1.5 and STARS:
        lst = (sidereal_deg(n) + config.LONGITUDE) * RAD
        sl, cl = math.sin(config.LATITUDE * RAD), math.cos(config.LATITUDE * RAD)
        for i, (ra, sd, cd, mag, tint, label) in enumerate(STARS):
            if mag > limit:
                continue
            ha = lst - ra
            ch = math.cos(ha)
            salt = sl * sd + cl * cd * ch
            if salt <= 0.02:
                continue
            az = math.atan2(-cd * math.sin(ha), sd * cl - cd * ch * sl) / RAD
            x, y = sky_proj(math.asin(salt) / RAD, az)
            if not _on_screen(x, y):
                continue
            level = min(4, 1 + int((limit - mag) * 1.6))
            twinkle = 60 if salt < 0.3 else 30           # scintille plus près de l'horizon
            pts.append((int(x), int(y), level, tint, (i * 37) & 255, twinkle, mag < 1.0, label))
    SKY_POINTS[:] = pts
    planets = []
    if sky_fresh():
        for name in ("Venus", "Jupiter", "Mars", "Saturn", "Mercury"):
            b = sky_bodies.get(name)
            if not b or b[2] > limit + 0.5:
                continue
            alt, az = altaz(b[0], b[1], n)
            if alt < 1:
                continue
            x, y = sky_proj(alt, az)
            if _on_screen(x, y):
                planets.append((int(x), int(y), name, b[2] < -1))
    PLANET_POINTS[:] = planets


def sky_object_at(x, y, moon_pos=None, sun_pos=None):
    """Le nom de l'astre touché en (x, y), ou None (planètes, étoiles brillantes, lune, soleil)."""
    if moon_pos and abs(x - moon_pos[0]) < 16 and abs(y - moon_pos[1]) < 16:
        return "La Lune", moon_pos
    if sun_pos and abs(x - sun_pos[0]) < 16 and abs(y - sun_pos[1]) < 16:
        return "Le Soleil", sun_pos
    best, best_d = None, 10 * 10                  # rayon de 10 pixels : un doigt n'est pas fin
    for px, py, name, big in PLANET_POINTS:
        d = (px - x) ** 2 + (py - y) ** 2
        if d < best_d:
            best, best_d = (PLANET_NAMES.get(name, name) + " - une planète", (px, py)), d
    if best:
        return best
    for pt in SKY_POINTS:
        if pt[7]:
            d = (pt[0] - x) ** 2 + (pt[1] - y) ** 2
            if d < best_d:
                best, best_d = (pt[7], (pt[0], pt[1])), d
    return best


def moon_spans(lit, waxing, r=12):
    spans = []
    for dy in range(-r, r + 1):
        w = int(math.sqrt(r * r - dy * dy) + 0.5)
        xt = int(w * (1 - 2 * lit))
        a, b = (-w, xt) if waxing else (-xt, w)
        if b > a:
            spans.append((a, dy, b - a + 1))
    return spans
