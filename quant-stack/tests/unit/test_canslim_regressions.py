"""Regression tests built from real misses (real prices, no network)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from canslim import ibd_log, paper
from canslim.bars import Bars
from canslim.market import analyze_index, index_volume_provisional
from canslim.technicals import analyze_stock, find_base

DATA = Path(__file__).parent


def _load(name: str) -> Bars:
    rows = json.loads((DATA / name).read_text())
    return Bars.from_rows("VIK", [(date.fromisoformat(r[0]), *r[1:]) for r in rows])


def test_intraday_poke_above_handle_high_does_not_reset_the_handle() -> None:
    """VIK 2026-12-02: high 102.33 poked above the 101.66 handle high but closed 100.75.

    The handle (from 11/18) and its pivot (handle high + $0.10) must stand; the engine
    instead dropped the handle and fell back to the August left-side high (pivot 110.19).
    """
    b = _load("data_vik_2026-12-03.json")
    dec2 = next(i for i, d in enumerate(b.dates) if d == date(2026, 12, 2))
    base = find_base(b, dec2)
    assert base is not None
    assert base.kind == "cup-with-handle"
    assert base.pivot == pytest.approx(101.76, abs=0.01)


def test_close_above_handle_pivot_on_light_volume_is_a_weak_breakout() -> None:
    """VIK 2026-12-03 closed 102.60 above the 101.76 pivot on 1.2x average volume:
    a breakout attempt that fails the 1.4x volume rule, not a buy and not a new base."""
    b = _load("data_vik_2026-12-03.json")
    bench = Bars("^GSPC", b.dates, b.open, b.high, b.low, np.full(len(b), 100.0), b.volume)
    t = analyze_stock(b, bench, 0.5, session="post")
    assert t.base is not None and t.base.pivot == pytest.approx(101.76, abs=0.01)
    assert t.status == "WEAK_VOLUME_BREAKOUT"
    assert t.breakout_date == date(2026, 12, 3)
    assert t.breakout_vol_ratio is not None and t.breakout_vol_ratio < 1.4


# --- 2026-12-10: post-close runs judged distribution days on incomplete index volume ---
# Yahoo's same-day index volume is not final when the post-close run fetches it: on 12/10
# (S&P 500 -2.91%, NYSE decliners ~6:1) it read 3.28B vs 5.41B the day before (-39%), and on
# 12/08 the post run read -40.5% where the final figure was -2.4%. The engine then recorded
# "no distribution day" as a fact; IBD called 12/10 a higher-volume decline on the Nasdaq.
# Fixture: real Yahoo bars through 12/10; the 12/10 S&P volume is the provisional 3.28B the
# post run saw (final was 5.42B, +0.2% vs 12/09 - a distribution day).


def _index(sym: str) -> Bars:
    rows = json.loads((DATA / "data_index_2026-12-10_post.json").read_text())[sym]
    return Bars.from_rows(sym, [(date.fromisoformat(r[0]), *r[1:]) for r in rows])


def test_same_day_index_bar_is_provisional_until_the_next_morning() -> None:
    dec10 = date(2026, 12, 10)
    assert index_volume_provisional(dec10, datetime(2026, 12, 10, 22, 49, tzinfo=UTC))
    assert index_volume_provisional(dec10, datetime(2026, 12, 11, 0, 22, tzinfo=UTC))
    assert not index_volume_provisional(dec10, datetime(2026, 12, 11, 13, 38, tzinfo=UTC))


def test_down_day_on_provisional_volume_is_pending_not_cleared() -> None:
    b = _index("^GSPC")
    assert b.dates[-1] == date(2026, 12, 10)
    s = analyze_index(b, "S&P 500", volume_provisional=True)
    assert s.volume_provisional
    assert "DISTRIBUTION_DAY_PENDING" in s.events_today
    assert "DISTRIBUTION_DAY" not in s.events_today
    assert s.dd_count == 1  # 12/07 only; 12/10 waits for final volume


def test_final_volume_settles_the_pending_distribution_day() -> None:
    b = _index("^GSPC")
    v = b.volume.copy()
    v[-1] = 5.9e9  # a final figure above 12/09's 5.41B
    final = Bars(b.symbol, b.dates, b.open, b.high, b.low, b.close, v)
    s = analyze_index(final, "S&P 500")
    assert not s.volume_provisional
    assert "DISTRIBUTION_DAY" in s.events_today
    assert s.dd_count == 2


def test_paper_dd_prediction_waits_for_final_volume_then_is_graded() -> None:
    b = _index("^GSPC")
    log = {"account": {"start": 1e5, "cash": 1e5, "realized": 0.0}, "positions": [], "days": [{
        "date": "2026-12-10", "ideas": [], "plans": [], "predictions": [
            {"id": "dd:S&P 500", "kind": "market", "text": "S&P 500 distribution day today",
             "predicted": "yes", "actual": None, "correct": None}]}]}
    s = analyze_index(b, "S&P 500", volume_provisional=True)
    paper.grade_day(log, "2026-12-10", s.state.value, False, {"S&P 500": s}, {})
    p = log["days"][0]["predictions"][0]
    assert p["correct"] is None and "pending" in p["actual"]
    v = b.volume.copy()
    v[-1] = 5.9e9
    nxt = Bars(b.symbol, b.dates, b.open, b.high, b.low, b.close, v)
    same_evening = datetime(2026, 12, 10, 23, 0, tzinfo=UTC)
    assert paper.settle_pending_dd(log, {"S&P 500": nxt}, same_evening) == 0
    n = paper.settle_pending_dd(log, {"S&P 500": nxt}, datetime(2026, 12, 11, 13, 38, tzinfo=UTC))
    assert n == 1
    assert p["actual"] == "yes" and p["correct"] is True
    assert log["days"][0]["score"]["graded"] == 1


# --- 2026-12-28: "no" was found inside "buyable NOw", so IBD's buy calls counted as "no buy" ---


def test_ibd_buyable_now_counts_as_a_buy_call(tmp_path: Path) -> None:
    f = tmp_path / "ibd_log.json"
    stored = {"ticker": "X", "ibd_call": "buyable now", "engine_verdict": "no", "agree": True,
              "reason": None, "suggested_reason": "base read"}
    f.write_text(json.dumps([{"date": "2026-12-01", "stocks": [stored]}]))
    (row,) = ibd_log.load(f)[0]["stocks"]
    assert row["agree"] is False and row["reason"] == "base read"  # old rows correct themselves


@pytest.mark.parametrize(("call", "buy"), [
    ("buyable now", True), ("early entry", True), ("buy (breakout to all-time high)", True),
    ("actionable (trade only)", True), ("actionable (cup base, no handle)", True),
    ("added on the 21-day line", True), ("buyable now, not extended", True),
    ("watch", False), ("watchlist", False), ("watch (could buy a pullback)", False),
    ("not actionable", False), ("not yet buyable", False), ("don't buy", False), ("no", False),
    ("avoid", False), ("selling into strength", False), ("extended", False), (None, None),
])
def test_ibd_calls_are_read_as_whole_words(call: str | None, buy: bool | None) -> None:
    assert ibd_log._ibd_says_buy(call) is buy
