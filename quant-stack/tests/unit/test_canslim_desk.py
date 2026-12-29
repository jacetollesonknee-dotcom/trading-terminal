"""The research-desk feed: ranking, gating, history lookup, IBD coverage and the short replay."""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import pytest

from canslim import desk, evidence, ibd_sources, shorts
from canslim.bars import Bars


def trade(
    i: int,
    ret: float,
    *,
    base="cup-no-handle",
    sector="Technology",
    rs=90,
    mkt="strong",
    year=2019,
    ok=True,
):
    d = date(year, 1, 2) + timedelta(days=i % 330)
    return {
        "symbol": f"T{i}",
        "entry_date": d.isoformat(),
        "exit_date": (d + timedelta(days=20)).isoformat(),
        "base": base,
        "sector": sector,
        "rs": rs,
        "market_ok": ok,
        "vol_ratio": 1.5,
        "feats": {"ma_align": 1.0, "ud": 1.0, "rs_new_high": 0.0, "rsi": 60.0},
        "c_pass": None,
        "a_pass": None,
        "rates_falling": False,
        "ladder": False,
        "exits": {"h8": ret},
        "score": 5,
        "fac": 5,
        "mkt": mkt,
    }


@pytest.fixture
def trades():
    good = [trade(i, 0.06 if i % 2 else 0.0, year=y) for y in (2019, 2024) for i in range(30)]
    bad = [
        trade(
            100 + i,
            -0.05 if i % 2 else 0.0,
            base="flat-base",
            sector="Energy",
            rs=70,
            mkt="weak",
            ok=False,
            year=y,
        )
        for y in (2019, 2024)
        for i in range(60)
    ]
    return good + bad


def row(sym: str, lst: str, score: int, **kw):
    return {
        "symbol": sym,
        "name": sym,
        "list": lst,
        "base": "cup-no-handle (stage 1)",
        "pivot": 100.0,
        "buy_zone_top": 105.0,
        "close": 99.0,
        "pct_from_pivot": -1.0,
        "stop": 93.0,
        "score": score,
        "size_pct": 4.0,
        "size_tier": "STARTER",
        "rs": 90,
        "factors": "C✓ A✓ S✗ I?",
        "volume_needed": 1_400_000,
        "reason": "",
        **kw,
    }


def dash(rows, *, long_ok=True, short_ok=False, short_rows=()):
    ix = {
        "close": 110.0,
        "change_pct": 0.1,
        "sma50": 100.0,
        "sma200": 90.0,
        "above_21": True,
        "above_50": True,
        "above_200": True,
        "distribution_days": 1,
        "ftd_date": None,
    }
    return {
        "summary": [
            {
                "asof": "2026-12-28",
                "generated_at": "2026-12-29T13:39Z",
                "regime": "Confirmed Uptrend" if long_ok else "Downtrend",
                "long_allowed": long_ok,
                "short_allowed": short_ok,
            }
        ],
        "market": [{"index": "Nasdaq Composite", **ix}, {"index": "S&P 500", **ix}],
        "ideas": rows,
        "shorts": list(short_rows),
    }


def test_history_picks_the_most_specific_group_and_shrinks_it(trades):
    ev = evidence.Evidence(trades)
    h = ev.like("cup-no-handle", "Technology", ["rs80", "mkt:strong"])
    assert h["n"] == 60 and h["avg"] == pytest.approx(3.0)
    assert ev.mean < h["expected"] < h["avg"]  # pulled toward the average of every breakout
    assert h["score"] > ev.like("flat-base", "Energy", ["mkt:weak"])["score"]


def test_unknown_setup_falls_back_to_every_breakout(trades):
    h = evidence.Evidence(trades).like("ipo-base", "Utilities", [])
    assert h["like"] == "Every breakout" and h["n"] == len(trades)


def test_order_check_never_looks_ahead(trades):
    """Changing the results of the last year must not change how that year was ranked."""
    a = {r["id"]: r for r in evidence.check(trades)}
    flipped = [
        t if t["entry_date"] < "2024" else {**t, "exits": {"h8": -t["exits"]["h8"]}} for t in trades
    ]
    b = {r["id"]: r for r in evidence.check(flipped)}
    assert a["history"]["gap"] == pytest.approx(-b["history"]["gap"])


def test_passing_names_rank_above_failing_ones_whatever_the_score(trades):
    d = desk.build(
        dash(
            [
                row("FAIL", "screened", 9, reason="fails C: EPS +3%"),
                row("WAIT", "watch", 5),
                row("BUYX", "buy", 5),
            ]
        ),
        trades,
        [],
        {},
    )
    assert [x["ticker"] for x in d["trades"]] == ["BUYX", "WAIT", "FAIL"]
    fail = d["trades"][2]
    assert (
        fail["state_text"] == "Not a buy" and fail["conviction"] == 0 and fail["size_pct"] is None
    )
    v = {x["ticker"]: x for x in desk.verdicts(d)}
    assert (
        v["FAIL"]["stance"] == "none"
        and v["FAIL"]["signed_score"] == 0
        and not v["FAIL"]["passes_rules"]
    )
    assert v["WAIT"]["stance"] == "long_if_triggered" and v["WAIT"]["signed_score"] == 0
    assert v["BUYX"]["stance"] == "long" and v["BUYX"]["signed_score"] > 0


def test_market_call_blocks_a_buy_and_never_more_than_five(trades):
    d = desk.build(dash([row(f"B{i}", "buy", 6) for i in range(8)], long_ok=False), trades, [], {})
    assert len(d["trades"]) == 5 and len(d["next"]) == 3
    assert d["n_real"] == 0 and all(x["state"] == "WAIT" for x in d["trades"])
    assert d["headline"].startswith("Nothing to buy or short today.")


def test_shorts_join_the_five_only_in_a_downtrend(trades):
    s = {
        "symbol": "DOWN",
        "pattern": "climax top",
        "score": 8,
        "rs": 20,
        "close": 50.0,
        "off_peak_pct": 40,
        "entry_low": 49.0,
        "entry_high": 52.0,
        "stop": 55.0,
    }
    fund = {**s, "symbol": "AGQ"}
    sic = {"AGQ": ["ProShares Trust II", "Commodity Contracts Brokers & Dealers", "6221"]}
    up = desk.build(dash([], short_rows=[s, fund]), trades, [], sic)
    assert up["trades"] == [] and [x["ticker"] for x in up["short_list"]] == [
        "DOWN"
    ]  # and the fund is dropped
    assert desk.verdicts(up)[0]["stance"] == "none"
    down = desk.build(dash([], long_ok=False, short_ok=True, short_rows=[s]), trades, [], {})
    assert down["trades"][0]["state"] == "SHORT" and desk.verdicts(down)[0]["signed_score"] < 0


def test_missing_data_does_not_break_the_feed():
    d = desk.build({"summary": [{"asof": "2026-12-28"}], "market": []}, [], [], {}, checks=[])
    assert d["trades"] == [] and d["market"]["long_allowed"] is False
    assert "Nothing to buy" in desk.note(d)


def test_ibd_names_are_stored_short_and_expire(tmp_path):
    ibd_sources.add(tmp_path, "2026-10-01", "site", "IBD 50", {"OLD": "x"})
    d = ibd_sources.add(
        tmp_path,
        "2026-12-29",
        "youtube",
        "A video",
        {"brk.b": "y" * 500, "VIK": "near a buy point"},
    )
    assert [x["ticker"] for x in d["names"]] == ["BRK-B", "VIK"] and len(
        d["names"][0]["call"]
    ) == 120
    assert {x["ticker"] for x in ibd_sources.recent(tmp_path, date(2026, 12, 30))} == {
        "BRK-B",
        "VIK",
    }
    assert ibd_sources.recent(tmp_path, date(2027, 1, 20)) == []
    with pytest.raises(ValueError, match="source"):
        ibd_sources.add(tmp_path, "2026-12-29", "blog", "x", {})


def test_coverage_lists_shows_not_reviewed(tmp_path):
    log = [
        {"date": "2026-12-22", "ibd_status": "Confirmed uptrend"},
        {"date": "2026-12-23", "ibd_status": None},
    ]
    eps = [
        {"date": "2026-12-22", "title": "a", "show": "daily"},
        {"date": "2026-12-23", "title": "b", "show": "daily"},
        {"date": "2026-12-16", "title": "old weekly", "show": "weekly"},
        {"date": "2026-12-23", "title": "new weekly", "show": "weekly"},
    ]
    c = ibd_sources.coverage(tmp_path, log, episodes=eps, weekly_through="2026-12-16")
    assert [e["title"] for e in c["not_reviewed"]] == ["b", "new weekly"]


def bars(o, h, lo, c):
    n = len(o)
    return Bars(
        "X",
        [date(2024, 1, 1) + timedelta(days=i) for i in range(n)],
        *(np.array(v, float) for v in (o, h, lo, c)),
        np.full(n, 1e6),
    )


def test_short_cover_uses_the_next_open_and_the_worse_price():
    b = bars([100, 100, 99, 115], [101, 102, 100, 118], [99, 98, 97, 114], [100, 99, 98, 116])
    j, r, how = shorts.cover(b, 0, 106.0)
    assert (j, how) == (3, "stop") and r == pytest.approx(
        (100 * 0.999 - 115 * 1.001) / 100
    )  # gap over the stop fills at the open
    b = bars([100, 100, 90], [101, 102, 91], [99, 98, 79], [100, 95, 80])
    j, r, how = shorts.cover(b, 0, 150.0)  # stop capped at 8%, target 20%
    assert (j, how) == (2, "target") and r == pytest.approx((100 * 0.999 - 80 * 1.001) / 100)


def test_lookup_explains_a_stock_outside_the_list(tmp_path, trades):
    d = desk.build(dash([row("WAIT", "watch", 5)]), trades, [], {})
    (tmp_path / "desk.json").write_text(json.dumps(d), encoding="utf-8")
    (tmp_path / "dashboard.json").write_text(json.dumps(dash([])), encoding="utf-8")
    (tmp_path / "scan_all.json").write_text(
        json.dumps({"SLOW": {"status": "NO_BASE", "rs": 40}}), encoding="utf-8"
    )
    assert desk.lookup(tmp_path, "wait")["stance"] == "long_if_triggered"
    assert "80 or more" in desk.lookup(tmp_path, "SLOW")["why"]
    assert "Not in the last scan" in desk.lookup(tmp_path, "ZZZZ")["why"]
