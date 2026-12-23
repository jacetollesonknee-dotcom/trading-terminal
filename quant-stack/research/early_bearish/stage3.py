"""Stage 3 (PREREGISTRATION.md Addendum B): breadth and credit at 3, 6 and 12 month horizons.

STATE test: mean fwd_h on state-ON days minus OFF days, circular block bootstrap (block = h).
ONSET test: episode-level (non-overlapping) first-ON events, bootstrap over episodes.
Walk-forward: yearly re-selection on prior data only, defensive SPY/T-bill rule OOS.
Outputs: outputs/stage3_*.csv, stage3_*.png; rows appended to experiment_log_phase2.csv (stage3).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import lib2

D, LD, OUT = lib2.DATA, lib2.DATA / "long", lib2.OUT
HS = (20, 63, 126, 252)
B = 2000
RNG = np.random.default_rng(20261223)
COST = 0.0005  # 5 bp per one-way switch (SPY spread + slippage; commission-free)


def px(name):
    return pd.read_csv(LD / f"{name}.csv", parse_dates=["date"]).set_index("date")


def fred(name, col):
    return pd.read_csv(D / name, parse_dates=["date"]).set_index("date")[col]


# ───────────────────────── states ─────────────────────────
def build_states(idx, spy):
    S = {}
    c = spy.close
    b = pd.read_csv(D / "breadth.csv", parse_dates=["date"]).set_index("date").reindex(idx)
    ok200 = b.n_valid200 >= 100
    ok50 = b.n_valid50 >= 100
    S["B1_pct>200d<50"] = (b.pct_above200 < 50).where(ok200)
    S["B2_pct>50d<50"] = (b.pct_above50 < 50).where(ok50)
    ad = b.ad_line.where(b.n_valid20 >= 100)
    adma = ad.rolling(200).mean()
    S["B3_ADline<sma200"] = (ad < adma).where(adma.notna())
    hi = c >= 0.98 * c.rolling(252).max()
    S["B4_divergence_hi&pct50<50"] = (hi & (b.pct_above50 < 50)).where(ok50)
    sect = pd.concat({s: px(s).close.reindex(idx) for s in ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]}, axis=1)
    for n, k in ((200, "B5"), (50, "B6")):
        ma = sect.rolling(n).mean()
        frac = (sect > ma).sum(axis=1) / 9.0
        S[f"{k}_sectors>{n}d<50%"] = (frac < 0.5).where(ma.notna().all(axis=1))
    rr = px("RSP").close.reindex(idx) / c
    rma = rr.rolling(200).mean()
    S["B7_RSP/SPY<sma200"] = (rr < rma).where(rma.notna())
    baa = fred("FRED_BAA10Y.csv", "BAA10Y").reindex(idx, method="ffill").shift(1)  # publication lag
    S["C1_BAA10Y_+50bp_63d"] = (baa - baa.shift(63) >= 0.50).where(baa.shift(63).notna())
    bma = baa.rolling(252).mean()
    S["C2_BAA10Y>sma252"] = (baa > bma).where(bma.notna())
    S["C3_BAA10Y_+15bp_20d"] = (baa - baa.shift(20) >= 0.15).where(baa.shift(20).notna())
    hr = px("HYG").close.reindex(idx) / px("IEF").close.reindex(idx)
    for n, k in ((200, "C4"), (50, "C5")):
        m = hr.rolling(n).mean()
        S[f"{k}_HYG/IEF<sma{n}"] = (hr < m).where(m.notna())
    s200, s50 = c.rolling(200).mean(), c.rolling(50).mean()
    S["R1_SPY<sma200"] = (c < s200).where(s200.notna())
    vix = fred("FRED_VIXCLS.csv", "VIXCLS").reindex(idx, method="ffill")
    v3 = pd.read_csv(D / "VIX3M.csv", parse_dates=["date"]).set_index("date").close.reindex(idx, method="ffill")
    S["R2_VIX/VIX3M>=1"] = (vix / v3 >= 1).where(v3.notna() & vix.notna())
    S["R3_SPY<sma50"] = (c < s50).where(s50.notna())
    return pd.DataFrame(S, index=idx)


def reference_cross(d):
    """Descriptive only (not in the BH family): 21 EMA below 50 SMA (Phase-1 trend state)."""
    e21 = d.close.ewm(span=21, adjust=False).mean()
    s50 = d.close.rolling(50).mean()
    return (e21 < s50).where(s50.notna())


def fwd(d, h):
    o1 = d.open.shift(-1)
    r = d.close.shift(-h) / o1 - 1
    lo = d.close[::-1].rolling(h, min_periods=h).min()[::-1].shift(-1)  # min close over t+1..t+h
    dd = (lo / o1 - 1).clip(upper=0)
    return r, dd


# ───────────────────────── tests ─────────────────────────
def block_boot_diff(y, s, h, reps=B):
    """Circular block bootstrap of the (y, s) pair series; returns point diff and draws."""
    y, s = np.asarray(y, float), np.asarray(s, float)
    n = len(y)
    on, off = s.sum(), n - s.sum()
    if on < 2 or off < 2:
        return np.nan, np.full(reps, np.nan)
    point = (y * s).sum() / on - (y * (1 - s)).sum() / off
    L = min(h, n // 4)
    nb = int(np.ceil(n / L))
    def bsum(x):
        xx = np.concatenate([x, x[:L]])
        cs = np.concatenate([[0.0], np.cumsum(xx)])
        return cs[L:L + n] - cs[:n]  # block sums starting at each position
    ys, ss, yss = bsum(y), bsum(s), bsum(y * s)
    st = RNG.integers(0, n, size=(reps, nb))
    Y, Sn, YS = ys[st].sum(1), ss[st].sum(1), yss[st].sum(1)
    N = nb * L
    with np.errstate(invalid="ignore", divide="ignore"):
        draws = YS / Sn - (Y - YS) / (N - Sn)
    return point, draws


def state_test(y, s, h):
    m = y.notna() & s.notna()
    yy, ss = y[m], s[m].astype(float)
    pt, dr = block_boot_diff(yy.values, ss.values, h)
    dr = dr[np.isfinite(dr)]
    p = float((dr >= 0).mean()) if len(dr) else np.nan
    return dict(n_days=int(m.sum()), frac_on=float(ss.mean()), mean_on=float(yy[ss == 1].mean()),
                mean_off=float(yy[ss == 0].mean()), diff=pt, ci90_lo=np.nanpercentile(dr, 5) if len(dr) else np.nan,
                ci90_hi=np.nanpercentile(dr, 95) if len(dr) else np.nan, p_one_sided=p,
                start=str(yy.index.min().date()), n_indep_windows=int(m.sum() // h))


def episodes(s, y, h, gap=20):
    s = s.dropna().astype(bool)
    prior_off = (~s).astype(int).rolling(gap).sum().shift(1) == gap
    ons = s.index[(s & prior_off).values]
    ep, last = [], None
    pos = {d: i for i, d in enumerate(s.index)}
    for d in ons:
        if last is None or pos[d] - pos[last] >= h:
            ep.append(d); last = d
    yv = y.reindex(ep).dropna()
    base = y.reindex(s.index).dropna().mean()
    x = (yv - base).values
    if len(x) < 2:
        return dict(n_episodes=len(x), ep_mean_raw=np.nan, ep_excess=np.nan, ep_ci90_lo=np.nan, ep_ci90_hi=np.nan, ep_p=np.nan, ep_hit_neg=np.nan), yv
    bt = RNG.choice(x, size=(B, len(x))).mean(1)
    return dict(n_episodes=len(x), ep_mean_raw=float(yv.mean()), ep_excess=float(x.mean()),
                ep_ci90_lo=float(np.percentile(bt, 5)), ep_ci90_hi=float(np.percentile(bt, 95)),
                ep_p=float((bt >= 0).mean()), ep_hit_neg=float((yv < 0).mean())), yv


# ───────────────────────── defensive rule ─────────────────────────
def rule_returns(spy, tb, out_state):
    """out_state[t] True => in T-bills. Decided on close t, executed at close t+1 => applies to day t+2's return."""
    r = spy.adjclose.pct_change()
    pos = (~out_state.fillna(False).astype(bool)).astype(float).shift(2).fillna(1.0)
    sw = pos.diff().abs().fillna(0)
    return pos * r + (1 - pos) * tb - sw * COST, pos


def perf(x, tb):
    x = x.dropna()
    ex = x - tb.reindex(x.index)
    eq = (1 + x).cumprod()
    yrs = len(x) / 252
    return dict(CAGR=eq.iloc[-1] ** (1 / yrs) - 1, vol=x.std() * np.sqrt(252),
                Sharpe=ex.mean() / ex.std() * np.sqrt(252), maxDD=float((eq / eq.cummax() - 1).min()))


def sharpe_diff_boot(a, b, tb, L=21, reps=B):
    ea, eb = (a - tb).values, (b - tb).values
    n = len(ea); nb = int(np.ceil(n / L))
    st = RNG.integers(0, n, size=(reps, nb))
    idx = ((st[:, :, None] + np.arange(L)) % n).reshape(reps, -1)[:, :n]
    A, Bb = ea[idx], eb[idx]
    d = A.mean(1) / A.std(1) - Bb.mean(1) / Bb.std(1)
    return float((d * np.sqrt(252) <= 0).mean())


def main():
    spy, qqq = px("SPY"), px("QQQ")
    idx = spy.index
    tb = (fred_long("FRED_DTB3.csv", "DTB3").reindex(idx, method="ffill") / 100 / 252).fillna(0)
    S = build_states(idx, spy)
    S.to_csv(OUT / "stage3_states.csv.gz")
    targets = {"SPY": spy, "QQQ": qqq.reindex(idx)}
    F = {(t, h): fwd(d, h) for t, d in targets.items() for h in HS}
    rows, ep_rows = [], []
    for sig in S.columns:
        for t in targets:
            for h in HS:
                y, dd = F[(t, h)]
                st = state_test(y, S[sig], h)
                m = dd.notna() & S[sig].notna()
                dd_diff = dd[m][S[sig][m] == 1].mean() - dd[m][S[sig][m] == 0].mean()
                # halves of the signal's own history (criterion 2)
                v = S[sig].dropna().index.intersection(y.dropna().index)
                mid = v[len(v) // 2]
                h1 = state_test(y[:mid], S[sig][:mid], h)["diff"]
                h2 = state_test(y[mid:], S[sig][mid:], h)["diff"]
                ep, yv = episodes(S[sig], y, h)
                rows.append(dict(signal=sig, family=sig[0], target=t, h=h, **st, fwd_dd_diff=dd_diff,
                                 diff_half1=h1, diff_half2=h2, split_date=str(mid.date()), **ep))
                for d0, val in yv.items():
                    ep_rows.append(dict(signal=sig, target=t, h=h, date=d0.date(), fwd=val))
    # reference: 21/50 cross state (descriptive)
    ref = []
    for t, d in targets.items():
        rc = reference_cross(d)
        for h in HS:
            st = state_test(F[(t, h)][0], rc, h)
            ep, _ = episodes(rc, F[(t, h)][0], h)
            ref.append(dict(signal="REF_ema21<sma50", target=t, h=h, **st, **ep))
    R = pd.DataFrame(rows)
    R["bh_q"] = multipletests(R.p_one_sided.fillna(1), method="fdr_bh")[1]
    R["holm_p"] = multipletests(R.p_one_sided.fillna(1), method="holm")[1]
    R["c1"] = (R["diff"] < 0) & (R.bh_q < 0.10)
    R["c2"] = (R.diff_half1 < 0) & (R.diff_half2 < 0)
    R["raw_neg"] = R.mean_on < 0
    R.to_csv(OUT / "stage3_state_tests.csv", index=False)
    pd.DataFrame(ref).to_csv(OUT / "stage3_reference_cross.csv", index=False)
    pd.DataFrame(ep_rows).to_csv(OUT / "stage3_episodes.csv", index=False)
    for r in R.itertuples():
        lib2.log_row(dict(exp_id=f"ST3|{r.signal}|{r.target}|h{r.h}", stage="3_long_horizon", signal=r.signal,
                          family=r.family, universe=r.target, period="full_signal_history", h=r.h, n=r.n_days,
                          n_months=r.n_indep_windows, mean_fwd_raw=r.mean_on, mean_excess_atr=np.nan,
                          ci90_lo=r.ci90_lo, ci90_hi=r.ci90_hi, p_one_sided=r.p_one_sided, bh_q_train=r.bh_q,
                          coef_atr=r.diff, p_one_sided_neg=np.nan))

    # ───── walk-forward (criterion 3) ─────
    y_spy = {h: F[("SPY", h)][0] for h in (63, 126, 252)}
    first = S.apply(lambda s: s.first_valid_index())
    wf, sel_hist = [], []
    pos_idx = pd.Series(np.arange(len(idx)), index=idx)
    out_state = pd.Series(False, index=idx)
    oos_years = range(2003, idx[-1].year + 1)
    for Y in oos_years:
        y0 = pd.Timestamp(f"{Y}-01-01")
        elig = [s for s in S.columns if first[s] <= y0 - pd.DateOffset(years=10)]
        tests = []
        for s in elig:
            for h in (63, 126, 252):
                # only windows fully observed before Y: t + h < first day of Y
                cut = idx[idx < y0]
                last_ok = cut[-1] if len(cut) else None
                k = pos_idx[last_ok] - h
                if k < 0:
                    continue
                ym = y_spy[h].iloc[: k + 1]
                st = state_test(ym, S[s].iloc[: k + 1], h)
                tests.append((s, h, st["diff"], st["p_one_sided"]))
        sel = []
        if tests:
            q = multipletests([t[3] if np.isfinite(t[3]) else 1 for t in tests], method="fdr_bh")[1]
            sel = sorted({t[0] for t, qq in zip(tests, q) if qq < 0.10 and t[2] < 0})
        sel_hist.append(dict(year=Y, n_eligible=len(elig), n_tests=len(tests), selected=";".join(sel)))
        yr = (idx >= y0) & (idx < pd.Timestamp(f"{Y + 1}-01-01"))
        if sel:
            out_state[yr] = S.loc[yr, sel].fillna(False).astype(bool).any(axis=1)
    rule, pos = rule_returns(spy, tb, out_state)
    bh = spy.adjclose.pct_change()
    oos = idx >= pd.Timestamp("2003-01-01")
    a, b_ = rule[oos].dropna(), bh[oos].dropna()
    a, b_ = a.align(b_, join="inner")
    t_ = tb.reindex(a.index)
    pr, pb = perf(a, t_), perf(b_, t_)
    p_wf = sharpe_diff_boot(a, b_, t_)
    wf = pd.DataFrame([dict(strategy="WF_defensive_rule_OOS_2003+", **pr, pct_time_out=float(1 - pos[oos].mean()), p_sharpe_better=p_wf),
                       dict(strategy="SPY_buy_hold_2003+", **pb, pct_time_out=0.0, p_sharpe_better=np.nan)])
    wf.to_csv(OUT / "stage3_walkforward.csv", index=False)
    pd.DataFrame(sel_hist).to_csv(OUT / "stage3_walkforward_selection.csv", index=False)

    # ───── descriptive, IN-SAMPLE: each state as a stand-alone defensive rule over its own history ─────
    desc = []
    for s in list(S.columns) + ["REF_ema21<sma50"]:
        st_ = reference_cross(spy) if s.startswith("REF") else S[s]
        st0 = st_.first_valid_index()
        rr, pp = rule_returns(spy, tb, st_)
        w = idx >= st0
        x, yb = rr[w].dropna(), bh[w].dropna()
        x, yb = x.align(yb, join="inner")
        tt = tb.reindex(x.index)
        pr_, pb_ = perf(x, tt), perf(yb, tt)
        desc.append(dict(signal=s, start=str(st0.date()), pct_time_out=float(1 - pp[w].mean()),
                         switches_per_yr=float(pp[w].diff().abs().sum() / (w.sum() / 252)),
                         rule_CAGR=pr_["CAGR"], bh_CAGR=pb_["CAGR"], rule_Sharpe=pr_["Sharpe"], bh_Sharpe=pb_["Sharpe"],
                         rule_maxDD=pr_["maxDD"], bh_maxDD=pb_["maxDD"], p_sharpe_better=sharpe_diff_boot(x, yb, tt)))
    pd.DataFrame(desc).to_csv(OUT / "stage3_defensive_insample.csv", index=False)

    # ───── chart: diff by horizon for SPY ─────
    fig, ax = plt.subplots(figsize=(11, 6))
    sub = R[(R.target == "SPY")]
    for i, h in enumerate(HS):
        g = sub[sub.h == h].reset_index(drop=True)
        xs = np.arange(len(g)) + (i - 1.5) * 0.2
        ax.errorbar(xs, g["diff"] * 100, yerr=[(g["diff"] - g.ci90_lo) * 100, (g.ci90_hi - g["diff"]) * 100],
                    fmt="o", ms=4, capsize=2, label=f"h={h}")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(range(len(S.columns))); ax.set_xticklabels(S.columns, rotation=60, ha="right", fontsize=8)
    ax.set_ylabel("SPY fwd return, state ON minus OFF (pp), 90% block-bootstrap CI")
    ax.set_title("Stage 3: long-horizon state tests (SPY)"); ax.legend()
    fig.tight_layout(); fig.savefig(OUT / "stage3_state_diffs_spy.png", dpi=130)
    print(R[["signal", "target", "h", "n_days", "frac_on", "mean_on", "mean_off", "diff", "ci90_lo", "ci90_hi",
             "p_one_sided", "bh_q", "c1", "c2", "n_episodes", "ep_excess", "ep_p"]].round(4).to_string())
    print(pd.DataFrame(ref).round(4).to_string())
    print(wf.round(4).to_string()); print(pd.DataFrame(sel_hist).to_string())
    print(pd.DataFrame(desc).round(3).to_string())


def fred_long(name, col):
    return pd.read_csv(LD / name, parse_dates=["date"]).set_index("date")[col]


if __name__ == "__main__":
    main()
