"""Performance statistics in R with uncertainty, plus Monte Carlo diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261222)


def max_drawdown(r: np.ndarray) -> float:
    if len(r) == 0:
        return 0.0
    eq = np.r_[0.0, np.cumsum(r)]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def longest_streak(win: np.ndarray, val: bool) -> int:
    best = cur = 0
    for w in win:
        cur = cur + 1 if w == val else 0
        best = max(best, cur)
    return best


def boot_ci(r: np.ndarray, n_boot: int = 4000, alpha: float = 0.05):
    if len(r) < 2:
        return (np.nan, np.nan)
    idx = RNG.integers(0, len(r), (n_boot, len(r)))
    means = r[idx].mean(axis=1)
    return (float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2)))


def summarize(tr: pd.DataFrame, col: str = "R_net") -> dict:
    r = tr[col].to_numpy(float) if len(tr) else np.array([])
    n = len(r)
    if n == 0:
        return {"n": 0}
    win = r > 0
    gains, losses = r[win].sum(), -r[~win].sum()
    lo, hi = boot_ci(r)
    se = r.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    srt = np.sort(r)[::-1]
    top5 = srt[:5].sum()
    return {
        "n": n,
        "win_rate": win.mean(),
        "avg_win_R": r[win].mean() if win.any() else np.nan,
        "avg_loss_R": r[~win].mean() if (~win).any() else np.nan,
        "expectancy_R": r.mean(),
        "exp_ci_lo": lo,
        "exp_ci_hi": hi,
        "t_stat": r.mean() / se if se and se > 0 else np.nan,
        "profit_factor": gains / losses if losses > 0 else np.inf,
        "total_R": r.sum(),
        "max_dd_R": max_drawdown(r),
        "longest_loss_streak": longest_streak(win, False),
        "longest_win_streak": longest_streak(win, True),
        "top5_share_of_total": top5 / r.sum() if r.sum() > 0 else np.nan,
        "exp_ex_top5": srt[5:].mean() if n > 5 else np.nan,
    }


def by_group(tr: pd.DataFrame, key: str) -> pd.DataFrame:
    if not len(tr):
        return pd.DataFrame()
    out = {k: summarize(g) for k, g in tr.groupby(key)}
    return pd.DataFrame(out).T


def monte_carlo(r: np.ndarray, n_sims: int = 10_000, block: int = 5) -> dict:
    """Shuffle (order-only) and stationary block bootstrap (keeps local dependence)."""
    n = len(r)
    if n < 10:
        return {}
    res = {}
    # 1) shuffle: total is invariant, path (drawdown, streaks) is not
    dd = np.empty(n_sims)
    for i in range(n_sims):
        dd[i] = max_drawdown(RNG.permutation(r))
    res["shuffle_maxdd_median"] = float(np.median(dd))
    res["shuffle_maxdd_p95"] = float(np.quantile(dd, 0.95))
    res["shuffle_maxdd_p99"] = float(np.quantile(dd, 0.99))
    # 2) stationary block bootstrap (resamples outcomes AND order)
    p = 1.0 / block
    tot = np.empty(n_sims)
    dd2 = np.empty(n_sims)
    for i in range(n_sims):
        idx = np.empty(n, dtype=int)
        j = RNG.integers(n)
        for k in range(n):
            if k == 0 or RNG.random() < p:
                j = RNG.integers(n)
            else:
                j = (j + 1) % n
            idx[k] = j
        s = r[idx]
        tot[i] = s.sum()
        dd2[i] = max_drawdown(s)
    res.update(
        {
            "boot_p_total_le_0": float(np.mean(tot <= 0)),
            "boot_total_median": float(np.median(tot)),
            "boot_total_p05": float(np.quantile(tot, 0.05)),
            "boot_total_p01": float(np.quantile(tot, 0.01)),
            "boot_maxdd_median": float(np.median(dd2)),
            "boot_maxdd_p95": float(np.quantile(dd2, 0.95)),
            "boot_maxdd_p99": float(np.quantile(dd2, 0.99)),
        }
    )
    return res
