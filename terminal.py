"""Paper-trading terminal:  python3 terminal.py            live NSE candles, pretend money
                            python3 terminal.py --replay   replay the last 5 days quickly
Then open http://127.0.0.1:8791 (slow strategy) or /fast (the 5-minute one). It never connects to a broker."""
import json
import os
import pickle
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from backtest import CAPITAL
from engine import GUARDED, VIRAL, Engine, ist_day
from market import DATA, load
from replay import refresh as refresh_replay
from swing_live import account

PORT = int(os.environ.get("PORT", 8791))
STATE = DATA / "paper_state.pkl"
HERE = Path(__file__).parent
PAGES = {"/": ("slow.html", "text/html"), "/fast": ("dashboard.html", "text/html"),
         "/style.css": ("style.css", "text/css"), "/common.js": ("common.js", "text/javascript")}
FILES = {"/backtest": "backtest.json", "/slow-backtest": "swing_backtest.json",
         "/recording": "replay.json"}
REPLAY = "--replay" in sys.argv
snapshot, status = {}, {"note": "Loading candles…", "error": None}
slow = {"note": "Loading daily prices…"}


def publish(engines):
    accounts = []
    for e in engines:
        accounts.append(dict(
            name=e.cfg.name, **e.summary(), curve=e.curve[-2000:], last_ts=e.last_ts,
            day_pnl=round(e.equity() - e.day_equity, 2), signals=list(e.signals)[::-1][:15],
            positions=[dict(symbol=s, side="LONG" if p["side"] > 0 else "SHORT", qty=p["qty"],
                            entry=p["entry"], stop=p["stop"], last=e.last[s],
                            pnl=p["side"] * p["qty"] * (e.last[s] - p["entry"]))
                       for s, p in e.pos.items()],
            recent=e.trades[::-1][:30]))
    snapshot["accounts"] = accounts


def replay(engines):
    candles, _ = load(5, "10d")
    days = sorted({ist_day(t) for t in candles})
    for ts, bars in candles.items():
        trading = ist_day(ts) in days[-5:]
        for e in engines:
            e.step(ts, bars, trade=trading)
        if trading:
            status["note"] = "Replaying the last 5 trading days"
            publish(engines)
            time.sleep(0.05)
    status["note"] = "Replay finished (last 5 trading days)"


def tick(engines):
    """Fetch new candles once, trade them, save. A new account's first tick only warms up."""
    try:
        fresh = not engines[0].last_ts
        candles, failed = load(5, "5d")
        if not candles:
            raise RuntimeError("no candles received")
        for ts, bars in candles.items():
            for e in engines:
                if ts > e.last_ts:
                    e.step(ts, bars, trade=not fresh)
        tmp = STATE.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps(engines))
        tmp.replace(STATE)
        age = time.time() - max(candles) - 300
        status["note"] = ("Live: following NSE 5-minute candles" if age < 1200
                          else "Waiting for the next NSE session (09:15 to 15:30 IST)")
        status["error"] = f"No data for: {', '.join(failed)}" if failed else None
        status["updated"] = time.time()
    except Exception as ex:
        candles = {}
        status["error"] = f"Data feed problem, retrying: {ex}"
    if engines[0].last_ts:
        publish(engines)
    return candles


def live(engines):
    while True:
        tick(engines)
        # 90 seconds after each candle closes, so the free feed has caught up.
        time.sleep(300 - (time.time() - 90) % 300)


def slow_tick(candles):
    try:
        fresh = account(candles)
        note = "Buys and sells happen at the next market open"
        if fresh["failed"]:
            note += f". No data for {fresh['failed']} stocks right now"
        slow.update(fresh, note=note, error=None, updated=time.time())
    except Exception as ex:
        slow["error"] = f"Data feed problem, retrying: {ex}"


def live_slow():
    """Refresh once an hour; a new daily candle appears after the close."""
    while True:
        slow_tick(load(5, "5d")[0])
        refresh_replay()
        time.sleep(3600 if not slow.get("error") else 300)


def saved_engines():
    if not REPLAY and STATE.exists():
        return pickle.loads(STATE.read_bytes())
    return [Engine(VIRAL, CAPITAL), Engine(GUARDED, CAPITAL)]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in PAGES:
            name, kind = PAGES[self.path]
            body, kind = (HERE / name).read_bytes(), kind + "; charset=utf-8"
        elif self.path == "/state":
            body, kind = json.dumps({**snapshot, **status}).encode(), "application/json"
        elif self.path == "/slow-state":
            body, kind = json.dumps(slow).encode(), "application/json"
        elif self.path in FILES and (DATA / FILES[self.path]).exists():
            body, kind = (DATA / FILES[self.path]).read_bytes(), "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_HEAD = do_GET

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}/fast"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        if "--open" in sys.argv:  # double-clicked twice: show the copy already running
            webbrowser.open(url)
        sys.exit(f"Port {PORT} is already in use. The app may already be running: {url}")
    engines = saved_engines()
    threading.Thread(target=replay if REPLAY else live, args=(engines,), daemon=True).start()
    if not REPLAY:
        threading.Thread(target=live_slow, daemon=True).start()
    print(f"Paper terminal: http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    if "--open" in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
