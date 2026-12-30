import unittest
from dataclasses import replace

from engine import ist_day
from swing import SLOW, SwingEngine, delivery_charges, simulate
from swing_live import add_missing_days

CFG = replace(SLOW, slippage_pct=0)
FLAT = {d: (100, 101, 99, 100, 1000) for d in range(20)}


class Swing(unittest.TestCase):
    def test_delivery_charges_by_hand(self):
        # Rs 1,00,000: STT 100, exchange 3.07, SEBI 0.1, GST 0.5706; + stamp 15 or demat 15.34
        self.assertAlmostEqual(delivery_charges(100_000, False), 118.7406)
        self.assertAlmostEqual(delivery_charges(100_000, True), 119.0806)

    def test_round_trip(self):
        bars = {**FLAT, 20: (100, 105, 100, 104, 3000), 21: (106, 107, 105, 106, 1000),
                22: (106, 106, 90, 95, 1000), 23: (94, 96, 93, 95, 1000)}
        e = simulate({"X": (bars, {22: 2.0})}, CFG, 25_000, 0)
        t = e.trades[0]
        self.assertEqual((t["opened"], t["entry"], t["closed"], t["exit"], t["qty"]), (21, 106, 23, 94, 47))
        fees = delivery_charges(47 * 106, False) + delivery_charges(47 * 94, True)
        self.assertAlmostEqual(e.cash, 25_000 - 47 * 12 - fees + 47 * 2)
        self.assertAlmostEqual(t["net"], e.cash - 25_000)

    def test_day_numbers_are_whole(self):
        # A float here once produced a price request the feed rejected.
        self.assertIsInstance(ist_day(1798594659.7), int)

    def test_missing_days_built_from_5_minute_candles(self):
        open_ = 20000 * 86400 + 9 * 3600 + 15 * 60 - 19800
        data = {"X": ({19999: (1, 1, 1, 1, 1)}, {})}
        candles = {open_: {"X": (10, 12, 9, 11, 100)}, open_ + 300: {"X": (11, 15, 10, 14, 50)}}
        add_missing_days(data, candles, open_ + 3600)  # mid-session: not finished yet
        self.assertNotIn(20000, data["X"][0])
        add_missing_days(data, candles, open_ + 86400)
        self.assertEqual(data["X"][0][20000], (10, 15, 9, 14, 150))

    def test_real_data(self):
        from daily import FILE, INDEX, cached
        if not FILE.exists():
            self.skipTest("run swing_backtest.py first")
        data = {s: v for s, v in cached().items() if s != INDEX}
        days = sorted({d for b, _ in data.values() for d in b})
        full = simulate(data, SLOW, 500_000, days[250])
        self.assertTrue(all(t["closed"] > t["opened"] for t in full.trades))
        held = sum(p["qty"] * p["entry"] + p["fee"] - p["divs"] for p in full.pos.values())
        self.assertAlmostEqual(full.cash + held, 500_000 + sum(t["net"] for t in full.trades), places=2)
        # Deleting the future must not change anything already closed.
        cut = days[len(days) // 2]
        past = {s: ({d: x for d, x in b.items() if d <= cut}, v) for s, (b, v) in data.items()
                if min(b) <= cut}
        part = simulate(past, SLOW, 500_000, days[250])
        self.assertEqual(part.trades, full.trades[:len(part.trades)])
        self.assertGreater(len(part.trades), 100)


if __name__ == "__main__":
    unittest.main()
