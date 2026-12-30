"""The slow version: buy strength, hold for days or weeks. Long only, no leverage, paper only.

Decisions use a day's closing data and fill at the next day's open.
"""
from collections import deque
from dataclasses import dataclass

TAX = 0.208  # 20% short-term capital gains tax + 4% cess, applied to the whole period


@dataclass(frozen=True)
class SwingConfig:
    entry_days: int = 20      # buy on a close above the highest high of this many days
    exit_days: int = 10       # sell on a close below the lowest low of this many days
    vol_mult: float = 2.0     # volume vs its entry_days average; 0 = ignore volume
    slots: int = 5            # equal-sized positions
    slippage_pct: float = 0.1  # per side: an assumption
    taxed: bool = False


SLOW = SwingConfig()


def delivery_charges(value, selling):
    """NSE equity delivery at Zerodha, from zerodha.com/charges, checked 2026-12-30."""
    exchange, sebi = value * 0.0000307, value * 0.000001
    fee = value * 0.001 + exchange + sebi + 0.18 * (exchange + sebi)  # STT is 0.1% each way
    return fee + (15.34 if selling else value * 0.00015)  # demat fee on sales, stamp on buys


def make_signals(data, cfg):
    """{day: {symbol: (volume ratio if it is a buy, else None; True if it is a sell)}}"""
    out = {}
    for sym, (bars, _) in data.items():
        highs, vols = deque(maxlen=cfg.entry_days), deque(maxlen=cfg.entry_days)
        lows = deque(maxlen=cfg.exit_days)
        for day in sorted(bars):
            _, h, l, c, v = bars[day]
            if len(highs) == cfg.entry_days:
                avg = sum(vols) / len(vols)
                ratio = v / avg if avg else 0
                buy = c > max(highs) and ratio > cfg.vol_mult
                sell = c < min(lows)
                if buy or sell:
                    out.setdefault(day, {})[sym] = (ratio if buy else None, sell)
            highs.append(h), lows.append(l), vols.append(v)
    return out


def fiscal_year(day):
    # Days since 1970; the Indian tax year starts on 1 April.
    import datetime
    d = datetime.date.fromordinal(719163 + day)
    return d.year - (d.month < 4)


class SwingEngine:
    def __init__(self, cfg, capital):
        self.cfg, self.start, self.cash = cfg, capital, capital
        self.pos, self.last, self.trades, self.curve = {}, {}, [], []
        self.buys, self.sells = [], set()  # orders waiting for the next open
        self.fy, self.fy_gain, self.tax_paid = None, 0.0, 0.0
        self.dividends = 0.0

    def equity(self):
        return self.cash + sum(p["qty"] * self.last[s] for s, p in self.pos.items())

    def step(self, day, bars, divs, signals):
        c, slip = self.cfg, self.cfg.slippage_pct / 100
        fy = fiscal_year(day)
        if c.taxed and self.fy is not None and fy != self.fy and self.fy_gain > 0:
            self.cash -= self.fy_gain * TAX
            self.tax_paid += self.fy_gain * TAX
            self.fy_gain = 0.0  # a loss year is left in place, so it offsets later gains
        self.fy = fy
        for s, p in self.pos.items():
            if s in divs:
                self.cash += p["qty"] * divs[s]
                p["divs"] += p["qty"] * divs[s]
                self.dividends += p["qty"] * divs[s]

        for s in list(self.sells):
            if s in bars and s in self.pos:
                p, price = self.pos.pop(s), bars[s][0] * (1 - slip)
                value = p["qty"] * price
                fee = delivery_charges(value, True)
                self.cash += value - fee
                net = value - p["qty"] * p["entry"] - fee - p["fee"]
                self.fy_gain += net
                self.trades.append(dict(
                    symbol=s, qty=p["qty"], entry=p["entry"], exit=price, opened=p["day"],
                    closed=day, net=net + p["divs"], costs=fee + p["fee"]
                    + slip * (value / (1 - slip) + p["qty"] * p["entry"] / (1 + slip))))
                self.sells.discard(s)
        size = self.equity() / c.slots
        for s in self.buys:
            if s in bars and s not in self.pos and len(self.pos) < c.slots:
                price = bars[s][0] * (1 + slip)
                qty = int(min(size, self.cash * 0.998) / price)  # leave room for charges
                if qty > 0:
                    fee = delivery_charges(qty * price, False)
                    self.cash -= qty * price + fee
                    self.pos[s] = dict(qty=qty, entry=price, day=day, fee=fee, divs=0.0)
        for s, b in bars.items():
            self.last[s] = b[3]
        self.sells |= {s for s in self.pos if signals.get(s, (None, False))[1]}
        free = c.slots - len(self.pos) + len(self.sells)
        ranked = sorted(((r, s) for s, (r, _) in signals.items() if r is not None and s not in self.pos),
                        reverse=True)
        self.buys = [s for r, s in ranked[:max(free, 0)]]
        self.curve.append((day, self.equity()))


def simulate(data, cfg, capital, first, last=10**9, signals=None):
    signals = make_signals(data, cfg) if signals is None else signals
    by_day = {}
    for s, (bars, divs) in data.items():
        for d, b in bars.items():
            if first <= d <= last:
                by_day.setdefault(d, ({}, {}))[0][s] = b
        for d, a in divs.items():
            if d in by_day:
                by_day[d][1][s] = a
    e = SwingEngine(cfg, capital)
    for d in sorted(by_day):
        e.step(d, *by_day[d], signals.get(d, {}))
    return e


def stats(curve):
    peak = dd = 0
    for _, v in curve:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    years = (curve[-1][0] - curve[0][0]) / 365.25
    return dict(final=round(curve[-1][1]), dd=round(dd * 100, 1),
                cagr=round(((curve[-1][1] / curve[0][1]) ** (1 / years) - 1) * 100, 1))
