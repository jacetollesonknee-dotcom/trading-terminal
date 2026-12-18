"""Phase 2: each filter measured INDEPENDENTLY on the baseline EMA21/SMA50 cross.
Evaluation: (a) gross fwd-20 short return of events, (b) net trade R with baseline
exit A (EMA21 crosses back above SMA50). Pass-set vs fail-set vs baseline."""
import sys; sys.path.insert(0, ".")
from lib import *

U = universe()
fk = list(filters(U["SPY"], "SPY").keys())
recs = []  # one row per (ticker, signal) with filter flags + outcomes
for s, d in U.items():
    sig = entries(d)["A_cross"]
    tr = simulate(d, s, sig, "A", start="2007-01-01")
    ev = event_study(d, sig).set_index("date")
    F = filters(d, s)
    for _, t in tr.iterrows():
        r = {"ticker": s, "signal_date": t.signal_date, "entry_date": t.entry_date, "R": t.R, "ret": t.ret,
             "bars_held": t.bars_held, "mfe_R": t.mfe_R, "mae_R": t.mae_R,
             "fwd20": ev.fwd20.get(t.signal_date, np.nan)}
        for k in fk:
            r[k] = bool(F[k].get(t.signal_date, False))
        recs.append(r)
T = pd.DataFrame(recs); T["period"] = tag_period(T.signal_date)
T.to_csv(OUT / "trades_phase2_baseline_with_filter_flags.csv", index=False)

rows = []
for per in ["train", "valid", "test", "presample", "ALL"]:
    P = T if per == "ALL" else T[T.period == per]
    b = trade_stats(P)
    rows.append({"filter": "BASELINE (no filter)", "period": per, "pass_rate": 1.0, **{f"pass_{k}": v for k, v in b.items()},
                 "pass_fwd20": P.fwd20.mean()})
    log_experiment("P2_BASELINE", "2", "EMA21/SMA50 cross, exit A", {"entry": "A_cross", "exit": "A"}, per, b)
    for k in fk:
        ps, fl = P[P[k]], P[~P[k]]
        sp, sf = trade_stats(ps), trade_stats(fl)
        rows.append({"filter": k, "period": per, "pass_rate": len(ps) / max(len(P), 1),
                     **{f"pass_{a}": v for a, v in sp.items()},
                     "fail_n": sf.get("n", 0), "fail_expectancy_R": sf.get("expectancy_R", np.nan),
                     "delta_vs_baseline_R": sp.get("expectancy_R", np.nan) - b["expectancy_R"],
                     "pass_minus_fail_R": sp.get("expectancy_R", np.nan) - sf.get("expectancy_R", np.nan),
                     "pass_fwd20": ps.fwd20.mean(), "fail_fwd20": fl.fwd20.mean()})
        log_experiment(f"P2_{k}", "2", f"baseline + {k} only", {"entry": "A_cross", "exit": "A", "filter": k}, per, sp)
R = pd.DataFrame(rows); R.to_csv(OUT / "phase2_filters.csv", index=False)
pd.set_option("display.width", 250)
for per in ["train", "valid", "test", "presample"]:
    print(f"\n=== {per} ===")
    print(R[R.period == per][["filter", "pass_rate", "pass_n", "pass_win_rate", "pass_expectancy_R", "pass_ci90_lo", "pass_ci90_hi",
                              "fail_expectancy_R", "pass_minus_fail_R", "pass_fwd20", "fail_fwd20"]].round(3).to_string(index=False))
