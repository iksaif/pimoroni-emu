"""Sauvegarde de la progression (cadeaux ouverts), dans la mémoire du Tufty.

Comme les autres apps badgeware (badgeware/state.py), on écrit un petit
fichier JSON dans /state/. Sur le Tufty, écrire dans la flash pendant que
l'écran tourne ne pose pas de problème (contrairement au Presto v2.0.0).

SAVE_PROGRESS = False : rien n'est enregistré, les cadeaux des jours passés
comptent comme ouverts (voir App.update_calendar).
Dans l'émulateur, on écrit directement config.STATE_FILE.
"""
import json
import sys

from . import config

ON_DEVICE = sys.implementation.name == "micropython"
STATE_DIR = "/state"
STATE_PATH = STATE_DIR + "/village_noel.json"


def _path():
    """Chemin du fichier de progression, ou None si on ne doit pas enregistrer."""
    if not config.SAVE_PROGRESS:
        return None
    return STATE_PATH if ON_DEVICE else config.STATE_FILE


def enabled():
    return _path() is not None


def load_opened(season):
    path = _path()
    if not path:
        return set()
    try:
        with open(path) as f:
            data = json.load(f)
        if data.get("season") == season:
            return set(data.get("opened", []))
    except Exception:
        pass
    return set()


def save_opened(season, opened):
    path = _path()
    if not path or config.PREVIEW_DATE:
        return  # aperçu : on ne touche pas à la vraie progression
    if ON_DEVICE:
        import os
        try:
            os.stat(STATE_DIR)
        except OSError:
            try:
                os.mkdir(STATE_DIR)
            except OSError:
                pass
    try:
        with open(path, "w") as f:
            json.dump({"season": season, "opened": sorted(opened)}, f)
    except Exception as e:
        print("Sauvegarde impossible:", e)
