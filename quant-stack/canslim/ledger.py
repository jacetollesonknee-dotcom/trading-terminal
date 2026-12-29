"""Graded ledger: every idea the engine issues, marked session by session.

Issued (post-market run only): every **buyable** idea (class ``buy``) and every
**ready-list** trigger (class ``ready``). Ranked setups that fail a rule are
logged as class ``ranked`` for research only; they are graded the same way but
never count in the engine's record.

Grading uses only completed daily bars and O'Neil's rules, unchanged:

* **Triggered**: a close at or above the pivot, within the 5% buy zone, on volume
  >= 1.4x the 50-day average. A ``buy`` issued while already in the buy zone on a
  volume breakout is triggered at the issue-day close.
* **Not triggered**: closed above the buy zone without a valid trigger, closed
  more than 8% below the pivot (base failed), or 20 sessions passed.
* After a trigger: **stopped** when the low reaches -7% (a gap below -8% records
  the open), **target** when the high reaches +20% (``+25%`` noted when reached),
  **time** exit after 60 sessions, otherwise **open**. Stop is checked first on a
  day that touches both (conservative).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.indicators import vol_mean

TRIGGER_VOL = 1.4
ZONE = 0.05
STOP = 0.07
STOP_MAX = 0.08
TARGET = 0.20
TARGET2 = 0.25
EXPIRE_SESSIONS = 20
HOLD_SESSIONS = 60
BASE_FAIL = 0.08


def load(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text()) if path.exists() else []


def save(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(rows, indent=1, default=str))


def _active(r: dict[str, Any]) -> bool:
    return r["status"] in ("pending", "open")


def issue(rows: list[dict[str, Any]], asof: date, regime: str, ideas: list[tuple[str, Any]]) -> int:
    """Add one row per new idea. ``ideas`` = [(class, Scored)]. Returns rows added."""
    added = 0
    for cls, x in ideas:
        t, z, b = x.tech, x.sizing, (x.tech.base if x.tech else None)
        if t is None or b is None:
            continue
        if any(r["ticker"] == x.symbol and _active(r) and abs(r["pivot"] - b.pivot) < 0.011 for r in rows):
            continue  # same setup already being tracked
        in_zone = t.status in ("BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE")
        entry_basis = t.close if (cls == "buy" and in_zone) else b.pivot
        rows.append({
            "id": f"{asof.isoformat()}-{x.symbol}-{cls}", "issued": asof.isoformat(), "ticker": x.symbol,
            "class": cls, "status_at_issue": t.status, "pivot": b.pivot, "buy_zone_top": round(b.pivot * (1 + ZONE), 2),
            "stop": round(entry_basis * (1 - STOP), 2), "stop_max": round(entry_basis * (1 - STOP_MAX), 2),
            "target1": round(entry_basis * (1 + TARGET), 2), "target2": round(entry_basis * (1 + TARGET2), 2),
            "size_tier": z.tier if z else "none", "size_pct": z.size_pct if z else 0.0, "score": x.score,
            "market_status": regime, "reason_at_issue": x.reason,
            "status": "open" if (cls == "buy" and in_zone) else "pending",
            "triggered": bool(cls == "buy" and in_zone),
            "trigger_date": asof.isoformat() if (cls == "buy" and in_zone) else None,
            "entry": round(float(t.close), 2) if (cls == "buy" and in_zone) else None,
            "outcome": None, "exit_date": None, "ret_pct": None, "max_gain_pct": None,
            "reached_25": False, "sessions": 0, "note": "",
        })
        added += 1
    return added


def grade_row(r: dict[str, Any], b: Bars) -> None:
    """Mark one row from its issue date through the last completed bar in ``b``."""
    if r["status"] in ("closed", "not_triggered"):
        return
    pos = {d.isoformat(): i for i, d in enumerate(b.dates)}
    i0 = pos.get(r["issued"])
    if i0 is None:
        # issue date missing from this series (holiday/data gap): start at the next bar after it
        later = [i for i, d in enumerate(b.dates) if d.isoformat() > r["issued"]]
        if not later:
            return
        i0 = later[0] - 1
    c, h, lo, o, v = b.close, b.high, b.low, b.open, b.volume
    piv, top = r["pivot"], r["buy_zone_top"]
    j = i0 + 1
    if r["status"] == "pending":
        unknown = ""  # a close in the buy zone that may have been the trigger: its volume was never published
        while j < len(c):
            age = j - i0
            avg = vol_mean(v[max(0, j - 50): j]) if j > 0 else 0.0
            if piv <= c[j] <= top and not np.isfinite(v[j]):
                unknown = f" (in the buy zone on {b.dates[j]}, volume unknown)"
            if piv <= c[j] <= top and avg > 0 and v[j] >= TRIGGER_VOL * avg:
                r.update(status="open", triggered=True, trigger_date=b.dates[j].isoformat(), entry=round(float(c[j]), 2))
                r["stop"], r["stop_max"] = round(c[j] * (1 - STOP), 2), round(c[j] * (1 - STOP_MAX), 2)
                r["target1"], r["target2"] = round(c[j] * (1 + TARGET), 2), round(c[j] * (1 + TARGET2), 2)
                j += 1
                break
            if c[j] > top:
                r.update(status="not_triggered", outcome="extended past buy zone without a 1.4x-volume trigger" + unknown,
                         exit_date=b.dates[j].isoformat())
                return
            if c[j] < piv * (1 - BASE_FAIL):
                r.update(status="not_triggered", outcome="base failed (closed >8% below pivot)" + unknown,
                         exit_date=b.dates[j].isoformat())
                return
            if age >= EXPIRE_SESSIONS:
                r.update(status="not_triggered", outcome="expired after 20 sessions" + unknown, exit_date=b.dates[j].isoformat())
                return
            j += 1
        else:
            r["sessions"] = len(c) - 1 - i0
            return
    # triggered: walk forward from the session after entry
    e = r["entry"]
    ti = pos.get(r["trigger_date"], i0)
    mx = 0.0
    for k in range(ti + 1, len(c)):
        if lo[k] <= e * (1 - STOP):
            ret = (o[k] / e - 1) if o[k] < e * (1 - STOP_MAX) else -STOP
            r.update(status="closed", outcome="stopped", exit_date=b.dates[k].isoformat(),
                     ret_pct=round(100 * ret, 2), max_gain_pct=round(100 * mx, 2), sessions=k - ti)
            return
        mx = max(mx, h[k] / e - 1)
        if h[k] >= e * (1 + TARGET):
            r.update(status="closed", outcome="target", exit_date=b.dates[k].isoformat(),
                     ret_pct=round(100 * TARGET, 2), max_gain_pct=round(100 * mx, 2),
                     reached_25=bool(h[k] >= e * (1 + TARGET2)), sessions=k - ti)
            return
        if k - ti >= HOLD_SESSIONS:
            r.update(status="closed", outcome="time (60 sessions)", exit_date=b.dates[k].isoformat(),
                     ret_pct=round(100 * (c[k] / e - 1), 2), max_gain_pct=round(100 * mx, 2), sessions=k - ti)
            return
    last = len(c) - 1
    r.update(status="open", outcome="open", ret_pct=round(100 * (c[last] / e - 1), 2) if last > ti else 0.0,
             max_gain_pct=round(100 * mx, 2), sessions=last - ti)


def grade(rows: list[dict[str, Any]], bars: dict[str, Bars]) -> None:
    for r in rows:
        b = bars.get(r["ticker"])
        if b is not None:
            grade_row(r, b)


def stats(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for label, keep in (("record (buyable + ready)", ("buy", "ready")), ("buyable", ("buy",)),
                        ("ready list", ("ready",)), ("ranked, not buyable (research)", ("ranked",))):
        rs = [r for r in rows if r["class"] in keep]
        trig = [r for r in rs if r["triggered"]]
        closed = [r for r in trig if r["status"] == "closed"]
        wins = [r for r in closed if (r["ret_pct"] or 0) > 0]
        losses = [r for r in closed if (r["ret_pct"] or 0) <= 0]
        decided = [r for r in closed if r["outcome"] in ("target", "stopped")]
        out.append({
            "scope": label, "issued": len(rs), "pending": sum(r["status"] == "pending" for r in rs),
            "triggered": len(trig), "trigger_rate_pct": round(100 * len(trig) / len(rs), 1) if rs else None,
            "not_triggered": sum(r["status"] == "not_triggered" for r in rs),
            "open": sum(r["status"] == "open" for r in trig), "closed": len(closed),
            "hit_target": sum(r["outcome"] == "target" for r in closed),
            "stopped": sum(r["outcome"] == "stopped" for r in closed),
            "hit_rate_pct": round(100 * sum(r["outcome"] == "target" for r in decided) / len(decided), 1) if decided else None,
            "avg_gain_pct": round(float(np.mean([r["ret_pct"] for r in wins])), 2) if wins else None,
            "avg_loss_pct": round(float(np.mean([r["ret_pct"] for r in losses])), 2) if losses else None,
        })
    return out
