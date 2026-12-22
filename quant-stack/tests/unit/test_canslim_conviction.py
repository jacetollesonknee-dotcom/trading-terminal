# ruff: noqa: E501
"""Counting signals and sizing by conviction."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import conviction as cv
from canslim.bars import Bars
from canslim.scoring import BANDS, size_for

D = [date(2025, 1, 1) + timedelta(days=i) for i in range(80)]


def _bars(s: str, c: list[float], spread: float = 0.0) -> Bars:
    a = np.array(c + [c[-1]] * (80 - len(c)), dtype=float)
    return Bars(s, D, a, a * (1 + spread), a * (1 - spread), a, np.ones(80))


def _sig(s: str, score: int, **k: object) -> dict:
    return {"symbol": s, "entry_date": D[0].isoformat(), "score": score, "rs": 90, "pivot": 100.0, "market_ok": True, "atr": 3.0, **k}


def test_tiers_match_the_live_sizing_bands() -> None:
    for score in range(11):
        k, _, size = cv.tier(score)
        live = size_for(score, 100.0, 1e5)
        assert (live is None) == (k == "skip")
        if live is not None:
            lo, hi = BANDS[live.tier]
            assert live.tier.lower() == k and lo <= 100 * size <= hi


def test_risk_adjusted_size_shrinks_for_jumpy_stocks_and_is_capped() -> None:
    assert cv.risk_size(8, 3.0) == 0.06
    assert cv.risk_size(8, 6.0) == 0.03 and cv.risk_size(8, 30.0) == 0.03
    assert abs(cv.risk_size(8, 1.0) - 0.09) < 1e-12
    assert cv.risk_size(9, 1.0) == 0.12
    assert cv.risk_size(4, 1.0) == 0.0


def test_atr_is_the_average_daily_range() -> None:
    assert abs(cv.atr_pct(_bars("A", [100.0], spread=0.02), 40) - 4.0) < 1e-9


def test_more_signals_get_more_money() -> None:
    win, lose = _bars("W", [100, 100, 121, 121]), _bars("L", [100, 100, 90, 90])
    bars = {"W": win, "L": lose}
    sigs = [_sig("W", 9), _sig("L", 5)]
    flat = _bars("SPX", [1.0])
    sized = cv.account(sigs, bars, flat, D[0], lambda t: cv.tier(t["score"])[2])
    equal = cv.account(sigs, bars, flat, D[0], lambda _t: 0.0675)
    assert sized["trades"] == equal["trades"] == 2
    assert sized["total_ret"] > equal["total_ret"] and sized["per_risk"] > equal["per_risk"]
    assert cv.account(sigs, bars, flat, D[0], lambda _t: 0.1, 7)["trades"] == 1


def test_group_strength_is_the_top_forty_percent() -> None:
    sic = {f"{g}{i}": ["", g, "1"] for g in "ABCDE" for i in range(3)}
    rs = {s: {"A": 90, "B": 80, "C": 50, "D": 40, "E": 10}[s[0]] for s in sic}
    assert cv.group_strength(rs, sic) == {"A": True, "B": True, "C": False, "D": False, "E": False}


def test_best_bet_matches_the_textbook_formula() -> None:
    p, b = 0.4, 2.5                                   # 40% win 2.5 times what they risk
    r = np.array([b * 0.07] * 40 + [-0.07] * 60)
    f = cv.best_risk(r)
    assert abs(f - (p - (1 - p) / b)) < 1e-6           # f* = p - q/b = 16%
    assert cv.growth(r, f) > cv.growth(r, f * 0.7) and cv.growth(r, f) > cv.growth(r, f * 1.3)
    assert cv.growth(r, 2.1 * f) < 0                   # past about twice the best bet the account shrinks


def test_no_edge_means_no_bet_and_a_gap_can_wipe_out_a_huge_bet() -> None:
    assert cv.best_risk(np.array([0.07, -0.07] * 50)) < 1e-9
    r = np.array([0.2] * 40 + [-0.07] * 59 + [-0.15])
    assert cv.growth(r, 0.02) is not None and cv.growth(r, 0.50) is None
