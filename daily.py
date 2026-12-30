"""Daily NSE candles and dividends, cleaned. Same free Yahoo feed as market.py."""
import calendar
import json
import pickle
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from engine import IST, ist_day
from market import DATA, symbols

INDEX = "NIFTYBEES"  # an ETF that tracks the Nifty 50, so the comparison is something buyable
FILE = DATA / "daily.pkl"

# One-off price breaks the feed leaves in. They are corporate actions, not gains or losses, so
# earlier prices are rescaled to remove the jump. Date: first candle after the break.
BREAKS = {
    "TMPV": "2025-10-14",       # Tata Motors demerger
    "VEDL": "2026-04-30",       # Vedanta demerger
    "TRENT": "2026-01-01",      # 1:2 bonus (June 2026) only partly applied by the feed
    "ADANIENT": "2015-06-03",   # Adani demerger
    "GRASIM": "2010-05-26",     # cement demerger
    "MOTHERSON": "2022-01-14",  # demerger, over-corrected by the feed
}


def fetch(sym, start):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}.NS"
           f"?interval=1d&period1={start}&period2={int(time.time())}&events=div,splits")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)["chart"]["result"][0]
            break
        except Exception:
            if attempt == 2:
                return {}, {}
            time.sleep(1 + attempt)
    now = time.time()
    # Today's candle only counts once the session is over.
    last_ok = ist_day(now) - (0 if (now + IST) % 86400 > 16 * 3600 else 1)
    q, bars = res["indicators"]["quote"][0], {}
    for ts, *b in zip(res.get("timestamp", []), q["open"], q["high"], q["low"], q["close"], q["volume"]):
        if None not in b and min(b[:4]) > 0 and ist_day(ts) <= last_ok:
            bars[ist_day(ts)] = tuple(b)
    divs = {ist_day(d["date"]): d["amount"]
            for d in res.get("events", {}).get("dividends", {}).values()}
    return fix_break(sym, drop_glitches(bars), divs)


def fix_break(sym, bars, divs):
    if sym not in BREAKS:
        return bars, divs
    cut = calendar.timegm(time.strptime(BREAKS[sym], "%Y-%m-%d")) // 86400
    before, after = [d for d in bars if d < cut], [d for d in bars if d >= cut]
    if not before or not after:
        return bars, divs
    k = bars[min(after)][3] / bars[max(before)][3]
    if 0.9 < k < 1.1:  # the feed has since fixed it
        return bars, divs
    return ({d: (*(x * k for x in b[:4]), b[4]) if d < cut else b for d, b in bars.items()},
            {d: a * k if d < cut else a for d, a in divs.items()})


def drop_glitches(bars):
    """Remove short runs at a wildly wrong price (e.g. a split the feed adjusted late)."""
    days, bad, i = sorted(bars), set(), 1
    while i < len(days):
        prev = bars[days[i - 1]][3]
        if not 0.5 < bars[days[i]][3] / prev < 2:
            back = next((j for j in range(i + 1, min(i + 6, len(days)))
                         if 0.7 < bars[days[j]][3] / prev < 1.4), None)
            if back:
                bad.update(days[i:back])
                i = back
        i += 1
    return {d: b for d, b in bars.items() if d not in bad}


def load(start=1262304000):  # 1 Jan 2010
    syms = symbols() + [INDEX]
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(lambda s: fetch(s, start), syms))
    return {s: g for s, g in zip(syms, got) if g[0]}


def cached(refresh=False):
    if FILE.exists() and not refresh:
        return pickle.loads(FILE.read_bytes())
    d = load()
    FILE.write_bytes(pickle.dumps(d))
    return d
