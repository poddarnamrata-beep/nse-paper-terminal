"""Strategy, Indian cost model and paper broker. No real orders are ever placed.

The backtester and the live paper terminal both drive this same Engine, one
closed candle at a time, so a backtest exercises exactly the code that runs live.
"""
from collections import deque
from dataclasses import asdict, dataclass

IST = 19800  # seconds ahead of UTC


def ist_day(ts):
    return int(ts + IST) // 86400  # int(): time.time() is a float


def ist_minute(ts):
    return int(ts + IST) % 86400 // 60


def hm(h, m):
    return h * 60 + m


@dataclass
class Config:
    name: str
    bar_min: int = 5
    lookback: int = 24          # candles in the 2-hour window (24 x 5 min)
    vol_mult: float = 2.0       # volume must exceed this x the window average
    atr_bars: int = 14
    stop_atr: float = 2.0       # trailing stop distance, in average candle ranges
    leverage: float = 5.0       # total exposure / equity
    max_positions: int = 1
    risk_pct: float = 0.0       # 0 = all-in; otherwise % of equity lost at the stop
    daily_loss_pct: float = 0.0  # 0 = off; otherwise stop entering after this loss
    slippage_pct: float = 0.03  # per side: an assumption, not a measured value
    last_entry: int = hm(14, 30)
    square_off: int = hm(15, 15)  # out before brokers force-close intraday trades


# As described in the post, with leverage at the usual NSE intraday maximum.
VIRAL = Config("viral")
# Same signal, no borrowed money, small risk per trade, daily stop.
GUARDED = Config("guarded", leverage=1.0, max_positions=3, risk_pct=0.5, daily_loss_pct=2.0)


def charges(buy_value, sell_value):
    """NSE equity intraday, from zerodha.com/charges, checked 2026-12-30."""
    brokerage = min(20, buy_value * 0.0003) + min(20, sell_value * 0.0003)
    turnover = buy_value + sell_value
    exchange = turnover * 0.0000307
    sebi = turnover * 0.000001
    stt = sell_value * 0.00025
    stamp = buy_value * 0.00003
    gst = 0.18 * (brokerage + exchange + sebi)
    return brokerage + exchange + sebi + stt + stamp + gst


class Engine:
    def __init__(self, cfg, capital):
        self.cfg, self.start, self.cash = cfg, capital, capital
        self.pos, self.pending, self.trades, self.curve = {}, {}, [], []
        self.hist, self.ranges, self.last = {}, {}, {}
        self.day, self.day_equity, self.last_ts = None, capital, 0
        self.breakouts = self.confirmed = 0
        self.signals = deque(maxlen=60)

    def equity(self):
        return self.cash + sum(
            p["side"] * p["qty"] * (self.last[s] - p["entry"]) for s, p in self.pos.items())

    def _close(self, sym, price, ts, reason):
        p = self.pos.pop(sym)
        price *= 1 - p["side"] * self.cfg.slippage_pct / 100
        a, b = p["qty"] * p["entry"], p["qty"] * price
        fee = charges(a, b) if p["side"] > 0 else charges(b, a)
        gross = p["side"] * (b - a)
        self.cash += gross - fee
        # Same trade with no charges and no slippage: is there any edge at all?
        slip = (a + b) * self.cfg.slippage_pct / 100
        self.trades.append(dict(
            symbol=sym, side="LONG" if p["side"] > 0 else "SHORT", qty=p["qty"],
            entry=p["entry"], exit=price, opened=p["ts"], closed=ts, reason=reason,
            raw=gross + slip, costs=fee + slip, net=gross - fee))

    def _open(self, sym, side, price, dist, ts):
        c = self.cfg
        eq = self.equity()
        halted = c.daily_loss_pct and eq < self.day_equity * (1 - c.daily_loss_pct / 100)
        if halted or eq <= 0 or len(self.pos) >= c.max_positions or sym in self.pos or dist <= 0:
            return
        fill = price * (1 + side * c.slippage_pct / 100)
        qty = eq * c.leverage / c.max_positions / fill
        if c.risk_pct:
            qty = min(qty, eq * c.risk_pct / 100 / dist)
        if int(qty) < 1:
            return
        self.pos[sym] = dict(side=side, qty=int(qty), entry=fill, stop=price - side * dist,
                             dist=dist, ts=ts)

    def step(self, ts, bars, trade=True):
        """bars: {symbol: (open, high, low, close, volume)} for the candle starting at ts.
        trade=False only warms up the indicators."""
        c = self.cfg
        if ist_day(ts) != self.day:
            # A missing last candle must never turn into an overnight position.
            for s in list(self.pos):
                self._close(s, self.last[s], self.last_ts, "day end")
            self.pending.clear()
            self.hist.clear()
            self.day, self.day_equity = ist_day(ts), self.cash
        end = ist_minute(ts) + c.bar_min

        # 1. Orders decided on the previous candle fill at this candle's open.
        for sym, (side, dist) in list(self.pending.items()):
            if sym in bars:
                self.last[sym] = bars[sym][0]
                self._open(sym, side, bars[sym][0], dist, ts)
        self.pending.clear()

        # 2. Stops. If price gapped through the stop, fill at the worse open.
        for sym in list(self.pos):
            if sym not in bars:
                continue
            o, h, l, cl, _ = bars[sym]
            p = self.pos[sym]
            self.last[sym] = cl
            if p["side"] > 0 and l <= p["stop"]:
                self._close(sym, min(o, p["stop"]), ts, "stop")
            elif p["side"] < 0 and h >= p["stop"]:
                self._close(sym, max(o, p["stop"]), ts, "stop")
            elif end >= c.square_off:
                self._close(sym, cl, ts, "square-off")
            else:
                trail = cl - p["side"] * p["dist"]
                p["stop"] = max(p["stop"], trail) if p["side"] > 0 else min(p["stop"], trail)

        # 3. New signals, using only earlier candles from the same day.
        found = []
        for sym, (o, h, l, cl, v) in bars.items():
            self.last[sym] = cl
            win = self.hist.setdefault(sym, deque(maxlen=c.lookback))
            rng = self.ranges.setdefault(sym, deque(maxlen=c.atr_bars))
            if trade and len(win) == c.lookback and len(rng) == c.atr_bars and end <= c.last_entry:
                side = 1 if cl > max(b[0] for b in win) else -1 if cl < min(b[1] for b in win) else 0
                if side:
                    self.breakouts += 1
                    avg = sum(b[2] for b in win) / len(win)
                    if avg > 0 and v > c.vol_mult * avg:
                        self.confirmed += 1
                        found.append((v / avg, sym, side, c.stop_atr * sum(rng) / len(rng)))
                        self.signals.append(dict(ts=ts, symbol=sym, price=cl, vol=v / avg,
                                                 side="LONG" if side > 0 else "SHORT"))
            win.append((h, l, v))
            rng.append(h - l)
        free = c.max_positions - len(self.pos)
        for _, sym, side, dist in sorted(found, reverse=True):
            if free <= 0:
                break
            if sym not in self.pos:
                self.pending[sym] = (side, dist)
                free -= 1
        self.last_ts = ts
        if trade:
            self.curve.append((ts, round(self.equity(), 2)))

    def summary(self):
        t = self.trades
        peak, dd = self.start, 0
        for _, e in self.curve:
            peak = max(peak, e)
            dd = max(dd, 1 - e / peak)
        wins = [x["net"] for x in t if x["net"] > 0]
        losses = -sum(x["net"] for x in t if x["net"] <= 0)
        return dict(
            config=asdict(self.cfg), start=self.start, equity=round(self.equity(), 2),
            return_pct=round((self.equity() / self.start - 1) * 100, 2), trades=len(t),
            win_rate=round(100 * len(wins) / len(t), 1) if t else None,
            profit_factor=round(sum(wins) / losses, 2) if losses else None,
            max_drawdown_pct=round(dd * 100, 1), raw_pnl=round(sum(x["raw"] for x in t), 2),
            costs=round(sum(x["costs"] for x in t), 2), breakouts=self.breakouts,
            confirmed=self.confirmed, days=len({ist_day(ts) for ts, _ in self.curve}))
