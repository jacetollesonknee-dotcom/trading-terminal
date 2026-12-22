"""Market-data I/O for the CAN SLIM engine (Yahoo chart endpoint)."""

from __future__ import annotations

import math
import time
from bisect import bisect_left
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from canslim.bars import Bars
from ingestion.yahoo_client import YahooClient, YahooClientError, _parse_bars, _parse_corp_actions

SPECIAL_DIV = 0.10  # a dividend this large a share of the price moves the chart like a split
_UA = "Mozilla/5.0 (compatible; quant-stack-canslim/0.1)"


def fetch_bars(client: YahooClient, symbol: str, period: str = "2y") -> Bars | None:
    """Daily bars, oldest first. Returns None if Yahoo has nothing usable."""
    try:
        # one request for the prices and Yahoo's own split and dividend records
        res = client._chart(symbol, period=period, interval="1d", events="div,split")  # type: ignore[arg-type]
        eb = _parse_bars(res, symbol=symbol, interval="1d")
    except (YahooClientError, Exception):
        return None
    if not eb:
        return None
    rows = [(b.as_of.date(), b.open, b.high, b.low, b.close, float(b.volume)) for b in eb]
    # Yahoo occasionally duplicates the live bar; keep the last per date.
    dedup: dict[Any, tuple[Any, ...]] = {r[0]: r for r in rows}
    bars = Bars.from_rows(symbol, list(dedup.values()))  # type: ignore[arg-type]
    try:
        acts = _parse_corp_actions(res, symbol=symbol)
    except Exception:  # the prices are still usable without the records
        return bars
    return adjust(bars, [(a.ex_date, a.ratio, a.cash_amount) for a in acts])


def adjust(b: Bars, actions: list[tuple[date, float | None, float | None]]) -> Bars:
    """Remove price drops that are not losses, using Yahoo's own records.

    * a split Yahoo has listed but not yet applied to the older prices (Embraer, 4-for-1, 2026-11-16);
    * a special dividend worth SPECIAL_DIV or more of the price (Symantec's $12 on a $28 stock).
    Ordinary dividends stay out, as on the charts O'Neil's method reads.
    """
    o, h, lo, c, v = (x.copy() for x in (b.open, b.high, b.low, b.close, b.volume))
    changed = False
    for ex, ratio, cash in sorted(actions, key=lambda a: a[0]):
        i = bisect_left(b.dates, ex)
        if not 0 < i < len(b) or o[i] <= 0 or c[i - 1] <= 0:
            continue
        k = 1.0
        if ratio and (ratio >= 1.2 or ratio <= 1 / 1.2):
            seen = math.log(o[i] / c[i - 1])
            if abs(seen + math.log(ratio)) < abs(seen):  # the drop matches the split: older prices were not adjusted
                k = 1 / ratio
                v[:i] *= ratio
        elif cash and SPECIAL_DIV <= cash / c[i - 1] < 0.95:
            k = 1 - cash / c[i - 1]
        if k != 1.0:
            changed = True
            for x in (o, h, lo, c):
                x[:i] *= k
    return Bars(b.symbol, b.dates, o, h, lo, c, v) if changed else b


def drop_open_session(bars: dict[str, Bars], now: datetime | None = None) -> dict[str, Bars]:
    """Without today's bar while the New York session is still running, so a test never reads a partial day."""
    ny = (now or datetime.now(UTC)).astimezone(ZoneInfo("America/New_York"))
    if (ny.hour, ny.minute) >= (16, 15):
        return bars
    return {s: (b.upto(len(b) - 1) if len(b) and b.dates[-1] >= ny.date() else b) for s, b in bars.items()}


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
