"""Early bearish signal research library (Phase 2). Definitions follow PREREGISTRATION.md."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bearish_trend"))
import lib as L1  # prior study's loaders/indicators (unchanged)

DATA, OUT = HERE / "data", HERE / "outputs"
OUT.mkdir(exist_ok=True)
TICKERS, PERIODS = L1.TICKERS, L1.PERIODS
H = (1, 5, 10, 20)
LOG = OUT / "experiment_log_phase2.csv"


def onset(x: pd.Series) -> pd.Series:
    x = x.fillna(False).astype(bool)
    return x & ~x.shift(1, fill_value=False)


def consec(x: pd.Series, k: int) -> pd.Series:
    return x.fillna(False).astype(int).rolling(k).sum() == k


def _csv(name, col="close"):
    d = pd.read_csv(DATA / name, parse_dates=["date"]).set_index("date")
    return d[col] if col else d


# ───────────────────────── market-level series ─────────────────────────
def market(U: dict) -> pd.DataFrame:
    spy, qqq = U["SPY"], U["QQQ"]
    idx = spy.index
    M = pd.DataFrame(index=idx)
    vix = pd.read_csv(L1.DATA / "VIX.csv", parse_dates=["date"]).set_index("date").close.reindex(idx).ffill()
    vix3m = _csv("VIX3M.csv").reindex(idx).ffill()
    baa = _csv("FRED_BAA10Y.csv", "BAA10Y").reindex(idx).ffill().shift(1)  # 1-day publication lag
    hyg, ief = _csv("HYG.csv").reindex(idx), _csv("IEF.csv").reindex(idx)
    rsp = _csv("RSP.csv").reindex(idx)
    sect = pd.concat({s: _csv(f"{s}.csv").reindex(idx) for s in ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]}, axis=1)
    above = (sect > sect.rolling(50).mean()).sum(axis=1) / 9.0
    sig = {}
    b = pd.read_csv(DATA / "breadth.csv", parse_dates=["date"]).set_index("date").reindex(idx) if (DATA / "breadth.csv").exists() else None
    if b is not None:
        for n in (20, 50, 200):
            sig[f"M_pct_above{n}_x<50"] = onset(b[f"pct_above{n}"] < 50)
        hi = spy.close >= 0.98 * spy.close.rolling(252).max()
        sig["M_breadth_divergence"] = onset(hi & (b.pct_above50 < 50))
        ad = b.ad_line
        sig["M_ADline_x<sma20"] = onset(ad < ad.rolling(20).mean())
        sig["M_ADline_20dlow_while_SPY>sma50"] = onset((ad <= ad.rolling(20).min()) & (spy.close > spy.sma50))
    sig["M_SPY_x<sma20"] = onset(spy.close < L1.sma(spy.close, 20))
    sig["M_SPY_x<sma50"] = onset(spy.close < spy.sma50)
    sig["M_QQQ_x<sma20"] = onset(qqq.close < L1.sma(qqq.close, 20))
    sig["M_QQQ_x<sma50"] = onset(qqq.close < qqq.sma50)
    sig["M_VIX+10%_5d_and_SPY_down5d"] = onset((vix / vix.shift(5) - 1 >= 0.10) & (spy.close.pct_change(5) < 0))
    sig["M_VIX/VIX3M_x>1"] = onset(vix / vix3m >= 1.0)
    sig["M_BAA10Y_+15bp_20d"] = onset(baa - baa.shift(20) >= 0.15)
    r = hyg / ief
    sig["M_HYG/IEF_x<sma50"] = onset(r < r.rolling(50).mean())
    sig["M_sectors_above50_x<50%"] = onset(above < 0.5)
    rr = rsp / spy.close
    sig["M_RSP/SPY_x<sma50"] = onset(rr < rr.rolling(50).mean())
    for k, v in sig.items():
        M[k] = v
    return M


# ───────────────────────── per-ticker signals ─────────────────────────
def signals(d: pd.DataFrame, sym: str, U: dict, M: pd.DataFrame) -> dict[str, pd.Series]:
    c, h, l, o, v, e21 = d.close, d.high, d.low, d.open, d.volume, d.ema21
    s = {}
    dn_e = e21 < e21.shift(1)
    for k in (2, 3, 5):
        s[f"S1_ema21_down_{k}d"] = onset(consec(dn_e, k))
    s["S1_ema21_x<its_prior5d_mean"] = onset(e21 < e21.shift(1).rolling(5).mean())
    s["S1_ema21_slope_neg_while>sma50"] = dn_e & ~dn_e.shift(1, fill_value=False) & (e21 > d.sma50)
    s["S1_close_x<ema21"] = onset(c < e21)
    s["S1_close<prior3dlow"] = c < l.shift(1).rolling(3).min()
    s["S1_close<prior5dlow"] = c < l.shift(1).rolling(5).min()
    down, up = c < c.shift(1), c > c.shift(1)
    for x in (1.2, 1.5, 2.0):
        s[f"S2_downday_rvol>={x}"] = down & (d.rvol >= x)
    for n in (5, 10):
        dv = (v * down).rolling(n).sum(); uv = (v * up).rolling(n).sum()
        s[f"S2_downvol/upvol_{n}d_x>1.5"] = onset(dv > 1.5 * uv)
    brk20 = c < l.shift(1).rolling(20).min()
    s["S2_break20dlow_ref"] = brk20
    s["S2_break20dlow_rvol>=1.5"] = brk20 & (d.rvol >= 1.5)
    rally = ((c - l.rolling(5).min()) / d.atr).shift(1).rolling(5).max() >= 1.5
    mid = (c.shift(1).rolling(5).max() + l.shift(1).rolling(10).min()) / 2
    s["S2_failed_rally_sell_volume"] = rally & down & (d.rvol >= 1.2) & (c < mid)
    for bname in ("SPY", "QQQ"):
        if sym == bname:
            continue
        B = U[bname].close.reindex(d.index)
        for n in (3, 5, 10, 20):
            rel = c.pct_change(n) - B.pct_change(n)
            q = rel.shift(1).rolling(252, min_periods=200).quantile(0.2)
            s[f"S3_rel{n}d_vs{bname}_bottomQ"] = onset(rel <= q)
        rs = c / B
        s[f"S3_RSratio_vs{bname}_x<sma20"] = onset(rs < rs.rolling(20).mean())
        if bname == "SPY":
            dr = c.pct_change() - B.pct_change()
            for k in (3, 5):
                s[f"S3_underperf_{k}consec_vsSPY"] = onset(consec(dr < 0, k))
    for col in M.columns:
        s[col] = M[col].reindex(d.index).fillna(False).astype(bool)
    s["REF_21EMA_x<50SMA"] = L1.cross_below(e21, d.sma50)
    return s


def family(name: str) -> str:
    return {"S1": "1_MA_deterioration", "S2": "2_downside_volume", "S3": "3_relative_weakness",
            "M_": "4_breadth_regime", "RE": "REF"}[name[:2]]


# ───────────────────────── outcomes ─────────────────────────
def outcomes(d: pd.DataFrame) -> pd.DataFrame:
    o1 = d.open.shift(-1)
    atrp = d.atr / d.close
    X = pd.DataFrame(index=d.index)
    for h in H:
        X[f"fwd{h}"] = d.close.shift(-h) / o1 - 1
        X[f"n{h}"] = X[f"fwd{h}"] / atrp
    lo20 = d.low[::-1].rolling(20).min()[::-1].shift(-1)
    hi20 = d.high[::-1].rolling(20).max()[::-1].shift(-1)
    X["mfe20"] = (o1 - lo20) / d.atr    # short-side favourable
    X["mae20"] = (hi20 - o1) / d.atr
    X["r5n"] = d.close.pct_change(5) / atrp
    X["r20n"] = d.close.pct_change(20) / atrp
    X["pre_cross"] = d.ema21 >= d.sma50
    X["atrp"] = atrp
    return X


def period_of(idx: pd.DatetimeIndex) -> pd.Series:
    return L1.tag_period(pd.Series(idx, index=idx))


def build_panel():
    """Long panel: one row per ticker-day with outcomes + all signal columns."""
    U = L1.universe()
    M = market(U)
    rows = []
    for sym, d in U.items():
        X = outcomes(d)
        S = pd.DataFrame(signals(d, sym, U, M))
        P = pd.concat([X, S], axis=1)
        P["ticker"] = sym
        P["period"] = period_of(P.index).values
        P["date"] = P.index
        rows.append(P[P.period != "none"])
    panel = pd.concat(rows, ignore_index=True)
    sigcols = [c for c in panel.columns if c[:2] in ("S1", "S2", "S3", "M_", "RE")]
    panel[sigcols] = panel[sigcols].fillna(False).astype(bool)
    # ticker-period unconditional means (random-day baseline)
    for h in H:
        g = panel.groupby(["ticker", "period"])
        panel[f"x{h}"] = panel[f"n{h}"] - g[f"n{h}"].transform("mean")
        panel[f"xr{h}"] = panel[f"fwd{h}"] - g[f"fwd{h}"].transform("mean")
    panel["month"] = panel.date.dt.to_period("M").astype(str)
    return U, M, panel, sigcols


def cluster_boot_mean(x: np.ndarray, cl: np.ndarray, n_boot=4000, seed=7):
    return L1.cluster_boot(x, cl, n_boot=n_boot, seed=seed)


def log_row(row: dict):
    pd.DataFrame([row]).to_csv(LOG, mode="a", header=not LOG.exists(), index=False)
