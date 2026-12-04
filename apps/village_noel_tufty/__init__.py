"""Le village de Noël : calendrier de l'Avent pour le Tufty 2350.

Portage de l'app du Presto (apps/presto/village_noel.py) : même village, mêmes
surprises, même ciel (heure, vraie météo, étoiles, planètes), avec les
boutons du Tufty à la place de l'écran tactile :

  A          ouvrir le cadeau du jour ; sur une carte : la réponse, puis fermer
  UP / DOWN  choisir un jour dans la barre d'étoiles (A pour relire sa surprise)
  B          nommer ce qu'on voit dans le ciel (lune, planètes, étoiles)
  C          une chanson de Noël (encore C : stop) ; le Tufty n'a pas de haut-parleur :
             elle se voit, et s'entend avec un buzzer piézo branché (BUZZER_PIN)
  HOME       retour au menu

Installation : copier ce dossier dans /system/apps/village_noel/ (mode
disque : appuyer deux fois sur RESET). WIFI_SSID et WIFI_PASSWORD dans
/secrets.py pour la date et la météo ; LATITUDE / LONGITUDE dans
noel/config.py. Tous les réglages sont dans noel/config.py.

Emulator:
    python -m emulator --device tufty apps/village_noel_tufty/__init__.py
"""
import os
import sys

# le dossier de l'app, quel que soit son nom (le menu l'affiche : « Village Noel »)
try:
    APP_DIR = __file__.rsplit("/", 1)[0]
except NameError:
    APP_DIR = "/system/apps/village_noel"
try:
    os.chdir(APP_DIR)
    sys.path.insert(0, APP_DIR)
except (OSError, NameError):
    pass

from noel import app  # noqa: E402


def on_exit():
    app.on_exit()


app.run_app()
