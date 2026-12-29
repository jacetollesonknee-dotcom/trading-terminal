"""Market-data I/O for the CAN SLIM engine (Yahoo chart endpoint).

Blank sessions: Yahoo's daily history sometimes lists a finished session without values, or leaves it
out (2026-12-22 was blank for every symbol on 12/23). Skipping it compares the next day with the wrong
one and hides a down day. Such a session, if recent, is rebuilt from Yahoo's hourly bars: regular-session
open, high, low and close, and for an index the official close when Yahoo states it. Its volume is
unknown (NaN), never a guess, and ``gap_alerts`` names the session in the report.
"""

from __future__ import annotations

import math
import time
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from canslim.bars import Bars
from ingestion.yahoo_client import YahooClient, _days_without, _parse_bars, _parse_corp_actions

NY = ZoneInfo("America/New_York")
RESTORE_SESSIONS = 60  # how far back a blank session is rebuilt
ALERT_SESSIONS = 25    # how long it stays in the alerts: as long as a distribution day counts
GIVE_UP = 20           # hourly requests failing in a row before the rest are not tried
SPECIAL_DIV = 0.10  # a dividend this large a share of the price moves the chart like a split
_UA = "Mozilla/5.0 (compatible; quant-stack-canslim/0.1)"


Action = tuple[date, float | None, float | None]


def _over(d: date, now: datetime) -> bool:
    """The New York session of ``d`` has finished."""
    ny = now.astimezone(NY)
    return d < ny.date() or (d == ny.date() and (ny.hour, ny.minute) >= (16, 15))


def _daily(client: YahooClient, symbol: str, period: str, now: datetime) -> tuple[Bars, set[date], list[Action]] | None:
    """Daily bars as Yahoo gives them, the recent finished sessions it left blank, and its split and
    dividend records (one request). None if Yahoo has nothing usable."""
    try:
        res = client._chart(symbol, period=period, interval="1d", events="div,split")  # type: ignore[arg-type]
        eb = _parse_bars(res, symbol=symbol, interval="1d")
        blank, no_volume = _days_without(res, "close"), _days_without(res, "volume")
    except Exception:
        return None
    if not eb:
        return None
    # Yahoo occasionally duplicates the live bar; keep the last per date.
    rows = {b.as_of.date(): (b.open, b.high, b.low, b.close, float(b.volume)) for b in eb}
    recent = {d for d in sorted(rows.keys() | blank)[-RESTORE_SESSIONS:] if _over(d, now)}
    for d in no_volume & recent & rows.keys():
        rows[d] = (*rows[d][:4], math.nan)  # a price without a volume: the volume is unknown, not 0
    try:
        acts = [(a.ex_date, a.ratio, a.cash_amount) for a in _parse_corp_actions(res, symbol=symbol)]
    except Exception:  # the prices are still usable without the records
        acts = []
    return Bars.from_rows(symbol, [(d, *v) for d, v in rows.items()]), blank & recent, acts


def _sessions(res: dict[str, Any], symbol: str) -> dict[date, tuple[float, float, float, float]]:
    """Open, high, low and close of each regular session in Yahoo's hourly bars."""
    ends: dict[date, datetime] = {}  # Yahoo's own closing times: a holiday half-day ends at 13:00
    for group in (res.get("meta") or {}).get("tradingPeriods") or []:
        for p in group if isinstance(group, list) else []:
            end = datetime.fromtimestamp(p["end"], NY)
            ends[end.date()] = end
    out: dict[date, tuple[float, float, float, float]] = {}
    for b in _parse_bars(res, symbol=symbol, interval="1h"):
        t = (b.as_of - timedelta(hours=1)).astimezone(NY)  # as_of is the bar's end
        d = t.date()
        if (t.hour, t.minute) < (9, 30) or t >= ends.get(d, t.replace(hour=16, minute=0, second=0)):
            continue
        o, h, lo, _ = out.get(d, (b.open, b.high, b.low, b.close))
        out[d] = (o, max(h, b.high), min(lo, b.low), b.close)
    return out


class _Restorer:
    """Rebuilds blank sessions from hourly bars: one hourly request per symbol, only when it needs one."""

    def __init__(self, client: YahooClient, now: datetime) -> None:
        self.client, self.now, self.failed = client, now, 0

    def fill(self, b: Bars, days: Iterable[date]) -> Bars:
        """``b`` with ``days`` added. Days the hourly bars cannot supply are listed in ``missing``."""
        want = sorted(set(days) - set(b.dates))
        if not want:
            return b
        got: dict[date, tuple[float, float, float, float]] = {}
        meta: dict[str, Any] = {}
        if self.failed < GIVE_UP:
            period = "1mo" if (self.now.date() - want[0]).days <= 25 else "3mo"
            try:
                res = self.client._chart(b.symbol, period=period, interval="1h", events=None)  # type: ignore[arg-type]
                got, meta = _sessions(res, b.symbol), res.get("meta") or {}
                self.failed = 0
            except Exception:
                self.failed += 1
        rows = list(zip(b.dates, *(x.tolist() for x in (b.open, b.high, b.low, b.close, b.volume)), strict=True))
        for d in want:
            if d in got:
                o, h, lo, c = got[d]
                if b.symbol.startswith("^"):
                    c = self._official(b, d, meta, c)
                rows.append((d, o, max(h, c), min(lo, c), c, math.nan))
        new = Bars.from_rows(b.symbol, rows)
        return replace(new, restored=tuple(sorted({*b.restored, *(d for d in want if d in got)})),
                       missing=tuple(sorted({*b.missing, *want} - got.keys())))

    def _official(self, b: Bars, d: date, meta: dict[str, Any], hourly: float) -> float:
        """The index's official close for ``d`` (the last hourly bar ends a few points off it), else ``hourly``."""
        t = meta.get("regularMarketTime")
        if t and datetime.fromtimestamp(t, NY).date() == d:
            close = meta.get("regularMarketPrice")
        else:
            try:  # Yahoo states the close before the first day asked for
                res = self.client._chart(b.symbol, period="5d", interval="1d", events=None, start=d + timedelta(days=1))
                close = (res.get("meta") or {}).get("chartPreviousClose")
            except Exception:
                return hourly
        i = bisect_left(b.dates, d)
        before = float(b.close[i - 1]) if i else math.nan
        if not close or abs(close / hourly - 1) > 0.005 or abs(close / before - 1) < 1e-5:
            return hourly  # not this session's close: Yahoo skipped the blank day here too
        return float(close)


def adjust(b: Bars, actions: list[Action]) -> Bars:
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
    return replace(b, open=o, high=h, low=lo, close=c, volume=v) if changed else b


def drop_open_session(bars: dict[str, Bars], now: datetime | None = None) -> dict[str, Bars]:
    """Without today's bar while the New York session is still running, so a test never reads a partial day."""
    ny = (now or datetime.now(UTC)).astimezone(NY)
    if (ny.hour, ny.minute) >= (16, 15):
        return bars
    return {s: (b.upto(len(b) - 1) if len(b) and b.dates[-1] >= ny.date() else b) for s, b in bars.items()}


def sessions(bars: Iterable[Bars]) -> list[date]:
    """The recent sessions that at least half of these symbols have (or are known to miss), counting only
    symbols already listed that day."""
    bs = [b for b in bars if len(b)]
    have = Counter(d for b in bs for d in {*b.dates[-RESTORE_SESSIONS:], *b.missing})
    return [d for d in sorted(have)[-RESTORE_SESSIONS:]
            if 2 * have[d] >= sum(b.dates[0] <= d for b in bs)]


def _lacks(b: Bars, known: list[date]) -> set[date]:
    """Sessions in ``known`` that ``b`` skips between two of its own."""
    return {d for d in known if len(b) and b.dates[0] < d < b.dates[-1]} - set(b.dates)


def fetch_many(
    symbols: list[str], period: str = "2y", pause_s: float = 0.0, workers: int = 8,
    known: Iterable[date] = (), now: datetime | None = None,
) -> dict[str, Bars]:
    """Fetch daily bars concurrently (Yahoo tolerates ~8 parallel requests).

    Recent sessions Yahoo left blank for a symbol, or that it skips although most of the other symbols
    (or ``known``) have them, are rebuilt from hourly bars.
    """
    now = now or datetime.now(UTC)
    with YahooClient(timeout_s=15.0) as yc, ThreadPoolExecutor(max_workers=workers) as ex:

        def one(s: str) -> tuple[Bars, set[date], list[Action]] | None:
            if pause_s:
                time.sleep(pause_s)
            return _daily(yc, s, period, now)

        raw = {s: r for s, r in zip(symbols, ex.map(one, symbols), strict=True) if r is not None}
        cal = sorted({*sessions(replace(b, missing=tuple(blank)) for b, blank, _ in raw.values()), *known})[-RESTORE_SESSIONS:]
        fix = _Restorer(yc, now)

        def finish(s: str) -> Bars:
            b, blank, acts = raw[s]
            return adjust(fix.fill(b, blank | _lacks(b, cal)), acts)

        return dict(zip(raw, ex.map(finish, raw), strict=True))


def align(bars: dict[str, Bars], known: list[date], now: datetime | None = None) -> dict[str, Bars]:
    """``bars`` with every finished session in ``known`` that a symbol lacks, up to the latest one."""
    now = now or datetime.now(UTC)
    gaps = {s: [d for d in known if d > b.dates[0] and _over(d, now) and d not in {*b.dates, *b.missing}]
            for s, b in bars.items()}
    if not any(gaps.values()):
        return bars
    with YahooClient(timeout_s=15.0) as yc:
        fix = _Restorer(yc, now)
        return {s: fix.fill(b, gaps[s]) for s, b in bars.items()}


def gap_alerts(index: dict[str, Bars], stocks: dict[str, Bars]) -> list[str]:
    """One "DATA:" line per recent session Yahoo left blank for an index or for 5% of the stocks, and one
    line for sessions blank in single stocks. ``index`` is keyed by the name to print."""
    def state(b: Bars, d: date) -> str | None:
        if d in b.restored:
            return "rebuilt"
        if d in b.missing:
            return "lost"
        i = bisect_left(b.dates, d)
        return "no volume" if i < len(b) and b.dates[i] == d and math.isnan(b.volume[i]) else None

    recent = sorted({d for b in index.values() for d in {*b.dates[-ALERT_SESSIONS:], *b.missing}})[-ALERT_SESSIONS:]
    out, single = [], []
    for d in recent:
        ix = {n: st for n, b in index.items() if (st := state(b, d))}
        sx = {s: st for s, b in stocks.items() if (st := state(b, d))}
        if not ix and len(sx) < max(1, 0.05 * len(stocks)):
            single += [(s, d, st) for s, st in sx.items()]
            continue
        n = Counter(sx.values())
        who = [*ix, *([f"{len(sx):,} of {len(stocks):,} stocks"] if sx else [])]
        text = f"DATA: Yahoo's daily history has a gap on {d} for {', '.join(who)}."
        if "rebuilt" in ix.values() or n["rebuilt"]:
            text += " Prices for that session were rebuilt from hourly bars."
        if "rebuilt" in ix.values() or "no volume" in ix.values() or n["rebuilt"] or n["no volume"]:
            text += (" Its volume is unknown, so volume rules on that day, and on the next day where it is compared "
                     "with it, are unsettled.")
        lost = [*(k for k, st in ix.items() if st == "lost"), *([f"{n['lost']:,} stocks"] if n["lost"] else [])]
        if lost:
            text += (f" It could not be rebuilt for {', '.join(lost)}: there the next session is compared with the "
                     "one before the gap, so a down day may be hidden.")
        out.append(text)
    if single:
        names = ", ".join(f"{s} {d:%m/%d}{' (not rebuilt)' if st == 'lost' else ''}" for s, d, st in single[:8])
        more = f" and {len(single) - 8} more" if len(single) > 8 else ""
        out.append(f"DATA: Yahoo left sessions blank in single stocks; volume unknown there: {names}{more}.")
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
