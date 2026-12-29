"""Pure numeric indicators over chronological (oldest-first) numpy arrays."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

Arr = NDArray[np.float64]


def sma(x: Arr, n: int) -> Arr:
    """Simple moving average; NaN until ``n`` observations exist."""
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    c = np.cumsum(np.insert(x.astype(float), 0, 0.0))
    out[n - 1 :] = (c[n:] - c[:-n]) / n
    return out


def vol_mean(v: Arr) -> float:
    """Average volume over the days whose volume is known (NaN = unknown); NaN if none is."""
    k = v[np.isfinite(v)]
    return float(np.mean(k)) if len(k) else float("nan")


def vol_sma(v: Arr, n: int) -> Arr:
    """``sma`` for volume: each average uses the days in its window whose volume is known."""
    known = np.isfinite(v)
    if known.all():
        return sma(v, n)
    total, share = sma(np.where(known, v, 0.0), n), sma(known.astype(float), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(share > 0, total / share, np.nan)


def ema(x: Arr, n: int) -> Arr:
    """Exponential moving average seeded with the first ``n``-period SMA."""
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    k = 2.0 / (n + 1.0)
    e = float(np.mean(x[:n]))
    out[n - 1] = e
    for i in range(n, len(x)):
        e = float(x[i]) * k + e * (1.0 - k)
        out[i] = e
    return out


def rsi(x: Arr, n: int = 14) -> Arr:
    """Wilder RSI."""
    out = np.full(len(x), np.nan)
    if len(x) <= n:
        return out
    d = np.diff(x.astype(float))
    gain = np.where(d > 0, d, 0.0)
    loss = np.where(d < 0, -d, 0.0)
    ag = float(np.mean(gain[:n]))
    al = float(np.mean(loss[:n]))
    out[n] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    for i in range(n, len(d)):
        ag = (ag * (n - 1) + gain[i]) / n
        al = (al * (n - 1) + loss[i]) / n
        out[i + 1] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def pct_change(x: Arr, lag: int) -> float:
    """Return over ``lag`` sessions ending at the last bar (NaN if too short)."""
    if len(x) <= lag or x[-1 - lag] <= 0:
        return float("nan")
    return float(x[-1] / x[-1 - lag] - 1.0)


def slope_up(series: Arr, lookback: int) -> bool:
    """True if the last value is above the value ``lookback`` bars earlier."""
    if len(series) <= lookback:
        return False
    a, b = series[-1], series[-1 - lookback]
    return bool(np.isfinite(a) and np.isfinite(b) and a > b)


def up_down_volume_ratio(close: Arr, volume: Arr, n: int = 50) -> float:
    """Sum of volume on up days / sum on down days over the last ``n`` sessions.

    IBD's classic Up/Down Volume ratio — used here as the *proxy* for the
    Accumulation/Distribution Rating (which is proprietary). A day of unknown volume counts for neither.
    """
    if len(close) < n + 1:
        return float("nan")
    ch = np.diff(close[-(n + 1) :])
    v = volume[-n:]
    up = float(np.nansum(v[ch > 0]))
    dn = float(np.nansum(v[ch < 0]))
    return up / dn if dn > 0 else float("inf")


def ud_grade(ratio: float) -> str:
    """Map the up/down-volume ratio onto an A–E grade (proxy for Acc/Dist)."""
    if not np.isfinite(ratio):
        return "A" if ratio == float("inf") else "?"
    if ratio >= 1.5:
        return "A"
    if ratio >= 1.2:
        return "B"
    if ratio >= 0.9:
        return "C"
    if ratio >= 0.7:
        return "D"
    return "E"


def ibd_style_rs_raw(close: Arr) -> float:
    """IBD-style weighted 12-month performance (latest quarter double-weighted).

    0.4·r(63) + 0.2·r(126) + 0.2·r(189) + 0.2·r(252). Percentile-ranking this
    across a universe gives the RS Rating *proxy*.
    """
    r = [pct_change(close, n) for n in (63, 126, 189, 252)]
    if any(not np.isfinite(v) for v in r):
        # Young listings: use what's available, renormalised.
        avail = [(w, v) for w, v in zip((0.4, 0.2, 0.2, 0.2), r, strict=True) if np.isfinite(v)]
        if not avail:
            return float("nan")
        tw = sum(w for w, _ in avail)
        return sum(w * v for w, v in avail) / tw
    return 0.4 * r[0] + 0.2 * r[1] + 0.2 * r[2] + 0.2 * r[3]


def percentile_ranks(values: dict[str, float]) -> dict[str, int]:
    """Rank finite values 1–99 (99 = best). Non-finite → 0."""
    finite = sorted((v, k) for k, v in values.items() if np.isfinite(v))
    n = len(finite)
    out = dict.fromkeys(values, 0)
    for i, (_, k) in enumerate(finite):
        out[k] = 1 if n == 1 else round(1 + 98 * i / (n - 1))
    return out
