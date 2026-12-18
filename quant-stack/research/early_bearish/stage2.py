"""Stage 2: pre-registered validation of Stage-1 results.
(a) p-value distribution vs the null; (b) sign consistency across all 4 periods; (c) anchored yearly
walk-forward of the selection rule (criterion 1 on all data before each year); (d) comparison with the
21/50 cross and lead time; (e) regime slices for the strongest near-misses (descriptive only)."""
import sys; sys.path.insert(0, ".")
from lib2 import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

R = pd.read_csv(OUT / "stage1_signal_tests.csv")
out = {}
# (a) null-distribution check
tr = R[(R.period == "train") & R.p_one_sided.notna()]
out["train_tests"] = len(tr)
for per in ["train", "valid", "test", "presample"]:
    x = R[(R.period == per) & R.p_one_sided.notna()]
    out[f"{per}_p<0.05_bearish"] = int((x.p_one_sided < 0.05).sum())
    out[f"{per}_p>0.95_bullish(reversal)"] = int((x.p_one_sided > 0.95).sum())
    out[f"{per}_expected_each_side_under_null"] = round(0.05 * len(x), 1)
    out[f"{per}_share_excess<0"] = round((x.mean_excess_atr < 0).mean(), 3)
fig, ax = plt.subplots(1, 4, figsize=(16, 3.2))
for a, per in zip(ax, ["train", "valid", "test", "presample"]):
    a.hist(R[(R.period == per)].p_one_sided.dropna(), bins=20, range=(0, 1), color="#4a6fa5")
    a.axhline(len(R[(R.period == per)].p_one_sided.dropna()) / 20, color="k", ls="--", lw=1)
    a.set_title(f"{per}: one-sided p (bearish)"); a.set_xlabel("p  (left = bearish, right = bullish)")
fig.tight_layout(); fig.savefig(OUT / "stage2_pvalue_histograms.png", dpi=110); plt.close(fig)

# (b) sign consistency
W = R.pivot_table(index=["signal", "universe", "h"], columns="period", values="mean_excess_atr")
Wn = R.pivot_table(index=["signal", "universe", "h"], columns="period", values="n")
W["periods_negative"] = (W[["train", "valid", "test", "presample"]] < 0).sum(axis=1)
W["min_n"] = Wn.min(axis=1)
W = W.reset_index()
W.to_csv(OUT / "stage2_sign_consistency.csv", index=False)
out["configs_negative_in_all_4_periods"] = int((W.periods_negative == 4).sum())
out["expected_all4_under_coinflip"] = round(len(W) / 16, 1)

# (c) walk-forward of the selection rule
U, M, P, SIG = build_panel()
def boot(x, cl, nb=1000, seed=7):
    u, inv = np.unique(cl, return_inverse=True); sums = np.bincount(inv, weights=x); cnts = np.bincount(inv)
    s = np.random.default_rng(seed).integers(0, len(u), (nb, len(u))); return sums[s].sum(1) / np.maximum(cnts[s].sum(1), 1)
P["year"] = P.date.dt.year
# excess relative to the ticker's mean over the TRAINING window only (no look-ahead in the baseline)
wf_rows, oos = [], []
for Y in range(2012, 2027):
    past = P[(P.year < Y) & (P.year >= 2007)]; now = P[P.year == Y]
    tests = []
    for s in SIG:
        if s.startswith("REF"): continue
        for uni in ("ALL", "PRE_CROSS"):
            m_ = past[s] & (past.pre_cross if uni == "PRE_CROSS" else True)
            for h in H:
                base = past.groupby("ticker")[f"n{h}"].mean()
                e = past[m_].dropna(subset=[f"n{h}"])
                if e.month.nunique() < 20: continue
                x = e[f"n{h}"].values - e.ticker.map(base).values
                b = boot(x, e.month.values)
                tests.append((s, uni, h, x.mean(), (b >= 0).mean()))
    T = pd.DataFrame(tests, columns=["signal", "universe", "h", "excess", "p"])
    p = T.p.clip(lower=1e-3).values; m = len(p); o = np.argsort(p)
    q = np.empty(m); q[o] = np.minimum.accumulate((p[o] * m / np.arange(1, m + 1))[::-1])[::-1]
    T["q"] = q
    sel = T[(T.excess < 0) & (T.q < 0.10)]
    wf_rows.append({"year": Y, "tests": m, "selected": len(sel), "selected_list": "; ".join(f"{a}|{b}|h{c}" for a, b, c in sel[["signal", "universe", "h"]].values[:10])})
    for r in sel.itertuples():
        base = past.groupby("ticker")[f"n{r.h}"].mean()
        m_ = now[r.signal] & (now.pre_cross if r.universe == "PRE_CROSS" else True)
        e = now[m_].dropna(subset=[f"n{r.h}"])
        oos.append(e.assign(x=e[f"n{r.h}"] - e.ticker.map(base), sel=f"{r.signal}|{r.universe}|h{r.h}")[["date", "ticker", "month", "x", "sel"]])
WF = pd.DataFrame(wf_rows); WF.to_csv(OUT / "stage2_walkforward_selection.csv", index=False)
print(WF[["year", "tests", "selected", "selected_list"]].to_string(index=False))
if oos:
    O = pd.concat(oos); O.to_csv(OUT / "stage2_walkforward_oos_events.csv", index=False)
    b = boot(O.x.values, O.month.values, nb=4000)
    out["WF_oos_events"] = len(O); out["WF_oos_mean_excess_atr"] = round(O.x.mean(), 4)
    out["WF_oos_ci90"] = (round(np.percentile(b, 5), 4), round(np.percentile(b, 95), 4))
else:
    out["WF_oos_events"] = 0
log_row({"exp_id": "ST2|walkforward_selection", "stage": "2_validation", "n": out["WF_oos_events"],
         "mean_excess_atr": out.get("WF_oos_mean_excess_atr"), "period": "WF_2012_2026"})

# (d) vs the 21/50 cross
ref = R[(R.signal == "REF_21EMA_x<50SMA") & (R.universe == "ALL")][["period", "h", "n", "mean_fwd_raw", "mean_excess_atr", "ci90_lo", "ci90_hi", "p_one_sided"]]
ref.to_csv(OUT / "stage2_reference_21_50_cross.csv", index=False)
LD = pd.read_csv(OUT / "stage1_lead_vs_21_50_cross.csv").sort_values("lift", ascending=False)
# per-signal train/test excess at h=20 PRE_CROSS next to lead stats
S20 = R[(R.universe == "PRE_CROSS") & (R.h == 20)].pivot_table(index="signal", columns="period", values="mean_excess_atr")
CMP = LD.merge(S20.add_prefix("excess20_").reset_index(), on="signal", how="left")
CMP.to_csv(OUT / "stage2_signal_vs_cross_comparison.csv", index=False)

# (e) regime slices for the 6 best train near-misses (descriptive; NOT a pass)
vix = pd.read_csv(L1.DATA / "VIX.csv", parse_dates=["date"]).set_index("date").close
reg = L1.regimes(U["SPY"], vix)
P = P.join(reg, on="date")
nm = tr.sort_values("p_one_sided").head(6)[["signal", "universe", "h"]].values
rows = []
for s, uni, h in nm:
    m_ = P[s] & (P.pre_cross if uni == "PRE_CROSS" else True)
    for dim in ["trend_regime", "vol_regime", "named_window"]:
        for g, e in P[m_].dropna(subset=[f"x{h}"]).groupby(dim):
            if g == "": continue
            rows.append({"signal": s, "universe": uni, "h": h, "dimension": dim, "group": g, "n": len(e), "months": e.month.nunique(),
                         "mean_excess_atr": e[f"x{h}"].mean(), "mean_fwd_raw": e[f"fwd{h}"].mean()})
pd.DataFrame(rows).to_csv(OUT / "stage2_nearmiss_regimes.csv", index=False)
pd.Series(out).to_csv(OUT / "stage2_summary.csv")
print(pd.Series(out).to_string())
print("\nREF 21/50 cross:\n", ref.round(4).to_string(index=False))
print("\nLead/coverage (top lift):\n", CMP.head(12).round(3).to_string(index=False))
