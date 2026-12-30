import pickle
import unittest

from engine import VIRAL, Engine, ist_day
from market import DATA
from replay import record


class Replay(unittest.TestCase):
    def test_matches_the_engine(self):
        f = DATA / "candles_5m.pkl"
        if not f.exists():
            self.skipTest("run backtest.py first")
        candles = pickle.loads(f.read_bytes())
        days = sorted({ist_day(t) for t in candles})[-8:]
        candles = {t: b for t, b in candles.items() if ist_day(t) >= days[0]}
        r, e = record(candles, set(days[3:])), Engine(VIRAL, 25_000)
        for ts, bars in candles.items():
            e.step(ts, bars, trade=ist_day(ts) in days[3:])
        last = r["frames"][-1]
        self.assertEqual(last["accounts"][0]["equity"], round(e.equity(), 2))
        self.assertEqual(last["accounts"][0]["trades"], len(r["trades"][0]))
        self.assertEqual(last["signals"], e.confirmed)
        self.assertEqual(last["accounts"][0]["dd"], e.summary()["max_drawdown_pct"])


if __name__ == "__main__":
    unittest.main()
