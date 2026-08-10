# Stock Ticker for Tufty 2350

Shows the live price, change, day range and an intraday sparkline for a
single stock symbol (defaults to `AAPL`), pulled from Yahoo Finance's
public chart endpoint — no API key needed.

> [!NOTE]
> This app requires internet access! Add your network details to
> `secrets.py` before using the app.

## Buttons/Controls

### B Button
Force an immediate refresh (otherwise the quote refreshes automatically
every 60 seconds).

## Configuring the symbol

Edit `SYMBOL` near the top of `__init__.py` to track a different ticker.

## Running

```bash
python -m emulator --device tufty apps/stock_ticker/__init__.py
```

Headless smoke test:

```bash
python -m emulator --device tufty --headless --max-frames 15 apps/stock_ticker/__init__.py
```
