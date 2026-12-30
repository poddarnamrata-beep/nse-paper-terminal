"""Run both risk profiles over history:  python3 backtest.py [--refresh]"""
import json
import pickle
import sys
import time
from dataclasses import replace

from engine import GUARDED, VIRAL, Engine, ist_day
from market import DATA, load

CAPITAL = 25_000

# The free feed has ~60 days of 5-minute candles but ~2 years of hourly ones. The
# hourly run (2-hour window = 2 candles) is a coarser version over a longer period.
SETS = {"5-minute": (5, "60d", {}), "hourly": (60, "730d", dict(bar_min=60, lookback=2))}


def cached(bar_min, period, refresh):
    f = DATA / f"candles_{bar_min}m.pkl"
    if f.exists() and not refresh:
        return pickle.loads(f.read_bytes())
    candles, failed = load(bar_min, period)
    if failed:
        print(f"No {bar_min}m data for {len(failed)}: {', '.join(failed)}")
    f.write_bytes(pickle.dumps(candles))
    return candles


def run(cfg, candles, capital=CAPITAL):
    e = Engine(cfg, capital)
    for ts, bars in candles.items():
        e.step(ts, bars)
    return e


def main():
    out = []
    for label, (bar_min, period, over) in SETS.items():
        candles = cached(bar_min, period, "--refresh" in sys.argv)
        fmt = lambda t: time.strftime("%d %b %Y", time.gmtime(t + 19800))
        span = f"{fmt(min(candles))} to {fmt(max(candles))}"
        print(f"\n{label} candles, {span}, {len({s for b in candles.values() for s in b})} stocks")
        for base in (VIRAL, GUARDED):
            e = run(replace(base, **over), candles)
            s = e.summary()
            daily = {ist_day(t): (t, v) for t, v in e.curve}
            out.append(dict(data=label, span=span, **s, curve=list(daily.values())))
            print(f"  {base.name:8} ₹{s['start']:,} -> ₹{s['equity']:,.0f} ({s['return_pct']:+.1f}%)  "
                  f"trades {s['trades']}  win {s['win_rate']}%  PF {s['profit_factor']}  "
                  f"max DD {s['max_drawdown_pct']}%  before costs ₹{s['raw_pnl']:+,.0f}  "
                  f"costs ₹{s['costs']:,.0f}  [{s['breakouts']} breakouts, {s['confirmed']} confirmed]")
    (DATA / "backtest.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
