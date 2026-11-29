"""Sauvegarde de la progression (cadeaux ouverts) dans la mémoire du Presto.
"""
import json

from . import config


def load_opened(season):
    try:
        with open(config.STATE_FILE) as f:
            data = json.load(f)
        if data.get("season") == season:
            return set(data.get("opened", []))
    except Exception:
        pass
    return set()


def save_opened(season, opened):
    if config.PREVIEW_DATE:
        return  # aperçu : on ne touche pas à la vraie progression
    try:
        with open(config.STATE_FILE, "w") as f:
            json.dump({"season": season, "opened": sorted(opened)}, f)
    except Exception as e:
        print("Sauvegarde impossible:", e)
