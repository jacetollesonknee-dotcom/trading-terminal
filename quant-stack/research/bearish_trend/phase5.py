"""Phase 5: portfolio comparison. Configs fixed by the pre-registered rules (see REPORT.md)."""
import sys; sys.path.insert(0, ".")
from lib import *
from portfolio import short_book, sleeve_book, perf
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

U = universe()
SPEC = ["F1_sma50_declining", "F2_below_sma200", "F3_rvol>=1.2", "F4_bear_candle_bottom30"]
CONFIGS = {
    "BASE_A_cross_exitA": ("A_cross", "A", []),
    "SELECTED_B5uncond_exitB_rvol1.2_ext1.5": ("B_break5_unconditional", "B", ["F3_rvol>=1.2", "F7_ext<=1.5ATR"]),
    "SPEC_B5bear_exitE_F1F2F3F4": ("B_break5_in_bear", "E", SPEC),
    "DEF_A_cross_exitB": ("A_cross", "B", []),
}
def trades_for(en, ex, fl, costs=Costs()):
    out = []
    for s, d in U.items():
        F = filters(d, s); sig = entries(d)[en].copy()
        for c in fl: sig &= F[c]
        out.append(simulate(d, s, sig, ex, costs=costs, start="2006-06-01"))
    return pd.concat(out, ignore_index=True)

TR = {k: trades_for(*v) for k, v in CONFIGS.items()}
WINDOWS = {"main_2015_2026": ("2015-01-02", "2026-12-18"), "train": ("2015-01-02", "2020-12-31"),
           "valid": ("2021-01-04", "2022-12-30"), "test": ("2023-01-03", "2026-12-18"),
           "presample_2007_2014": ("2007-01-03", "2014-12-31")}
rows, curves = [], {}
for w, (a, b) in WINDOWS.items():
    tick = TICKERS if w != "presample_2007_2014" else [t for t in TICKERS if t != "META"]
    books = {}
    books["BuyHold_EW"], _ = sleeve_book(U, None, a, b, "buyhold", tickers=tick)
    books["BuyHold_SPY"], _ = sleeve_book(U, None, a, b, "buyhold", tickers=["SPY"])
    for k, T in TR.items():
        E, taken = short_book(U, T, a, b)
        books[f"ShortOnly|{k}"] = E
        if w == "main_2015_2026":
            taken.to_csv(OUT / f"portfolio_trades_shortonly_{k}.csv", index=False)
        books[f"LongCash|{k}"], _ = sleeve_book(U, T, a, b, "longcash", tickers=tick)
        books[f"LongShort|{k}"], _ = sleeve_book(U, T, a, b, "longshort", tickers=tick)
    for name, E in books.items():
        rows.append({"window": w, "strategy": name, **perf(E)})
        if w in ("main_2015_2026", "presample_2007_2014"):
            curves[(w, name)] = E
M = pd.DataFrame(rows); M.to_csv(OUT / "phase5_portfolio_metrics.csv", index=False)
for w in ("main_2015_2026", "presample_2007_2014"):
    eqs = pd.DataFrame({n: E.equity for (ww, n), E in curves.items() if ww == w})
    eqs.to_csv(OUT / f"portfolio_equity_curves_{w}.csv")
    dds = eqs / eqs.cummax() - 1; dds.to_csv(OUT / f"portfolio_drawdowns_{w}.csv")
    exps = pd.DataFrame({n: E.gross_exposure for (ww, n), E in curves.items() if ww == w}); exps.to_csv(OUT / f"portfolio_exposure_{w}.csv")
    for grp in ("ShortOnly", "LongCash", "LongShort"):
        cols = ["BuyHold_EW", "BuyHold_SPY"] + [c for c in eqs if c.startswith(grp)]
        fig, ax = plt.subplots(2, 1, figsize=(12, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
        for c in cols:
            ax[0].plot(eqs.index, eqs[c] / 1e3, lw=1.4 if "BuyHold" in c else 1.0, label=c.replace(grp + "|", ""))
            ax[1].plot(dds.index, dds[c] * 100, lw=1.0)
        ax[0].set_yscale("log"); ax[0].set_ylabel("equity ($k, log)"); ax[0].legend(fontsize=8); ax[0].grid(alpha=.3)
        ax[0].set_title(f"{grp} vs Buy & Hold — {w} (start $100k, net of modelled costs)")
        ax[1].set_ylabel("drawdown %"); ax[1].grid(alpha=.3)
        fig.tight_layout(); fig.savefig(OUT / f"equity_dd_{grp}_{w}.png", dpi=110); plt.close(fig)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
print(M[M.window.isin(["main_2015_2026", "test", "presample_2007_2014"])][["window", "strategy", "CAGR", "ann_vol", "Sharpe_excess", "Sortino_excess",
         "max_drawdown", "Calmar", "avg_gross_exposure", "time_in_market", "exposure_adj_excess_return"]].round(3).to_string(index=False))
