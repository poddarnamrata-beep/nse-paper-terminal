"""Record the last five finished trading days of the fast strategy, for the "Watch replay" button."""
import json
import time

from backtest import CAPITAL
from engine import GUARDED, VIRAL, Engine, hm, ist_day, ist_minute
from market import DATA, load

FILE = DATA / "replay.json"
DAYS = 5


def record(candles, days):
    engines = [Engine(VIRAL, CAPITAL), Engine(GUARDED, CAPITAL)]
    frames, signals, peak, dd = [], [], [CAPITAL] * 2, [0.0] * 2
    for ts, bars in candles.items():
        trading = ist_day(ts) in days
        for e in engines:
            e.step(ts, bars, trade=trading)
        if not trading:
            continue
        # Both accounts see the same signals, so one list serves both.
        signals += [s for s in engines[0].signals if s["ts"] == ts]
        accounts = []
        for i, e in enumerate(engines):
            eq = e.equity()
            peak[i] = max(peak[i], eq)
            dd[i] = max(dd[i], 1 - eq / peak[i])
            accounts.append(dict(
                equity=round(eq, 2), day_pnl=round(eq - e.day_equity, 2), dd=round(dd[i] * 100, 1),
                breakouts=e.breakouts, confirmed=e.confirmed, trades=len(e.trades),
                positions=[dict(symbol=s, side="LONG" if p["side"] > 0 else "SHORT", qty=p["qty"],
                                entry=round(p["entry"], 2), stop=round(p["stop"], 2),
                                last=round(e.last[s], 2),
                                pnl=round(p["side"] * p["qty"] * (e.last[s] - p["entry"]), 2))
                           for s, p in e.pos.items()]))
        frames.append(dict(ts=ts, signals=len(signals), accounts=accounts))
    keep = ("symbol", "side", "qty", "entry", "exit", "closed", "reason", "costs", "net")
    tidy = lambda d: {k: round(v, 2) if isinstance(v, float) else v for k, v in d.items()}
    return dict(start=CAPITAL, names=[e.cfg.name for e in engines], frames=frames,
                signals=[tidy(s) for s in signals],
                trades=[[tidy({k: t[k] for k in keep}) for t in e.trades] for e in engines])


def refresh():
    """Rebuild once a day. A failure keeps the previous recording."""
    try:
        now = time.time()
        today_done = ist_minute(now) >= hm(15, 45)
        built = json.loads(FILE.read_text())["built"] if FILE.exists() else None
        stamp = ist_day(now) - (0 if today_done else 1)  # last day that could be finished
        if built == stamp:
            return
        candles, _ = load(5, "15d")
        candles = {t: b for t, b in candles.items() if ist_day(t) <= stamp}
        days = sorted({ist_day(t) for t in candles})[-DAYS:]
        if len(days) == DAYS:
            FILE.write_text(json.dumps(dict(record(candles, set(days)), built=stamp),
                                       separators=(",", ":")))
    except Exception as ex:
        print("Replay not rebuilt:", ex)
