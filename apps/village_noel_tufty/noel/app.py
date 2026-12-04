"""La boucle principale : démarrage, calendrier, boutons, dessin, sons, lumières.

Dessin en deux temps :
- le décor fixe, dans une image hors écran (core.BACK), redessiné seulement
  quand il change (cadeau ouvert, minute qui passe, petite scène qui
  commence...) ou toutes les 15 s ;
- à chaque image, on recopie ce décor sur l'écran (screen.blit) puis on
  dessine par-dessus ce qui bouge.

Les boutons (le Presto avait un écran tactile) :
- A : ouvrir le cadeau du jour ; sur une carte, voir la réponse puis fermer ;
- UP / DOWN : choisir une étoile de la barre (un jour), A pour relire sa surprise ;
- B : qu'y a-t-il dans le ciel ? (la lune, les planètes, les étoiles brillantes) ;
- C : une chanson de Noël (encore C : stop) ; sans buzzer, elle se voit (notes,
  étincelles, lumières en rythme), avec un buzzer elle s'entend aussi ;
- HOME : retour au menu du Tufty.
"""
import math
import time

from . import astro, config, core, env, leds, sound, storage
from .colors import BAR, BOOT_OK, CONFETTI_COLORS, GREY, RED, WHITE, YELLOW
from .content import CARD_STYLES, ELEMENTS, EVENT_FOR_DAY
from .core import now_ms, rnd
from .dates import days_until_christmas, is_party, season_of, time_is_sane, today
from .gfx import MEDIUM, SMALL, draw_spark, rect, text, text_center, text_w
from .net import fetch_sky, fetch_weather, sync_time, weather, weather_label
from .particles import burst, draw_precip, update_sparkles
from .storage import load_opened, save_opened
from .ui import (
    GIFT_W,
    GIFT_X,
    GIFT_Y,
    Card,
    boot_screen,
    draw_bar,
    draw_bar_moving,
    draw_bubble,
    draw_cursor,
    draw_gift,
    draw_sky_label,
    draw_song,
    draw_title,
    info_lines,
)

ENV_EVERY_MS = 30000                # couleurs du ciel, étoiles
WEATHER_EVERY_MS = 20 * 60000       # météo et planètes
STATIC_EVERY_S = 15                 # le décor fixe se redessine au moins toutes les 15 s
CURSOR_MS = 6000                    # le curseur de la barre disparaît tout seul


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
        self.sky_label = None                # (nom, (x, y), jusqu'à) : l'astre montré avec B
        self.sky_index = -1
        self.cursor_day = None               # étoile choisie avec UP / DOWN
        self.cursor_until = 0
        self.highlight_day = 0               # élément tout juste découvert, qui scintille
        self.highlight_until = 0
        self.notes_seen = 0                  # notes de la chanson déjà accompagnées d'étincelles
        # dessin
        self.last_bg = None
        self.last_bar = None
        self.night = False
        self.env_at = 0
        self.weather_at = 0
        self.t_start = 0
        self.frame_start = 0

    # ── Démarrage ────────────────────────────────────────────────
    def boot(self):
        core.set_brightness(1.0)
        boot_screen("Bonjour !", 0.0)
        self.synced = sync_time(boot_screen)
        # Sans WiFi, l'horloge à pile du Tufty garde la date (réglée par
        # une mise à l'heure précédente, ou par l'app Horloge).
        while not time_is_sane():
            boot_screen("Je ne connais pas la date !", 0.4, RED,
                        "Mets WIFI_SSID et WIFI_PASSWORD dans secrets.py, ou règle l'heure avec l'app Horloge.")
            for _ in range(300):
                time.sleep(0.1)
                core.poll()
            self.synced = sync_time(boot_screen)
        self.last_sync_day = today()[2]
        if self.synced or config.PREVIEW_WEATHER:
            boot_screen("Quel temps fait-il ?", 0.75)
            fetch_weather()
            boot_screen(weather_label(), 0.9, BOOT_OK if weather.get("ok") else GREY)
            time.sleep(0.6)
        self.weather_at = now_ms()

        # Les sprites (sapins, maison...) sont générés à l'import : ça prend
        # une ou deux secondes, d'où le message.
        boot_screen("Je dessine le village...", 0.95)
        global landscape, scene, events
        from . import events, landscape, scene  # noqa: F401  (import lent, voulu ici)
        boot_screen("C'est parti !", 1.0)
        time.sleep(0.4)
        if self.synced or config.PREVIEW_DATE:
            fetch_sky(*today())              # planètes, soleil et lune du jour
        core.poll()                          # oublie les boutons appuyés pendant le démarrage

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
            core.set_brightness(0.35 if is_night else 1.0)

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

    # ── Boutons ──────────────────────────────────────────────────
    def handle_buttons(self):
        for b in ("A", "B", "C", "UP", "DOWN"):
            if b in self.buttons:
                self.press(b)

    def press(self, b):
        if self.mode == "card":
            if b == "A":
                if self.card.tap():
                    self.close_card()
            elif b in ("B", "C"):
                self.close_card()
            return
        if self.mode != "scene":
            return
        if b == "A":
            self.press_a()
        elif b in ("UP", "DOWN"):
            self.move_cursor(-1 if b == "UP" else 1)
        elif b == "B":
            self.next_sky_object()
        elif b == "C":
            self.press_c()

    def cursor_on(self):
        return self.cursor_day is not None and time.ticks_diff(self.cursor_until, now_ms()) > 0

    def press_a(self):
        stars = self.all_stars()
        if self.cursor_on():
            day = self.cursor_day
            if day in stars:
                self.cursor_day = None
                self.card = Card(day, False)            # relire la surprise d'un jour
                self.mode = "card"
                sound.play(sound.SND_TAP)
            elif day in self.avail_days:
                self.cursor_day = None
                self.open_gift()
            else:
                self.bubble("Patience, ce jour n'est pas encore arrivé !", 2500)
                sound.play(sound.SND_PATIENCE)
        elif self.next_day:
            self.open_gift()
        elif self.locked_day:
            self.bubble("Le calendrier commence le 1er décembre !", 2500)
            sound.play(sound.SND_PATIENCE)
            leds.led_event_set("calm", 1500)
        else:
            # plus de cadeau aujourd'hui : un peu de magie quand même
            self.sparkles(14)

    def open_gift(self):
        self.mode = "opening"
        self.opening_day = self.next_day
        self.opening_t0 = now_ms()
        burst(GIFT_X + GIFT_W // 2, GIFT_Y, 40)
        sound.play(sound.SND_OPEN)
        leds.led_event_set("flash", 900)

    def bubble(self, msg, ms):
        self.bubble_msg = msg
        self.bubble_until = time.ticks_add(now_ms(), ms)

    def move_cursor(self, step):
        stars = self.all_stars()
        if not self.cursor_on():
            # on part du dernier jour ouvert (ou du cadeau qui attend)
            if self.next_day:
                day = self.next_day
            elif stars:
                day = max(stars)
            else:
                day = 1
        else:
            day = (self.cursor_day - 1 + step) % 24 + 1
        self.cursor_day = day
        self.cursor_until = time.ticks_add(now_ms(), CURSOR_MS)
        self.sky_label = None
        sound.play(sound.SND_TAP)

    def sky_objects(self):
        """Ce qu'on peut nommer dans le ciel, de gauche à droite."""
        objs = []
        if env.MOON_POS and self.have(5):
            objs.append(("La Lune", env.MOON_POS))
        if env.SUN_POS and env.LIGHT > 0.02:
            objs.append(("Le Soleil", env.SUN_POS))
        for px, py, name, big in astro.PLANET_POINTS:
            objs.append((astro.PLANET_NAMES.get(name, name) + " - une planète", (px, py)))
        for pt in astro.SKY_POINTS:
            if pt[7] and pt[1] < 125:
                objs.append((pt[7], (pt[0], pt[1])))
        objs.sort(key=lambda o: o[1][0])
        # la lune et le soleil d'abord : ce sont les plus faciles à trouver
        objs.sort(key=lambda o: 0 if o[0] in ("La Lune", "Le Soleil") else 1)
        return objs

    def next_sky_object(self):
        objs = self.sky_objects()
        self.cursor_day = None
        if not objs:
            self.bubble("Le ciel est tout caché ! Reviens ce soir...", 2000)
            return
        if not self.sky_label:
            self.sky_index = -1             # on recommence par la lune
        self.sky_index = (self.sky_index + 1) % len(objs)
        name, pos = objs[self.sky_index]
        self.sky_label = (name, pos, time.ticks_add(now_ms(), 4000))
        sound.play(sound.SND_TAP)

    def press_c(self):
        """Une chanson de Noël, ou stop si elle joue déjà."""
        sound.toggle_song()
        if sound.song_name:
            self.notes_seen = sound.note_count
            self.sparkles(14)

    def sparkles(self, n):
        x = 50 + rnd() * 220
        y = 60 + rnd() * 120
        if self.party:
            burst(x, y, n + n // 2, CONFETTI_COLORS)
        else:
            burst(x, y, n, [WHITE, env.SNOW_SHADE, YELLOW])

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

    # ── Dessin ───────────────────────────────────────────────────
    def draw_static(self, t, date):
        """Le décor fixe (core.BACK) : redessiné seulement si quelque chose a changé."""
        y, m, d, hour, minute = date
        name = events.EV["name"]
        exclude = name if name in events.MOVING else None    # l'animal en vadrouille quitte le décor
        gift_static = self.locked_day if (self.mode == "scene" and not self.next_day and not self.party) else None
        key = (len(self.opened), self.party, int(t / STATIC_EVERY_S), exclude, gift_static, self.days,
               minute, self.highlight_day, self.mode == "card", len(self.avail_days))
        if key == self.last_bg:
            return
        self.last_bg = key
        self.last_bar = None
        self.rebuilds += 1
        tb = int(t / STATIC_EVERY_S) * STATIC_EVERY_S
        core.img = core.BACK
        scene.draw_village(self.have, tb, exclude, self.highlight_day)
        if gift_static:
            draw_gift(gift_static, False, tb)
        if self.mode != "card" and not self.party:
            draw_title(self.days, False, tb, info_lines(y, m, d, hour, minute))
        draw_bar(self.all_stars(), self.avail_days)

    def all_stars(self):
        return self.opened if not self.party else set(range(1, 25))

    def draw_moving(self, t, date):
        """L'écran : le décor fixe, puis ce qui bouge par-dessus."""
        core.img = screen                       # noqa: F821
        screen.blit(core.BACK, vec2(0, 0))      # noqa: F821
        scene.draw_moving(self.have, t, self.highlight_day)

        if self.mode == "opening":
            self.draw_opening(t)
        elif not self.party and self.next_day:
            draw_gift(self.next_day, True, t)
        self.draw_highlight(t)
        if self.party and self.frame % 4 == 0:
            burst(rnd() * core.SCREEN_W, -4, 2, CONFETTI_COLORS, gravity=0.03, speed=0.6)
        draw_precip()
        update_sparkles()
        draw_song(t)
        if self.sky_label:
            name, (lx, ly), until = self.sky_label
            if time.ticks_diff(until, now_ms()) > 0 and self.mode == "scene":
                draw_sky_label(name, lx, ly, 16 if name in ("La Lune", "Le Soleil") else 6, t)
            else:
                self.sky_label = None
        if self.mode == "scene" and self.next_day and not self.cursor_on() and math.sin(t * 2.5) > -0.3:
            text_center("Appuie sur A !", 52, MEDIUM, YELLOW)

        if self.mode != "card" and self.party:
            draw_title(self.days, True, t, info_lines(*date))
        draw_bar_moving(self.all_stars(), self.avail_days, t)
        if self.mode == "scene" and self.cursor_on():
            draw_cursor(self.cursor_day, self.all_stars(), self.avail_days, t)
        if self.bubble_msg and time.ticks_diff(self.bubble_until, now_ms()) > 0:
            draw_bubble(self.bubble_msg, t)
        else:
            self.bubble_msg = None
        if self.mode == "card":
            self.card.draw(t)
        if config.DEBUG:
            s = "{} r{}".format(self.frame, self.rebuilds)
            rect(1, 208, text_w(s, SMALL) + 2, 12, BAR)
            text(s, 2, 208, SMALL, GREY)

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

    # ── Une image ────────────────────────────────────────────────
    def update(self):
        """Appelé par badgeware à chaque image (run(update))."""
        now = now_ms()
        if self.frame == 0:
            self.t_start = self.frame_start = now
        dt = time.ticks_diff(now, self.frame_start)
        self.frame_start = now
        core.STEP = min(4.0, dt / 33.3)
        core.STEP16 = min(64, dt * 16 // 33)
        core.T_MS = time.ticks_diff(now, self.t_start)
        t = core.T_MS / 1000

        date = today()
        y, m, d, hour, minute = date
        self.refresh_world(y, m, d, hour, minute)
        self.update_calendar(m, d)
        self.days = days_until_christmas(y, m, d)
        self.buttons = core.pressed()
        self.handle_buttons()

        events.update_events(self.have)
        self.draw_static(t, date)
        self.draw_moving(t, date)

        sound.update_sound()
        if sound.song_name and sound.note_count != self.notes_seen:
            self.notes_seen = sound.note_count
            self.sparkles(8)                             # des étincelles à chaque note
        if self.frame % 3 == 0 or leds.led_event:        # les lumières changent lentement
            card_rgb = CARD_STYLES.get(self.card.kind, CARD_STYLES["defi"])[1] if self.card else None
            leds.update_leds(t, self.party, self.night, bool(self.next_day), card_rgb)
        self.frame += 1

        # limiteur : on dort le reste du temps de l'image (badgeware affiche ensuite)
        left = 1000 // config.FPS - time.ticks_diff(now_ms(), self.frame_start)
        if left > 0:
            time.sleep_ms(left)
        return None


def on_exit():
    """Retour au menu : on éteint le buzzer et les lumières."""
    try:
        sound.stop_sound()
        badge.caselights(0)                       # noqa: F821
    except Exception:
        pass


def run_app():
    app = App()
    app.boot()
    run(app.update)                               # noqa: F821  (boucle de badgeware)
