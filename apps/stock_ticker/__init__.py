# Stock ticker for Tufty 2350. Shows price, change and an intraday
# sparkline for a single symbol, pulled from Yahoo Finance's public
# chart endpoint (no API key required).

import os
import sys

import requests
import wifi

# Standalone bootstrap for finding app assets
os.chdir("/system/apps/stock_ticker")

# Standalone bootstrap for module imports
sys.path.insert(0, "/system/apps/stock_ticker")

SYMBOL = "AAPL"

CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/" + SYMBOL
    + "?range=1d&interval=5m"
)
# Yahoo returns 429s for requests without a browser-like User-Agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (Tufty 2350)"}

REFRESH_SECONDS = 60

badge.mode(HIRES)
screen.antialias = image.X4

GREEN = color.rgb(40, 255, 90)
DIM_GREEN = color.rgb(0, 110, 40)
FAINT_GREEN = color.rgb(0, 55, 22)
RED = color.rgb(255, 60, 60)
BLACK = color.black
BG = BLACK

label_font = rom_font.vest
header_font = rom_font.smart
price_font = font.load("/system/assets/fonts/MonaSans-Medium.af")
PRICE_SIZE = 34

MARGIN = 10
W = screen.width - MARGIN * 2

_CURSOR_PERIOD = 600

quote = None
error = None
last_fetch_ticks = None


def fetch_quote():
    global quote, error

    try:
        r = requests.get(CHART_URL, headers=HEADERS)
        j = r.json()
        r.close()

        result = j["chart"]["result"][0]
        meta = result["meta"]
        closes = result["indicators"]["quote"][0]["close"]
        closes = [c for c in closes if c is not None]

        price = meta.get("regularMarketPrice")
        prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")

        quote = {
            "price": price,
            "prev_close": prev_close,
            "day_high": meta.get("regularMarketDayHigh"),
            "day_low": meta.get("regularMarketDayLow"),
            "closes": closes,
        }
        error = None
    except (OSError, ValueError, KeyError, IndexError) as e:
        error = str(e)


def draw_sparkline(x, y, w, h, values, up):
    accent = GREEN if up else RED

    screen.pen = BLACK
    screen.shape(shape.rectangle(x, y, w, h))
    screen.pen = FAINT_GREEN
    screen.shape(shape.rectangle(x, y, w, h).stroke(1))

    # Corner ticks, like a scope/HUD readout frame.
    tick = 5
    screen.pen = DIM_GREEN
    for cx, cy, dx, dy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        screen.shape(shape.line(cx, cy, cx + tick * dx, cy, 1))
        screen.shape(shape.line(cx, cy, cx, cy + tick * dy, 1))

    if len(values) < 2:
        return

    pad = 6
    ix, iy, iw, ih = x + pad, y + pad, w - pad * 2, h - pad * 2

    # Horizontal grid lines (quartiles), scanline-style.
    screen.pen = FAINT_GREEN
    for frac in (0.25, 0.5, 0.75):
        gy = iy + ih * frac
        screen.shape(shape.line(ix, gy, ix + iw, gy, 1))

    lo = min(values)
    hi = max(values)
    span = (hi - lo) or 1.0

    step = iw / (len(values) - 1)
    points = []
    for i, v in enumerate(values):
        nx = ix + i * step
        ny = iy + ih - ((v - lo) / span) * ih
        points.append(vec2(nx, ny))

    fill_points = [vec2(points[0].x, iy + ih)] + points + [vec2(points[-1].x, iy + ih)]
    screen.pen = brush.pattern(accent, BLACK, 24)
    screen.shape(shape.custom(fill_points))

    # Dashed reference line at the day's opening price, so it's obvious
    # where "now" sits relative to where the day started.
    open_val = values[0]
    open_y = iy + ih - ((open_val - lo) / span) * ih
    screen.pen = DIM_GREEN
    dash, gap = 4, 3
    dx = ix
    while dx < ix + iw:
        dx2 = min(dx + dash, ix + iw)
        screen.shape(shape.line(dx, open_y, dx2, open_y, 1))
        dx += dash + gap

    screen.font = label_font
    label_text = f"OPEN {open_val:.2f}"
    lw, lh = screen.measure_text(label_text)
    room_above = open_y - iy
    room_below = (iy + ih) - open_y
    label_y = open_y - 11 if room_above >= room_below else open_y + 4
    screen.pen = BLACK
    screen.shape(shape.rectangle(ix + 8, label_y - 1, lw + 4, lh + 2))
    screen.pen = DIM_GREEN
    screen.text(label_text, ix + 10, label_y)

    screen.pen = accent
    for i in range(1, len(points)):
        screen.shape(shape.line(points[i - 1].x, points[i - 1].y, points[i].x, points[i].y, 1))

    # Hollow marker at the start point, matching the filled marker at "now".
    start = points[0]
    screen.pen = BLACK
    screen.shape(shape.circle(start.x, start.y, 3))
    screen.pen = accent
    screen.shape(shape.circle(start.x, start.y, 3).stroke(1))

    last = points[-1]
    screen.pen = accent
    screen.shape(shape.circle(last.x, last.y, 3))
    screen.pen = BLACK
    screen.shape(shape.circle(last.x, last.y, 1))


def draw_bracket_text(x, y, text, accent):
    tw, th = screen.measure_text(text)
    screen.pen = accent
    screen.text("[", x, y)
    bw, _ = screen.measure_text("[")
    screen.text(text, x + bw + 2, y)
    screen.text("]", x + bw + 2 + tw + 2, y)
    return bw + 2 + tw + 2 + bw


def draw_header():
    blink = (badge.ticks % _CURSOR_PERIOD) < (_CURSOR_PERIOD // 2)

    screen.font = header_font
    screen.pen = GREEN
    screen.text(f"> {SYMBOL}", MARGIN, 4)

    if blink:
        tw, th = screen.measure_text(f"> {SYMBOL}")
        screen.pen = GREEN
        screen.shape(shape.rectangle(MARGIN + tw + 4, 6, 9, th))

    screen.pen = DIM_GREEN
    screen.shape(shape.line(MARGIN, 26, screen.width - MARGIN, 26, 1))


def draw():
    screen.pen = BLACK
    screen.clear()

    draw_header()

    if error is not None:
        screen.font = label_font
        screen.pen = RED
        screen.text("! ERROR FETCHING QUOTE", MARGIN, 40)
        screen.pen = DIM_GREEN
        screen.text(error, MARGIN, 56)
        return

    if quote is None:
        screen.font = label_font
        screen.pen = GREEN
        dots = "." * (1 + (badge.ticks // 300) % 3)
        screen.text(f"LOADING{dots}", MARGIN, 40)
        return

    price = quote["price"]
    prev_close = quote["prev_close"]
    up = price >= prev_close if (price is not None and prev_close) else True
    accent = GREEN if up else RED

    price_y = 36
    screen.font = price_font
    screen.pen = accent
    price_text = f"${price:.2f}" if price is not None else "--"
    screen.text(price_text, MARGIN, price_y, PRICE_SIZE)

    if price is not None and prev_close:
        change = price - prev_close
        pct = (change / prev_close) * 100
        sign = "+" if change >= 0 else ""
        change_text = f"{sign}{change:.2f} {sign}{pct:.2f}%"
    else:
        change_text = "--"

    row_y = price_y + 40
    screen.font = label_font
    draw_bracket_text(MARGIN, row_y, change_text, accent)

    if quote["day_low"] and quote["day_high"]:
        range_text = f"RANGE {quote['day_low']:.2f}-{quote['day_high']:.2f}"
        screen.pen = DIM_GREEN
        rw, _ = screen.measure_text(range_text)
        screen.text(range_text, MARGIN + W - rw, row_y + 1)

    screen.pen = FAINT_GREEN
    screen.shape(shape.line(MARGIN, row_y + 20, screen.width - MARGIN, row_y + 20, 1))

    footer_y = screen.height - 20
    spark_y = row_y + 28
    spark_h = footer_y - 6 - spark_y
    draw_sparkline(MARGIN, spark_y, W, spark_h, quote["closes"], up)

    if last_fetch_ticks is not None:
        age = (badge.ticks - last_fetch_ticks) // 1000
        screen.font = label_font
        screen.pen = DIM_GREEN
        screen.text(f"root@ticker:~$ synced {age}s ago", MARGIN, footer_y)


def update():
    global last_fetch_ticks

    if wifi.connect():
        due = last_fetch_ticks is None or (badge.ticks - last_fetch_ticks) >= REFRESH_SECONDS * 1000
        if due or badge.pressed(BUTTON_B):
            fetch_quote()
            last_fetch_ticks = badge.ticks

        draw()
    else:
        wifi.tick()
        screen.pen = BLACK
        screen.clear()
        screen.font = label_font
        screen.pen = GREEN
        dots = "." * (1 + (badge.ticks // 300) % 3)
        screen.text(f"> connecting to wifi{dots}", MARGIN, 10)


run(update)
