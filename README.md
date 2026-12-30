# NSE paper terminal

Two breakout strategies on Nifty 100 stocks, run with pretend money. It cannot place real orders.

- **Slow** (http://127.0.0.1:8791): holds for days or weeks, delivery charges.
- **Fast** (http://127.0.0.1:8791/fast): 5-minute candles, closed the same day.

    python3 terminal.py             # live paper trading, then open http://127.0.0.1:8791
    python3 terminal.py --replay    # watch the last 5 trading days quickly
    python3 backtest.py --refresh   # download fresh history and re-test
    python3 swing_backtest.py --refresh   # the same for the slow strategy (about 2 minutes)
    python3 -m unittest             # check the engine

Python 3 only; nothing to install. Keep the terminal running, with the Mac awake, during
market hours (09:15 to 15:30 IST). Delete `data/paper_state.pkl` (fast) or
`data/swing_start.json` (slow) to restart from Rs 25,000.

## Start without typing commands
1. Install Python 3.9 or newer, once, from https://www.python.org/downloads/ (on Windows, tick
   "Add Python to PATH").
2. Unzip the whole folder, then double-click **Start on Mac.command** or **Start on Windows.bat**.
   The browser opens by itself. A small window also opens: keep it open, and close it to stop.

The first time, a Mac may block the file. Open System Settings > Privacy & Security, scroll down
and click "Open Anyway". Windows may show "Windows protected your PC": click More info > Run anyway.
Only do this if you got the folder from someone you trust.

It needs internet access, but no broker login, password or API key. Each computer keeps its
own paper accounts, starting from Rs 25,000.

## Website (optional)
`publish.py` updates the paper accounts once and writes a static site to `site/`. On GitHub,
`.github/workflows/update.yml` runs it every 10 minutes in market hours (each run starts the next;
`next_run.py` sets the times) and publishes it with
GitHub Pages (Settings > Pages > Source: GitHub Actions). Missed
candles are caught up on the next run. The accounts are kept on the `state` branch: delete that
branch to restart from Rs 25,000. The website's accounts are separate from any computer's.

## Slow rules
- Buy at the next open after a close above the 20-day high, on over 2x the 20-day average volume.
- Sell at the next open after a close below the 10-day low.
- Five equal positions, no borrowing. If too many qualify, the highest volume ratio wins.
- Charges: Zerodha delivery rates (30 Dec 2026) plus 0.1% slippage per side, an assumption.
- The Mac only needs to be on some time after the close. The account is rebuilt from fresh
  prices each time, so small feed corrections can slightly change past figures.
- `daily.py` lists the demergers and bonus issues corrected by hand. A future one the feed
  misses would show up as a false crash, so check any sudden 20%+ fall.

## Fast rules
- **Watch replay** on the page plays the last five finished trading days in about a minute, each
  account starting from Rs 25,000. It is rebuilt once a day (`replay.py`).
- Buy when a 5-minute candle closes above the previous 2 hours' high; short below the low.
- Volume must be over 2x the 2-hour average. If several qualify, the highest ratio wins.
- Enter at the next candle's open. The window restarts each day, so signals start at 11:20.
- Exit on a trailing stop (2x the average candle range) or at 15:15. The post gave no exit
  rule, so this one is ours.
- Charges are Zerodha's published intraday rates (30 Dec 2026) plus 0.03% slippage per side,
  which is an assumption.

Settings are at the top of `engine.py`.

## Limits
- Prices are Yahoo Finance's free, unofficial feed: it can lag or miss candles.
- History covers today's Nifty 100 members only, which flatters past results,
  a lot over 16 years.
- Income tax is not included, except in the slow backtest's after-tax figure.
