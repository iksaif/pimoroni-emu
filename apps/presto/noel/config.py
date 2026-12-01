"""Réglages du village de Noël : c'est le seul fichier à modifier.

La date et la météo viennent du WiFi : WIFI_SSID et WIFI_PASSWORD sont lus
dans secrets.py (à la racine du Presto).
"""

# ─── Lieu ────────────────────────────────────────────────────────
LATITUDE = 48.1173        # Rennes (sert à la météo et au ciel)
LONGITUDE = -1.6778
ORIENTATION = 180         # direction regardée par l'écran : 180 = sud (plus tard : magnétomètre)

# ─── Services en ligne (gratuits, sans compte) ───────────────────
WEATHER = True            # météo (open-meteo.com) ; False : il neige doucement
SKY_API = True            # planètes, soleil et lune (visibleplanets.dev)

# ─── Écran, son, lumières ────────────────────────────────────────
SOUND = True              # petit son quand on touche l'écran
LED_BRIGHTNESS = 0.35     # lumière à l'arrière (0.0 à 1.0)
NIGHT_START = 20          # le soir, l'écran baisse sa luminosité…
NIGHT_END = 7             # …jusqu'au matin
FPS = 20                  # images par seconde max (inutile de brûler du CPU)

# ─── Progression des enfants ─────────────────────────────────────
# True : enregistrée sur la carte microSD (si elle est là), dans STATE_FILE.
# Sans carte, ou False : rien n'est enregistré, les cadeaux des jours passés
# comptent comme ouverts et celui du jour est à rouvrir après un redémarrage.
# (Jamais dans la mémoire flash du Presto : son firmware v2.0.0 gèle.)
SAVE_PROGRESS = True
STATE_FILE = "noel_state.json"

# ─── Aperçu (pour les parents) ───────────────────────────────────
# En mode aperçu, rien n'est enregistré : la progression des enfants est intacte.
PREVIEW_DATE = None       # ex. (2026, 12, 10) pour voir le 10 décembre
PREVIEW_HOUR = None       # ex. 17.5 pour voir le ciel à 17h30
PREVIEW_WEATHER = None    # "clair", "nuageux", "couvert", "pluie", "neige", "brouillard", "orage"
DEBUG = False             # True : affiche le numéro d'image en bas à gauche
