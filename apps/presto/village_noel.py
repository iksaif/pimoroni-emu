"""Le village de Noël : calendrier de l'Avent pour Presto.

Un compte à rebours de Noël pour les enfants, en français.

- En haut de l'écran : « N jours avant Noël ! », en gros chiffres.
- Chaque jour de décembre, on touche le cadeau pour l'ouvrir. On découvre
  une surprise (blague, devinette ou défi) et un nouvel
  élément apparaît dans le village. Le 24, le village est complet.
- Les 24 étoiles en bas montrent la progression. Une étoile dorée se
  touche pour relire la surprise de ce jour-là.
- Les jours oubliés (un week-end loin de la maison…) restent à ouvrir.
  Une fois le cadeau du jour ouvert, il ne reste que le village.
- Du 25 décembre au 6 janvier : grande fête, tout le village s'illumine.
- Le ciel suit l'heure (aube, jour, crépuscule, nuit) et la vraie météo
  (nuages, pluie, neige, brouillard, orage) via open-meteo.com. Le sol
  reste enneigé et, sous 1 °C, la pluie devient de la neige.
- Les lumières à l'arrière réagissent : guirlande, battement doré quand
  un cadeau attend, flash à l'ouverture, veilleuse ambrée le soir.

Le seul son est un petit « ding » quand on touche (SOUND = False pour
le couper). La date et la météo viennent du WiFi : renseignez WIFI_SSID
et WIFI_PASSWORD dans secrets.py, à côté de ce fichier, et LATITUDE /
LONGITUDE dans noel/config.py.

Tous les réglages (lieu, son, lumières, aperçu pour tester un autre jour...)
sont dans noel/config.py.

Sur le Presto, copier ce fichier, le dossier noel/ et etoiles.csv à la racine,
puis lancer « import village_noel » (main.py le fait au démarrage).

Emulator:
    python -m emulator --device presto apps/presto/village_noel.py
"""

from noel import app

app.run()
