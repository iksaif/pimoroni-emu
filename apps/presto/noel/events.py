"""Les petites scènes qui arrivent de temps en temps (train, renard, traîneau...).

Le village reste calme ; toutes les 4 à 10 minutes environ, il se passe un truc.
"""
import time

from . import env
from .core import now_ms, rnd

# Le village reste calme ; toutes les 4 à 10 minutes environ, il se passe un truc.
EV = {"name": None, "t0": 0, "dur": 1, "seed": 0}
_next_event = time.ticks_add(time.ticks_ms(), 60000 + int(rnd() * 60000))
EVENT_LENGTH = {
    "train": 16000, "renard": 9000, "lapin": 3500, "oiseaux": 11000, "traineau": 9000,
    "etoile": 1300, "coucou": 3000, "chouette": 2600, "chat": 3500,
}


def start_event(name):
    global _next_event
    now = now_ms()
    EV.update(name=name, t0=now, dur=EVENT_LENGTH[name], seed=int(rnd() * 1000))
    _next_event = time.ticks_add(now, EVENT_LENGTH[name] + 240000 + int(rnd() * 360000))


def ev(name):
    """Avancement (0 à 1) de la scène `name` si elle est en cours, sinon None."""
    if EV["name"] != name:
        return None
    p = time.ticks_diff(now_ms(), EV["t0"]) / EV["dur"]
    return p if p <= 1.0 else None


def update_events(have):
    if EV["name"] and time.ticks_diff(now_ms(), EV["t0"]) > EV["dur"]:
        EV["name"] = None
    if EV["name"] or time.ticks_diff(now_ms(), _next_event) < 0:
        return
    night_sky = env.LIGHT < 0.4 and env.FX["cloud"] < 0.7
    choices = [("train", 3)]
    for name, ok, weight in (
        ("renard", have(8), 2), ("lapin", have(19), 1), ("traineau", have(24), 3),
        ("oiseaux", env.LIGHT > 0.5 and not env.FX["precip"], 2), ("etoile", have(21) and night_sky, 2),
        ("coucou", have(4), 1), ("chouette", have(14), 1), ("chat", have(18), 1),
    ):
        if ok:
            choices.append((name, weight))
    total = sum(w for _, w in choices)
    pick = rnd() * total
    for name, w in choices:
        pick -= w
        if pick <= 0:
            break
    start_event(name)


# Ces animaux quittent le décor fixe pendant leur petite scène
MOVING = ("renard", "lapin", "coucou", "chat")
