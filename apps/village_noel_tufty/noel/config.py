"""Réglages du village de Noël (Tufty 2350) : c'est le seul fichier à modifier.

La date et la météo viennent du WiFi : WIFI_SSID et WIFI_PASSWORD sont lus
dans secrets.py (à la racine du Tufty, comme pour les autres apps).
Sans WiFi, l'horloge du Tufty (gardée par sa pile) suffit pour la date.
"""

# ─── Lieu ────────────────────────────────────────────────────────
LATITUDE = 48.1173        # Rennes (sert à la météo et au ciel)
LONGITUDE = -1.6778
ORIENTATION = 180         # direction regardée par l'écran : 180 = sud

# ─── Services en ligne (gratuits, sans compte) ───────────────────
WEATHER = True            # météo (open-meteo.com) ; False : il neige doucement
SKY_API = True            # planètes, soleil et lune (visibleplanets.dev)

# ─── Écran, son, lumières ────────────────────────────────────────
# Le Tufty n'a pas de haut-parleur : pour entendre les petits sons et les
# chansons, brancher un buzzer piézo et indiquer sa broche (ex. 26).
BUZZER_PIN = None
SOUND = True              # sans effet si BUZZER_PIN = None
CASE_LIGHTS = 0.5         # les 4 lumières du boîtier (0.0 à 1.0, 0 = éteintes)
NIGHT_START = 20          # le soir, l'écran baisse sa luminosité…
NIGHT_END = 7             # …jusqu'au matin
FPS = 20                  # images par seconde max (la batterie dure plus longtemps)

# ─── Progression des enfants ─────────────────────────────────────
# True : enregistrée dans la mémoire du Tufty (/state/village_noel.json).
# False : rien n'est enregistré, les cadeaux des jours passés comptent comme
# ouverts et celui du jour est à rouvrir après un redémarrage.
SAVE_PROGRESS = True
STATE_FILE = "noel_state.json"    # dans l'émulateur seulement

# ─── Aperçu (pour les parents) ───────────────────────────────────
# En mode aperçu, rien n'est enregistré : la progression des enfants est intacte.
PREVIEW_DATE = None       # ex. (2026, 12, 10) pour voir le 10 décembre
PREVIEW_HOUR = None       # ex. 17.5 pour voir le ciel à 17h30
PREVIEW_WEATHER = None    # "clair", "nuageux", "couvert", "pluie", "neige", "brouillard", "orage"
DEBUG = False             # True : affiche le numéro d'image en bas à gauche
