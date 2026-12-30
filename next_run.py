"""Print how many seconds to wait before the website's next update, or nothing if today is done."""
import time

from engine import hm, ist_day, ist_minute

EVERY = 10              # minutes between updates while NSE is open
FIRST = hm(9, 20)       # the first 5-minute candle of the day has closed
LAST = hm(15, 50)       # late enough for the slow strategy to use the day's closing prices
SETTLE = 90             # seconds for the free feed to catch up


def seconds_until_next(now):
    if (ist_day(now) + 3) % 7 >= 5 or ist_minute(now) >= LAST:  # weekend, or finished today
        return None
    minute = max(FIRST, (ist_minute(now) // EVERY + 1) * EVERY)
    midnight = ist_day(now) * 86400 - 19800
    wait = midnight + minute * 60 + SETTLE - now
    return int(wait)


if __name__ == "__main__":
    wait = seconds_until_next(time.time())
    if wait is not None:
        print(wait)
