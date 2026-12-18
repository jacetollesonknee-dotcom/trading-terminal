"""Phases 3-4: entry x exit grid (no extra filters). Every cell logged."""
import sys; sys.path.insert(0, ".")
from lib import *

U = universe()
ENTRIES = list(entries(U["SPY"]).keys())
EXITS = {"A": "EMA21 crosses above SMA50 -> next open", "B": "close > SMA50 -> next open",
         "C": "2ATR stop / 4ATR target (frozen ATR)", "D": "2ATR initial stop + 2.5ATR trail",
         "E": "50% at 2ATR, rest trailed 2.5ATR, 2ATR initial stop"}
rows, alltr = [], []
for en in ENTRIES:
    # event-level gross forward returns for the entry definition
    ev = pd.concat([event_study(d, entries(d)[en]).assign(ticker=s) for s, d in U.items()])
    ev["period"] = tag_period(ev.date)
    for ex in EXITS:
        tr = pd.concat([simulate(d, s, entries(d)[en], ex, start="2007-01-01") for s, d in U.items()])
        tr["period"] = tag_period(tr.signal_date); tr["entry_rule"] = en; tr["exit_rule"] = ex
        alltr.append(tr)
        for per in ["train", "valid", "test", "presample", "ALL"]:
            P = tr if per == "ALL" else tr[tr.period == per]
            E = ev if per == "ALL" else ev[ev.period == per]
            st = trade_stats(P)
            rows.append({"entry": en, "exit": ex, "period": per, **st,
                         "ev_n": len(E), "ev_fwd10": E.fwd10.mean(), "ev_fwd20": E.fwd20.mean(),
                         "ev_fwd20_hit": (E.fwd20 > 0).mean()})
            log_experiment(f"P34_{en}_{ex}", "3-4", f"{en} entry, exit {ex}: {EXITS[ex]}",
                           {"entry": en, "exit": ex}, per, st)
G = pd.DataFrame(rows); G.to_csv(OUT / "phase34_entry_exit_grid.csv", index=False)
pd.concat(alltr).to_csv(OUT / "trades_phase34_grid.csv", index=False)
pd.set_option("display.width", 250)
for per in ["train", "valid", "test", "presample"]:
    print(f"\n=== {per} ===")
    print(G[G.period == per][["entry", "exit", "n", "n_clusters", "win_rate", "avg_win_R", "avg_loss_R", "profit_factor",
                              "expectancy_R", "ci90_lo", "ci90_hi", "p_boot_le0", "avg_bars", "ev_fwd20"]].round(3).to_string(index=False))
