"""Correctness and no-lookahead tests for strategies/gianluca_15m."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("numba")

from strategies.gianluca_15m import data as D
from strategies.gianluca_15m import profile as P
from strategies.gianluca_15m import strategy as S


# ── R-MS-1: transcript examples (1:12:40-1:13:22, 1:20:43, 1:21:12) ─────────
@pytest.mark.parametrize(
    ("o", "h", "l", "c", "expected"),
    [
        (10.0, 13.0, 6.0, 6.0, True),  # red, body 4 > upper wick 3
        (10.0, 16.0, 7.0, 7.0, False),  # red, body 3 < upper wick 6
        (100.0, 156.0, 84.0, 84.0, False),  # NQ: body 16, wick 56 -> invalid
        (100.0, 124.0, 46.0, 46.0, True),  # NQ: body 54, wick 24 -> valid
        (10.0, 13.0, 7.0, 7.0, False),  # tie body 3 == wick 3 -> invalid ("higher")
    ],
)
def test_valid_candle_examples(o, h, l, c, expected):
    got = S.valid_candle(np.array([o]), np.array([h]), np.array([l]), np.array([c]))[0]
    assert bool(got) is expected


def test_value_area_simple():
    hist = np.array([1.0, 1.0, 10.0, 5.0, 1.0, 0.5])
    poc, lo, hi = P._value_area(hist, 0.70)
    assert poc == 2
    # 70% of 18.5 = 12.95 -> POC(10) + row3(5) = 15 >= 12.95
    assert (lo, hi) == (2, 3)


def _synthetic_minutes(n_sessions=12, seed=7):
    rng = np.random.default_rng(seed)
    idx = []
    start = pd.Timestamp("2025-03-02 23:00", tz="UTC")  # Sunday 18:00 ET (EST)
    day = start
    for _ in range(n_sessions):
        idx.append(pd.date_range(day, periods=23 * 60, freq="1min"))
        day = day + pd.Timedelta(days=1)
        while day.tz_convert(D.ET).dayofweek == 5:
            day += pd.Timedelta(days=1)
    idx = idx[0].append(idx[1:])
    steps = rng.normal(0, 2.0, len(idx)).cumsum()
    close = 20000 + np.round(steps / 0.25) * 0.25
    open_ = np.r_[close[0], close[:-1]]
    hi = np.maximum(open_, close) + rng.integers(0, 6, len(idx)) * 0.25
    lo = np.minimum(open_, close) - rng.integers(0, 6, len(idx)) * 0.25
    vol = rng.integers(1, 400, len(idx)).astype(float)
    df = pd.DataFrame(
        {"open": open_, "high": hi, "low": lo, "close": close, "volume": vol}, index=idx
    )
    return D.add_session(df)


def _market(m1):
    b15 = D.resample(m1)
    dev1, fin1 = P.developing_profiles(m1, b15)
    dev15, fin15 = P.developing_profiles(b15, b15)
    prof = {
        "P1m": (dev1, P.previous_session_levels(b15, fin1)),
        "P15m": (dev15, P.previous_session_levels(b15, fin15)),
    }
    return S.Market(b15, m1, prof, "synthetic"), dev1, b15


def test_truncation_invariance_profiles_structure_and_trades():
    """Nothing computed at or before time t may change when data after t is removed."""
    m1 = _synthetic_minutes()
    full, dev_full, b_full = _market(m1)
    cut = b_full.index[len(b_full) * 2 // 3]
    trunc, dev_tr, b_tr = _market(m1[m1.index < cut + pd.Timedelta(minutes=15)])
    common = b_tr.index[b_tr.index <= cut]
    pd.testing.assert_frame_equal(dev_full.loc[common], dev_tr.loc[common])
    for lvl in ("4a", "4b"):
        pd.testing.assert_frame_equal(full.struct[lvl].loc[common], trunc.struct[lvl].loc[common])
    for side in ("long", "short"):
        for tt in ("a", "b"):
            cfg = S.Config(side=side, trend_test=tt, distance_pts=1.5)
            tf, _ = S.run(full, cfg)
            tt_, _ = S.run(trunc, cfg)
            if len(tf):
                tf = tf[tf["exit_ts"] < cut]
            if len(tt_):
                tt_ = tt_[tt_["exit_ts"] < cut]
            assert len(tf) == len(tt_)
            if len(tf):
                np.testing.assert_allclose(tf["R_net"].to_numpy(), tt_["R_net"].to_numpy())


def test_previous_session_levels_come_from_prior_session_only():
    m1 = _synthetic_minutes(n_sessions=4)
    b15 = D.resample(m1)
    _, fin = P.developing_profiles(m1, b15)
    prev = P.previous_session_levels(b15, fin)
    sessions = sorted(b15["session"].unique())
    first = b15["session"] == sessions[0]
    assert prev.loc[first, "prev_vah"].isna().all()
    second = b15["session"] == sessions[1]
    assert (prev.loc[second, "prev_vah"] == fin.loc[sessions[0], "vah"]).all()


REAL = "data/raw/firstrate/NQ_Z26_1min_sample.csv"


@pytest.mark.skipif(not __import__("os").path.exists(REAL), reason="local free-data file absent")
def test_truncation_invariance_on_real_nq():
    m1 = D.add_session(D.load_firstrate(REAL))
    m1 = m1[(m1.session >= "2026-09-11") & (m1.session <= "2026-12-10")]
    full, _, b = _market(m1)
    cut = b.index[len(b) * 3 // 4]
    trunc, _, _ = _market(m1[m1.index < cut + pd.Timedelta(minutes=15)])
    n_checked = 0
    for side in ("long", "short"):
        for tt in ("a", "b"):
            for d in (1.5, 6.0):
                cfg = S.Config(side=side, trend_test=tt, distance_pts=d)
                a, _ = S.run(full, cfg)
                z, _ = S.run(trunc, cfg)
                a = a[a["exit_ts"] < cut] if len(a) else a
                z = z[z["exit_ts"] < cut] if len(z) else z
                assert len(a) == len(z)
                if len(a):
                    np.testing.assert_allclose(a["R_net"].to_numpy(), z["R_net"].to_numpy())
                    n_checked += len(a)
    assert n_checked > 10
