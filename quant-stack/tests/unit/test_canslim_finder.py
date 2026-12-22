# ruff: noqa: E501
"""The 'what works best' finder: exits, the two-period check, and matching today's setups."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import finder
from canslim.bars import Bars
from canslim.portfolio import COST

NET = lambda g: g * (1 - COST) / (1 + COST) - 1  # noqa: E731


def _bars(c: list[float]) -> Bars:
    a = np.array(c, dtype=float)
    d = [date(2024, 1, 1) + timedelta(days=i) for i in range(len(a))]
    return Bars("X", d, a, a, a, a, np.ones(len(a)))


def test_each_exit_sells_where_it_should() -> None:
    pre = [100.0] * 60
    path = [100, 105, 110, 121, 130, 140, 150, *([160] * 40), *np.linspace(158, 110, 30)]
    x = finder.exit_returns(_bars(pre + [float(v) for v in path]), 59)
    assert abs(x["t20"] - NET(1.20)) < 1e-9
    assert abs(x["h8"] - NET(1.60)) < 1e-9            # up 20% within 3 weeks: kept 8 weeks
    assert x["ma50"] > x["t20"]                        # rides past +20% until the 50-day line breaks


def test_all_exits_share_the_stop_and_gap_at_the_open() -> None:
    x = finder.exit_returns(_bars([100.0] * 61 + [85.0] * 5), 59)
    assert all(abs(v - NET(0.85)) < 1e-9 for v in x.values())


def _t(day: str, r: float, sector: str = "Technology", base: str = "flat-base", rs: int = 90, **k: object) -> dict:
    return {"symbol": "S", "entry_date": day, "sector": sector, "base": base, "rs": rs, "market_ok": True, "ladder": True, "above50": True,
            "above200": True, "vol_ratio": 1.5, "c_pass": False, "rates_falling": False, "feats": {"rs_new_high": 0, "ud": 1.0},
            "exits": dict.fromkeys(finder.EXITS, r), **k}


def test_a_winner_in_one_period_is_not_called_held_up() -> None:
    once = [_t("2020-05-01", 0.05) for _ in range(40)] + [_t("2024-05-01", -0.02) for _ in range(40)]
    both = [_t("2020-05-01", 0.05) for _ in range(40)] + [_t("2024-05-01", 0.01) for _ in range(40)]
    assert finder.verdict(finder.halves(once)) == "one period only"
    assert finder.verdict(finder.halves(both)) == "held up"
    assert finder.verdict(finder.halves(both[:50])) == "too few"


def test_search_ranks_by_the_weaker_period() -> None:
    ts = [_t("2020-05-01", 0.20, "Energy") for _ in range(60)] + [_t("2024-05-01", -0.05, "Energy") for _ in range(60)]
    ts += [_t("2020-05-01", 0.03) for _ in range(60)] + [_t("2024-05-01", 0.02) for _ in range(60)]
    best, meta = finder.search(ts)
    assert "Technology" in best[0]["combo"] and best[0]["avg2"] == 2.0
    assert meta["combos"] > 10 and meta["double"] >= 1


def test_noise_does_not_produce_a_surplus_of_double_winners() -> None:
    rng = np.random.default_rng(5)
    ts = [_t(d, float(r), s, vol_ratio=float(v)) for d in ("2020-05-01", "2024-05-01") for r, s, v in
          zip(rng.normal(0, 0.1, 600), rng.choice(["Energy", "Technology", "Financials"], 600), rng.uniform(1.4, 4, 600), strict=True)]
    _, meta = finder.search(ts)
    assert meta["double"] <= meta["double_luck"] + 6


def test_match_widens_until_both_periods_have_enough() -> None:
    ts = [_t(d, 0.01, "Energy", "cup-with-handle") for d in ("2020-05-01", "2024-05-01") for _ in range(10)]
    ts += [_t(d, 0.02, "Technology", "cup-with-handle") for d in ("2020-05-01", "2024-05-01") for _ in range(40)]
    m = finder.match([{"symbol": "A", "base": "cup-with-handle 9w 20%", "rs": 95}], ts, lambda _s: "Energy")[0]
    assert m["like"] == "cup with handle, RS 80+" and m["n"] == 100 and m["verdict"] == "held up"


def test_guide_reports_each_pattern_and_when_it_worked() -> None:
    ts = [_t(d, 0.04, base="cup-with-handle", market_ok=True) for d in ("2020-05-01", "2024-05-01") for _ in range(40)]
    ts += [_t(d, -0.06, base="cup-with-handle", market_ok=False) for d in ("2020-05-01", "2024-05-01") for _ in range(40)]
    for t in ts:
        t["outcome"] = "target" if t["exits"]["h8"] > 0 else "stop"
    g = finder.guide(ts)
    cup = next(r for r in g["guide_patterns"] if r["id"] == "cup-with-handle")
    assert (cup["n"], cup["avg"], cup["win"], cup["stopped"], cup["verdict"]) == (160, -1.0, 50.0, 50.0, "lost in both")
    assert cup["rules_avg"] == 4.0 and cup["rules_verdict"] == "held up"
    up = next(r for r in g["guide_when"] if r["id"] == "cup-with-handle|uptrend")
    assert (up["avg"], up["without"], up["verdict"]) == (4.0, -6.0, "held up")


def test_peak_gain_stops_counting_at_the_stop() -> None:
    assert abs(finder.peak_gain(_bars([100.0] * 61 + [130, 160, 120]), 59) - 0.60) < 1e-9
    assert finder.peak_gain(_bars([100.0] * 61 + [92, 300]), 59) == 0.0        # sold at -7% before the run
    w = finder.winners([_t("2026-03-01", 0.2, peak=0.7), _t("2026-04-01", -0.07, peak=0.1), _t("2025-04-01", 0.0, peak=0.9)])
    assert [(y["year"], y["n"], y["big50"]) for y in w["guide_years"]] == [("2025", 1, 1), ("2026", 2, 1)]
    assert [x["peak"] for x in w["guide_winners"]] == [70.0, 10.0]
