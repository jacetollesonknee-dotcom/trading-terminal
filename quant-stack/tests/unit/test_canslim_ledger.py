"""Ledger grading and IBD agreement log (synthetic bars, no network)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import ibd_log, ledger
from canslim.bars import Bars

D0 = date(2026, 1, 5)


def bars(closes: list[float], vols: list[float], highs: list[float] | None = None,
         lows: list[float] | None = None) -> Bars:
    c = np.array(closes, float)
    h = np.array(highs if highs else [x * 1.005 for x in closes], float)
    lo = np.array(lows if lows else [x * 0.995 for x in closes], float)
    dates = [D0 + timedelta(days=i) for i in range(len(c))]
    return Bars("T", dates, c, h, lo, c, np.array(vols, float))


def row(issued_idx: int, pivot: float, cls: str = "ready") -> dict:
    issued = (D0 + timedelta(days=issued_idx)).isoformat()
    return {"id": "x", "issued": issued, "ticker": "T", "class": cls,
            "pivot": pivot, "buy_zone_top": round(pivot * 1.05, 2), "stop": 0, "stop_max": 0,
            "target1": 0,
            "target2": 0, "status": "pending", "triggered": False, "trigger_date": None,
            "entry": None,
            "outcome": None, "exit_date": None, "ret_pct": None, "max_gain_pct": None,
            "reached_25": False,
            "sessions": 0}


BASE = [98.0] * 60
VOL = [1e6] * 60


def test_trigger_needs_volume_then_target() -> None:
    closes = [*BASE, 100.5, 101.0, 103, 108, 115, 123]
    vols = [*VOL, 1.2e6, 1.6e6, 1e6, 1e6, 1e6, 1e6]       # day 60 light (no trigger), day 61 1.6x
    r = row(59, 100.0)
    ledger.grade_row(r, bars(closes, vols))
    assert r["triggered"] and r["trigger_date"] == (D0 + timedelta(days=61)).isoformat()
    assert r["entry"] == 101.0
    assert r["outcome"] == "target" and r["ret_pct"] == 20.0


def test_stop_at_seven_percent_and_gap_below_eight() -> None:
    closes = [*BASE, 101.0, 99, 96]
    vols = [*VOL, 1.6e6, 1e6, 1e6]
    lows = [x * 0.995 for x in closes]
    lows[-1] = 93.5                                       # -7.4% intraday: stopped at -7%
    r = row(59, 100.0)
    ledger.grade_row(r, bars(closes, vols, lows=lows))
    assert r["outcome"] == "stopped" and r["ret_pct"] == -7.0
    gap = [*BASE, 101.0, 92.0]
    b = bars(gap, [*VOL, 1.6e6, 1e6])
    b.open[-1] = 92.0                                     # opens -8.9%: records the open
    r2 = row(59, 100.0)
    ledger.grade_row(r2, b)
    assert r2["outcome"] == "stopped" and r2["ret_pct"] < -8.0


def test_not_triggered_when_extended_on_light_volume() -> None:
    closes = [*BASE, 104.0, 106.0]
    vols = [*VOL, 1.1e6, 1.2e6]
    r = row(59, 100.0)
    ledger.grade_row(r, bars(closes, vols))
    assert r["status"] == "not_triggered" and "extended" in r["outcome"]


def test_open_position_and_stats() -> None:
    closes = [*BASE, 101.0, 104.0]
    r = row(59, 100.0)
    ledger.grade_row(r, bars(closes, [*VOL, 1.6e6, 1e6]))
    assert r["status"] == "open" and r["ret_pct"] > 0
    done = row(59, 100.0, cls="buy")
    done.update(triggered=True, status="closed", outcome="stopped", ret_pct=-7.0)
    research = row(59, 100.0, cls="ranked")
    research.update(triggered=True, status="closed", outcome="target", ret_pct=20.0)
    st = {s["scope"]: s for s in ledger.stats([r, done, research])}
    rec = st["record (buyable + ready)"]
    assert rec["issued"] == 2 and rec["triggered"] == 2
    assert rec["open"] == 1 and rec["hit_rate_pct"] == 0.0
    assert rec["avg_loss_pct"] == -7.0
    assert st["ranked, not buyable (research)"]["hit_target"] == 1   # never mixed into the record


def test_ibd_agreement_market_and_stocks() -> None:
    rows: list[dict] = []
    ibd_log.set_ibd_side(rows, "2026-12-01", "Confirmed uptrend", None,
                         {"VIK": ("watch", None), "ELF": ("actionable", "GAAP vs adjusted EPS")})
    rows[0]["engine_status"] = "Confirmed Uptrend"
    for s in rows[0]["stocks"]:
        s["engine_verdict"] = "no"
    ibd_log.set_ibd_side(rows, "2026-12-01", None, None, {})
    ag = {a["scope"]: a for a in ibd_log.agreement(rows)}
    assert ag["market status (days)"]["rate_pct"] == 100.0
    st = ag["featured stocks (buy / no buy)"]
    assert st["compared"] == 2 and st["agree"] == 1 and "GAAP vs adjusted EPS" in st["top_reasons"]
    assert ibd_log.category("Uptrend Under Pressure") == "uptrend under pressure"
    assert ibd_log.category("Market in correction") == "correction"


def test_restore_tracking_merges_without_deleting(tmp_path) -> None:
    import json  # noqa: PLC0415

    from canslim.dashboard import restore_tracking  # noqa: PLC0415

    local = [{"id": "a", "issued": "2026-12-01", "ticker": "A", "sessions": 1, "exit_date": None}]
    (tmp_path / "ledger.json").write_text(json.dumps(local))
    (tmp_path / "ibd_log.json").write_text(json.dumps([{"date": "2026-12-01", "ibd_status": None}]))
    src = tmp_path / "dash.json"
    src.write_text(json.dumps({
        "ledger_raw": [
            {"id": "a", "issued": "2026-12-01", "ticker": "A", "sessions": 3, "exit_date": None},
            {"id": "b", "issued": "2026-12-02", "ticker": "B", "sessions": 0, "exit_date": None},
        ],
        "ibd_log_raw": [{"date": "2026-12-01", "ibd_status": "Confirmed uptrend"}],
        "improvements": [{"date": "2026-12-02", "pr": "x", "item": "y"}],
    }))
    counts = restore_tracking(src, tmp_path)
    assert counts == {"ledger": 2, "ibd_log": 1, "improvements": 1}
    rows = {r["id"]: r for r in json.loads((tmp_path / "ledger.json").read_text())}
    assert rows["a"]["sessions"] == 3
    log = json.loads((tmp_path / "ibd_log.json").read_text())
    assert log[0]["ibd_status"] == "Confirmed uptrend"
