"""Regression tests built from real misses (real prices, no network)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from canslim.bars import Bars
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
