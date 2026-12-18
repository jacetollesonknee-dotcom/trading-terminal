"""Phase 4b: filter COMBINATIONS, only after Phase 2 measured each alone.
Pre-registered: candidate configs = top-3 by TRAIN ci90_lo (n>=30) from the Phase 3-4 grid
plus the baseline A_cross/A. Filters = all subsets of the 5 filters with the largest TRAIN
pass-minus-fail improvement or a priori importance (F1, F2, F3 rvol>=1.2, F4, F7<=1.5ATR).
Selection uses TRAIN only. All cells logged (count toward multiple testing)."""
import sys, itertools; sys.path.insert(0, ".")
from lib import *

U = universe()
G = pd.read_csv(OUT / "phase34_entry_exit_grid.csv")
tr = G[(G.period == "train") & (G.n >= 30)].sort_values("ci90_lo", ascending=False)
cands = [tuple(x) for x in tr[["entry", "exit"]].head(3).values] + [("A_cross", "A")]
print("candidates:", cands)
FS = ["F1_sma50_declining", "F2_below_sma200", "F3_rvol>=1.2", "F4_bear_candle_bottom30", "F7_ext<=1.5ATR"]
rows = []
for en, ex in cands:
    for k in range(len(FS) + 1):
        for combo in itertools.combinations(FS, k):
            trs = []
            for s, d in U.items():
                F = filters(d, s); sig = entries(d)[en].copy()
                for c in combo: sig &= F[c]
                trs.append(simulate(d, s, sig, ex, start="2007-01-01"))
            T = pd.concat(trs); T["period"] = tag_period(T.signal_date)
            for per in ["train", "valid", "test", "presample"]:
                st = trade_stats(T[T.period == per])
                rows.append({"entry": en, "exit": ex, "filters": "+".join(combo) or "none", "k": k, "period": per, **st})
                log_experiment(f"P4b_{en}_{ex}_{'+'.join(combo) or 'none'}", "4b", "filter combination",
                               {"entry": en, "exit": ex, "filters": list(combo)}, per, st)
R = pd.DataFrame(rows); R.to_csv(OUT / "phase4b_filter_combos.csv", index=False)
W = R.pivot_table(index=["entry", "exit", "filters"], columns="period", values=["n", "expectancy_R", "ci90_lo"]).reset_index()
W.columns = ["_".join([c for c in col if c]) for col in W.columns]
W = W[W.n_train >= 30].sort_values("ci90_lo_train", ascending=False)
pd.set_option("display.width", 250)
print("configs tested:", len(R) // 4, " with train n>=30:", len(W))
print(W[["entry", "exit", "filters", "n_train", "expectancy_R_train", "ci90_lo_train", "n_valid", "expectancy_R_valid",
         "n_test", "expectancy_R_test", "n_presample", "expectancy_R_presample"]].head(15).round(3).to_string(index=False))
print("\nany train expectancy > 0 ?", (R[(R.period == 'train') & (R.n >= 30)].expectancy_R > 0).sum())
print("train expectancy>0 with n>=10:", R[(R.period == 'train') & (R.n >= 10) & (R.expectancy_R > 0)][["entry","exit","filters","n","expectancy_R","ci90_lo"]].to_string(index=False))
