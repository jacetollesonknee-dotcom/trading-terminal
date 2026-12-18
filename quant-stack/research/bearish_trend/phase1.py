"""Phase 1: MA-pair comparison (event study + matched cross-back trades)."""
import sys; sys.path.insert(0, ".")
from lib import *

U = universe()
ev_all, rows = [], []
# unconditional short baseline: every day is an "event"
base = []
for s, d in U.items():
    e = event_study(d, pd.Series(True, index=d.index)); e["ticker"] = s; base.append(e)
base = pd.concat(base); base["period"] = tag_period(base.date)

for name, (f, sl) in MA_PAIRS.items():
    tr_all = []
    for s, d in U.items():
        sig = cross_below(d[f], d[sl])
        e = event_study(d, sig); e["ticker"] = s; e["pair"] = name
        # whipsaw: fast crosses back above slow within 10 sessions
        up = cross_above(d[f], d[sl]).values
        pos = {dt: i for i, dt in enumerate(d.index)}
        e["whipsaw10"] = [up[pos[dt] + 1: pos[dt] + 11].any() for dt in e.date]
        ev_all.append(e)
        tr = simulate(d, s, sig, "SIG", exit_sig=cross_above(d[f], d[sl]), start="2007-01-01")
        tr_all.append(tr)
    tr_all = pd.concat(tr_all); tr_all["period"] = tag_period(tr_all.signal_date)
    tr_all.to_csv(OUT / f"trades_phase1_{name.replace('/', '_')}.csv", index=False)
    ev = pd.concat([x for x in ev_all if x.pair.iloc[0] == name]); ev["period"] = tag_period(ev.date)
    for per in list(PERIODS) + ["ALL"]:
        evp = ev if per == "ALL" else ev[ev.period == per]
        bp = base if per == "ALL" else base[base.period == per]
        trp = tr_all if per == "ALL" else tr_all[tr_all.period == per]
        yrs = len(bp) / 252 / 8 if per != "ALL" else len(bp) / 252 / 8
        st = trade_stats(trp)
        r = {"pair": name, "period": per, "events": len(evp),
             "events_per_ticker_year": len(evp) / max(len(bp) / 252, 1e-9),
             "whipsaw10_rate": evp.whipsaw10.mean(),
             "entry_dd_from_60d_high_pct_med": evp.dd_from_60d_high_pct.median(),
             "entry_dd_from_60d_high_atr_med": evp.dd_from_60d_high_atr.median()}
        for h in (5, 10, 20, 40):
            r[f"fwd{h}_mean"] = evp[f"fwd{h}"].mean()
            r[f"fwd{h}_hit"] = (evp[f"fwd{h}"] > 0).mean()
            r[f"fwd{h}_excess_vs_uncond"] = evp[f"fwd{h}"].mean() - bp[f"fwd{h}"].mean()
        r["mfe20_atr_med"] = evp.mfe20_atr.median(); r["mae20_atr_med"] = evp.mae20_atr.median()
        r["mfe_mae_ratio"] = evp.mfe20_atr.mean() / evp.mae20_atr.mean()
        r.update({f"trade_{k}": v for k, v in st.items()})
        rows.append(r)
        log_experiment(f"P1_{name}", "1", f"{name} bearish cross, exit on cross back, next-open fills, net costs",
                       {"pair": name, "exit": "cross_back"}, per, st)

res = pd.DataFrame(rows)
res.to_csv(OUT / "phase1_ma_comparison.csv", index=False)
pd.concat(ev_all).to_csv(OUT / "phase1_events.csv", index=False)
ub = base.groupby("period")[["fwd5", "fwd10", "fwd20", "fwd40"]].mean()
ub.to_csv(OUT / "unconditional_short_baseline.csv")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
print("Unconditional short fwd returns (mean, gross):\n", ub.round(4))
cols = ["pair", "period", "events", "events_per_ticker_year", "whipsaw10_rate", "entry_dd_from_60d_high_pct_med",
        "fwd10_mean", "fwd20_mean", "fwd20_hit", "fwd20_excess_vs_uncond", "mfe20_atr_med", "mae20_atr_med",
        "trade_n", "trade_win_rate", "trade_expectancy_R", "trade_ci90_lo", "trade_ci90_hi", "trade_profit_factor"]
print(res[cols].round(3).to_string(index=False))
