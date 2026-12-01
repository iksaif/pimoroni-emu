"""Sauvegarde de la progression (cadeaux ouverts), sur la carte microSD.

Le firmware Presto v2.0.0 gèle quand on écrit dans sa mémoire flash interne
pendant que l'écran tourne (le gestionnaire de pause du second cœur, dans
presto.cpp, ne suit plus le protocole du pico-sdk 2.2+). On n'écrit donc que
sur la carte microSD : elle est sur le bus SPI0, sans rapport avec la flash.

Sans carte (ou SAVE_PROGRESS = False), rien n'est enregistré : les cadeaux
des jours passés comptent comme ouverts (voir App.update_calendar).
Dans l'émulateur, on écrit directement config.STATE_FILE.
"""
import json
import sys

from . import config

ON_DEVICE = sys.implementation.name == "micropython"
SD_MOUNT = "/sd"
_sd_ready = None            # None : pas encore essayé


def _mount_sd():
    try:
        import os

        import machine
        import sdcard
        if SD_MOUNT[1:] in os.listdir("/"):
            return True     # déjà montée (après un redémarrage logiciel)
        out = machine.Pin.OUT
        spi = machine.SPI(0, sck=machine.Pin(34, out), mosi=machine.Pin(35, out), miso=machine.Pin(36, out))
        os.mount(sdcard.SDCard(spi, machine.Pin(39)), SD_MOUNT)
        print("Carte microSD prête")
        return True
    except Exception as e:
        print("Pas de carte microSD, progression non enregistrée:", e)
        return False


def _path():
    """Chemin du fichier de progression, ou None si on ne peut pas enregistrer."""
    global _sd_ready
    if not config.SAVE_PROGRESS:
        return None
    if not ON_DEVICE:
        return config.STATE_FILE
    if _sd_ready is None:
        _sd_ready = _mount_sd()
    return SD_MOUNT + "/" + config.STATE_FILE if _sd_ready else None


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
        return  # pas de carte (ou aperçu : on ne touche pas à la vraie progression)
    try:
        with open(path, "w") as f:
            json.dump({"season": season, "opened": sorted(opened)}, f)
    except Exception as e:
        print("Sauvegarde impossible:", e)
