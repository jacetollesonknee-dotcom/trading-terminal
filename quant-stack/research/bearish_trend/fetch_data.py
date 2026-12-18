"""Fetch daily OHLCV + dividends/splits from Yahoo's chart endpoint via the
repo's own YahooClient transport (honest UA, retry policy).

Price convention (Yahoo v8 chart, interval=1d):
  open/high/low/close/volume : split-adjusted, NOT dividend-adjusted
  adjclose                   : split + dividend adjusted (used only for checks)
  events.dividends           : cash amount per (split-adjusted) share on ex-date
Run: python research/bearish_trend/fetch_data.py   (from quant-stack/)
"""
from __future__ import annotations
import json, sys, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ingestion.yahoo_client import YahooClient  # noqa: E402
from ingestion._http import get_with_retry  # noqa: E402

OUT = Path(__file__).resolve().parent / "data"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "^VIX", "^IRX"]

def to_frames(sym, res):
    ts = res["timestamp"]; q = res["indicators"]["quote"][0]
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    # Yahoo daily timestamps are session-open instants in UTC; convert to NY date
    dates = pd.to_datetime(ts, unit="s", utc=True).tz_convert("America/New_York").date
    df = pd.DataFrame({"date": pd.to_datetime(dates), "open": q["open"], "high": q["high"],
                       "low": q["low"], "close": q["close"], "volume": q["volume"],
                       "adjclose": adj if adj else q["close"]})
    ev = res.get("events", {}) or {}
    divs = pd.DataFrame([{"date": pd.Timestamp(int(k), unit="s", tz="UTC").tz_convert("America/New_York").normalize().tz_localize(None),
                          "dividend": v["amount"]}
                         for k, v in (ev.get("dividends") or {}).items()])
    spl = pd.DataFrame([{"date": pd.Timestamp(int(k), unit="s", tz="UTC").tz_convert("America/New_York").normalize().tz_localize(None),
                         "num": v["numerator"], "den": v["denominator"]}
                        for k, v in (ev.get("splits") or {}).items()])
    return df, divs, spl

with YahooClient(timeout_s=30) as c:
    for s in SYMS:
        # range=max silently downsamples to monthly; explicit period1/period2 keeps daily bars
        params = {"period1": int(datetime(2005, 1, 1, tzinfo=timezone.utc).timestamp()),
                  "period2": int(datetime.now(timezone.utc).timestamp()),
                  "interval": "1d", "events": "div,split"}
        r = get_with_retry(c._client, f"/v8/finance/chart/{s}", params=params, retries=3, backoff_s=1.0)
        res = r.json()["chart"]["result"][0]
        df, divs, spl = to_frames(s, res)
        name = s.replace("^", "")
        df.to_csv(OUT / f"{name}.csv", index=False)
        if len(divs): divs.sort_values("date").to_csv(OUT / f"{name}_div.csv", index=False)
        if len(spl): spl.sort_values("date").to_csv(OUT / f"{name}_split.csv", index=False)
        print(s, len(df), df.date.min().date(), df.date.max().date(), "divs", len(divs), "splits", len(spl))
        time.sleep(1.5)
(OUT / "FETCHED_AT.txt").write_text(datetime.now(timezone.utc).isoformat() + " source=Yahoo Finance v8 chart endpoint\n")
