"""Unit tests for the CAN SLIM engine (synthetic data, no network)."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pytest

from canslim.bars import Bars
from canslim.fundamentals import Fundamentals
from canslim.indicators import ema, percentile_ranks, rsi, sma, ud_grade
from canslim.market import Regime, analyze_index, combine
from canslim.scoring import score_long, size_for
from canslim.technicals import Base, StockTech, find_base


def make_bars(close: list[float], vol: list[float] | None = None, spread: float = 0.01) -> Bars:
    c = np.array(close, dtype=float)
    v = np.array(vol if vol is not None else [1e6] * len(c), dtype=float)
    d0 = date(2024, 1, 1)
    dates = [d0 + timedelta(days=i) for i in range(len(c))]
    return Bars("TEST", dates, c, c * (1 + spread), c * (1 - spread), c, v)


def test_sma_ema_rsi_basics() -> None:
    x = np.arange(1, 31, dtype=float)
    assert sma(x, 5)[-1] == pytest.approx(28.0)
    assert np.isnan(sma(x, 5)[3])
    assert ema(x, 10)[-1] < x[-1]
    assert rsi(x, 14)[-1] == pytest.approx(100.0)


def test_percentile_ranks_and_grades() -> None:
    r = percentile_ranks({"a": 0.1, "b": 0.5, "c": -0.2, "d": float("nan")})
    assert r["b"] == 99 and r["c"] == 1 and r["d"] == 0
    assert ud_grade(1.6) == "A" and ud_grade(1.25) == "B" and ud_grade(0.5) == "E"


def _uptrend_then_correction_then_ftd(
    ftd_gain: float, ftd_vol_up: bool, ftd_vol: float | None = None,
) -> Bars:
    close = list(np.linspace(100, 160, 240))            # steady uptrend
    vol = [1e6] * 240
    # correction: 8 distribution days, ~15% decline
    for _ in range(12):
        close.append(close[-1] * 0.985)
        vol.append(vol[-1] * 1.05)
    low_close = close[-1]
    # rally attempt: day1..day3 small gains on lower volume
    for _ in range(3):
        close.append(close[-1] * 1.004)
        vol.append(9.5e5)
    # day 4: candidate FTD
    close.append(close[-1] * (1 + ftd_gain))
    vol.append(ftd_vol if ftd_vol is not None else (1.0e6 if ftd_vol_up else 9e5))
    assert close[-1] > low_close
    return make_bars(close, vol)


def test_follow_through_day_confirms_uptrend() -> None:
    s = analyze_index(_uptrend_then_correction_then_ftd(0.02, True), "X")
    assert s.state in (Regime.UPTREND, Regime.POWER_UPTREND, Regime.UNDER_PRESSURE)
    assert s.ftd_date is not None
    assert "FOLLOW_THROUGH_DAY" in s.events_today


def test_no_ftd_on_lower_volume_or_small_gain() -> None:
    a = analyze_index(_uptrend_then_correction_then_ftd(0.02, False), "X")
    b = analyze_index(_uptrend_then_correction_then_ftd(0.008, True), "X")
    for s in (a, b):
        assert s.state in (Regime.CORRECTION, Regime.DOWNTREND)
        assert s.rally_day == 4
        assert s.ftd_date is None


def test_ftd_in_spirit_on_holiday_half_session() -> None:
    s = analyze_index(_uptrend_then_correction_then_ftd(0.02, False, ftd_vol=4e5), "X")
    assert s.ftd_date is not None
    assert "FOLLOW_THROUGH_DAY_IN_SPIRIT" in s.events_today
    assert any("in spirit" in n for n in s.ftd_quality_notes)
    weak = analyze_index(_uptrend_then_correction_then_ftd(0.012, False, ftd_vol=4e5), "X")
    assert weak.ftd_date is None


def test_combine_ftd_on_either_index_confirms() -> None:
    up = analyze_index(_uptrend_then_correction_then_ftd(0.02, True), "A")
    dn = analyze_index(_uptrend_then_correction_then_ftd(0.008, True), "B")
    assert combine([up, dn]) in (Regime.UPTREND, Regime.POWER_UPTREND)


def test_flat_base_detected_with_pivot() -> None:
    close = list(np.linspace(50, 100, 150))            # +100% prior uptrend
    close += [100 - 6 * abs(np.sin(i / 5)) for i in range(40)]  # ~6% deep, 8 wks
    b = make_bars(close, spread=0.005)
    base = find_base(b)
    assert base is not None
    assert base.kind == "flat-base"
    assert base.pivot == pytest.approx(b.high[149] + 0.10, abs=0.02)
    assert base.depth_pct <= 15


def test_cup_with_handle_detected() -> None:
    up = list(np.linspace(40, 100, 150))
    cup = [100 - 25 * np.sin(np.pi * i / 50) for i in range(51)]  # 25% deep, ~10 wks
    rise = list(np.linspace(cup[-1], 97, 10))
    handle = list(np.linspace(97, 91, 8))                         # ~6% handle
    b = make_bars(up + cup + rise + handle, spread=0.004)
    base = find_base(b)
    assert base is not None
    assert base.kind == "cup-with-handle"
    assert base.handle_depth_pct is not None and 3 < base.handle_depth_pct < 15
    assert base.pivot < base.left_high + 0.2


def test_too_deep_is_rejected() -> None:
    close = [*np.linspace(50, 100, 150), *np.linspace(100, 50, 30), *np.linspace(50, 60, 20)]
    assert find_base(make_bars(close)) is None


def test_sizing_tiers_and_risk_cap() -> None:
    full = size_for(9, 100.0, 100_000)
    med = size_for(7, 100.0, 100_000)
    small = size_for(5, 100.0, 100_000)
    assert full and med and small
    assert (full.tier, med.tier, small.tier) == ("FULL", "MEDIUM", "STARTER")
    assert full.stop == pytest.approx(93.0) and full.stop_max == pytest.approx(92.0)
    assert full.risk_pct_of_capital <= 1.0
    assert size_for(4, 100.0, 100_000) is None
    short = size_for(9, 100.0, 100_000, short=True)
    assert short and short.stop == pytest.approx(107.0)


def test_close_below_ftd_line_in_sand_means_under_pressure() -> None:
    b = _uptrend_then_correction_then_ftd(0.02, True)
    close = [*b.close, b.close[-1] * 0.97]  # undercut the FTD's low, stay above rally low
    vol = [*b.volume, 8e5]
    s = analyze_index(make_bars(close, vol), "X")
    assert s.state == Regime.UNDER_PRESSURE
    assert "FTD_LINE_IN_SAND_BROKEN" in s.events_today
    assert any("BROKEN" in n for n in s.ftd_quality_notes)


def test_unverified_earnings_are_never_buyable() -> None:
    base = Base("flat-base", date(2024, 1, 1), 6, 10, 100.1, 100, 90, None, True, 50)
    t = StockTech("X", date(2024, 3, 1), 101, 2, 3e6, 1e6, 3, 98, 95, 80, True, True, 60,
                  102, 1, 6, 1, True, True, False, base, "BREAKOUT", date(2024, 3, 1), 3.0)
    unknown = score_long(t, Fundamentals("X", error="foreign filer"), 95, 1.6, "A", True, "g", 1e5)
    assert not unknown.actionable and "unverified" in unknown.reason
    good = Fundamentals("X", q_eps_yoy=[30, 40, 60], q_rev_yoy=[25, 25, 30],
                        annual_growth=[None, 30, 35, 40])
    ok = score_long(t, good, 95, 1.6, "A", True, "g", 1e5)
    assert ok.actionable and ok.sizing is not None


@pytest.mark.parametrize(
    ("text", "eps", "yoy"),
    [
        ("GAAP Diluted EPS of $0.79, up 61% ● Adjusted Diluted EPS of $0.80, up 74% vs prior year",
         0.80, 74),
        ("Net income – Non-GAAP 6,679 6,312 6% Earnings per share – Non-GAAP (1) 7.48 7.02 7% (1)",
         7.48, None),
        ("GAAP and non-GAAP earnings per diluted share were $2.70 and $2.68, respectively.",
         2.68, None),
        ("Diluted earnings per share was $0.50 per share on a GAAP basis. "
         "Adjusted diluted earnings per share "
         "(diluted earnings per share calculated with adjusted net income) were $1.21. "
         "Adjusted diluted earnings per share $3.50-3.55 $3.82-3.86", 1.21, None),
        ("Non-GAAP net income / earnings per share $ 3,471 $ 2.09 $ 2,760 $ 1.66 $ 1,965 $ 1.20",
         2.09, None),
        ("adjusted net earnings of $1.11 billion, or $4.84 per diluted share, for the quarter",
         4.84, None),
        ("Non-GAAP EPS of $0.88, up 35% year-over-year", 0.88, 35),
    ],
)
def test_release_eps_parsing(text: str, eps: float, yoy: float | None) -> None:
    from canslim.adjusted_eps import parse_release  # noqa: PLC0415

    got, got_yoy, _, _ = parse_release(text)
    assert got == pytest.approx(eps)
    assert got_yoy == (pytest.approx(yoy) if yoy is not None else None)


def test_yoy_prefers_year_ago_column_and_detects_split() -> None:
    from canslim.adjusted_eps import ReleaseEPS, yoy_growth  # noqa: PLC0415

    rels = [ReleaseEPS("2026-11-20", 0.34, None, [0.24], ""),
            ReleaseEPS("2025-11-20", 0.96, None, [], "")]  # pre-split figure (4:1)
    g, how = yoy_growth(rels, 0)
    assert g == pytest.approx(41.67, abs=0.1)
    assert "split 1:4" in how


def test_size_band_scales_with_signal_strength() -> None:
    weak = size_for(9, 100.0, 100_000, quintile=1)
    strong = size_for(9, 100.0, 100_000, quintile=5)
    mid = size_for(7, 100.0, 100_000, quintile=None)
    assert weak and strong and mid
    assert weak.size_pct == pytest.approx(8.0)       # bottom of the 8-12% FULL band
    assert strong.size_pct <= 1.0 / 0.07 + 1e-9      # 1% risk cap binds before 12%
    assert strong.size_pct > weak.size_pct
    assert mid.size_pct == pytest.approx(6.0)        # MEDIUM band midpoint without a model


def test_calibration_never_extrapolates() -> None:
    from canslim.model import calibrated  # noqa: PLC0415

    m = {"calibration": {"logit_range": [-2.0, -0.5], "hit": [1.0, 0.0],
                         "win": [0.0, 0.0], "ret": [1.0, 0.0]}}
    lo = calibrated(m, 0.001)[0]
    hi = calibrated(m, 0.999)[0]
    assert lo == pytest.approx(100 / (1 + math.exp(2.0)))
    assert hi == pytest.approx(100 / (1 + math.exp(0.5)))
