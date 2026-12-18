"""Breadth from CURRENT S&P 500 members, each counted only on/after its Wikipedia 'Date added'.
Survivorship-biased (removed members unavailable) — documented in REPORT. Output: data/breadth.csv"""
import pandas as pd, numpy as np
from pathlib import Path
D = Path(__file__).resolve().parent / "data"
cur = pd.read_csv(D / "sp500_current_wikipedia.csv")
added = pd.to_datetime(cur["Date added"], errors="coerce")
added.index = cur.Symbol.astype(str).str.replace(".", "-", regex=False)
closes = {}
for f in (D / "constituents").glob("*.csv"):
    s = pd.read_csv(f, parse_dates=["date"]).set_index("date").close
    closes[f.stem] = s[~s.index.duplicated()]
C = pd.DataFrame(closes).sort_index().loc["2005-01-01":]
member = pd.DataFrame({s: C.index >= (added.get(s) if pd.notna(added.get(s)) else pd.Timestamp("1900-01-01")) for s in C}, index=C.index)
out = pd.DataFrame(index=C.index)
for n in (20, 50, 200):
    ma = C.rolling(n, min_periods=n).mean()
    valid = member & ma.notna() & C.notna()
    out[f"pct_above{n}"] = 100 * ((C > ma) & valid).sum(axis=1) / valid.sum(axis=1)
    out[f"n_valid{n}"] = valid.sum(axis=1)
chg = C.diff(); valid = member & chg.notna()
adv = ((chg > 0) & valid).sum(axis=1); dec = ((chg < 0) & valid).sum(axis=1)
out["advancers"], out["decliners"] = adv, dec
out["ad_line"] = (adv - dec).cumsum()
out.reset_index().rename(columns={"index": "date"}).to_csv(D / "breadth.csv", index=False)
print(out.iloc[[250, 1500, 3000, -1]].round(1).to_string()); print("symbols:", C.shape[1])
