"""Volume-confirmed bearish trend research library.

Every rule here is mechanical. Conventions (documented in REPORT.md):
  * Signals are computed on the CLOSE of day t using data <= t only.
  * Entries and signal-based exits fill at the OPEN of day t+1.
  * Prices: Yahoo split-adjusted OHLC (not dividend-adjusted). Dividends are
    handled explicitly as cash flows (shorts PAY dividends whose ex-date falls
    inside the holding period).
  * Short P&L is per share: entry_fill - exit_fill - dividends - borrow.
  * R = 2 x ATR14 (Wilder) frozen at the signal-day close.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)

TICKERS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
ETFS = {"SPY", "QQQ"}

# Chronological splits (by SIGNAL date). Fixed before any results were seen.
PERIODS = {
    "presample": ("2007-01-01", "2014-12-31"),  # untouched holdout #2 (backward, incl. 2008)
    "train": ("2015-01-01", "2020-12-31"),
    "valid": ("2021-01-01", "2022-12-31"),
    "test": ("2023-01-01", "2026-12-31"),       # untouched holdout #1 (forward)
}


# ───────────────────────────── data ─────────────────────────────
def load(sym: str) -> pd.DataFrame:
    d = pd.read_csv(DATA / f"{sym}.csv", parse_dates=["date"]).set_index("date")
    d = d[["open", "high", "low", "close", "volume", "adjclose"]].astype(float)
    dv = DATA / f"{sym}_div.csv"
    d["div"] = 0.0
    if dv.exists():
        divs = pd.read_csv(dv, parse_dates=["date"]).groupby("date")["dividend"].sum()
        divs = divs[divs.index.isin(d.index)]
        d.loc[divs.index, "div"] = divs.values
    return d


def load_aux() -> tuple[pd.Series, pd.Series]:
    vix = pd.read_csv(DATA / "VIX.csv", parse_dates=["date"]).set_index("date")["close"].ffill()
    irx = pd.read_csv(DATA / "IRX.csv", parse_dates=["date"]).set_index("date")["close"].ffill()
    return vix, irx / 100.0  # IRX quoted in percent (13-week T-bill discount yield)


# ─────────────────────────── indicators ──────────────────────────
def sma(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=n).mean()


def ema(x: pd.Series, n: int) -> pd.Series:
    # Same recursion as thinkScript ExpAverage (alpha = 2/(n+1)).
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def wilder(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def add_indicators(d: pd.DataFrame, spy_close: pd.Series) -> pd.DataFrame:
    d = d.copy()
    c, h, l, o, v = d.close, d.high, d.low, d.open, d.volume
    d["sma21"], d["sma50"], d["sma200"] = sma(c, 21), sma(c, 50), sma(c, 200)
    d["ema21"], d["ema50"] = ema(c, 21), ema(c, 50)
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    d["atr"] = wilder(tr, 14)
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr_w = wilder(tr, 14)
    pdi = 100 * wilder(pd.Series(pdm, index=d.index), 14) / atr_w
    ndi = 100 * wilder(pd.Series(ndm, index=d.index), 14) / atr_w
    dx = 100 * (pdi - ndi).abs() / (pdi + ndi)
    d["adx"] = wilder(dx, 14)
    # Relative volume vs PRIOR 20 sessions (today excluded from its own baseline).
    d["rvol"] = v / v.rolling(20, min_periods=20).mean().shift(1)
    rng = (h - l).replace(0, np.nan)
    d["clv"] = ((c - l) / rng).fillna(0.5)  # 0 = closed on low, 1 = closed on high
    sc = spy_close.reindex(d.index)
    for n in (5, 10, 20):
        d[f"rs{n}"] = c.pct_change(n) - sc.pct_change(n)
    d["ext_atr"] = (d.ema21 - c) / d.atr  # >0 means price below 21 EMA, in ATRs
    d["low5_prev"] = l.rolling(5).min().shift(1)
    return d


# ───────────────────────────── signals ───────────────────────────
MA_PAIRS = {
    "SMA21/SMA50": ("sma21", "sma50"),
    "EMA21/SMA50": ("ema21", "sma50"),
    "EMA21/EMA50": ("ema21", "ema50"),
}


def cross_below(fast: pd.Series, slow: pd.Series) -> pd.Series:
    return (fast < slow) & (fast.shift(1) >= slow.shift(1))


def cross_above(fast: pd.Series, slow: pd.Series) -> pd.Series:
    return (fast > slow) & (fast.shift(1) <= slow.shift(1))


def filters(d: pd.DataFrame, sym: str) -> dict[str, pd.Series]:
    f = {
        "F1_sma50_declining": d.sma50 < d.sma50.shift(5),
        "F2_below_sma200": d.close < d.sma200,
        "F4_bear_candle_bottom30": (d.close < d.open) & (d.clv <= 0.30),
    }
    for x in (1.1, 1.2, 1.5, 2.0):
        f[f"F3_rvol>={x}"] = d.rvol >= x
    for n in (5, 10, 20):
        # Not applicable to SPY (relative to itself) -> passes (documented).
        f[f"F5_rs{n}<0"] = (d[f"rs{n}"] < 0) if sym != "SPY" else pd.Series(True, index=d.index)
    for x in (20, 25):
        f[f"F6_adx>{x}"] = d.adx > x
    for x in (1.5, 2.0, 2.5):
        f[f"F7_ext<={x}ATR"] = d.ext_atr <= x
    return f


def bear_state(d: pd.DataFrame) -> pd.Series:
    return d.ema21 < d.sma50


def entries(d: pd.DataFrame) -> dict[str, pd.Series]:
    bs = bear_state(d)
    established = (bs.rolling(10).sum() == 10) & (d.sma50 < d.sma50.shift(5))
    touch = d.high >= d.ema21 - 0.25 * d.atr
    reject = d.close < d.ema21
    return {
        "A_cross": cross_below(d.ema21, d.sma50),
        "B_break5_in_bear": bs & (d.close < d.low5_prev),
        "B_break5_unconditional": d.close < d.low5_prev,
        "C_pullback_strict": established & touch & reject & (d.close < d.open) & (d.clv <= 0.30) & (d.rvol >= 1.2),
        "C_pullback_relaxed": established & touch & reject & (d.close < d.open) & (d.clv <= 0.50) & (d.rvol >= 1.0),
    }


# ───────────────────────────── engine ────────────────────────────
@dataclass
class Costs:
    slip_etf_bps: float = 2.0     # per side, incl. half-spread
    slip_stock_bps: float = 5.0   # per side, incl. half-spread
    borrow_annual: float = 0.003  # easy-to-borrow general collateral fee (assumption)
    commission: float = 0.0       # per-share commission $ (most US brokers: 0)

    def slip(self, sym: str) -> float:
        return (self.slip_etf_bps if sym in ETFS else self.slip_stock_bps) / 1e4


def _exit_signal(d: pd.DataFrame, kind: str) -> np.ndarray:
    if kind == "A":
        return cross_above(d.ema21, d.sma50).values
    if kind == "B":
        return (d.close > d.sma50).values
    return np.zeros(len(d), dtype=bool)


def simulate(d: pd.DataFrame, sym: str, entry: pd.Series, exit_kind: str,
             costs: Costs = Costs(), start: str | None = None, end: str | None = None,
             stop_atr: float = 2.0, target_atr: float = 4.0, trail_atr: float = 2.5,
             partial_atr: float = 2.0, exit_sig: pd.Series | None = None) -> pd.DataFrame:
    """One position at a time per ticker. Short side. Returns a trade table."""
    O, H, L, C = (d[k].values for k in ("open", "high", "low", "close"))
    atr, div = d.atr.values, d["div"].values
    idx = d.index
    sig = entry.fillna(False).values.astype(bool)
    in_win = np.ones(len(d), bool)
    if start: in_win &= idx >= pd.Timestamp(start)
    if end: in_win &= idx <= pd.Timestamp(end)
    xs = exit_sig.fillna(False).values.astype(bool) if exit_sig is not None else _exit_signal(d, exit_kind)
    slip = costs.slip(sym)
    trades = []
    n = len(d)
    t = 0
    while t < n - 1:
        if not (sig[t] and in_win[t] and np.isfinite(atr[t])):
            t += 1
            continue
        e = t + 1
        A = atr[t]
        px_e = O[e] * (1 - slip)            # short sale fill
        stop = px_e + stop_atr * A
        tgt = px_e - target_atr * A
        ptgt = px_e - partial_atr * A
        ll = np.inf
        legs = []                            # (fraction, exit_price, index, reason)
        remaining = 1.0
        x = None
        path_hi, path_lo = O[e], O[e]
        for i in range(e, n):
            o, h, l, c = O[i], H[i], L[i], C[i]
            if exit_kind in ("C", "D", "E"):
                # gap through levels at the open (i == e: open is our fill, no gap)
                if i > e and o >= stop:
                    legs.append((remaining, o, i, "stop_gap")); remaining = 0; x = i; break
                if exit_kind == "C" and i > e and o <= tgt:
                    legs.append((remaining, o, i, "target_gap")); remaining = 0; x = i; break
                if exit_kind == "E" and remaining == 1.0 and i > e and o <= ptgt:
                    legs.append((0.5, o, i, "partial_gap")); remaining = 0.5
                # intrabar: CONSERVATIVE -> stop assumed first when both touched
                if h >= stop:
                    legs.append((remaining, max(stop, o), i, "stop")); remaining = 0; x = i
                    path_hi = max(path_hi, stop); path_lo = min(path_lo, l)
                    break
                if exit_kind == "C" and l <= tgt:
                    legs.append((remaining, tgt, i, "target")); remaining = 0; x = i
                    path_lo = min(path_lo, tgt); path_hi = max(path_hi, h)
                    break
                if exit_kind == "E" and remaining == 1.0 and l <= ptgt:
                    legs.append((0.5, ptgt, i, "partial")); remaining = 0.5
            path_hi, path_lo = max(path_hi, h), min(path_lo, l)
            if exit_kind in ("D", "E"):
                ll = min(ll, l)
                stop = min(stop, ll + trail_atr * A)   # applies from next bar
            if exit_kind in ("A", "B", "SIG") and xs[i] and i + 1 < n:
                legs.append((remaining, O[i + 1], i + 1, "signal")); remaining = 0; x = i + 1
                path_hi, path_lo = max(path_hi, O[i + 1]), min(path_lo, O[i + 1])
                break
        if x is None:  # still open at end of data -> mark at last close
            legs.append((remaining, C[n - 1], n - 1, "open_eod")); x = n - 1
        gross = sum(f * (px_e - p * (1 + slip)) for f, p, _, _ in legs)
        # dividends owed while short: ex-dates in (e, exit_idx]; weighted by fraction still short
        frac = 1.0
        leg_sorted = sorted(legs, key=lambda z: z[2])
        div_paid = 0.0
        k = 0
        for j in range(e + 1, x + 1):
            while k < len(leg_sorted) and leg_sorted[k][2] < j:
                frac -= leg_sorted[k][0]; k += 1
            # a leg exiting AT bar j (open or intrabar) still owes j's ex-div if j is ex-date
            if div[j] > 0:
                div_paid += max(frac, 0) * div[j]
        days = (idx[x] - idx[e]).days
        borrow = costs.borrow_annual * px_e * max(days, 1) / 360.0
        pnl = gross - div_paid - borrow - 2 * costs.commission
        R = stop_atr * A
        trades.append({
            "ticker": sym, "signal_date": idx[t], "entry_date": idx[e], "exit_date": idx[x],
            "entry_px": px_e, "exit_px_avg": sum(f * p for f, p, _, _ in legs),
            "atr_entry": A, "R_dollars": R, "bars_held": x - e + 1, "cal_days": days,
            "exit_reason": "+".join(z[3] for z in legs),
            "gross_ps": gross, "div_ps": div_paid, "borrow_ps": borrow, "pnl_ps": pnl,
            "ret": pnl / px_e, "R": pnl / R,
            "mfe_R": (px_e - path_lo) / R, "mae_R": (path_hi - px_e) / R,
            "mfe_pct": (px_e - path_lo) / px_e, "mae_pct": (path_hi - px_e) / px_e,
            "open_at_end": x == n - 1 and legs[-1][3] == "open_eod",
            # legs: [fraction, raw exit price (pre-slippage), exit date] for the portfolio layer
            "legs": json.dumps([[f, float(p), str(idx[j].date())] for f, p, j, _ in legs]),
        })
        t = x if x > t else t + 1  # next signal can fire on/after exit bar's close
    return pd.DataFrame(trades)


# ─────────────────────────── event study ─────────────────────────
def event_study(d: pd.DataFrame, sig: pd.Series, horizons=(5, 10, 20, 40),
                mfe_h: int = 20) -> pd.DataFrame:
    """Forward SHORT returns from next open; independent of positions (gross, no costs)."""
    O, H, L, C, A = (d[k].values for k in ("open", "high", "low", "close", "atr"))
    hi60 = d.high.rolling(60).max().values
    n = len(d)
    rows = []
    for t in np.flatnonzero(sig.fillna(False).values):
        if t + 1 >= n or not np.isfinite(A[t]):
            continue
        e = t + 1
        r = {"date": d.index[t], "entry_px": O[e], "atr": A[t],
             "dd_from_60d_high_pct": C[t] / hi60[t] - 1,
             "dd_from_60d_high_atr": (hi60[t] - C[t]) / A[t]}
        for h in horizons:
            j = e + h - 1
            r[f"fwd{h}"] = -(C[j] / O[e] - 1) if j < n else np.nan
        j = min(e + mfe_h, n)
        if e + mfe_h <= n:
            r["mfe20_atr"] = (O[e] - L[e:j].min()) / A[t]
            r["mae20_atr"] = (H[e:j].max() - O[e]) / A[t]
        rows.append(r)
    return pd.DataFrame(rows)


# ───────────────────────────── stats ─────────────────────────────
def cluster_boot(x: np.ndarray, clusters: np.ndarray, n_boot: int = 4000,
                 seed: int = 7) -> np.ndarray:
    """Bootstrap of the mean, resampling whole clusters (calendar months of entry)
    to respect cross-ticker clustering of signals in the same selloff."""
    rng = np.random.default_rng(seed)
    u = pd.unique(clusters)
    groups = [x[clusters == g] for g in u]
    sums = np.array([g.sum() for g in groups]); cnts = np.array([len(g) for g in groups])
    k = len(u)
    out = np.empty(n_boot)
    for b in range(n_boot):
        s = rng.integers(0, k, k)
        out[b] = sums[s].sum() / max(cnts[s].sum(), 1)
    return out


def trade_stats(tr: pd.DataFrame, col: str = "R") -> dict:
    if tr is None or len(tr) == 0:
        return {"n": 0}
    x = tr[col].values.astype(float)
    w, l_ = x[x > 0], x[x <= 0]
    cl = pd.to_datetime(tr.entry_date).dt.to_period("M").astype(str).values
    bs = cluster_boot(x, cl)
    se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
    return {
        "n": len(x), "n_clusters": len(pd.unique(cl)),
        "win_rate": len(w) / len(x),
        "avg_win_R": w.mean() if len(w) else np.nan, "avg_loss_R": l_.mean() if len(l_) else np.nan,
        "profit_factor": w.sum() / -l_.sum() if l_.sum() < 0 else np.inf,
        "expectancy_R": x.mean(), "median_R": np.median(x),
        "ci90_lo": np.percentile(bs, 5), "ci90_hi": np.percentile(bs, 95),
        "ci95_lo": np.percentile(bs, 2.5), "ci95_hi": np.percentile(bs, 97.5),
        "p_boot_le0": (bs <= 0).mean(),          # one-sided: P(mean <= 0)
        "t_naive": x.mean() / se if se and se > 0 else np.nan,
        "expectancy_ret": tr.ret.mean(), "avg_bars": tr.bars_held.mean(),
        "mfe_R_med": tr.mfe_R.median(), "mae_R_med": tr.mae_R.median(),
    }


def tag_period(dates: pd.Series) -> pd.Series:
    out = pd.Series("none", index=dates.index)
    for k, (a, b) in PERIODS.items():
        out[(dates >= a) & (dates <= b)] = k
    return out


# ─────────────────────────── regimes ─────────────────────────────
def regimes(spy: pd.DataFrame, vix: pd.Series) -> pd.DataFrame:
    r126 = spy.close.pct_change(126)
    trend = pd.Series("sideways", index=spy.index)
    trend[r126 > 0.10] = "strong_bull"
    trend[r126 < -0.05] = "bear"
    v = vix.reindex(spy.index).ffill()
    vol = pd.Series("normal_vol", index=spy.index)
    vol[v >= 25] = "high_vol"; vol[v < 15] = "low_vol"
    named = pd.Series("", index=spy.index)
    for name, (a, b) in {"GFC_2007_09": ("2007-10-09", "2009-03-09"),
                         "COVID_crash_2020": ("2020-02-19", "2020-03-23"),
                         "bear_2022": ("2022-01-03", "2022-10-12"),
                         "tariff_drawdown_2025": ("2025-02-19", "2025-04-08")}.items():
        named[(spy.index >= a) & (spy.index <= b)] = name
    return pd.DataFrame({"trend_regime": trend, "vol_regime": vol, "named_window": named})


# ──────────────────────── experiment log ─────────────────────────
LOG = OUT / "experiment_log.csv"


def log_experiment(exp_id: str, phase: str, desc: str, config: dict, period: str, stats: dict):
    row = {"exp_id": exp_id, "phase": phase, "description": desc,
           "config": json.dumps(config, sort_keys=True), "period": period}
    row.update({k: (round(v, 6) if isinstance(v, float) else v) for k, v in stats.items()})
    df = pd.DataFrame([row])
    df.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)


def universe() -> dict[str, pd.DataFrame]:
    spy = load("SPY")
    return {s: add_indicators(load(s), spy.close) for s in TICKERS}
