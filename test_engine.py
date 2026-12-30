"""python3 -m unittest"""
import pickle
import unittest
from dataclasses import replace

from engine import GUARDED, VIRAL, Engine, charges, ist_day, ist_minute
from market import DATA

OPEN = 20000 * 86400 + 9 * 3600 + 15 * 60 - 19800  # 09:15 IST
CFG = replace(VIRAL, slippage_pct=0)


def feed(e, bars, sym="X", start=OPEN):
    for i, b in enumerate(bars):
        e.step(start + i * 300, {sym: b})


FLAT = [(100, 101, 99, 100, 1000)] * 24  # average range 2, so the stop sits 4 away


class Strategy(unittest.TestCase):
    def test_charges_by_hand(self):
        # Rs 1,00,000 each way: brokerage 40, exchange 6.14, SEBI 0.2, STT 25, stamp 3, GST 8.3412
        self.assertAlmostEqual(charges(100_000, 100_000), 82.6812, places=4)

    def test_long_fills_next_open_and_stops(self):
        e = Engine(CFG, 25_000)
        feed(e, FLAT + [(100, 103, 100, 102, 3000)])
        self.assertFalse(e.pos)  # signalled, not filled on the same candle
        feed(e, [(103, 104, 102, 103, 1000)], start=OPEN + 25 * 300)
        p = e.pos["X"]
        self.assertEqual((p["side"], p["entry"], p["qty"]), (1, 103, 1213))
        feed(e, [(103, 103, 90, 95, 1000)], start=OPEN + 26 * 300)
        t = e.trades[0]
        self.assertAlmostEqual(t["exit"], 103 - 4)
        self.assertAlmostEqual(e.cash, 25_000 - 4 * 1213 - charges(103 * 1213, 99 * 1213))

    def test_short_profits_when_price_falls(self):
        e = Engine(CFG, 25_000)
        feed(e, FLAT + [(100, 100, 97, 98, 3000), (98, 98, 97, 97, 1000), (90, 95, 90, 95, 1000)])
        feed(e, [(100, 100, 100, 100, 1)], start=OPEN + 27 * 300)
        self.assertEqual(e.trades[0]["side"], "SHORT")
        self.assertAlmostEqual(e.trades[0]["exit"], 100)  # gapped past the 99 stop

    def test_low_volume_is_filtered(self):
        e = Engine(CFG, 25_000)
        feed(e, FLAT + [(100, 103, 100, 102, 1500)])
        self.assertEqual((e.breakouts, e.confirmed), (1, 0))


class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = DATA / "candles_5m.pkl"
        if not f.exists():
            raise unittest.SkipTest("run backtest.py first")
        cls.candles = pickle.loads(f.read_bytes())

    def test_invariants(self):
        for cfg in (VIRAL, GUARDED):
            e = Engine(cfg, 25_000)
            for ts, bars in self.candles.items():
                e.step(ts, bars)
                self.assertLessEqual(len(e.pos), cfg.max_positions)
            self.assertAlmostEqual(e.cash, 25_000 + sum(t["net"] for t in e.trades), places=4)
            for t in e.trades:
                self.assertEqual(ist_day(t["opened"]), ist_day(t["closed"]))  # never overnight
                self.assertAlmostEqual(t["raw"] - t["costs"], t["net"], places=6)

    def test_no_lookahead(self):
        """Hiding the future must not change any trade already closed."""
        times = list(self.candles)
        cut = times[len(times) // 2]
        full, part = Engine(VIRAL, 25_000), Engine(VIRAL, 25_000)
        for ts, bars in self.candles.items():
            full.step(ts, bars)
            if ts <= cut:
                part.step(ts, bars)
        self.assertEqual(part.trades, full.trades[:len(part.trades)])


if __name__ == "__main__":
    unittest.main()
