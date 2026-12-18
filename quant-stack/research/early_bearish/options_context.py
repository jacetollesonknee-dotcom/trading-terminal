"""CONTEXT ONLY (no signal passed, so no strategy is built): what does a 1-month ATM put held to
expiry earn on signal days vs all days? Entry premium = Black-Scholes with the historical 30-day IV
index (VIX->SPY, VXN->QQQ, VXAPL/VXAZN/VXGOG -> AAPL/AMZN/GOOGL from 2010-06), r = 13w T-bill,
q = trailing-12m dividend yield, T = 21 sessions. Payoff = max(K - S_T, 0) on the ACTUAL close 21
sessions later. Costs: half-spread 1% (ETF) / 3% (stock) of premium paid at entry.
Caveat: 30-day vol indices are variance-swap style and include OTM skew, so they run ~1-3 vol pts
above ATM IV -> premium modestly OVERSTATED (biases against the put buyer)."""
import sys; sys.path.insert(0, ".")
from lib2 import *
from scipy.stats import norm

U, M, P, SIG = build_panel()
_, irx = L1.load_aux()
ivsrc = {"SPY": ("VIXCLS", 0.01), "QQQ": ("VXNCLS", 0.01), "AAPL": ("VXAPLCLS", 0.03), "AMZN": ("VXAZNCLS", 0.03), "GOOGL": ("VXGOGCLS", 0.03)}
def bs_put(S, K, T, r, q, s):
    d1 = (np.log(S / K) + (r - q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return K * np.exp(-r * T) * norm.cdf(-d2) - S * np.exp(-q * T) * norm.cdf(-d1), -np.exp(-q * T) * norm.cdf(-d1)
rows = []
EARLY = [s for s in SIG if s[:2] in ("S1", "S2", "S3", "M_")]
for tk, (fid, hs) in ivsrc.items():
    d = U[tk]; iv = pd.read_csv(DATA / f"FRED_{fid}.csv", parse_dates=["date"]).set_index("date")[fid].reindex(d.index).ffill() / 100
    S0 = d.close; ST = d.close.shift(-21); T = 21 / 252
    r = irx.reindex(d.index).ffill().fillna(0); q = (d["div"].rolling(252).sum() / d.close).fillna(0)
    prem, delta = bs_put(S0, S0, T, r, q, iv)
    pay = np.maximum(S0 - ST, 0)
    ret = (pay - prem * (1 + hs)) / (prem * (1 + hs))
    rv = np.log(d.close).diff().rolling(21).std().shift(-21) * np.sqrt(252)
    df = pd.DataFrame({"ret": ret, "iv": iv, "rv_next21": rv, "prem_pct": prem / S0, "delta": delta,
                       "theta_per_day_pct": -(prem / S0) / 21})  # avg decay of premium if spot unchanged (approx.)
    g = P[P.ticker == tk].set_index("date")
    any_early = g[[s for s in EARLY if s in g]].any(axis=1) & g.pre_cross
    df = df.join(any_early.rename("any_early_signal")).join(g["period"])
    df = df[df.iv.notna() & df.ret.notna() & (df.period != "none")]
    for lab, m_ in {"all_days": df.ret.notna(), "any_early_signal_pre_cross": df.any_early_signal.fillna(False)}.items():
        for per in ["ALL", "train", "valid", "test", "presample"]:
            x = df[m_ & ((df.period == per) if per != "ALL" else True)]
            if len(x) < 30: continue
            rows.append({"ticker": tk, "days": lab, "period": per, "n": len(x), "mean_put_return": x.ret.mean(), "median_put_return": x.ret.median(),
                         "pct_expire_profitable": (x.ret > 0).mean(), "mean_IV": x.iv.mean(), "mean_RV_next21": x.rv_next21.mean(),
                         "IV_minus_RV_volpts": 100 * (x.iv - x.rv_next21).mean(), "mean_premium_pct_spot": x.prem_pct.mean()})
O = pd.DataFrame(rows); O.to_csv(OUT / "options_context_atm_put.csv", index=False)
pd.set_option("display.width", 220)
print(O[O.period == "ALL"].round(3).to_string(index=False))
