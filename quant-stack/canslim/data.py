"""Market-data I/O for the CAN SLIM engine (Yahoo chart endpoint)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from canslim.bars import Bars
from ingestion.yahoo_client import YahooClient, YahooClientError

_UA = "Mozilla/5.0 (compatible; quant-stack-canslim/0.1)"


def fetch_bars(client: YahooClient, symbol: str, period: str = "2y") -> Bars | None:
    """Daily bars, oldest first. Returns None if Yahoo has nothing usable."""
    try:
        eb = client.get_history(symbol, period=period, interval="1d")  # type: ignore[arg-type]
    except (YahooClientError, Exception):
        return None
    if not eb:
        return None
    rows = [(b.as_of.date(), b.open, b.high, b.low, b.close, float(b.volume)) for b in eb]
    # Yahoo occasionally duplicates the live bar; keep the last per date.
    dedup: dict[Any, tuple[Any, ...]] = {r[0]: r for r in rows}
    return Bars.from_rows(symbol, list(dedup.values()))  # type: ignore[arg-type]


def fetch_many(
    symbols: list[str], period: str = "2y", pause_s: float = 0.0, workers: int = 8,
) -> dict[str, Bars]:
    """Fetch daily bars concurrently (Yahoo tolerates ~8 parallel requests)."""
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    out: dict[str, Bars] = {}
    with YahooClient(timeout_s=15.0) as yc:

        def one(s: str) -> tuple[str, Bars | None]:
            if pause_s:
                time.sleep(pause_s)
            return s, fetch_bars(yc, s, period)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            for s, b in ex.map(one, symbols):
                if b is not None and len(b) > 0:
                    out[s] = b
    return out


@dataclass(frozen=True)
class ExtendedQuote:
    symbol: str
    regular_close: float      # last regular-session close
    last: float               # latest trade incl. pre/post market
    change_pct: float         # last vs regular close


def fetch_extended_quote(symbol: str) -> ExtendedQuote | None:
    """Latest pre/post-market print vs the last regular close."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    params = {"range": "1d", "interval": "5m", "includePrePost": "true"}
    try:
        r = httpx.get(url, params=params, headers={"User-Agent": _UA}, timeout=10.0)
        res = r.json()["chart"]["result"][0]
    except Exception:
        return None
    meta = res.get("meta", {})
    if meta.get("instrumentType") == "FUTURE":
        # futures trade nearly 24h: compare with the prior settlement instead
        reg = meta.get("previousClose") or meta.get("chartPreviousClose")
    else:
        reg = meta.get("regularMarketPrice") or meta.get("chartPreviousClose")
    closes = [x for x in (res.get("indicators", {}).get("quote") or [{}])[0].get("close") or [] if x]
    if not reg:
        return None
    last = float(closes[-1]) if closes else float(reg)
    return ExtendedQuote(symbol, float(reg), last, (last / float(reg) - 1) * 100)
