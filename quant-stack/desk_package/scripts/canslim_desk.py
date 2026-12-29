"""CAN SLIM for the research desk: run the engine, then hand its results to the desk.

    python scripts/canslim_desk.py post              full scan after the close, then grade the paper trades (the main run)
    python scripts/canslim_desk.py morning           reuse last night's scan; rescan only if it is out of date
    python scripts/canslim_desk.py morning --full    pre-market scan with futures and gaps, then log the day's paper plans
    python scripts/canslim_desk.py tab               rebuild the tab from the last scan, no rescan
    python scripts/canslim_desk.py verdict NVDA      what CAN SLIM says about one stock, as JSON
    python scripts/canslim_desk.py gaps              IBD shows not reviewed yet
    python scripts/canslim_desk.py ibd-add --date 2026-12-29 --source site --where "IBD 50" --stock "ANET=near a buy point"
    python scripts/canslim_desk.py engine <any engine command>

After post, morning and tab it writes:
    data/command/canslim.json            the "CAN SLIM Trades" tab
    data/canslim/verdicts.json           one verdict per stock, for the desk's decision step
    data/canslim/history/<date>.json     the same verdicts, kept so the desk can grade them later
    signals/<date>-CANSLIM-momentum.md   the seat's note

Standard library only. Research and paper trading only: nothing here can place an order.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DESK = Path(__file__).resolve().parent.parent
ENGINE = DESK / "canslim_engine"
REPORTS = ENGINE / "reports" / "canslim"
TAB = DESK / "data" / "command" / "canslim.json"
SEAT = DESK / "data" / "canslim"


def engine(*args: str) -> int:
    env = os.environ | {"PYTHONPATH": str(ENGINE), "PYTHONUTF8": "1"}  # UTF-8 files and output on Windows
    return subprocess.run([sys.executable, "-m", "canslim", *args], cwd=ENGINE, env=env, check=False).returncode


def last_session(now: datetime | None = None) -> date:
    """The last weekday whose close has passed. A market holiday only costs one extra scan."""
    et = now or datetime.now(ZoneInfo("America/New_York"))
    d = et.date() if et.hour >= 17 else et.date() - timedelta(days=1)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return d


def scan_date() -> str:
    f = REPORTS / "dashboard.json"
    return str(json.loads(f.read_text(encoding="utf-8"))["summary"][0].get("asof")) if f.exists() else ""


def put(path: Path, text: str) -> None:
    """Write beside the target, then swap, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    print("wrote", path.relative_to(DESK))


def deliver(failed: str | None = None) -> int:
    code = engine("desk")
    if code:
        failed = failed or f"the desk feed step stopped with code {code}"
        if not TAB.exists():
            print("CAN SLIM FAILED:", failed)
            return 1
        d = json.loads(TAB.read_text(encoding="utf-8"))
    else:
        d = json.loads((REPORTS / "desk.json").read_text(encoding="utf-8"))
        v = (REPORTS / "desk_verdicts.json").read_text(encoding="utf-8")
        put(SEAT / "verdicts.json", v)
        put(SEAT / "history" / f"{d['date']}.json", v)
        put(DESK / "signals" / f"{d['date']}-CANSLIM-momentum.md", (REPORTS / "desk_note.md").read_text(encoding="utf-8"))
    if failed:  # keep the last good numbers, and say so at the top of the tab
        d["tabHealth"] |= {"state": "FAILED", "failed": [{"engine": "CAN SLIM scan", "status": "FAILED", "why": failed}]}
    put(TAB, json.dumps(d, ensure_ascii=False, indent=1))
    if failed:
        print("CAN SLIM FAILED:", failed)
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("cmd", choices=["post", "morning", "tab", "verdict", "gaps", "ibd-add", "engine"])
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    if a.cmd == "verdict":
        return engine("verdict", *a.rest)
    if a.cmd == "gaps":
        return engine("ibd-gaps")
    if a.cmd == "ibd-add":
        return engine("ibd-add", *a.rest)
    if a.cmd == "engine":
        return engine(*a.rest)
    full = "--full" in a.rest
    code = 0
    if a.cmd == "post":
        code = engine("run", "--session", "post")
        if not code and engine("paper-grade"):
            print("[warn] the paper trades were not graded; the scan itself is fine")
    elif a.cmd == "morning" and (full or scan_date() < last_session().isoformat()):
        print(f"last scan is {scan_date() or 'missing'}; scanning")
        code = engine("run", "--session", "pre")
        if not code and full and engine("paper-open"):
            print("[warn] the day's paper plans were not logged; the scan itself is fine")
    return deliver(f"the scan stopped with code {code}" if code else None)


if __name__ == "__main__":
    sys.exit(main())
