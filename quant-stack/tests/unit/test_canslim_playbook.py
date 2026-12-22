# ruff: noqa: E501
"""Listing the most profitable setups."""

from __future__ import annotations

import numpy as np

from canslim import playbook as pb


def _t(day: str, r: float, **k: object) -> dict:
    return {"entry_date": day, "exits": {"h8": r}, "base": "flat-base", "sector": "Energy", "market_ok": True, "ladder": False,
            "rs": 50, "feats": {"rs_new_high": 0, "ud": 1.0}, "above50": True, "above200": True, "c_pass": False,
            "vol_ratio": 1.5, "rates_falling": False, **k}


def test_needs_profit_in_both_periods_and_without_its_best_trade() -> None:
    e = np.array([True] * 20 + [False] * 20)
    assert pb.passes(np.full(40, 0.01), e)
    assert not pb.passes(np.r_[np.full(20, -0.01), np.full(20, 0.05)], e)
    assert not pb.passes(np.r_[np.full(39, -0.001), 2.0], np.array([True, False] * 20))
    assert not pb.passes(np.full(40, 0.01), np.array([True] * 30 + [False] * 10))


def test_finds_the_paying_pattern_condition_and_sector() -> None:
    days = ("2020-05-04", "2024-05-06")
    ts = [_t(d, 0.10, base="cup-no-handle", rs=95, sector="Technology") for d in days for _ in range(30)]
    ts += [_t(d, -0.05, base="cup-no-handle", rs=60, sector="Technology") for d in days for _ in range(30)]
    ts += [_t(d, -0.05) for d in days for _ in range(40)]
    out = pb.build(ts)
    a, b = out["setup_patterns"][0], out["setup_sectors"][0]
    assert (a["pattern"], a["n"], a["avg"], a["win"], a["strength"]) == ("cup no handle", 60, 10.0, 100.0, "early lead")
    assert "RS rating 80 or more" in a["when"]
    assert b["sector"] == "Technology" and b["avg"] == 10.0
    assert len(out["setup_patterns"]) == len(out["setup_sectors"]) == 1  # the losing ones are not listed
    assert out["setup_meta"][0]["luck_top_avg"] < out["setup_meta"][0]["top_avg"]
    assert pb.build([])["setup_top"] == []
