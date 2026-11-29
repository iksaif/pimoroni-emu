"""Dates : heure de Paris, compte à rebours, saison du calendrier.
"""
import time

from . import config


def _last_sunday(year, month):
    # Dernier dimanche du mois (mois de 31 jours : mars / octobre)
    t = time.mktime((year, month, 31, 12, 0, 0, 0, 0))
    wday = time.localtime(t)[6]  # lundi = 0
    return 31 - ((wday + 1) % 7)


def utc_to_paris(utc):
    """UTC vers heure de Paris (heure d'été européenne incluse)."""
    year, month, day, hour = utc[0], utc[1], utc[2], utc[3]
    summer = False
    if 3 < month < 10:
        summer = True
    elif month == 3:
        ls = _last_sunday(year, 3)
        summer = day > ls or (day == ls and hour >= 1)
    elif month == 10:
        ls = _last_sunday(year, 10)
        summer = day < ls or (day == ls and hour < 1)
    return time.localtime(time.mktime(utc) + (2 if summer else 1) * 3600)


def today():
    """(année, mois, jour, heure, minute)"""
    t = time.localtime()
    hour, minute = t[3], t[4]
    if config.PREVIEW_HOUR is not None:
        hour, minute = int(config.PREVIEW_HOUR), int(config.PREVIEW_HOUR % 1 * 60)
    if config.PREVIEW_DATE:
        return config.PREVIEW_DATE[0], config.PREVIEW_DATE[1], config.PREVIEW_DATE[2], hour, minute
    return t[0], t[1], t[2], hour, minute


def day_number(y, m, d):
    return time.mktime((y, m, d, 12, 0, 0, 0, 0)) // 86400


def days_until_christmas(y, m, d):
    target = y if not (m == 12 and d > 25) else y + 1
    return day_number(target, 12, 25) - day_number(y, m, d)


def season_of(y, m, d):
    # Les jours de fête de janvier appartiennent au Noël de l'année d'avant
    return y - 1 if (m == 1 and d <= 6) else y


def is_party(m, d):
    return (m == 12 and d >= 25) or (m == 1 and d <= 6)


def time_is_sane():
    return config.PREVIEW_DATE is not None or time.localtime()[0] >= 2025


def paris_offset(y, m, d):
    """Décalage UTC de l'heure de Paris (1 l'hiver, 2 l'été)."""
    if 3 < m < 10:
        return 2
    if m == 3:
        return 2 if d >= _last_sunday(y, 3) else 1
    if m == 10:
        return 2 if d < _last_sunday(y, 10) else 1
    return 1
