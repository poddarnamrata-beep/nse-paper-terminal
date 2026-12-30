"""NSE candles from Yahoo Finance's free, unofficial feed (fine for paper trading only)."""
import csv
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engine import hm, ist_minute

DATA = Path(__file__).parent / "data"


def symbols():
    with open(DATA / "nifty100.csv") as f:
        return [r["Symbol"].strip() for r in csv.DictReader(f) if not r["Symbol"].startswith("DUMMY")]


def fetch(sym, bar_min, period):
    interval = {5: "5m", 60: "60m"}[bar_min]
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}.NS"
           f"?interval={interval}&range={period}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.load(r)["chart"]["result"][0]
            break
        except Exception:
            if attempt == 2:
                return {}
            time.sleep(1 + attempt)
    q, out, now = res["indicators"]["quote"][0], {}, time.time()
    for ts, *bar in zip(res.get("timestamp", []), q["open"], q["high"], q["low"], q["close"], q["volume"]):
        m = ist_minute(ts)
        # Regular session, on the candle grid, fully closed (with a minute's grace).
        if (None in bar or not hm(9, 15) <= m < hm(15, 30) or (m - hm(9, 15)) % bar_min
                or ts % 60 or ts + bar_min * 60 + 60 > now):
            continue
        out[ts] = tuple(bar)
    return out


def load(bar_min, period):
    """Return ({timestamp: {symbol: bar}}, [symbols that failed])."""
    syms = symbols()
    with ThreadPoolExecutor(6) as ex:
        series = list(ex.map(lambda s: fetch(s, bar_min, period), syms))
    merged = {}
    for s, bars in zip(syms, series):
        for ts, b in bars.items():
            merged.setdefault(ts, {})[s] = b
    return dict(sorted(merged.items())), [s for s, b in zip(syms, series) if not b]
