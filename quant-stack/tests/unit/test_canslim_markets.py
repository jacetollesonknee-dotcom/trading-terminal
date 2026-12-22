# ruff: noqa: E501
"""Results by type of market."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import markets as mk
from canslim.bars import Bars


def _t(day: str, r: float, **k: object) -> dict:
    return {"entry_date": day, "symbol": "X", "exits": {"h8": r}, "peak": max(r, 0.0), "base": "flat-base", "sector": "Energy",
            "market_ok": True, "ladder": False, "rs": 50, "feats": {"rs_new_high": 0, "ud": 1.0}, "above50": True,
            "above200": True, "c_pass": False, "vol_ratio": 1.5, "rates_falling": True, "mkt": "strong", **k}


def test_four_market_types_cover_every_case() -> None:
    assert [mk.market_type(c, 100, a) for c, a in ((110, 90), (95, 90), (110, 120), (95, 120))] == ["strong", "pullback", "recovery", "weak"]


def test_market_type_uses_only_closes_up_to_that_day() -> None:
    d = [date(2020, 1, 1) + timedelta(days=i) for i in range(260)]
    c = np.r_[np.linspace(100, 200, 250), np.full(10, 50.0)]
    spx = Bars("S", d, c, c, c, c, np.ones(260))
    ts = [_t(d[249].isoformat(), 0.1), _t(d[255].isoformat(), 0.1), _t(d[10].isoformat(), 0.1)]
    days = mk.enrich(ts, spx)
    assert [t["mkt"] for t in ts] == ["strong", "weak", None]
    assert len(days) == 61


def test_cells_verdicts_and_examples() -> None:
    ts = [_t(y, 0.05) for y in ("2020-05-01", "2024-05-01") for _ in range(20)]
    ts += [_t(y, -0.07, mkt="pullback", rates_falling=False) for y in ("2020-05-01", "2024-05-01") for _ in range(20)]
    out = mk.build(ts, {"2020-05-01": "strong", "2024-05-01": "pullback"}, date(2018, 1, 1))
    c = {x["id"]: x for x in out["mkt_cells"]}
    assert (c["every~flat-base~strong"]["avg"], c["every~flat-base~strong"]["verdict"]) == (5.0, "worked in both periods")
    assert c["every~Energy~pullback"]["verdict"] == "lost in both periods" and c["every~all~rising"]["n"] == 40
    assert c["every~all~weak"]["n"] == 0 and c["every~all~weak"]["verdict"] == "too few"
    assert sum(b["cell"] == "every~all~strong" for b in out["mkt_best"]) == 3
    assert {x["id"]: x["days_pct"] for x in out["mkt_types"]}["strong"] == 50.0
    s = [x for x in out["mkt_setups"] if x["market"] == "strong"]
    assert s[0]["avg"] == 5.0 and not [x for x in out["mkt_setups"] if x["market"] == "pullback"]
    ts[0] |= {"rs": 85}
    c = {x["id"]: x for x in mk.build(ts, {}, date(2018, 1, 1))["mkt_cells"]}
    assert c["method~all~strong"]["n"] == 1 and "method~rs80~strong" not in c
    # every row and market shown on the page has its explanation
    assert {x["row"] for x in out["mkt_cells"]} <= set(mk.WHY)
    assert mk.verdict(np.full(29, 1.0), np.ones(29, bool)) == "too few"


def test_index_edge_compares_above_and_under_the_50_day() -> None:
    ts = [{"entry_date": (date(2018 + (i % 2) * 6, 1, 1) + timedelta(days=5 * i)).isoformat(), "market_ok": True, "rs": 90,
           "mkt": "strong" if i % 2 == 0 or i % 4 == 1 else "weak", "exits": {"h8": 0.05 if i % 2 == 0 or i % 4 == 1 else -0.03}}
          for i in range(160)]
    e = mk.index_edge(ts)
    assert (e["above"], e["under"], e["gap"]) == (5.0, -3.0, 8.0) and e["gap_lo"] == e["gap_hi"] == 8.0
    assert mk.index_edge(ts[:10]) == {}
