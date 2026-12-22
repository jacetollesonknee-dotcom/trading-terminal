# ruff: noqa: E501
"""Market-gate test versions run beside the live gate and never change it."""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np

from canslim import gates, market, shadow
from canslim.bars import Bars


def _idx(c: list[float], v: list[float] | None = None) -> Bars:
    a = np.array(c, dtype=float)
    d = [date(2025, 1, 1) + timedelta(days=i) for i in range(len(a))]
    return Bars("^IXIC", d, a, a * 1.001, a * 0.999, a, np.array(v or [1e9] * len(a), dtype=float))


def test_ladder_needs_all_three_averages() -> None:
    up = _idx(list(np.linspace(100, 200, 260)))
    assert gates.ladder(up)[-1] and gates.ladder_gaps(up) == []
    dip = _idx([*np.linspace(100, 200, 260), 185.0])        # under the 21-day and 50-day, above the 200-day
    assert not gates.ladder(dip)[-1]
    assert gates.ladder_gaps(dip) == ["21-day", "50-day"]


def test_ladder_is_point_in_time() -> None:
    c = [*np.linspace(100, 200, 260), 150.0, 140.0, 230.0]
    full = gates.ladder(_idx(c))
    for k in (255, 261, 262):
        assert full[k - 1] == gates.ladder(_idx(c[:k]))[-1]


def test_ladder_can_only_remove_days_and_live_is_untouched() -> None:
    rng = np.random.default_rng(3)
    c = list(100 * np.cumprod(1 + rng.normal(0.0004, 0.013, 420)))
    v = list(rng.uniform(0.8e9, 1.3e9, 420))
    a, b = _idx(c, v), _idx([x * 1.01 for x in c], v)
    before = market.FTD_LINE_ENDS_RALLY
    g = gates.by_day([a, b], 300)
    assert market.FTD_LINE_ENDS_RALLY is before is False
    assert set(g) == {"live", "ftd", "ladder"}
    assert all(g["live"][d] for d, ok in g["ladder"].items() if ok)
    assert any(g["live"].values()) and not all(g["live"].values())


def test_flag_is_restored_after_an_error() -> None:
    try:
        with gates.ftd_rule():
            assert market.FTD_LINE_ENDS_RALLY is True
            raise RuntimeError
    except RuntimeError:
        pass
    assert market.FTD_LINE_ENDS_RALLY is False


def test_forward_record_counts_only_trades_after_the_test_began() -> None:
    day = date.fromisoformat(gates.STARTED)
    old, new = day - timedelta(days=5), day + timedelta(days=1)
    mk = lambda d, r, rs=90: {"entry_date": d.isoformat(), "ret_fill": r, "ret_oneil": r, "bench_ret": 0.0, "rs": rs, "days": 5, "outcome": "time"}  # noqa: E731
    ts = [mk(old, 0.1), mk(new, 0.2), mk(new, -0.07), mk(new, 0.5, rs=50)]
    ok = {"live": {old: True, new: True}, "ftd": {old: True, new: False}, "ladder": {old: False, new: True}}
    rows = {r["id"]: r for r in gates.trade_rows(ts, ok)}
    assert (rows["live"]["n"], rows["live"]["fwd_n"], rows["live"]["fwd_avg"]) == (3, 2, 6.5)
    assert (rows["ftd"]["n"], rows["ftd"]["fwd_n"], rows["ftd"]["fwd_avg"]) == (1, 0, None)
    assert (rows["ladder"]["n"], rows["ladder"]["fwd_n"]) == (2, 2)


def test_gate_tests_do_not_trigger_a_second_scan(tmp_path) -> None:
    doc = {"proposals": [{"id": "a", "kind": "gate", "status": "testing", "changes": {"canslim.market.X": 1}},
                         {"id": "b", "status": "testing", "changes": {"canslim.market.Y": 2}}]}
    (tmp_path / "shadow.json").write_text(json.dumps(doc))
    assert shadow.active_changes(shadow.load(tmp_path / "shadow.json")) == {"canslim.market.Y": 2}
