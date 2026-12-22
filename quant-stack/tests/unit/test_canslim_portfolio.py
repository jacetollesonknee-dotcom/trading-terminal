# ruff: noqa: E501
"""The account simulation: next-open entries, slots, costs, gaps, the 8-week hold; and point-in-time selection."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import portfolio
from canslim.backtest import _next_open, rs_by_date
from canslim.bars import Bars

D = [date(2025, 1, 1) + timedelta(days=i) for i in range(80)]


def _bars(sym: str, o: list[float], c: list[float]) -> Bars:
    o_, c_ = (np.array(x + [x[-1]] * (80 - len(x)), dtype=float) for x in (o, c))
    return Bars(sym, D, o_, np.maximum(o_, c_), np.minimum(o_, c_), c_, np.ones(80))


def _sig(sym: str, rs: int = 90, pivot: float = 100.0) -> dict:
    return {"symbol": sym, "entry_date": D[0].isoformat(), "rs": rs, "pivot": pivot}


def _run(sigs: list[dict], bars: list[Bars], **kw: object) -> dict:
    return portfolio.simulate(sigs, {b.symbol: b for b in bars}, _bars("SPX", [1.0], [1.0]), D[0], lambda _t: True, **kw)


def _net(gross: float) -> float:
    return gross * (1 - portfolio.COST) / (1 + portfolio.COST) - 1


def test_buys_the_next_open_and_pays_costs() -> None:
    out = _run([_sig("A")], [_bars("A", [90, 100, 121], [99, 101, 121])])
    assert len(out["rets"]) == 1 and abs(out["rets"][0] - _net(1.20)) < 1e-12   # from 100, not 99


def test_gap_through_the_stop_fills_at_the_open() -> None:
    out = _run([_sig("A")], [_bars("A", [100, 100, 80], [100, 100, 80])])
    assert abs(out["rets"][0] - _net(0.80)) < 1e-12


def test_open_above_the_buy_zone_is_not_chased() -> None:
    assert _run([_sig("A")], [_bars("A", [100, 106], [100, 106])])["rets"] == []


def test_slots_go_to_the_strongest_first() -> None:
    names = [f"S{i}" for i in range(portfolio.SLOTS + 2)]
    bars = [_bars(n, [100, 100, 121 if i < 2 else 80], [100, 100, 121 if i < 2 else 80]) for i, n in enumerate(names)]
    out = _run([_sig(n, rs=80 + i) for i, n in enumerate(names)], bars)
    assert len(out["rets"]) == portfolio.SLOTS and max(out["rets"]) < 0   # the two weakest (the winners) had no room


def test_eight_week_hold_keeps_a_fast_winner() -> None:
    b = _bars("A", [100, 100, 121, 150], [100, 101, 121, 150])
    assert abs(_run([_sig("A")], [b])["rets"][0] - _net(1.20)) < 1e-12
    assert abs(_run([_sig("A")], [b], hold8=True)["rets"][0] - _net(1.50)) < 1e-12


def test_next_open_return_matches_the_account() -> None:
    b = _bars("A", [100, 100, 80], [100, 100, 80])
    assert abs(_next_open(b, 0) - _run([_sig("A")], [b])["rets"][0]) < 1e-12


def test_rs_pool_is_judged_on_the_day_not_today() -> None:
    n = 300
    d = [date(2024, 1, 1) + timedelta(days=i) for i in range(n)]

    def mk(s: str, c: np.ndarray) -> Bars:
        return Bars(s, d, c, c, c, c, np.ones(n))

    pool = {f"P{i}": mk(f"P{i}", np.linspace(10, 11 + i, n)) for i in range(60)}
    crash = np.full(n, 50.0)
    crash[-10:] = 1.0                                   # a penny stock today, a $50 stock then
    pool["CRASH"] = mk("CRASH", crash)
    rs = rs_by_date(pool, d)
    assert "CRASH" in rs[d[-20]] and "CRASH" not in rs[d[-1]]
