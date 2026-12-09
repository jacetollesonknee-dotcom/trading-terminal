"""Paper log and test-version (shadow) support. Synthetic data, no network."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from canslim import paper, shadow
from canslim.bars import Bars


def dash(regime: str = "Confirmed Uptrend") -> dict:
    return {
        "summary": [
            {"asof": "2026-12-08", "session": "pre", "regime": regime, "long_allowed": True}
        ],
        "market": [
            {"index": "Nasdaq Composite", "line_in_sand": 23585.8},
            {"index": "S&P 500", "line_in_sand": None},
        ],
        "ideas": [
            {
                "symbol": "AAA",
                "list": "watch",
                "pivot": 100.0,
                "buy_zone_top": 105.0,
                "size_tier": "MEDIUM",
                "size_pct": 6.0,
                "shares": 60,
            }
        ],
        "ranking": [
            {"symbol": "BBB", "entry_low": 50.0, "entry_high": 52.5, "size": "", "p_target": 25.0}
        ],
    }


def pre(nq: float) -> dict:
    return {
        "premarket": {
            "NQ=F": {"change_pct": nq},
            "ES=F": {"change_pct": 0.1},
            "gaps": [
                {
                    "symbol": "AAA",
                    "last": 101.0,
                    "change_pct": 1.5,
                    "pivot": 100.0,
                    "tag": "above pivot",
                }
            ],
        }
    }


def bars(sym: str, closes: list[float], vols: list[float], day: date) -> Bars:
    c = np.array(closes, float)
    dates = [day - timedelta(days=len(c) - 1 - i) for i in range(len(c))]
    return Bars(sym, dates, c, c * 1.01, c * 0.99, c, np.array(vols, float))


MORNING = datetime(2026, 12, 9, 14, 0, tzinfo=UTC)  # 9:00 ET


def test_open_day_logs_before_open_and_predicts() -> None:
    log = paper.load(__import__("pathlib").Path("/nonexistent"))
    e = paper.open_day(log, dash(), pre(-0.8), now=MORNING)
    assert e["logged_before_open"] is True
    ids = {p["id"]: p for p in e["predictions"]}
    assert ids["regime"]["predicted"] == "Confirmed Uptrend"
    assert "line:Nasdaq Composite" in ids and "line:S&P 500" not in ids
    assert ids["dd:Nasdaq Composite"]["predicted"] == "yes"  # futures -0.8%
    assert ids["dd:S&P 500"]["predicted"] == "no"
    assert ids["trig:AAA"]["predicted"] == "trigger"  # pre-market above pivot
    assert ids["trig:BBB"]["predicted"] == "no trigger"
    assert [p["symbol"] for p in e["plans"]] == ["AAA"]  # ranked names never get paper plans
    with pytest.raises(ValueError, match="already has an entry"):
        paper.open_day(log, dash(), pre(0.0), now=MORNING)
    late = paper.load(__import__("pathlib").Path("/nonexistent"))
    assert (
        paper.open_day(late, dash(), None, now=datetime(2026, 12, 9, 15, 0, tzinfo=UTC))[
            "logged_before_open"
        ]
        is False
    )


def test_grade_day_fills_on_trigger_and_scores() -> None:
    log = paper.load(__import__("pathlib").Path("/nonexistent"))
    paper.open_day(log, dash(), pre(-0.8), now=MORNING)
    day = date(2026, 12, 9)
    b = {
        "AAA": bars("AAA", [98.0] * 60 + [102.0], [1e6] * 60 + [1.6e6], day),
        "BBB": bars("BBB", [49.0] * 60 + [49.5], [1e6] * 61, day),
    }
    idx = {
        "Nasdaq Composite": SimpleNamespace(
            close=24000.0, asof=day, events_today=["DISTRIBUTION_DAY"]
        ),
        "S&P 500": SimpleNamespace(close=7300.0, asof=day, events_today=[]),
    }
    e = paper.grade_day(log, "2026-12-09", "Confirmed Uptrend", True, idx, b)
    res = {p["id"]: p["correct"] for p in e["predictions"]}
    assert res == {
        "regime": True,
        "line:Nasdaq Composite": True,
        "dd:Nasdaq Composite": True,
        "dd:S&P 500": True,
        "trig:AAA": True,
        "trig:BBB": True,
    }
    assert e["score"]["pct"] == 100.0
    pos = log["positions"][0]
    assert pos["ticker"] == "AAA" and pos["entry"] == 102.0 and pos["shares"] == 60
    assert log["account"]["cash"] == pytest.approx(100_000 - 60 * 102.0)


def test_no_fill_when_market_turns_and_stop_grading() -> None:
    log = paper.load(__import__("pathlib").Path("/nonexistent"))
    paper.open_day(log, dash(), pre(0.0), now=MORNING)
    day = date(2026, 12, 9)
    b = {"AAA": bars("AAA", [98.0] * 60 + [102.0], [1e6] * 60 + [1.6e6], day)}
    idx = {
        "Nasdaq Composite": SimpleNamespace(close=23000.0, asof=day, events_today=[]),
        "S&P 500": SimpleNamespace(close=7000.0, asof=day, events_today=[]),
    }
    e = paper.grade_day(log, "2026-12-09", "Uptrend Under Pressure", False, idx, b)
    assert "no longer in a confirmed uptrend" in e["plans"][0]["status"] and not log["positions"]
    # a position stopped at -7%
    log["positions"].append(
        {
            "id": "x",
            "ticker": "AAA",
            "opened": "2026-12-09",
            "entry": 100.0,
            "shares": 10,
            "stop": 93.0,
            "stop_max": 92.0,
            "target1": 120.0,
            "target2": 125.0,
            "status": "open",
            "exit_date": None,
            "exit": None,
            "ret_pct": None,
            "pnl": None,
            "outcome": None,
        }
    )
    cash0 = log["account"]["cash"]
    later = bars("AAA", [100.0, 96.0, 93.5], [1e6] * 3, date(2026, 12, 11))
    later.low[-1] = 92.9
    paper.grade_positions(log, {"AAA": later})
    p = log["positions"][-1]
    assert p["outcome"] == "stopped" and p["ret_pct"] == -7.0 and p["pnl"] == -70.0
    assert log["account"]["cash"] == pytest.approx(cash0 + 930.0)


def test_shadow_patches_constants_everywhere_and_leaves_live_untouched_on_disk() -> None:
    import canslim.backtest as bt  # noqa: PLC0415
    import canslim.technicals as tech  # noqa: PLC0415

    old = tech.BREAKOUT_VOL
    try:
        done = shadow.apply({"canslim.technicals.BREAKOUT_VOL": 1.6})
        assert tech.BREAKOUT_VOL == 1.6 and bt.BREAKOUT_VOL == 1.6
        assert done == [f"canslim.technicals.BREAKOUT_VOL: {old} -> 1.6"]
    finally:
        shadow.apply({"canslim.technicals.BREAKOUT_VOL": old})
    assert shadow.active_changes(
        {
            "proposals": [
                {"status": "approved", "changes": {"a.B": 1}},
                {"status": "testing", "changes": {"a.C": 2}},
            ]
        }
    ) == {"a.C": 2}
