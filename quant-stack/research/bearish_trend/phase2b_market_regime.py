"""Phase 2b (supplemental, added because the Objective names 'market regime' but the Phase 2
list only covers the stock's own 200 SMA). Market-regime filters on SPY, measured individually
on (a) baseline A_cross/A and (b) the user-spec stack B_break5_in_bear/E + F1+F2+F3(1.2)+F4."""
import sys; sys.path.insert(0, ".")
from lib import *

U = universe(); spy = U["SPY"]; vix, _ = load_aux()
MR = {"M0_none": pd.Series(True, index=spy.index),
      "M1_SPY<SMA200": spy.close < spy.sma200,
      "M2_SPY_EMA21<SMA50": spy.ema21 < spy.sma50,
      "M3_SPY<SMA200_and_SMA200_falling": (spy.close < spy.sma200) & (spy.sma200 < spy.sma200.shift(20)),
      "M4_VIX>=20": vix.reindex(spy.index).ffill() >= 20}
SPEC = ["F1_sma50_declining", "F2_below_sma200", "F3_rvol>=1.2", "F4_bear_candle_bottom30"]
rows = []
for label, en, ex, fl in [("baseline A_cross/A", "A_cross", "A", []),
                          ("spec stack B_in_bear/E+F1+F2+F3+F4", "B_break5_in_bear", "E", SPEC)]:
    for m, ms in MR.items():
        trs = []
        for s, d in U.items():
            F = filters(d, s); sig = entries(d)[en] & ms.reindex(d.index).fillna(False)
            for c in fl: sig &= F[c]
            trs.append(simulate(d, s, sig, ex, start="2007-01-01"))
        T = pd.concat(trs); T["period"] = tag_period(T.signal_date)
        for per in ["train", "valid", "test", "presample"]:
            st = trade_stats(T[T.period == per])
            rows.append({"config": label, "market_filter": m, "period": per, **st})
            log_experiment(f"P2b_{en}_{ex}_{m}", "2b", f"{label} + {m}", {"entry": en, "exit": ex, "filters": fl, "market": m}, per, st)
R = pd.DataFrame(rows); R.to_csv(OUT / "phase2b_market_regime.csv", index=False)
W = R.pivot_table(index=["config", "market_filter"], columns="period", values=["n", "expectancy_R", "ci90_lo", "ci90_hi"])
pd.set_option("display.width", 250)
print(W.round(3).to_string())
