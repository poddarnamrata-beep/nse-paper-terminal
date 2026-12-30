"""Update the paper accounts once and write a static website to site/ (used by GitHub Actions)."""
import json
import shutil

import terminal
from market import DATA

SITE = terminal.HERE / "site"


def main():
    engines = terminal.saved_engines()
    candles = terminal.tick(engines)
    terminal.slow_tick(candles)
    terminal.refresh_replay()
    SITE.mkdir(exist_ok=True)
    for src, dst in (("slow.html", "index.html"), ("dashboard.html", "fast.html"),
                     ("style.css", "style.css"), ("common.js", "common.js")):
        shutil.copy(terminal.HERE / src, SITE / dst)
    for path, name in terminal.FILES.items():
        if (DATA / name).exists():
            shutil.copy(DATA / name, SITE / path[1:])
    accounts = [{k: v for k, v in a.items() if k != "curve"}
                for a in terminal.snapshot.get("accounts", [])]
    state = {**terminal.status, **({"accounts": accounts} if accounts else {})}
    (SITE / "state").write_text(json.dumps(state))
    (SITE / "slow-state").write_text(json.dumps(terminal.slow))
    print("fast:", terminal.status, "| slow:", terminal.slow.get("error") or terminal.slow["note"])
    if not candles:
        raise SystemExit("No prices received, so the website was not updated.")


if __name__ == "__main__":
    main()
