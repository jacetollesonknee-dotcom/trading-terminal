"""Builds outputs/REPORT_TABLES.md and outputs/ranked_strategies.csv from saved results."""
import sys; sys.path.insert(0, ".")
from lib import *
O = []
def md(df, title, nd=3):
    O.append(f"\n### {title}\n\n" + df.round(nd).to_markdown(index=False) + "\n")
L = pd.read_csv(LOG)
L["cfg"] = L.exp_id
W = L.pivot_table(index=["cfg", "phase", "description"], columns="period", values=["n", "expectancy_R", "ci90_lo", "ci90_hi", "win_rate", "profit_factor"]).reset_index()
W.columns = ["_".join([c for c in col if c]) for col in W.columns]
P4 = [p for p in ["train", "valid", "test", "presample"] if f"expectancy_R_{p}" in W]
W["min_period_expectancy_R"] = W[[f"expectancy_R_{p}" for p in P4]].min(axis=1)
W["periods_positive"] = (W[[f"expectancy_R_{p}" for p in P4]] > 0).sum(axis=1)
W["n_total"] = W[[f"n_{p}" for p in P4]].sum(axis=1)
R = W[W.n_total >= 60].sort_values(["periods_positive", "min_period_expectancy_R"], ascending=False)
R.to_csv(OUT / "ranked_strategies.csv", index=False)
cols = ["cfg", "n_train", "expectancy_R_train", "ci90_lo_train", "n_valid", "expectancy_R_valid", "n_test", "expectancy_R_test",
        "ci90_hi_test", "n_presample", "expectancy_R_presample", "periods_positive", "min_period_expectancy_R"]
md(R[cols].head(20), "Ranked short configurations (robustness rank: # periods with positive expectancy, then worst-period expectancy; n_total>=60)")
md(R[cols].tail(5), "Bottom 5")
P1 = pd.read_csv(OUT / "phase1_ma_comparison.csv")
md(P1[["pair", "period", "events", "events_per_ticker_year", "whipsaw10_rate", "entry_dd_from_60d_high_pct_med", "fwd20_mean",
       "fwd20_excess_vs_uncond", "mfe20_atr_med", "mae20_atr_med", "trade_n", "trade_win_rate", "trade_expectancy_R", "trade_ci90_lo", "trade_ci90_hi"]],
   "Phase 1 MA pairs (fwd returns are gross SHORT returns from next open; trade R net of costs)")
P2 = pd.read_csv(OUT / "phase2_filters.csv")
piv = P2.pivot_table(index="filter", columns="period", values="pass_minus_fail_R")
piv["periods_helping"] = (piv[["train", "valid", "test", "presample"]] > 0).sum(axis=1)
md(piv.reset_index()[["filter", "train", "valid", "test", "presample", "periods_helping"]].sort_values("periods_helping", ascending=False),
   "Phase 2: filter information = expectancy(pass) - expectancy(fail), R, on baseline EMA21/SMA50 cross, exit A")
piv2 = P2.pivot_table(index="filter", columns="period", values="pass_expectancy_R")
md(piv2.reset_index()[["filter", "train", "valid", "test", "presample"]], "Phase 2: expectancy of filtered (pass) set, R")
G = pd.read_csv(OUT / "phase34_entry_exit_grid.csv")
for per in ["train", "test"]:
    md(G[G.period == per][["entry", "exit", "n", "win_rate", "avg_win_R", "avg_loss_R", "profit_factor", "expectancy_R", "ci90_lo", "ci90_hi", "avg_bars", "mfe_R_med", "mae_R_med"]],
       f"Phases 3-4 entry x exit grid — {per}")
M = pd.read_csv(OUT / "phase5_portfolio_metrics.csv")
for w in ["main_2015_2026", "train", "valid", "test", "presample_2007_2014"]:
    md(M[M.window == w][["strategy", "CAGR", "ann_vol", "Sharpe_excess", "Sortino_excess", "max_drawdown", "Calmar", "avg_gross_exposure",
                         "time_in_market", "exposure_adj_excess_return"]], f"Phase 5 portfolio — {w}")
B = pd.read_csv(OUT / "phase6_breakdowns_ticker_regime.csv")
md(B[["config", "dimension", "group", "n", "win_rate", "expectancy_R", "ci90_lo", "ci90_hi", "profit_factor"]], "Phase 6 breakdowns by period / ticker / regime")
S = pd.read_csv(OUT / "phase7_cost_stress.csv")
md(S.pivot_table(index=["config", "costs"], columns="period", values="expectancy_R").reset_index(), "Phase 7 cost stress — expectancy R")
md(pd.read_csv(OUT / "phase7_defensive_vs_volmatched.csv").rename(columns={"Unnamed: 0": "strategy"}), "Phase 7 defensive walk-forward vs vol-matched static mix (OOS 2012-2026)")
(OUT / "REPORT_TABLES.md").write_text("# Auto-generated result tables\n" + "".join(O))
print(R[cols].head(8).round(3).to_string(index=False)); print(len(R), "configs ranked")
