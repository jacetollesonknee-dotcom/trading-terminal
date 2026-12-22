"""Causal session volume profiles built from bars (no trade-level data is free).

Bar-based allocation (labelled APPROXIMATE everywhere): each source bar's volume is
spread uniformly over the tick rows from its low to its high (inclusive). The source
bars can be 1-minute ("P1m") or 15-minute ("P15m") -- the two profile variants.

Value area (RULEBOOK S-1/S-3 baseline): row = 1 tick (0.25); start at the POC (first
maximum = lowest price on ties) and add the single adjacent row with the larger volume
(upper row on ties) until the area holds >= va_pct of session volume.

Causality: the developing profile for 15-minute bar k is computed from source bars whose
start time falls inside 15-minute bars 0..k of the same session, i.e. only data that
exists when bar k closes. The completed profile of a session is its last snapshot and is
only ever used by LATER sessions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

TICK = 0.25


@njit(cache=True)
def _value_area(hist, va_pct):
    n = hist.shape[0]
    total = 0.0
    poc = 0
    best = -1.0
    for i in range(n):
        total += hist[i]
        if hist[i] > best:
            best = hist[i]
            poc = i
    if total <= 0.0:
        return poc, poc, poc
    lo = poc
    hi = poc
    acc = hist[poc]
    target = va_pct * total
    while acc < target:
        up = hist[hi + 1] if hi + 1 < n else -1.0
        dn = hist[lo - 1] if lo - 1 >= 0 else -1.0
        if up < 0 and dn < 0:
            break
        if up >= dn:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += dn
    return poc, lo, hi


@njit(cache=True)
def _session_kernel(lo_row, hi_row, vol, grp, n_groups, n_rows, va_pct):
    """Return (poc, val, vah) row indices after each 15-minute group closes."""
    hist = np.zeros(n_rows)
    out = np.full((n_groups, 3), -1, dtype=np.int64)
    m = lo_row.shape[0]
    for j in range(m):
        w = hi_row[j] - lo_row[j] + 1
        add = vol[j] / w
        for r in range(lo_row[j], hi_row[j] + 1):
            hist[r] += add
        last_of_group = (j == m - 1) or (grp[j + 1] != grp[j])
        if last_of_group:
            p, a, b = _value_area(hist, va_pct)
            out[grp[j], 0] = p
            out[grp[j], 1] = a
            out[grp[j], 2] = b
    return out


def developing_profiles(
    src: pd.DataFrame,
    bars15: pd.DataFrame,
    va_pct: float = 0.70,
    tick: float = TICK,
    rule: str = "15min",
) -> pd.DataFrame:
    """Developing POC/VAL/VAH at the close of every 15-minute bar in `bars15`.

    `src` = source bars (1m or 15m) with a `session` column, indexed by UTC start time.
    Returns a frame aligned to bars15.index with dev_poc, dev_val, dev_vah (prices) and
    the session's final values (prof_poc/val/vah) -- the latter for use by later sessions.
    """
    res = pd.DataFrame(index=bars15.index, columns=["dev_poc", "dev_val", "dev_vah"], dtype=float)
    finals = {}
    src = src.assign(b15=src.index.floor(rule))
    pos15 = pd.Series(np.arange(len(bars15)), index=bars15.index)
    for sess, s in src.groupby("session", sort=True):
        s = s[s["volume"] > 0]
        if s.empty:
            continue
        keys = s["b15"].to_numpy()
        uniq, grp = np.unique(keys, return_inverse=True)
        lo_abs = np.floor(s["low"].to_numpy() / tick + 1e-9).astype(np.int64)
        hi_abs = np.floor(s["high"].to_numpy() / tick + 1e-9).astype(np.int64)
        base = lo_abs.min()
        n_rows = int(hi_abs.max() - base + 1)
        out = _session_kernel(
            lo_abs - base,
            hi_abs - base,
            s["volume"].to_numpy(float),
            grp.astype(np.int64),
            len(uniq),
            n_rows,
            va_pct,
        )
        prices = (out + base) * tick
        uidx = pd.DatetimeIndex(uniq)
        valid = uidx.isin(bars15.index)
        idx = pos15.loc[uidx[valid]].to_numpy()
        # kernel column order is (poc, val, vah) == res column order
        res.iloc[idx, :] = prices[valid]
        finals[sess] = prices[-1]
    # forward-fill developing values within a session for 15m bars with no source bars
    res["session"] = bars15["session"]
    res[["dev_poc", "dev_val", "dev_vah"]] = res.groupby("session")[
        ["dev_poc", "dev_val", "dev_vah"]
    ].ffill()
    fin = pd.DataFrame.from_dict(finals, orient="index", columns=["poc", "val", "vah"])
    fin.index.name = "session"
    return res.drop(columns="session"), fin.sort_index()


def previous_session_levels(bars15: pd.DataFrame, finals: pd.DataFrame) -> pd.DataFrame:
    """Map each bar to the COMPLETED profile of the previous session present in the data."""
    sessions = finals.index.sort_values()
    prev = pd.Series(sessions[:-1], index=sessions[1:])
    p = prev.reindex(bars15["session"].to_numpy()).to_numpy()
    lv = finals.reindex(p)
    return pd.DataFrame(
        {
            "prev_session": p,
            "prev_poc": lv["poc"].to_numpy(),
            "prev_val": lv["val"].to_numpy(),
            "prev_vah": lv["vah"].to_numpy(),
        },
        index=bars15.index,
    )
