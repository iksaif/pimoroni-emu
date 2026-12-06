"""Réseau : WiFi, mise à l'heure (NTP), météo (open-meteo.com) et ciel (visibleplanets.dev).
"""
import time

from . import config
from .colors import BOOT_OK, RED
from .core import machine_rtc, now_ms
from .dates import paris_offset, utc_to_paris


def connect_wifi(show=None):
    """Se connecte au WiFi de secrets.py en faisant avancer la barre (0 → 0.4)."""
    try:
        import secrets

        import network
        WIFI_SSID = getattr(secrets, "WIFI_SSID", "")
        WIFI_PASSWORD = getattr(secrets, "WIFI_PASSWORD", "")
    except ImportError:
        return False
    if not WIFI_SSID:
        return False                    # pas de WiFi configuré : l'horloge du Tufty suffira
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        return True
    wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    steps = 150  # 15 secondes maximum
    for i in range(steps):
        if wlan.isconnected():
            return True
        if show and i % 3 == 0:
            show("Connexion au WiFi" + "." * (i // 3 % 4), 0.02 + 0.36 * i / steps)
        time.sleep(0.1)
    return wlan.isconnected()


def sync_time(show=None):
    """WiFi puis mise à l'heure (NTP). La barre va de 0 à 0.65."""
    try:
        if not connect_wifi(show):
            if show:
                show("Pas de WiFi...", 0.4, RED, "Vérifie WIFI_SSID et WIFI_PASSWORD dans secrets.py")
                time.sleep(2)
            return False
        if show:
            show("WiFi connecté !", 0.4, BOOT_OK)
            time.sleep(0.4)
        import ntptime
        for attempt in range(3):
            if show:
                show("Mise à l'heure" + "." * (attempt + 1), 0.45 + attempt * 0.05)
            try:
                ntptime.settime()
                utc = time.localtime()
                if utc[0] >= 2025:
                    t = utc_to_paris(utc)
                    machine_rtc.datetime((t[0], t[1], t[2], t[6], t[3], t[4], t[5], 0))
                    keep_time()
                    if show:
                        lt = time.localtime()
                        show("Il est {}h{:02d}".format(lt[3], lt[4]), 0.65, BOOT_OK)
                        time.sleep(0.5)
                    return True
            except Exception:
                time.sleep(1)
        if show:
            show("Pas d'heure...", 0.65, RED, "Le serveur de temps ne répond pas")
            time.sleep(2)
    except Exception as e:
        print("WiFi:", e)
    return False


def keep_time():
    """Recopie l'heure dans l'horloge à pile du Tufty : elle survit aux redémarrages.

    Comme l'app Horloge du Tufty, on y garde l'heure locale.
    """
    try:
        # (pas builtins.rtc : MicroPython ne montre pas les builtins ajoutés comme attributs)
        rtc.localtime_to_rtc()      # noqa: F821  (badgeware : l'horloge à pile pcf85063a)
    except Exception as e:
        print("Horloge:", e)


WEATHER_PRESETS = {
    # nom : (code météo WMO, couverture nuageuse %)
    "clair": (0, 5), "nuageux": (2, 50), "couvert": (3, 100), "pluie": (63, 100),
    "neige": (73, 90), "brouillard": (45, 100), "orage": (95, 100),
}
# Sans réseau : il neige doucement (c'est Noël !)
weather = {"code": 71, "cloud": 45, "temp": 0.0, "wind": 6.0}


def fetch_weather():
    if config.PREVIEW_WEATHER:
        code, cloud = WEATHER_PRESETS.get(config.PREVIEW_WEATHER, (71, 45))
        weather.update(code=code, cloud=cloud, temp=-2.0 if code == 73 else 6.0, wind=12.0, ok=True)
        return
    if not config.WEATHER:
        return
    try:
        try:
            import requests
        except ImportError:
            import urequests as requests
        url = ("https://api.open-meteo.com/v1/forecast?latitude={}&longitude={}"
               "&current=temperature_2m,weather_code,cloud_cover,wind_speed_10m")
        url = url.format(config.LATITUDE, config.LONGITUDE)
        r = requests.get(url, timeout=10)
        data = r.json()
        r.close()
        cur = data["current"]
        weather.update(
            code=int(cur["weather_code"]), cloud=int(cur["cloud_cover"]),
            temp=float(cur["temperature_2m"]), wind=float(cur["wind_speed_10m"]), ok=True)
        print("Météo:", weather)
    except Exception as e:
        print("Météo indisponible:", e)


# Coordonnées célestes (ascension droite et déclinaison, en radians) données
# par visibleplanets.dev ; la hauteur et la direction sont recalculées sur place.
RAD = 3.141592653589793 / 180
sky_bodies = {"time": None}     # nom -> (ra, dec, magnitude[, phase]), "time" -> ms du dernier succès


def fetch_sky(y, m, d, hour, minute):
    if not config.SKY_API:
        return
    try:
        try:
            import requests
        except ImportError:
            import urequests as requests
        url = ("https://api.visibleplanets.dev/v3?latitude={}&longitude={}"
               "&showCoords=true&aboveHorizon=false").format(config.LATITUDE, config.LONGITUDE)
        if config.PREVIEW_DATE or config.PREVIEW_HOUR is not None:
            hu = hour - paris_offset(y, m, d)
            dd = d + (1 if hu >= 24 else -1 if hu < 0 else 0)
            url += "&time={:04d}-{:02d}-{:02d}T{:02d}:{:02d}:00Z".format(y, m, dd, int(hu % 24), minute)
        r = requests.get(url, timeout=10)
        data = r.json()["data"]
        r.close()
        for b in data:
            name = b["name"]
            if name in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"):
                sky_bodies[name] = (b["rightAscension"]["raw"] * 15 * RAD, b["declination"]["raw"] * RAD,
                                    b["magnitude"], b.get("phase"))
        sky_bodies["time"] = now_ms()
        print("Ciel: planètes reçues")
    except Exception as e:
        print("Ciel indisponible:", e)


def sky_fresh():
    t0 = sky_bodies["time"]
    return t0 is not None and time.ticks_diff(now_ms(), t0) < 6 * 3600000


def weather_label():
    """Une petite phrase sur la météo actuelle, pour l'écran de démarrage."""
    if not weather.get("ok"):
        return "Météo inconnue : il neigera !"
    code = weather["code"]
    if code <= 1:
        txt = "Ciel dégagé"
    elif code == 2:
        txt = "Quelques nuages"
    elif code == 3:
        txt = "Ciel couvert"
    elif code in (45, 48):
        txt = "Brouillard"
    elif 51 <= code <= 57:
        txt = "Bruine"
    elif 61 <= code <= 67:
        txt = "Pluie"
    elif 71 <= code <= 77 or code in (85, 86):
        txt = "Neige"
    elif 80 <= code <= 82:
        txt = "Averses"
    else:
        txt = "Orage"
    return "{}, {} degrés".format(txt, int(round(weather["temp"])))


def weather_effects():
    """(précipitation, quantité 0-1, orage, brouillard) d'après le code WMO."""
    code, temp = weather["code"], weather["temp"]
    precip, amount, storm, fog = None, 0.0, False, False
    if code in (45, 48):
        fog = True
    elif 51 <= code <= 57:
        precip, amount = "pluie", 0.3
    elif 61 <= code <= 67:
        precip, amount = "pluie", (0.4, 0.6, 0.9)[min(2, (code - 61) // 2)]
    elif 71 <= code <= 77:
        precip, amount = "neige", {71: 0.3, 73: 0.6, 75: 0.95}.get(code, 0.35)
    elif 80 <= code <= 82:
        precip, amount = "pluie", (0.5, 0.7, 0.9)[code - 80]
    elif code in (85, 86):
        precip, amount = "neige", (0.5, 0.9)[code - 85]
    elif code >= 95:
        precip, amount, storm = "pluie", 0.8, True
    # Un peu de magie de Noël : sous 1 °C, la pluie devient de la neige
    if precip == "pluie" and temp <= 1.0:
        precip = "neige"
    return precip, amount, storm, fog
