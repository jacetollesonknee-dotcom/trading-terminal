# ruff: noqa: E501
"""History that scheduled runs carry between each other, and the market test version."""

from __future__ import annotations

import json
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import numpy as np

from canslim import dashboard, market, paper, run
from canslim.bars import Bars
from canslim.ibd_feed import Episode


def _day(d: str, correct: bool | None) -> dict:
    return {"date": d, "ideas": [], "plans": [], "logged_before_open": True, "logged_at": d,
            "predictions": [
        {"id": "regime", "kind": "market", "text": "t", "predicted": "x", "actual": None, "correct": correct}]}


def _log(days: list[dict], cash: float = 100_000.0, positions: list[dict] | None = None) -> dict:
    return {"account": {"start": 100_000.0, "cash": cash, "realized": 0.0}, "days": days, "positions": positions or []}


def test_paper_log_survives_the_dashboard_round_trip(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    paper.save(a / "paper_log.json", _log([_day("2026-12-17", True), _day("2026-12-18", None)]))
    up = tmp_path / "dashboard.json"
    up.write_text(json.dumps(dashboard.paper_and_shadow(a)))
    paper.save(b / "paper_log.json", _log([_day("2026-12-18", True)]))   # this copy graded 12/18
    assert dashboard.restore_tracking(up, b)["paper_days"] == 2
    got = paper.load(b / "paper_log.json")["days"]
    assert [d["date"] for d in got] == ["2026-12-17", "2026-12-18"]
    assert all(d["predictions"][0]["correct"] for d in got)   # neither graded day is lost


def test_restored_trades_keep_their_cash_and_none_are_dropped() -> None:
    pos = {"ticker": "AAA", "opened": "2026-12-17", "status": "open", "entry": 10.0, "shares": 100}
    out = dashboard.merge_paper(_log([]), _log([_day("2026-12-17", True)], 99_000.0, [pos]))
    assert out["account"]["cash"] == 99_000.0 and out["positions"] == [pos]
    other = {**pos, "ticker": "BBB", "status": "closed"}
    out = dashboard.merge_paper(_log([], 98_000.0, [other]), _log([], 99_000.0, [pos]))
    assert out["positions"] == [other] and out["unreconciled_positions"] == [pos]


def test_ibd_log_gets_the_scored_cross_check_not_the_raw_feed() -> None:
    src = Path(run.__file__).read_text()
    assert "record_engine_side(ibd_rows, asof.isoformat(), regime.value, ibd_check, long_ok)" in src


def _ftd_then_break() -> Bars:
    c = list(np.linspace(100, 150, 230)) + list(np.linspace(149, 125, 25))      # uptrend, then a correction
    c += [126, 126.5, 127, 130, 131, 132, 126.5, 127.5]                          # rally, FTD (+2.4%), break, reclaim
    n = len(c)
    c_ = np.array(c, dtype=float)
    v = np.full(n, 1e9)
    v[n - 5] = 2e9                                                              # the FTD's higher volume
    v[n - 2] = 9e8
    d = [date(2025, 1, 1) + timedelta(days=i) for i in range(n)]
    return Bars("X", d, c_, c_ + 0.2, c_ - 0.2, c_, v)


def test_line_in_sand_break_is_pressure_live_and_correction_in_the_test_version(monkeypatch) -> None:
    b = _ftd_then_break()
    assert market.FTD_LINE_ENDS_RALLY is False                                  # live rule unchanged
    assert market.analyze_index(b.upto(len(b) - 1), "X").state == market.Regime.UNDER_PRESSURE
    assert market.analyze_index(b, "X").state in market.LONG_OK                 # one close back above re-opens buying
    monkeypatch.setattr(market, "FTD_LINE_ENDS_RALLY", True)
    assert market.analyze_index(b.upto(len(b) - 1), "X").state not in market.LONG_OK
    assert market.analyze_index(b, "X").state not in market.LONG_OK             # needs a new follow-through day
    c, v = np.append(b.close, 130.0), np.append(b.volume, 3e9)                  # +2% on higher volume, day 4+ of the SAME rally
    b2 = Bars("X", [*b.dates, b.dates[-1] + timedelta(days=1)], c, c + 0.2, c - 0.2, c, v)
    after = market.analyze_index(b2, "X")
    assert after.state in market.LONG_OK and "FOLLOW_THROUGH_DAY" in after.events_today


def test_late_evening_show_keeps_its_new_york_date() -> None:
    late = Episode(parsedate_to_datetime("Thu, 10 Dec 2026 00:15:00 +0000"), "Fed day", "u")
    assert late.day == date(2026, 12, 9)
    assert Episode(parsedate_to_datetime("Thu, 10 Dec 2026 22:40:00 +0000"), "t", "u").day == date(2026, 12, 10)
