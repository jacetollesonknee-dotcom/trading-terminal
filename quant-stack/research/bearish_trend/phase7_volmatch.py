"""Is the long/cash overlay better than a static vol-matched mix of Buy&Hold + T-bills?
w is fixed ex ante per year from TRAILING data only (ratio of trailing vols), to avoid look-ahead."""
import sys; sys.path.insert(0, ".")
from lib import *
from portfolio import _tbill_daily
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
_, irx = load_aux()
GR = pd.read_csv(OUT / "phase7_longcash_grid_daily_returns.csv", index_col=0, parse_dates=True)
D = pd.read_csv(OUT / "phase7_walkforward_longcash_oos_daily.csv", index_col=0, parse_dates=True)
rf = _tbill_daily(irx, GR.index)
lc, bh = GR["A_cross|B"], GR["BuyHold_EW_daily_rebal"]
static = []
for Y in range(2012, 2027):
    past = slice("2007", str(Y - 1))
    w = lc[past].std() / bh[past].std()
    yr = str(Y)
    static.append(w * bh[yr] + (1 - w) * rf.reindex(bh[yr].index))
D["Static_volmatched_BH+Tbill"] = pd.concat(static)
def m(r):
    eq = (1 + r).cumprod(); yrs = len(r) / 252; x = r - rf.reindex(r.index).values
    return {"CAGR": eq.iloc[-1] ** (1 / yrs) - 1, "vol": r.std() * np.sqrt(252), "Sharpe_excess": x.mean() / x.std() * np.sqrt(252),
            "maxDD": (eq / eq.cummax() - 1).min(), "worst_year": r.groupby(r.index.year).apply(lambda z: (1 + z).prod() - 1).min()}
S = pd.DataFrame({c: m(D[c]) for c in D}).T
S.to_csv(OUT / "phase7_defensive_vs_volmatched.csv"); print(S.round(3).to_string())
yr = D.groupby(D.index.year).apply(lambda z: (1 + z).prod() - 1); yr.to_csv(OUT / "phase7_defensive_calendar_years.csv")
print(yr.round(3).to_string())
eq = (1 + D).cumprod(); dd = eq / eq.cummax() - 1
fig, ax = plt.subplots(2, 1, figsize=(12, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
for c in D: ax[0].plot(eq.index, eq[c], label=c); ax[1].plot(dd.index, dd[c] * 100)
ax[0].set_yscale("log"); ax[0].legend(); ax[0].grid(alpha=.3)
ax[0].set_title("Walk-forward OOS 2012-2026: long/cash overlay vs Buy&Hold EW vs vol-matched static mix (growth of $1)")
ax[1].set_ylabel("drawdown %"); ax[1].grid(alpha=.3); fig.tight_layout(); fig.savefig(OUT / "equity_dd_defensive_walkforward.png", dpi=110)
