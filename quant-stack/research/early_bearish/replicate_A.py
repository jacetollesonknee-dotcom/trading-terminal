"""Addendum A: confirmatory replication of relative-weakness on 495 other S&P 500 members."""
import sys; sys.path.insert(0, ".")
from lib2 import *

def boot(x, cl, nb=4000, seed=7):
    u, inv = np.unique(cl, return_inverse=True); sums = np.bincount(inv, weights=x); cnts = np.bincount(inv)
    s = np.random.default_rng(seed).integers(0, len(u), (nb, len(u))); return sums[s].sum(1) / np.maximum(cnts[s].sum(1), 1)

cur = pd.read_csv(DATA / "sp500_current_wikipedia.csv")
added = dict(zip(cur.Symbol.astype(str).str.replace(".", "-", regex=False), pd.to_datetime(cur["Date added"], errors="coerce")))
spy = pd.read_csv(L1.DATA / "SPY.csv", parse_dates=["date"]).set_index("date").close
PER = {"presample": ("2007-01-01", "2014-12-31"), "A_2015_2020": ("2015-01-01", "2020-12-31"), "B_2021_2026": ("2021-01-01", "2026-12-31")}
ev_rows = []
for f in sorted((DATA / "constituents").glob("*.csv")):
    sym = f.stem
    if sym in TICKERS: continue
    c = pd.read_csv(f, parse_dates=["date"]).drop_duplicates("date").set_index("date").close
    c = c[c > 0]
    if len(c) < 300: continue
    sp = spy.reindex(c.index)
    a = added.get(sym); mem = c.index >= (a if pd.notna(a) else pd.Timestamp("1900-01-01"))
    sd = c.pct_change().rolling(20).std()
    per = pd.Series("none", index=c.index)
    for k, (s0, s1) in PER.items(): per[(c.index >= s0) & (c.index <= s1)] = k
    F = {}
    for h in (5, 10, 20):
        fw = c.shift(-(1 + h)) / c.shift(-1) - 1
        nz = fw / sd
        base = pd.DataFrame({"n": nz, "r": fw, "p": per})[mem].groupby("p").mean()
        F[h] = (fw, nz, per.map(base["n"]), per.map(base["r"]))
    for N in (5, 10, 20):
        rel = c.pct_change(N) - sp.pct_change(N)
        q = rel.shift(1).rolling(252, min_periods=200).quantile(0.2)
        ev = onset(rel <= q) & mem & (per != "none")
        for t in np.flatnonzero(ev.values):
            r = {"sym": sym, "N": N, "date": c.index[t], "period": per.iloc[t]}
            for h in (5, 10, 20):
                fw, nz, bn, br = F[h]
                r[f"fwd{h}"] = fw.iloc[t]; r[f"x{h}"] = nz.iloc[t] - bn.iloc[t]; r[f"xr{h}"] = fw.iloc[t] - br.iloc[t]
            ev_rows.append(r)
E = pd.DataFrame(ev_rows); E["month"] = E.date.dt.to_period("M").astype(str)
E.to_csv(OUT / "replicationA_events.csv.gz", index=False, compression="gzip")
rows = []
for (N, per), g in E.groupby(["N", "period"]):
    for h in (5, 10, 20):
        e = g.dropna(subset=[f"x{h}"])
        b = boot(e[f"x{h}"].values, e.month.values)
        rows.append({"N": N, "period": per, "h": h, "n": len(e), "n_stocks": e.sym.nunique(), "n_months": e.month.nunique(),
                     "mean_fwd_raw": e[f"fwd{h}"].mean(), "mean_excess_raw": e[f"xr{h}"].mean(), "mean_excess_sd": e[f"x{h}"].mean(),
                     "ci90_lo": np.percentile(b, 5), "ci90_hi": np.percentile(b, 95), "p_one_sided": (b >= 0).mean()})
R = pd.DataFrame(rows)
prim = R[R.h == 20].copy()
for per in ["A_2015_2020", "B_2021_2026"]:
    m = prim.period == per; p = prim.loc[m, "p_one_sided"].values; o = np.argsort(p)
    adj = np.empty(len(p)); adj[o] = np.minimum(1, np.maximum.accumulate((len(p) - np.arange(len(p))) * p[o]))
    prim.loc[m, "p_holm"] = adj
R = R.merge(prim[["N", "period", "h", "p_holm"]], on=["N", "period", "h"], how="left")
R.to_csv(OUT / "replicationA_results.csv", index=False)
for r in R.to_dict("records"):
    log_row({"exp_id": f"RepA|rel{r['N']}d_vsSPY_bottomQ|h{r['h']}", "stage": "A_confirmatory", "signal": f"rel{r['N']}d_vsSPY_bottomQ",
             "universe": "495_other_SP500_members", "period": r["period"], "h": r["h"], "n": r["n"], "n_months": r["n_months"],
             "mean_fwd_raw": r["mean_fwd_raw"], "mean_excess_atr": r["mean_excess_sd"], "ci90_lo": r["ci90_lo"], "ci90_hi": r["ci90_hi"],
             "p_one_sided": r["p_one_sided"]})
pd.set_option("display.width", 220)
print(R.round(4).to_string(index=False))
n20 = R[(R.N == 20) & (R.h == 20)].set_index("period")
ok = all(n20.loc[p, "mean_excess_sd"] < 0 and n20.loc[p, "p_holm"] < 0.05 for p in ["A_2015_2020", "B_2021_2026"]) and n20.loc["presample", "mean_excess_sd"] < 0
print("\nPRE-REGISTERED PASS (N=20, h=20):", ok)
