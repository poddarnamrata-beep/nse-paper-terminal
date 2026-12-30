"""Test the slow strategy with delivery charges:  python3 swing_backtest.py [--refresh]"""
import calendar
import datetime
import json
import random
import sys
from dataclasses import replace

from daily import INDEX, cached
from market import DATA
from swing import SLOW, TAX, delivery_charges, make_signals, simulate, stats

CAPITAL = 25_000


def day(y, m=1, d=1):
    return calendar.timegm((y, m, d, 0, 0, 0)) // 86400


def show(d):
    return datetime.date.fromordinal(719163 + d).strftime("%d %b %Y")


def index_fund(data, capital, first, last=10**9):
    """Buy a Nifty 50 ETF once and hold. Closes only: this ETF's opens are junk in the feed."""
    bars = data[INDEX][0]
    days = [d for d in sorted(bars) if first <= d <= last]
    qty = int(capital * 0.998 / bars[days[0]][3])
    cash = capital - qty * bars[days[0]][3] - delivery_charges(qty * bars[days[0]][3], False)
    return [(d, cash + qty * bars[d][3]) for d in days]


def same_stocks(stocks, capital, first, last=10**9):
    """Equal amounts in every stock then listed, reset each January. No costs. It has the same
    hindsight (today's index members) as the strategy, so it is the fair comparison."""
    days = sorted({d for b, _ in stocks.values() for d in b if first <= d <= last})
    value, curve, held, year = capital, [], {}, None
    for d in days:
        y = datetime.date.fromordinal(719163 + d).year
        for s, h in held.items():
            h["cash"] += h["qty"] * stocks[s][1].get(d, 0)
            if d in stocks[s][0]:
                h["px"] = stocks[s][0][d][3]
        if held:
            value = sum(h["qty"] * h["px"] + h["cash"] for h in held.values())
        if y != year:
            live = [s for s, (b, _) in stocks.items() if d in b]
            held = {s: dict(qty=value / len(live) / stocks[s][0][d][3], px=stocks[s][0][d][3], cash=0)
                    for s in live}
            year = y
        curve.append((d, value))
    return curve


def shuffled(signals, stocks, rng):
    """Same buy dates and the same sell rule, but randomly chosen stocks."""
    out = {}
    listed = {s: (min(b), b) for s, (b, _) in stocks.items()}
    for d, sig in signals.items():
        n = sum(r is not None for r, _ in sig.values())
        new = {s: (None, sell) for s, (_, sell) in sig.items() if sell}
        pool = [s for s, (lo, b) in listed.items() if d in b and s not in new]
        for s in rng.sample(pool, min(n, len(pool))):
            new[s] = (rng.random(), False)
        out[d] = new
    return out


def main():
    data = cached("--refresh" in sys.argv)
    stocks = {s: v for s, v in data.items() if s != INDEX}
    first, sig = day(2011), make_signals(stocks, SLOW)
    e = simulate(stocks, SLOW, CAPITAL, first, signals=sig)
    end = e.curve[-1][0]
    t = e.trades
    print(f"{show(e.curve[0][0])} to {show(end)}, {len(stocks)} stocks\n")

    runs = {"slow": e.curve, "stocks": same_stocks(stocks, CAPITAL, first),
            "index": index_fund(data, CAPITAL, first)}
    for name, c in runs.items():
        print(f"{name:8}", stats(c))
    won = [x for x in t if x["net"] > 0]
    hold = sorted(x["closed"] - x["opened"] for x in t)
    detail = dict(trades=len(t), win_rate=round(100 * len(won) / len(t), 1), median_hold=hold[len(t) // 2],
                  costs=round(sum(x["costs"] for x in t)), dividends=round(e.dividends))
    print("slow detail", detail)

    taxed = stats(simulate(stocks, replace(SLOW, taxed=True), CAPITAL, first, signals=sig).curve)
    gain = runs["index"][-1][1] - CAPITAL
    fund_tax = max(0, gain - 125_000) * 0.125 * 1.04
    print("after tax: slow", taxed, "| index fund", round(CAPITAL + gain - fund_tax))

    print("\nBy period (return a year)")
    periods = []
    for a, b in ((2011, 2014), (2015, 2018), (2019, 2022), (2023, 2026)):
        x, y = day(a), day(b, 12, 31)
        row = dict(period=f"{a} to {b}", slow=stats(simulate(stocks, SLOW, CAPITAL, x, y, sig).curve)["cagr"],
                   stocks=stats(same_stocks(stocks, CAPITAL, x, y))["cagr"],
                   index=stats(index_fund(data, CAPITAL, x, y))["cagr"])
        periods.append(row)
        print(" ", row)

    print("\nOther settings (not used to pick the rule)")
    variants = []
    for name, cfg, cap in [
            ("Main rule, ₹25,000", SLOW, CAPITAL), ("Main rule, ₹5,00,000", SLOW, 500_000),
            ("No volume filter", replace(SLOW, vol_mult=0), CAPITAL),
            ("Slower: 55-day high, 20-day low", replace(SLOW, entry_days=55, exit_days=20), CAPITAL),
            ("Slowest: 100-day high, 50-day low", replace(SLOW, entry_days=100, exit_days=50), CAPITAL),
            ("10 positions, ₹5,00,000", replace(SLOW, slots=10), 500_000),
            ("Double slippage", replace(SLOW, slippage_pct=0.2), CAPITAL)]:
        r = simulate(stocks, cfg, cap, first)
        row = dict(name=name, trades=len(r.trades), **stats(r.curve))
        variants.append(row)
        print(" ", row)

    # ₹5 lakh so that neither side is distorted by shares too expensive for a small account.
    n, chance = 200, []
    for name, cfg in (("Main: 20-day high, 10-day low", SLOW),
                      ("55-day high, 20-day low", replace(SLOW, entry_days=55, exit_days=20)),
                      ("100-day high, 50-day low", replace(SLOW, entry_days=100, exit_days=50))):
        rng, sg = random.Random(1), make_signals(stocks, cfg)
        ours = stats(simulate(stocks, cfg, 500_000, first, signals=sg).curve)["cagr"]
        luck = sorted(stats(simulate(stocks, cfg, 500_000, first, signals=shuffled(sg, stocks, rng)).curve)["cagr"]
                      for _ in range(n))
        chance.append(dict(name=name, ours=ours, beaten=sum(x < ours for x in luck), runs=n,
                           median=luck[n // 2], low=luck[n // 20], high=luck[-n // 20]))
        print("Random stock picks, same dates and exits:", chance[-1])

    weekly = lambda c: [(d * 86400, round(v)) for i, (d, v) in enumerate(c) if i % 5 == 0 or i == len(c) - 1]
    (DATA / "swing_backtest.json").write_text(json.dumps(dict(
        span=f"{show(e.curve[0][0])} to {show(end)}", start=CAPITAL, detail=detail, taxed=taxed,
        fund_after_tax=round(CAPITAL + gain - fund_tax), periods=periods, variants=variants, chance=chance,
        runs=[dict(name=k, **stats(c), curve=weekly(c)) for k, c in runs.items()])))


if __name__ == "__main__":
    main()
