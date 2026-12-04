# Le village de Noël — Tufty 2350

Calendrier de l'Avent pour enfants, en français : portage pour le Tufty 2350
(badgeware) de l'app Presto `apps/presto/village_noel.py`. Même village,
mêmes 24 surprises, même ciel (heure réelle, vraie météo, étoiles, lune,
aurores), sur l'écran 320x240 du Tufty.

## Boutons

| Bouton      | Action |
|-------------|--------|
| **A**       | Ouvrir le cadeau du jour. Sur une carte : voir la réponse, puis fermer. |
| **UP/DOWN** | Choisir un jour dans la barre d'étoiles ; **A** relit sa surprise. |
| **B**       | Nommer ce qu'on voit dans le ciel (la lune, les planètes, les étoiles brillantes). |
| **C**       | Une chanson de Noël (encore **C** : stop). Elle se voit : titre, notes qui s'envolent, étincelles et lumières du boîtier en rythme ; avec un buzzer branché, elle s'entend aussi. |
| **HOME**    | Retour au menu. |

## Installation

1. Mode disque : appuyer deux fois sur RESET.
2. Copier ce dossier dans `/system/apps/village_noel/` (avec `noel/`,
   `noel/etoiles.csv` et `icon.png`) : il apparaît dans le menu sous le nom
   « Village Noel ».
3. Dans `/secrets.py` : `WIFI_SSID` et `WIFI_PASSWORD` (date et météo).
4. Dans `noel/config.py` : `LATITUDE` / `LONGITUDE`, et les autres réglages.

Sans WiFi, la date vient de l'horloge à pile du Tufty (réglée par une mise à
l'heure précédente ou par l'app Horloge) ; la météo reste « il neige ».
L'heure est celle de Paris (heure d'été comprise), comme sur le Presto.

## Différences avec le Presto

- Boutons au lieu de l'écran tactile (voir le tableau).
- Écrit directement pour badgeware (`screen`, `image`, `color`, polices de la
  ROM), en coordonnées de l'écran 320x240 : le village est au milieu, le ciel,
  les montagnes, la forêt, le sol, la neige et le petit train vont d'un bord à
  l'autre.
- Pas de haut-parleur : les chansons (bouton C) se jouent en silence, en
  images et en lumières ; pour les entendre, brancher un buzzer piézo
  (`BUZZER_PIN` dans `noel/config.py`).
- Les 4 lumières du boîtier (blanches) remplacent les 7 LEDs de couleur :
  même ambiance, en intensité seulement.
- La progression est enregistrée dans la mémoire du Tufty
  (`/state/village_noel.json`), pas sur une carte microSD.
- L'app tourne en continu (20 images/s) : mieux vaut laisser le Tufty branché.

## Émulateur

```bash
python -m emulator --device tufty apps/village_noel_tufty/__init__.py
```

Tests : `pytest tests/test_village_noel_tufty.py`.
