import sys; sys.path.insert(0, ".")
from lib2 import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = pd.read_csv(OUT / "stage1_signal_tests.csv"); LD = pd.read_csv(OUT / "stage1_lead_vs_21_50_cross.csv")
def piv(uni, h):
    x = R[(R.universe == uni) & (R.h == h)]
    a = x.pivot_table(index="signal", columns="period", values="mean_excess_atr").add_prefix(f"xs{h}_")
    b = x[x.period == "train"].set_index("signal")[["n", "p_one_sided", "bh_q_train", "coef_atr", "p_one_sided_neg"]].add_suffix(f"_train_h{h}")
    return a.join(b)
T = piv("PRE_CROSS", 5).join(piv("PRE_CROSS", 20)).reset_index().merge(LD, on="signal", how="left")
T["family"] = T.signal.map(family)
ref = piv("ALL", 5).join(piv("ALL", 20)).loc[["REF_21EMA_x<50SMA"]].reset_index()
ref["family"] = "REF"
T = pd.concat([T, ref], ignore_index=True).sort_values(["family", "signal"])
T.to_csv(OUT / "signal_comparison_table.csv", index=False)
cols = ["family", "signal", "n_train_h20", "xs5_train", "xs20_train", "p_one_sided_train_h20", "bh_q_train_train_h20", "coef_atr_train_h20",
        "xs20_valid", "xs20_test", "xs20_presample", "median_lead_sessions", "lift", "coverage_of_crosses_20d"]
md = "# Signal comparison (PRE_CROSS universe; reference cross uses ALL)\n\nxsH = mean excess forward return in ATR units vs the same ticker's random-day mean. Negative = bearish.\n\n"
md += T[cols].round(3).to_markdown(index=False)
for f, t in [("replicationA_results.csv", "Addendum A replication (495 other S&P members; excess in 20d-stdev units)"),
             ("options_context_atm_put.csv", "Context: 1-month ATM put held to expiry"), ("stage2_walkforward_selection.csv", "Walk-forward selection by year"),
             ("stage2_reference_21_50_cross.csv", "Reference: 21/50 cross forward excess")]:
    md += f"\n\n## {t}\n\n" + pd.read_csv(OUT / f).round(4).to_markdown(index=False)
(OUT / "REPORT_TABLES_phase2.md").write_text(md)
x = T[T.family != "REF"]
fig, ax = plt.subplots(1, 2, figsize=(14, 5.5))
colors = {"1_MA_deterioration": "#d62728", "2_downside_volume": "#1f77b4", "3_relative_weakness": "#2ca02c", "4_breadth_regime": "#9467bd"}
for a, per in zip(ax, ["train", "test"]):
    for fam, g in x.groupby("family"):
        a.scatter(g.lift, g[f"xs20_{per}"], s=30, label=fam, color=colors[fam])
    r = T[T.family == "REF"]; a.axhline(0, color="k", lw=0.8); a.axvline(1, color="gray", lw=0.6, ls=":")
    a.axhline(float(r[f"xs20_{per}"].iloc[0]), color="orange", ls="--", lw=1, label="21/50 cross (ref)")
    a.set_xlabel("earliness: P(21/50 cross within 20d | signal) / base rate"); a.set_ylabel("20-day excess fwd return (ATR units)")
    a.set_title(f"{per}: earlier ≠ more predictive (below 0 = bearish)"); a.grid(alpha=.3)
ax[0].legend(fontsize=8); fig.tight_layout(); fig.savefig(OUT / "earliness_vs_predictiveness.png", dpi=110)
print(T[cols].round(3).head(60).to_string(index=False))
