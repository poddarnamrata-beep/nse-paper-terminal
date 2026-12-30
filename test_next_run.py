import calendar
import unittest

from next_run import seconds_until_next


def ist(day, h, m, s=0):  # December 2026; the 30th is a Wednesday
    return calendar.timegm((2026, 12, day, h, m, s, 0, 0, 0)) - 19800


class NextRun(unittest.TestCase):
    def due(self, now):
        return now + seconds_until_next(now)

    def test_during_market(self):
        self.assertEqual(self.due(ist(30, 11, 3)), ist(30, 11, 11, 30))
        self.assertEqual(self.due(ist(30, 11, 12, 20)), ist(30, 11, 21, 30))

    def test_early_start_waits_for_the_open(self):
        self.assertEqual(self.due(ist(30, 5, 37)), ist(30, 9, 21, 30))

    def test_last_run_is_after_the_close_then_stops(self):
        self.assertEqual(self.due(ist(30, 15, 42)), ist(30, 15, 51, 30))
        self.assertIsNone(seconds_until_next(ist(30, 15, 52)))

    def test_weekend(self):
        self.assertIsNone(seconds_until_next(ist(26, 11, 0)))
        self.assertIsNone(seconds_until_next(ist(27, 11, 0)))
        self.assertIsNotNone(seconds_until_next(ist(28, 11, 0)))

    def test_always_moves_forward(self):
        for t in range(ist(30, 5, 30), ist(30, 15, 50), 37):
            self.assertGreaterEqual(seconds_until_next(t), 90)
            self.assertLess(seconds_until_next(t), 5 * 3600)


if __name__ == "__main__":
    unittest.main()
