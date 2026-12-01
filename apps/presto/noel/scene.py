"""Assemblage du village : le décor fixe (calque 0) et ce qui bouge (calque 1).
"""
from . import env
from .colors import WARM_SNOW
from .core import WIDTH, display
from .events import EV, ev
from .gfx import ellipse
from .landscape import (
    SCENE_H,
    draw_aurora,
    draw_backdrop,
    draw_church,
    draw_clouds,
    draw_fog,
    draw_footprints,
    draw_forest,
    draw_glints,
    draw_ground,
    draw_lightning,
    draw_moon,
    draw_pond,
    draw_sky,
    draw_stars,
    draw_sun,
    veiled,
)
from .village import (
    draw_big_tree,
    draw_birds,
    draw_cat,
    draw_fox,
    draw_house,
    draw_lamp,
    draw_owl_event,
    draw_rabbit,
    draw_shooting_star,
    draw_sled,
    draw_sleigh,
    draw_small_tree,
    draw_smoke,
    draw_snowman,
    draw_string_lights,
    draw_track,
    draw_train,
    draw_tree_twinkle,
)


def draw_village(have, t, exclude=None, highlight=0):
    """Le décor fixe (calque 0), redessiné toutes les quelques secondes."""
    display.set_clip(0, 0, WIDTH, SCENE_H)      # ne jamais déborder sur la barre
    _draw_village(have, t, exclude, highlight)
    display.remove_clip()


def _draw_village(have, t, exclude, highlight):
    draw_sky(t)
    # Aurores : la nuit, par ciel dégagé (ou quand on vient de les découvrir)
    night_sky = env.LIGHT < 0.4 and env.FX["cloud"] < 0.7
    if have(20) and (night_sky or highlight == 20):
        draw_aurora(t)
    if not veiled(env.SUN_ALT):
        draw_sun(t)
    if have(5) and not veiled(env.MOON_ALT):
        draw_moon(force=highlight == 5)
    draw_backdrop()
    if have(13):
        draw_church()
    draw_forest(t)
    if env.FX["fog"]:
        draw_fog(t)
    draw_ground()
    draw_pond()
    draw_glints(t)
    # Flaques de lumière chaude sur la neige, quand il fait sombre
    if env.LIGHT < 0.7:
        if have(3):
            ellipse(86, 200, 24, 5, WARM_SNOW)
        if have(11):
            ellipse(148, 200, 17, 4, WARM_SNOW)
    if have(2):
        draw_footprints()
    if have(1):
        draw_big_tree(have, t)
    if have(2):
        draw_house(have, t)
        if exclude != "chat" and have(18):
            draw_cat(t)
    if have(22):
        draw_string_lights(t)
    if have(11):
        draw_lamp(have, t)
    if have(4) and exclude != "coucou":
        draw_snowman(have, t)
    if have(6):
        draw_small_tree(have, t)
    if have(8) and exclude != "renard":
        draw_fox(t)
    if have(16):
        draw_sled()
    if have(19) and exclude != "lapin":
        draw_rabbit(t)
    draw_track()


def draw_moving(have, t, highlight=0):
    """Ce qui bouge (calque 1), redessiné à chaque image."""
    draw_stars(t, have(1), have(11))
    # Les nuages glissent en continu, tout en haut du ciel (jamais devant le village)
    draw_clouds(t)
    if veiled(env.SUN_ALT):
        draw_sun(t)
    if have(5) and veiled(env.MOON_ALT):
        draw_moon(force=highlight == 5)
    sp = ev("etoile")
    if sp is not None:
        draw_shooting_star(sp)
    bp = ev("oiseaux")
    if bp is not None:
        draw_birds(bp, t)
    if env.FX["storm"]:
        draw_lightning(t)
    sl = ev("traineau")
    if sl is not None:
        draw_sleigh(sl, t)
    if have(9):
        draw_smoke(t)
    draw_tree_twinkle(have, t)
    if have(14):
        draw_owl_event()
    name = EV["name"]
    if name == "chat" and have(18):
        draw_cat(t)
    elif name == "coucou" and have(4):
        draw_snowman(have, t)
    elif name == "renard" and have(8):
        draw_fox(t)
    elif name == "lapin" and have(19):
        draw_rabbit(t)
    tp = ev("train")
    if tp is not None:
        draw_train(tp, t)
