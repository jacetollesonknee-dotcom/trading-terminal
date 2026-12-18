"""Phase-2 data: market/regime series + S&P 500 constituent prices for breadth.

Sources (all public):
  Yahoo v8 chart via the repo's YahooClient transport: ETFs, ^VIX3M, ^VXN, constituents
  FRED fredgraph CSV: BAA10Y (Moody's Baa - 10y Treasury, credit spread), VIXCLS, VXVCLS (VIX3M),
                      VXNCLS, VXAPLCLS, VXAZNCLS, VXGOGCLS (CBOE single-stock 30d IV indices)
  Wikipedia "List of S&P 500 companies": current members + dated changes table, used to
                      reconstruct approximate point-in-time membership.
Run from quant-stack/:  python research/early_bearish/fetch_phase2.py [--constituents]
"""
from __future__ import annotations
import io, sys, time
from datetime import datetime, timezone
from pathlib import Path
import httpx, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ingestion.yahoo_client import YahooClient  # noqa: E402
from ingestion._http import get_with_retry  # noqa: E402

D = Path(__file__).resolve().parent / "data"
P1 = int(datetime(2005, 1, 1, tzinfo=timezone.utc).timestamp())

def yahoo(c, sym):
    params = {"period1": P1, "period2": int(time.time()), "interval": "1d", "events": "div,split"}
    r = get_with_retry(c._client, f"/v8/finance/chart/{sym}", params=params, retries=3, backoff_s=2.0)
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    dates = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").normalize().tz_localize(None)
    df = pd.DataFrame({"date": dates, "open": q["open"], "high": q["high"], "low": q["low"],
                       "close": q["close"], "volume": q["volume"]}).dropna(subset=["close"])
    return df.drop_duplicates("date")

def fred(sid):
    r = httpx.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=60)
    d = pd.read_csv(io.StringIO(r.text)); d.columns = ["date", sid]
    d[sid] = pd.to_numeric(d[sid], errors="coerce"); d["date"] = pd.to_datetime(d["date"])
    return d.dropna()

def main(constituents: bool):
    for sid in ["BAA10Y", "VIXCLS", "VXVCLS", "VXNCLS", "VXAPLCLS", "VXAZNCLS", "VXGOGCLS"]:
        fred(sid).to_csv(D / f"FRED_{sid}.csv", index=False); print("FRED", sid)
    with YahooClient(timeout_s=30) as c:
        for s in ["RSP", "HYG", "LQD", "IEF", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "^VIX3M", "^VXN"]:
            df = yahoo(c, s); df.to_csv(D / f"{s.replace('^', '')}.csv", index=False)
            print(s, len(df), df.date.min().date()); time.sleep(1.0)
        if not constituents:
            return
        html = httpx.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", timeout=60,
                         headers={"User-Agent": "quant-stack-research/0.1 (research script)"}).text
        t = pd.read_html(io.StringIO(html))
        cur, chg = t[0], t[1]
        cur.to_csv(D / "sp500_current_wikipedia.csv", index=False)
        chg.columns = ["_".join([str(x) for x in col if "Unnamed" not in str(x)]) if isinstance(col, tuple) else col for col in chg.columns]
        chg.to_csv(D / "sp500_changes_wikipedia.csv", index=False)
        syms = set(cur["Symbol"].astype(str))
        rem_col = [c_ for c_ in chg.columns if c_.lower().startswith("removed") and "ticker" in c_.lower()][0]
        add_col = [c_ for c_ in chg.columns if c_.lower().startswith("added") and "ticker" in c_.lower()][0]
        syms |= set(chg[rem_col].dropna().astype(str)) | set(chg[add_col].dropna().astype(str))
        syms = sorted(s.strip().replace(".", "-") for s in syms if s.strip() and s.strip() != "nan")
        print("constituent symbols to fetch:", len(syms))
        ok, miss = 0, []
        for s in syms:
            f = D / "constituents" / f"{s}.csv"
            if f.exists(): ok += 1; continue
            try:
                df = yahoo(c, s); df[["date", "close", "volume"]].to_csv(f, index=False); ok += 1
            except Exception as e:  # unknown/delisted symbol on Yahoo
                miss.append((s, type(e).__name__))
            time.sleep(0.8)
        pd.DataFrame(miss, columns=["symbol", "error"]).to_csv(D / "constituents_missing.csv", index=False)
        print("fetched", ok, "missing", len(miss))
    (D / "FETCHED_AT.txt").write_text(datetime.now(timezone.utc).isoformat() + "\n")

if __name__ == "__main__":
    main("--constituents" in sys.argv)
