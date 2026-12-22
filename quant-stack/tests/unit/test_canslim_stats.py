"""Point-in-time fundamentals and the per-rule backtest statistics."""
# ruff: noqa: E501

from __future__ import annotations

from datetime import date

import numpy as np

from canslim import pit, strategy_stats
from canslim.backtest import _gap_fill
from canslim.bars import Bars

EPS, NI, REV = "EarningsPerShareDiluted", "NetIncomeLoss", "Revenues"


def _q(end: str, filed: str, val: float) -> list:
    y, m, d = (int(x) for x in end.split("-"))
    start = date(y, m, d).toordinal() - 90
    return [date.fromordinal(start).isoformat(), end, filed, val]


def _facts() -> dict:
    ends = ["2023-03-31", "2023-06-30", "2023-09-30", "2024-03-31", "2024-06-30", "2024-09-30"]
    filed = ["2023-05-05", "2023-08-04", "2023-11-03", "2024-05-03", "2024-08-02", "2024-11-01"]
    eps = [1.00, 1.00, 1.00, 1.10, 1.30, 1.60]
    return {
        EPS: [_q(e, f, v) for e, f, v in zip(ends, filed, eps, strict=True)],
        NI: [_q(e, f, v * 100e6) for e, f, v in zip(ends, filed, eps, strict=True)],
        REV: [_q(e, f, v * 1e9) for e, f, v in zip(ends, filed, [1, 1, 1, 1.1, 1.25, 1.3], strict=True)],
    }


def test_only_figures_already_filed_are_used() -> None:
    f = _facts()
    before = pit.as_of(f, date(2024, 8, 1))   # the June quarter is filed 8/2: not knowable yet
    assert before["q_end"] == "2024-03-31" and round(before["eps_yoy"]) == 10 and before["c_pass"] is False
    after = pit.as_of(f, date(2024, 8, 2))
    assert after["q_end"] == "2024-06-30" and round(after["eps_yoy"]) == 30 and after["c_pass"] is True


def test_c_needs_sales_or_acceleration_as_live() -> None:
    f = _facts()
    r = pit.as_of(f, date(2024, 11, 5))   # EPS +60%, sales +30%
    assert round(r["eps_yoy"]) == 60 and round(r["rev_yoy"]) == 30 and r["c_pass"] is True
    f[REV] = [x for x in f[REV] if x[1] < "2024-09-30"] + [_q("2024-09-30", "2024-11-01", 1.05e9)]
    slow = pit.as_of(f, date(2024, 11, 5))   # sales +5%, but EPS growth 10% -> 30% -> 60% is accelerating
    assert round(slow["rev_yoy"]) == 5 and slow["c_pass"] is True


def test_a_split_is_unknown_not_a_collapse() -> None:
    f = _facts()
    # a 2-for-1 split: the newest quarter is stated on twice the shares, the year-ago one is not restated yet
    f[EPS][-1] = _q("2024-09-30", "2024-11-01", 0.80)
    r = pit.as_of(f, date(2024, 11, 5))
    assert r["eps_yoy"] is None and r["c_pass"] is None


def test_loss_a_year_ago_fails_c_and_stale_filings_are_unknown() -> None:
    f = _facts()
    f[EPS][2] = _q("2023-09-30", "2023-11-03", -0.20)
    f[NI][2] = _q("2023-09-30", "2023-11-03", -20e6)
    assert pit.as_of(f, date(2024, 11, 5))["c_pass"] is False
    assert pit.as_of(_facts(), date(2025, 9, 1))["c_pass"] is None   # nothing filed for ten months


def test_stop_that_gaps_down_fills_at_the_open() -> None:
    d = [date(2026, 1, k) for k in (5, 6, 7)]
    b = Bars("X", d, np.array([100.0, 99.0, 85.0]), np.array([101.0, 100.0, 86.0]), np.array([99.0, 98.0, 84.0]),
             np.array([100.0, 99.0, 85.0]), np.array([1e6, 1e6, 1e6]))
    assert abs(_gap_fill(b, 0, 2, -0.07, "stop") + 0.15) < 1e-12
    assert _gap_fill(b, 0, 1, -0.07, "stop") == -0.07   # opened above the stop: filled at the stop
    assert _gap_fill(b, 0, 2, 0.2, "target") == 0.2


def _trade(i: int, ret: float, **kw: object) -> dict:
    t = {"symbol": f"S{i}", "entry_date": date.fromordinal(date(2025, 1, 6).toordinal() + 7 * ((i // 4) % 40)).isoformat(),
         "ret": ret, "ret_fill": ret, "ret_oneil": ret, "bench_ret": 0.01, "outcome": "target" if ret > 0 else "stop",
         "days": 20, "base": "cup-with-handle", "vol_ratio": 2.0, "rs": 90, "market_ok": True, "above50": True,
         "above200": True, "c_pass": True, "a_pass": None,
         "feats": {"ma_align": 1.0, "ud": 1.5, "rs_new_high": 1.0, "rsi": 65.0}}
    t.update(kw)
    return t


def test_statistics_match_hand_arithmetic() -> None:
    good = [_trade(i, 0.20 if i % 2 else -0.07) for i in range(80)]   # RS 90: mean +6.5%
    bad = [_trade(100 + i, 0.20 if i % 4 == 0 else -0.07, rs=50) for i in range(80)]   # RS 50: mean -0.25%
    out = strategy_stats.build(good + bad)
    rs = next(r for r in out["strategy_rules"] if r["id"] == "rs80")
    assert (rs["pass_n"], rs["fail_n"], rs["unknown"]) == (80, 80, 0)
    assert rs["pass_avg_ret"] == 6.5 and rs["fail_avg_ret"] == -0.25 and rs["edge"] == 6.75
    assert rs["pass_win_rate"] == 50.0 and rs["pass_profit_factor"] == round(40 * 0.20 / (40 * 0.07), 2)
    assert rs["edge_lo"] <= 6.75 <= rs["edge_hi"] and rs["p_value"] < 0.05
    every = next(r for r in out["strategy_stacks"] if r["id"] == "all")
    assert every["n"] == 160 and every["avg_ret"] == 3.12 and every["excess_ret"] == 2.12
    assert every["ci_lo"] <= every["avg_ret"] <= every["ci_hi"]


def test_unknown_earnings_are_counted_not_guessed() -> None:
    ts = [_trade(i, 0.1, c_pass=None) for i in range(10)]
    ts += [_trade(20 + i, 0.1, c_pass=False) for i in range(5)]
    c = next(r for r in strategy_stats.build(ts)["strategy_rules"] if r["id"] == "c_eps")
    assert (c["pass_n"], c["fail_n"], c["unknown"]) == (0, 5, 10) and c["edge"] is None
    full = next(r for r in strategy_stats.build(ts)["strategy_stacks"] if r["id"] == "full")
    assert full["n"] == 0
