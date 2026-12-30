"""Paper account for the slow strategy. Only the start day is saved: the account is rebuilt from
fresh prices each time, so a later split or bonus cannot corrupt its positions."""
import json
import time

import daily
from backtest import CAPITAL
from engine import IST, hm, ist_day, ist_minute
from market import DATA
from swing import SLOW, delivery_charges, simulate, stats

START = DATA / "swing_start.json"


def add_missing_days(data, candles, now):
    """The daily feed can run a day late; build recent days from 5-minute candles instead."""
    done = ist_day(now) - (0 if ist_minute(now) >= hm(15, 45) else 1)
    built = {}
    for ts in sorted(candles):
        d = ist_day(ts)
        if d > done:
            continue
        for s, (o, h, l, c, v) in candles[ts].items():
            b = built.setdefault((s, d), [o, h, l, c, 0])
            b[1], b[2], b[3], b[4] = max(b[1], h), min(b[2], l), c, b[4] + v
    for (s, d), b in built.items():
        if s in data and d not in data[s][0]:
            data[s][0][d] = tuple(b)


def start_day(data, now):
    if START.exists():
        return json.loads(START.read_text())["day"]
    # Before the open (or after the close) the last finished day can still set tomorrow's
    # orders. Mid-session it cannot: that would mean buying at an open already gone.
    trading_hours = hm(9, 15) <= ist_minute(now) < hm(15, 45)
    day = ist_day(now) if trading_hours else max(d for b, _ in data.values() for d in b)
    START.write_text(json.dumps({"day": day}))
    return day


def account(candles):
    now = time.time()
    saved = json.loads(START.read_text())["day"] if START.exists() else ist_day(now)
    data = daily.load((saved - 150) * 86400)
    if not data:
        raise RuntimeError("no daily prices received")
    add_missing_days(data, candles, now)
    fund = data.pop(daily.INDEX, ({}, {}))[0]
    first = start_day(data, now)
    e = simulate(data, SLOW, CAPITAL, first)
    s = stats(e.curve) if len(e.curve) > 1 else dict(final=CAPITAL, dd=0)
    # The same money put in a Nifty 50 fund at the close of the start day.
    days = [d for d in sorted(fund) if d >= first]
    bench = None
    if days:
        px = fund[days[0]][3]
        qty = int(CAPITAL * 0.998 / px)
        bench = CAPITAL - qty * px - delivery_charges(qty * px, False) + qty * fund[days[-1]][3]
    return dict(
        started=first * 86400, last_day=e.curve[-1][0] * 86400 if e.curve else None,
        start=CAPITAL, equity=round(e.equity(), 2), cash=round(e.cash, 2), fund=bench,
        drawdown=s["dd"], trades=len(e.trades), wins=sum(t["net"] > 0 for t in e.trades),
        costs=round(sum(t["costs"] for t in e.trades) + sum(p["fee"] for p in e.pos.values()), 2),
        failed=len(daily.symbols()) - len(data),
        positions=[dict(symbol=s, qty=p["qty"], entry=p["entry"], last=e.last[s], day=p["day"] * 86400,
                        pnl=p["qty"] * (e.last[s] - p["entry"]) + p["divs"] - p["fee"],
                        selling=s in e.sells) for s, p in e.pos.items()],
        buys=[dict(symbol=s, last=e.last[s], qty=int(e.equity() / SLOW.slots / e.last[s]))
              for s in e.buys],
        closed=[{**t, "opened": t["opened"] * 86400, "closed": t["closed"] * 86400}
                for t in e.trades[::-1][:50]])
