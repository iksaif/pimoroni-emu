"""La boucle principale : démarrage, calendrier, toucher, dessin, sons, lumières.

Dessin en deux calques (le Presto les superpose tout seul) :
- calque 0 : le décor fixe, redessiné seulement quand il change (cadeau ouvert,
  minute qui passe, petite scène qui commence...) ou toutes les 15 s ;
- calque 1 : ce qui bouge, effacé à chaque image (ses pixels noirs laissent
  voir le calque 0).
"""
import math
import time

from . import astro, config, core, env, leds, sound, storage
from .colors import BAR, BOOT_OK, CONFETTI_COLORS, GREY, RED, TRANSPARENT, WHITE, YELLOW
from .content import CARD_STYLES, ELEMENTS, EVENT_FOR_DAY
from .core import display, now_ms, presto, rnd
from .dates import days_until_christmas, is_party, season_of, time_is_sane, today
from .gfx import draw_spark, rect, text_center, text_w
from .net import fetch_sky, fetch_weather, sync_time, weather, weather_label
from .particles import burst, draw_precip, update_sparkles
from .storage import load_opened, save_opened
from .ui import (
    GIFT_W,
    GIFT_X,
    GIFT_Y,
    Card,
    bar_hit,
    boot_screen,
    draw_bar,
    draw_bar_moving,
    draw_bubble,
    draw_gift,
    draw_sky_label,
    draw_song,
    draw_title,
    gift_hit,
    info_lines,
)

ENV_EVERY_MS = 30000                # couleurs du ciel, étoiles
WEATHER_EVERY_MS = 20 * 60000       # météo et planètes
STATIC_EVERY_S = 15                 # le décor fixe se redessine au moins toutes les 15 s
DOUBLE_TAP_MS = 650


class App:
    def __init__(self):
        self.synced = False
        self.last_sync_day = None
        self.frame = 0
        self.rebuilds = 0                    # nombre de fois où le décor a été redessiné (debug)
        # calendrier
        self.season = None
        self.opened = set()
        self.party = False
        self.days = 0
        self.avail_days = []
        self.next_day = None                 # prochain cadeau à ouvrir
        self.locked_day = None               # cadeau fermé (avant le 1er décembre)
        # interaction
        self.mode = "scene"                  # "scene" | "opening" | "card"
        self.card = None
        self.opening_day = 0
        self.opening_t0 = 0
        self.bubble_msg = None
        self.bubble_until = 0
        self.sky_label = None                # (nom, (x, y), jusqu'à) : l'astre qu'on vient de toucher
        self.highlight_day = 0               # élément tout juste découvert, qui scintille
        self.highlight_until = 0
        self.was_touched = False
        self.last_tap = None                 # (ms, x, y) du tap précédent, pour le double tap
        # dessin
        self.last_bg = None
        self.last_bar = None
        self.night = False
        self.env_at = 0
        self.weather_at = 0

    # ── Démarrage ────────────────────────────────────────────────
    def boot(self):
        presto.set_backlight(1.0)
        self.synced = sync_time(boot_screen)
        while not time_is_sane():
            boot_screen("Je ne connais pas la date ! Vérifie le WiFi (secrets.py)", color=RED)
            time.sleep(30)
            self.synced = sync_time(boot_screen)
        self.last_sync_day = today()[2]
        if self.synced or config.PREVIEW_WEATHER:
            boot_screen("Quel temps fait-il ?", 0.75)
            fetch_weather()
            boot_screen(weather_label(), 0.9, BOOT_OK if weather.get("ok") else GREY)
            time.sleep(0.6)
        self.weather_at = now_ms()

        # Les sprites (sapins, maison...) sont générés à l'import : ça prend
        # une ou deux secondes sur le Presto, d'où le message.
        boot_screen("Je dessine le village...", 0.95)
        global landscape, scene, events
        from . import events, landscape, scene  # noqa: F401  (import lent, voulu ici)
        boot_screen("C'est parti !", 1.0)
        time.sleep(0.4)
        if self.synced or config.PREVIEW_DATE:
            fetch_sky(*today())              # planètes, soleil et lune du jour

    # ── Le monde : heure, météo, saison ──────────────────────────
    def refresh_world(self, y, m, d, hour, minute):
        # resynchronise l'heure une fois par jour (vers 3h du matin)
        if self.synced and hour == 3 and d != self.last_sync_day:
            self.last_sync_day = d
            sync_time()
        s = season_of(y, m, d)
        if s != self.season:
            self.season = s
            self.opened = load_opened(s)
        if self.frame == 0 or time.ticks_diff(now_ms(), self.env_at) > ENV_EVERY_MS:
            if self.synced and time.ticks_diff(now_ms(), self.weather_at) > WEATHER_EVERY_MS:
                fetch_weather()
                fetch_sky(y, m, d, hour, minute)
                self.weather_at = now_ms()
            env.update_env(y, m, d, hour, minute)
            landscape.set_wind(weather["wind"])
            self.env_at = now_ms()
        # le soir, l'écran baisse sa luminosité
        is_night = hour >= config.NIGHT_START or hour < config.NIGHT_END
        if is_night != self.night or self.frame == 0:
            self.night = is_night
            presto.set_backlight(0.35 if is_night else 1.0)

    def update_calendar(self, m, d):
        self.party = is_party(m, d)
        if m == 12 and not storage.enabled():
            # sans sauvegarde : les cadeaux des jours passés sont ouverts d'office
            self.opened.update(range(1, min(d, 25)))
        if m == 12 and d <= 24:
            self.avail_days = [n for n in range(1, d + 1) if n not in self.opened]
        else:
            self.avail_days = []
        self.next_day = self.avail_days[0] if self.avail_days else None
        self.locked_day = 1 if (not self.party and m != 12) else None

    def have(self, n):
        """L'élément n du village est-il débloqué ?"""
        return self.party or n in self.opened

    # ── Toucher ──────────────────────────────────────────────────
    def handle_touch(self):
        touch = presto.touch_a
        tapped = touch.touched and not self.was_touched     # seulement quand le doigt se pose
        self.was_touched = touch.touched
        if not tapped:
            return
        tx, ty = touch.x, touch.y
        if self.mode == "card":
            if self.card.tap():
                self.close_card()
        elif self.mode == "scene":
            self.tap_scene(tx, ty)

    def close_card(self):
        card = self.card
        if card.is_new:
            self.highlight_day = card.day
            self.highlight_until = time.ticks_add(now_ms(), 5000)
            if card.day in EVENT_FOR_DAY:
                events.start_event(EVENT_FOR_DAY[card.day])
        self.mode = "scene"
        self.card = None
        sound.play(sound.SND_TAP)

    def tap_scene(self, tx, ty):
        star_day = bar_hit(tx, ty)
        if star_day and (star_day in self.opened or self.party):
            self.card = Card(star_day, False)            # relire la surprise d'un jour
            self.mode = "card"
            sound.play(sound.SND_TAP)
        elif self.next_day and gift_hit(tx, ty):
            self.mode = "opening"
            self.opening_day = self.next_day
            self.opening_t0 = now_ms()
            burst(GIFT_X + GIFT_W // 2, GIFT_Y, 40)
            sound.play(sound.SND_OPEN)
            leds.led_event_set("flash", 900)
        elif self.locked_day and gift_hit(tx, ty):
            self.bubble_msg = "Le calendrier commence le 1er décembre !"
            self.bubble_until = time.ticks_add(now_ms(), 2500)
            sound.play(sound.SND_PATIENCE)
            leds.led_event_set("calm", 1500)
        elif self.tap_sky(tx, ty):
            pass
        else:
            now = now_ms()
            last = self.last_tap
            if (last and time.ticks_diff(now, last[0]) < DOUBLE_TAP_MS
                    and abs(tx - last[1]) < 45 and abs(ty - last[2]) < 45):
                self.last_tap = None
                sound.toggle_song()                      # double tap : une chanson de Noël
            else:
                self.last_tap = (now, tx, ty)
                if self.party:
                    burst(tx, ty, 25, CONFETTI_COLORS)
                else:
                    burst(tx, ty, 10, [WHITE, env.SNOW_SHADE])

    def tap_sky(self, tx, ty):
        """Toucher une planète, une étoile brillante, la lune ou le soleil affiche son nom."""
        if ty > 125:
            return False
        hit = astro.sky_object_at(tx, ty, env.MOON_POS if self.have(5) else None, env.SUN_POS)
        if not hit:
            return False
        self.sky_label = (hit[0], hit[1], time.ticks_add(now_ms(), 4000))
        self.last_tap = None
        sound.play(sound.SND_TAP)
        return True

    # ── Dessin ───────────────────────────────────────────────────
    def draw_static(self, t, date):
        """Calque 0 : redessiné seulement si quelque chose a changé."""
        y, m, d, hour, minute = date
        name = events.EV["name"]
        exclude = name if name in events.MOVING else None    # l'animal en vadrouille quitte le décor
        gift_static = self.locked_day if (self.mode == "scene" and not self.next_day and not self.party) else None
        key = (len(self.opened), self.party, int(t / STATIC_EVERY_S), exclude, gift_static, self.days,
               minute, self.highlight_day, self.mode == "card", len(self.avail_days))
        if key == self.last_bg:
            return
        self.last_bg = key
        self.rebuilds += 1
        tb = int(t / STATIC_EVERY_S) * STATIC_EVERY_S
        display.set_layer(0)
        scene.draw_village(self.have, tb, exclude, self.highlight_day)
        if gift_static:
            draw_gift(gift_static, False, tb)
        if self.mode != "card" and not self.party:
            draw_title(self.days, False, tb, info_lines(y, m, d, hour, minute))
        # la barre d'étoiles a sa propre zone : seulement quand elle change
        stars = self.all_stars()
        bar = (len(stars), tuple(self.avail_days))
        if bar != self.last_bar:
            self.last_bar = bar
            draw_bar(stars, self.avail_days)

    def all_stars(self):
        return self.opened if not self.party else set(range(1, 25))

    def draw_moving(self, t, date):
        """Calque 1 : effacé et redessiné à chaque image."""
        display.set_layer(1)
        display.set_pen(TRANSPARENT)
        display.clear()
        scene.draw_moving(self.have, t, self.highlight_day)

        if self.mode == "opening":
            self.draw_opening(t)
        elif not self.party and self.next_day:
            draw_gift(self.next_day, True, t)
        self.draw_highlight(t)
        if self.party and self.frame % 4 == 0:
            burst(rnd() * 240, -4, 2, CONFETTI_COLORS, gravity=0.03, speed=0.6)
        draw_precip()
        update_sparkles()
        draw_song(t)
        if self.mode != "card" and self.party:
            draw_title(self.days, True, t, info_lines(*date))
        if self.mode == "scene" and self.next_day and math.sin(t * 2.5) > -0.3:
            text_center("Touche le cadeau !", 50, 1, YELLOW)
        draw_bar_moving(self.all_stars(), self.avail_days, t)
        if self.bubble_msg and time.ticks_diff(self.bubble_until, now_ms()) > 0:
            draw_bubble(self.bubble_msg, t)
        else:
            self.bubble_msg = None
        if self.sky_label:
            name, (lx, ly), until = self.sky_label
            if time.ticks_diff(until, now_ms()) > 0 and self.mode == "scene":
                draw_sky_label(name, lx, ly)
            else:
                self.sky_label = None
        if self.mode == "card":
            self.card.draw(t)
        if config.DEBUG:
            s = "{} r{}".format(self.frame, self.rebuilds)
            rect(1, 213, text_w(s, 1) + 2, 8, BAR)
            display.set_pen(GREY)
            display.text(s, 2, 213, -1, 1)

    def draw_opening(self, t):
        p = time.ticks_diff(now_ms(), self.opening_t0) / 1000
        if p < 0.35:
            draw_gift(self.opening_day, True, t, 0.0, shake=1.0)
        elif p < 1.0:
            draw_gift(self.opening_day, True, t, lid_lift=(p - 0.35) / 0.65)
        else:
            self.opened.add(self.opening_day)
            save_opened(self.season, self.opened)
            self.card = Card(self.opening_day, True)
            self.mode = "card"

    def draw_highlight(self, t):
        """Des étincelles autour de l'élément tout juste découvert."""
        if not self.highlight_day:
            return
        if time.ticks_diff(self.highlight_until, now_ms()) <= 0:
            self.highlight_day = 0
            return
        _, hx, hy = ELEMENTS[self.highlight_day - 1]
        if self.highlight_day == 5 and env.MOON_POS:
            hx, hy = env.MOON_POS
        for i in range(4):
            a = t * 2.5 + i * 1.57
            draw_spark(hx + math.cos(a) * 16, hy + math.sin(a) * 12)

    # ── Boucle ───────────────────────────────────────────────────
    def loop(self):
        frame_ms = 1000 // config.FPS
        t_start = now_ms()
        frame_start = t_start
        while True:
            now = now_ms()
            dt = time.ticks_diff(now, frame_start)
            frame_start = now
            core.STEP = min(4.0, dt / 33.3)
            core.STEP16 = min(64, dt * 16 // 33)
            core.T_MS = time.ticks_diff(now, t_start)
            t = core.T_MS / 1000

            date = today()
            y, m, d, hour, minute = date
            self.refresh_world(y, m, d, hour, minute)
            self.update_calendar(m, d)
            self.days = days_until_christmas(y, m, d)
            self.handle_touch()

            events.update_events(self.have)
            self.draw_static(t, date)
            self.draw_moving(t, date)

            sound.update_sound()
            if self.frame % 3 == 0 or leds.led_event:        # les LEDs changent lentement
                card_rgb = CARD_STYLES.get(self.card.kind, CARD_STYLES["defi"])[1] if self.card else None
                leds.update_leds(t, self.party, self.night, bool(self.next_day), card_rgb)
            presto.update()
            self.frame += 1

            # limiteur : on dort le reste du temps de l'image
            left = frame_ms - time.ticks_diff(now_ms(), frame_start)
            if left > 0:
                time.sleep_ms(left)


def run():
    app = App()
    app.boot()
    app.loop()
