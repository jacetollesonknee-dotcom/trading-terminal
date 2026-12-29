"""Did we miss anything IBD said? Shows not reviewed yet, and stocks IBD named that we never checked.

Three sources, all written down as short facts (ticker, source, a few words), never as copied text:

* the daily and weekly shows, from their public podcast feeds (the same shows IBD posts on YouTube);
* ``youtube``: stocks from IBD videos that are not in the podcast feeds;
* ``site``: stocks on investors.com pages the operator can open with their own login.

The last two are added by hand or by the operator's own browser session with ``ibd-add``. The next scan
then scores every added stock against the strict rules, exactly like the stocks from the shows.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

T = dict[str, Any]
FILE = "ibd_sources.json"
SOURCES = ("site", "youtube")
KEEP_DAYS, LOOK_DAYS = 60, 7


def load(out_dir: Path) -> T:
    f = out_dir / FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"names": [], "reviewed": []}


def add(out_dir: Path, day: str, source: str, where: str, names: dict[str, str]) -> T:
    """Record stocks seen at one place (``where``: a page or video title) and mark that place reviewed."""
    if source not in SOURCES:
        msg = f"source must be one of {SOURCES}"
        raise ValueError(msg)
    date.fromisoformat(day)
    d = load(out_dir)
    have = {(x["date"], x["ticker"], x["where"]): x for x in d["names"]}
    for tic, call in names.items():
        sym = tic.strip().upper().replace(".", "-")
        have[(day, sym, where)] = {"date": day, "ticker": sym, "source": source, "where": where, "call": call.strip()[:120]}
    seen = {(x["date"], x["source"], x["where"]): x for x in d["reviewed"]}
    seen[(day, source, where)] = {"date": day, "source": source, "where": where, "names": len(names)}
    old = (date.fromisoformat(day) - timedelta(days=KEEP_DAYS)).isoformat()
    d = {"names": sorted((x for x in have.values() if x["date"] >= old), key=lambda x: (x["date"], x["ticker"], x["where"])),
         "reviewed": sorted((x for x in seen.values() if x["date"] >= old), key=lambda x: (x["date"], x["source"], x["where"]))}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / FILE).write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    return d


def recent(out_dir: Path, asof: date) -> list[T]:
    """Added stocks from the last week, in the shape the scan's IBD cross-check reads."""
    lo = (asof - timedelta(days=LOOK_DAYS)).isoformat()
    out: dict[str, T] = {}
    for x in load(out_dir)["names"]:
        if x["date"] >= lo:
            out[x["ticker"]] = {"date": date.fromisoformat(x["date"]), "ticker": x["ticker"], "episode": x["where"],
                                "source": x["source"], "call": x["call"]}
    return list(out.values())


def coverage(out_dir: Path, log: list[T], *, live: bool = True, episodes: list[T] | None = None,
             weekly_through: str | None = None) -> T:
    """Shows published but not yet in the IBD log, and when the site and YouTube were last looked at.

    ``weekly_through``: the date of the last weekly show the lessons were taken from."""
    err = None
    if episodes is None and live:
        from canslim.ibd_feed import WEEKLY_URL, fetch_episodes  # noqa: PLC0415

        try:
            episodes = [{"date": e.day.isoformat(), "title": e.title, "show": "daily"} for e in fetch_episodes(10)]
            episodes += [{"date": e.day.isoformat(), "title": e.title, "show": "weekly"} for e in fetch_episodes(2, url=WEEKLY_URL)]
        except Exception as e:
            err = f"show feed not reachable: {type(e).__name__}"
    d = load(out_dir)
    done = {r["date"] for r in log if r.get("ibd_status")}
    weekly = {x["where"] for x in d["reviewed"]}
    first = min(done, default="9999")
    missing = [e for e in episodes or [] if e["date"] >= first and
               (e["date"] not in done if e["show"] == "daily" else e["title"] not in weekly and e["date"] > (weekly_through or ""))]
    last = {s: max((x["date"] for x in d["reviewed"] if x["source"] == s), default=None) for s in SOURCES}
    return {"checked": episodes is not None, "error": err, "shows": len(episodes or []), "not_reviewed": missing,
            "site_last": last["site"], "youtube_last": last["youtube"], "names_added": len(d["names"])}
