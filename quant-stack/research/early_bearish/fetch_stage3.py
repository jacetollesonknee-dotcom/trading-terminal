"""Stage 3 (Addendum B) data: long daily histories (1990+) for SPY, QQQ, sector ETFs, RSP, HYG, IEF;
FRED 3-month T-bill (DTB3). Saved to data/long/ (prior data untouched). Uses the repo's YahooClient."""
import sys, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ingestion.yahoo_client import YahooClient  # noqa: E402
from ingestion._http import get_with_retry  # noqa: E402
import fetch_phase2 as F

D = Path(__file__).resolve().parent / "data" / "long"
P1 = int(datetime(1990, 1, 1, tzinfo=timezone.utc).timestamp())

def yahoo(c, sym):
    params = {"period1": P1, "period2": int(time.time()), "interval": "1d", "events": "div,split"}
    r = get_with_retry(c._client, f"/v8/finance/chart/{sym}", params=params, retries=3, backoff_s=2.0)
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    dates = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/New_York").normalize().tz_localize(None)
    df = pd.DataFrame({"date": dates, "open": q["open"], "high": q["high"], "low": q["low"],
                       "close": q["close"], "volume": q["volume"], "adjclose": adj}).dropna(subset=["close"])
    return df.drop_duplicates("date")

if __name__ == "__main__":
    D.mkdir(parents=True, exist_ok=True)
    F.fred("DTB3").to_csv(D / "FRED_DTB3.csv", index=False)
    with YahooClient(timeout_s=30) as c:
        for s in ["SPY", "QQQ", "RSP", "HYG", "IEF", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "^GSPC"]:
            df = yahoo(c, s); df.to_csv(D / f"{s.replace('^', '')}.csv", index=False)
            print(s, len(df), df.date.min().date(), df.date.max().date()); time.sleep(1.0)
    (D / "FETCHED_AT.txt").write_text(datetime.now(timezone.utc).isoformat() + "\n")
