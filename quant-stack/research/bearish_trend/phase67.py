"""Phases 6-7: trade statistics by ticker/regime, walk-forward, multiple testing, cost stress,
significance of defensive overlay vs buy & hold."""
import sys, json; sys.path.insert(0, ".")
from lib import *
from portfolio import sleeve_book, perf, _tbill_daily
from scipy import stats as sst

U = universe(); vix, irx = load_aux()
REG = regimes(U["SPY"], vix)
SPEC = ["F1_sma50_declining", "F2_below_sma200", "F3_rvol>=1.2", "F4_bear_candle_bottom30"]
CONFIGS = {"BASE_A_cross_exitA": ("A_cross", "A", []),
           "SELECTED_B5uncond_exitB_rvol1.2_ext1.5": ("B_break5_unconditional", "B", ["F3_rvol>=1.2", "F7_ext<=1.5ATR"]),
           "SPEC_B5bear_exitE_F1F2F3F4": ("B_break5_in_bear", "E", SPEC),
           "DEF_A_cross_exitB": ("A_cross", "B", [])}
def trades_for(en, ex, fl, costs=Costs(), excl=None):
    out = []
    for s, d in U.items():
        F = filters(d, s); sig = entries(d)[en].copy()
        for c in fl: sig &= F[c]
        if excl is not None and s == excl[0]:
            sig &= ~((sig.index >= excl[1]) & (sig.index <= excl[2]))
        out.append(simulate(d, s, sig, ex, costs=costs, start="2007-01-01"))
    T = pd.concat(out, ignore_index=True); T["period"] = tag_period(T.signal_date)
    return T.join(REG, on="signal_date")

# ── 6a. breakdowns ──
rows = []
for k, v in CONFIGS.items():
    T = trades_for(*v); T.to_csv(OUT / f"trades_{k}.csv", index=False)
    for dim in ["period", "ticker", "trend_regime", "vol_regime", "named_window"]:
        for g, P in T.groupby(dim):
            if dim == "named_window" and g == "": continue
            rows.append({"config": k, "dimension": dim, "group": g, **trade_stats(P)})
    rows.append({"config": k, "dimension": "ALL_2007_2026", "group": "all", **trade_stats(T)})
B = pd.DataFrame(rows); B.to_csv(OUT / "phase6_breakdowns_ticker_regime.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 300)
print(B[["config", "dimension", "group", "n", "win_rate", "expectancy_R", "ci90_lo", "ci90_hi", "profit_factor", "mfe_R_med", "mae_R_med"]].round(3).to_string(index=False))

# ── 7a. anchored walk-forward of the SHORT selection procedure ──
_g = []
for en in entries(U["SPY"]):
    for ex in "ABCDE":
        _t = pd.concat([simulate(d, s, entries(d)[en], ex, start="2007-01-01") for s, d in U.items()])
        _g.append(_t.assign(entry_rule=en, exit_rule=ex))
G = pd.concat(_g, ignore_index=True); G.to_csv(OUT / "trades_phase34_grid.csv", index=False)
wf = []
for Y in range(2012, 2027):
    cut = pd.Timestamp(f"{Y}-01-01")
    best, bl = None, -np.inf
    for (en, ex), P in G.groupby(["entry_rule", "exit_rule"]):
        tr = P[(P.signal_date >= "2007-01-01") & (P.exit_date < cut)]
        if len(tr) < 30: continue
        lo = trade_stats(tr)["ci90_lo"]
        if lo > bl: bl, best = lo, (en, ex)
    oos = G[(G.entry_rule == best[0]) & (G.exit_rule == best[1]) & (G.signal_date.dt.year == Y)]
    wf.append(oos.assign(wf_year=Y, chosen=f"{best[0]}|{best[1]}", train_ci90_lo=bl))
WF = pd.concat(wf); WF.to_csv(OUT / "phase7_walkforward_short_oos_trades.csv", index=False)
print("\nWALK-FORWARD (short) chosen per year:\n", WF.groupby("wf_year")[["chosen", "train_ci90_lo"]].first().join(
    WF.groupby("wf_year").R.agg(["count", "mean"])).round(3).to_string())
wfs = trade_stats(WF); print("WF short OOS pooled:", {k: round(v, 3) if isinstance(v, float) else v for k, v in wfs.items()})
log_experiment("P7_WF_short", "7", "anchored yearly WF over 25-cell grid, select by train ci90_lo", {}, "WF_2012_2026", wfs)

# ── 7b. defensive (long/cash) walk-forward over the 25-cell grid ──
def sleeve_rets(trades, mode):
    R = {}
    for s in TICKERS:
        st = "2012-05-21" if s == "META" else "2007-01-03"
        E, _ = sleeve_book(U, trades, st, "2026-12-18", mode, tickers=[s])
        R[s] = E.equity.pct_change()
    return pd.DataFrame(R).mean(axis=1, skipna=True).dropna()  # daily-rebalanced EW of available sleeves
bh = sleeve_rets(None, "buyhold")
grid_ret = {}
for (en, ex), P in G.groupby(["entry_rule", "exit_rule"]):
    grid_ret[f"{en}|{ex}"] = sleeve_rets(P, "longcash")
GR = pd.DataFrame(grid_ret); GR["BuyHold_EW_daily_rebal"] = bh
GR.to_csv(OUT / "phase7_longcash_grid_daily_returns.csv")
rf = _tbill_daily(irx, GR.index)
def sharpe(r): x = r - rf.reindex(r.index).values; return x.mean() / x.std() * np.sqrt(252)
dwf, picks = [], []
for Y in range(2012, 2027):
    tr = GR[(GR.index < f"{Y}-01-01")].drop(columns="BuyHold_EW_daily_rebal")
    sc = tr.apply(sharpe); pick = sc.idxmax()
    dwf.append(GR.loc[str(Y), pick].rename("WF_longcash")); picks.append((Y, pick, sc.max()))
DWF = pd.concat(dwf).to_frame().join(GR["BuyHold_EW_daily_rebal"])
DWF.to_csv(OUT / "phase7_walkforward_longcash_oos_daily.csv")
print("\nDefensive WF picks:", picks)
def summ(r):
    eq = (1 + r).cumprod(); yrs = len(r) / 252; dd = (eq / eq.cummax() - 1).min()
    return {"CAGR": eq.iloc[-1] ** (1 / yrs) - 1, "vol": r.std() * np.sqrt(252), "Sharpe_excess": sharpe(r), "maxDD": dd}
print("WF long/cash OOS 2012-2026:", {k: round(v, 3) for k, v in summ(DWF.WF_longcash).items()})
print("B&H EW same window       :", {k: round(v, 3) for k, v in summ(DWF.BuyHold_EW_daily_rebal).items()})
# block bootstrap of Sharpe difference and maxDD difference
def block_boot(a, b, n=2000, L=20, seed=11):
    rng = np.random.default_rng(seed); N = len(a); out = []
    A, Bv = a.values, b.values
    for _ in range(n):
        st = rng.integers(0, N - L, N // L + 1); ix = (st[:, None] + np.arange(L)).ravel()[:N]
        ra, rb = pd.Series(A[ix], index=a.index), pd.Series(Bv[ix], index=a.index)
        out.append(sharpe(ra) - sharpe(rb))
    return np.array(out)
diff = block_boot(DWF.WF_longcash, DWF.BuyHold_EW_daily_rebal)
print(f"Sharpe(WF long/cash) - Sharpe(B&H): point {sharpe(DWF.WF_longcash)-sharpe(DWF.BuyHold_EW_daily_rebal):.3f}, "
      f"90% CI [{np.percentile(diff,5):.3f}, {np.percentile(diff,95):.3f}], P(diff<=0)={np.mean(diff<=0):.3f}")
full = {c: summ(GR[c].loc["2007":]) for c in GR}
FS = pd.DataFrame(full).T.sort_values("Sharpe_excess", ascending=False); FS.to_csv(OUT / "phase7_longcash_grid_fullperiod.csv")
print("\nLong/cash grid full period 2007-2026 (in-sample, for reference):\n", FS.round(3).head(10).to_string())

# ── 7c. multiple testing ──
L = pd.read_csv(LOG)
n_cfg = L.exp_id.nunique()
Lt = L[(L.period == "train") & (L.n >= 30)].copy()
p = Lt.p_boot_le0.clip(1e-4, 1).values
order = np.argsort(p); m = len(p); holm = np.empty(m)
holm[order] = np.minimum(1, np.maximum.accumulate((m - np.arange(m)) * p[order]))
Lt["p_holm"] = holm
print(f"\nMultiple testing: {n_cfg} distinct experiment ids logged; {m} train cells with n>=30; "
      f"train cells with expectancy>0: {(Lt.expectancy_R>0).sum()}; min Holm p (H1: expectancy>0) = {Lt.p_holm.min():.3f}")
# Deflated Sharpe (Bailey & Lopez de Prado 2014) for the best TRAIN per-trade Sharpe
Lt["sr"] = Lt.expectancy_R / ((Lt.ci90_hi - Lt.ci90_lo) / (2 * 1.645) * np.sqrt(Lt.n))
best = Lt.sort_values("sr").iloc[-1]; N = len(Lt); v = Lt.sr.var()
emax = np.sqrt(v) * ((1 - 0.5772) * sst.norm.ppf(1 - 1 / N) + 0.5772 * sst.norm.ppf(1 - 1 / (N * np.e)))
dsr = sst.norm.cdf((best.sr - emax) * np.sqrt(best.n - 1))
print(f"Best train per-trade SR={best.sr:.3f} ({best.exp_id}); expected max SR under null of {N} trials={emax:.3f}; DSR={dsr:.3f}")
Lt.to_csv(OUT / "phase7_multiple_testing_train.csv", index=False)

# ── 7d. cost stress + NVDA anomaly exclusion ──
rows = []
for k, v in CONFIGS.items():
    for lab, c in {"base": Costs(), "slip_x2": Costs(4, 10, 0.003), "slip_x3": Costs(6, 15, 0.003),
                   "borrow_1pct": Costs(2, 5, 0.01), "borrow_3pct": Costs(2, 5, 0.03), "zero_cost": Costs(0, 0, 0)}.items():
        T = trades_for(*v, costs=c)
        for per in ["train", "valid", "test", "presample"]:
            rows.append({"config": k, "costs": lab, "period": per, **trade_stats(T[T.period == per])})
    T = trades_for(*v, excl=("NVDA", "2026-11-13", "2026-11-30"))
    rows.append({"config": k, "costs": "base_excl_NVDA_Nov2026", "period": "test", **trade_stats(T[T.period == "test"])})
S = pd.DataFrame(rows); S.to_csv(OUT / "phase7_cost_stress.csv", index=False)
print("\nCost stress (expectancy_R):\n", S.pivot_table(index=["config", "costs"], columns="period", values="expectancy_R").round(3).to_string())
