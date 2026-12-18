"""Stage 1: every pre-registered signal measured INDEPENDENTLY. No combinations."""
import sys, time; sys.path.insert(0, ".")
from lib2 import *
import statsmodels.api as sm

t0 = time.time()
U, M, P, SIG = build_panel()
print("panel", P.shape, "signals", len(SIG), f"{time.time()-t0:.0f}s")

def boot(x, cl, nb=4000, seed=7):
    u, inv = np.unique(cl, return_inverse=True)
    sums = np.bincount(inv, weights=x); cnts = np.bincount(inv)
    rng = np.random.default_rng(seed); s = rng.integers(0, len(u), (nb, len(u)))
    return sums[s].sum(1) / np.maximum(cnts[s].sum(1), 1)

def placebo(Pp, ev, h, nd=1000, seed=3):
    """Stratified random-day placebo: same count per ticker-year, mean excess (descriptive)."""
    rng = np.random.default_rng(seed); tot = np.zeros(nd); n = 0
    yr = Pp.date.dt.year
    for (tk, y), g in ev.groupby([ev.ticker, ev.date.dt.year]):
        pool = Pp.loc[(Pp.ticker == tk) & (yr == y), f"x{h}"].dropna().values
        if len(pool) == 0: continue
        idx = rng.integers(0, len(pool), (nd, len(g))); tot += pool[idx].sum(1); n += len(g)
    return tot / max(n, 1)

rows = []
periods = ["train", "valid", "test", "presample"]
for sname in SIG:
    for uni in ("ALL", "PRE_CROSS"):
        mask_u = P[sname] & (P.pre_cross if uni == "PRE_CROSS" else True)
        for per in periods:
            Pp = P[P.period == per]
            ev = Pp[mask_u.loc[Pp.index]]
            for h in H:
                e = ev.dropna(subset=[f"x{h}"])
                r = {"signal": sname, "family": family(sname), "universe": uni, "period": per, "h": h, "n": len(e),
                     "n_months": e.month.nunique(), "n_dates": e.date.nunique()}
                if len(e) >= 5:
                    b = boot(e[f"x{h}"].values, e.month.values)
                    r.update({"mean_fwd_raw": e[f"fwd{h}"].mean(), "mean_excess_raw": e[f"xr{h}"].mean(),
                              "mean_norm": e[f"n{h}"].mean(), "mean_excess_atr": e[f"x{h}"].mean(),
                              "ci90_lo": np.percentile(b, 5), "ci90_hi": np.percentile(b, 95), "p_one_sided": (b >= 0).mean(),
                              "hit_neg": (e[f"fwd{h}"] < 0).mean(), "base_hit_neg": (Pp[f"fwd{h}"] < 0).mean(),
                              "mfe20_med": e.mfe20.median(), "mae20_med": e.mae20.median()})
                    if per == "train" and h in (5, 20):
                        pl = placebo(Pp, e, h); r["placebo_pctile"] = (pl <= r["mean_excess_atr"]).mean()
                rows.append(r)
R = pd.DataFrame(rows)

# BH-FDR over all TRAIN tests (pre-registered family = every train test)
tr = R[(R.period == "train") & R.p_one_sided.notna()].copy()
p = tr.p_one_sided.clip(lower=1 / 4000).values; m = len(p); o = np.argsort(p)
q = np.empty(m); q[o] = np.minimum.accumulate((p[o] * m / np.arange(1, m + 1))[::-1])[::-1]
R.loc[tr.index, "bh_q_train"] = np.minimum(q, 1)

# incremental regressions (train): y ~ onset + r5n + r20n + ticker FE, month-clustered SE
Ptr = P[P.period == "train"].copy()
fe = pd.get_dummies(Ptr.ticker, drop_first=True, dtype=float)
reg = []
for sname in SIG:
    for uni in ("ALL", "PRE_CROSS"):
        s_ = (Ptr[sname] & (Ptr.pre_cross if uni == "PRE_CROSS" else True)).astype(float)
        if s_.sum() < 20: continue
        for h in H:
            y = Ptr[f"n{h}"]; ok = y.notna() & Ptr.r20n.notna()
            X = sm.add_constant(pd.concat([s_.rename("signal"), Ptr[["r5n", "r20n"]], fe], axis=1)[ok])
            f = sm.OLS(y[ok], X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(Ptr.month[ok])[0]})
            b, t = f.params["signal"], f.tvalues["signal"]
            from scipy.stats import norm
            reg.append({"signal": sname, "universe": uni, "h": h, "coef_atr": b, "t": t, "p_one_sided_neg": norm.cdf(t),
                        "coef_r5n": f.params["r5n"], "coef_r20n": f.params["r20n"]})
RG = pd.DataFrame(reg)
R = R.merge(RG.assign(period="train"), on=["signal", "universe", "h", "period"], how="left")

# lead time / coverage vs the 21/50 cross (all periods 2007+)
lead = []
for sname in SIG:
    if sname.startswith("REF"): continue
    L_, cov_hits, n_cross, follow, nev, base = [], 0, 0, 0, 0, []
    for tk, g in P.groupby("ticker"):
        g = g.reset_index(drop=True)
        cr = np.flatnonzero(g["REF_21EMA_x<50SMA"].values)
        ev = np.flatnonzero((g[sname] & g.pre_cross).values)
        n_cross += len(cr); nev += len(ev)
        for c_ in cr:
            if ((ev < c_) & (ev >= c_ - 20)).any(): cov_hits += 1
        for e_ in ev:
            nxt = cr[cr > e_]
            if len(nxt) and nxt[0] - e_ <= 60: L_.append(nxt[0] - e_)
            if len(nxt) and nxt[0] - e_ <= 20: follow += 1
        allpre = np.flatnonzero(g.pre_cross.values)
        base.append(np.mean([((cr > i) & (cr <= i + 20)).any() for i in allpre[::5]]))
    lead.append({"signal": sname, "pre_cross_events": nev, "median_lead_sessions": np.median(L_) if L_ else np.nan,
                 "P_cross_within20_given_signal": follow / max(nev, 1), "P_cross_within20_random_precross_day": np.mean(base),
                 "coverage_of_crosses_20d": cov_hits / max(n_cross, 1)})
LD = pd.DataFrame(lead); LD["lift"] = LD.P_cross_within20_given_signal / LD.P_cross_within20_random_precross_day
LD.to_csv(OUT / "stage1_lead_vs_21_50_cross.csv", index=False)
R.to_csv(OUT / "stage1_signal_tests.csv", index=False)
for r in R.to_dict("records"):
    log_row({"exp_id": f"ST1|{r['signal']}|{r['universe']}|h{r['h']}", "stage": "1_independent", **{k: r.get(k) for k in
             ["signal", "family", "universe", "period", "h", "n", "n_months", "mean_fwd_raw", "mean_excess_atr", "ci90_lo", "ci90_hi",
              "p_one_sided", "bh_q_train", "coef_atr", "p_one_sided_neg"]}})
print(f"done {time.time()-t0:.0f}s; tests:", len(R))
