"""Sector and macro backdrop for each backtest trade, as known on the breakout day.

* sector: from the company's SEC industry (SIC) code - a fixed attribute;
* VIX: the close of the session BEFORE the breakout (FRED VIXCLS);
* 10-year Treasury yield: the prior session's level against 50 sessions earlier (FRED DGS10);
* S&P 500 against its own 200-day average, on the breakout day's close.

None of these is an O'Neil rule. They are context, reported beside the rules.
"""

from __future__ import annotations

from bisect import bisect_left
from datetime import date
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.indicators import sma
from canslim.meta_store import load_sic

VIX_CALM = 20.0
RATE_LOOKBACK = 50

_RANGES: list[tuple[int, int, str]] = [
    (3570, 3579, "Technology"), (3660, 3679, "Technology"), (7370, 7379, "Technology"),
    (2830, 2836, "Health care"), (3840, 3851, "Health care"), (8000, 8099, "Health care"), (8731, 8734, "Health care"),
    (5122, 5122, "Health care"), (5912, 5912, "Health care"),
    (6798, 6798, "Real estate"), (6500, 6599, "Real estate"),
    (6000, 6499, "Financials"), (6700, 6799, "Financials"),
    (1300, 1389, "Energy"), (2900, 2999, "Energy"), (1200, 1299, "Energy"), (4920, 4925, "Energy"),
    (4900, 4991, "Utilities"),
    (4800, 4899, "Communication"), (2700, 2799, "Communication"), (7810, 7841, "Communication"),
    (1000, 1499, "Materials"), (2600, 2699, "Materials"), (2800, 2899, "Materials"), (3300, 3399, "Materials"),
    (3711, 3716, "Consumer"), (2000, 2399, "Consumer"), (5000, 5999, "Consumer"), (7000, 7299, "Consumer"),
    (7800, 7999, "Consumer"), (3900, 3999, "Consumer"), (2500, 2599, "Consumer"), (3100, 3199, "Consumer"),
    (1500, 1799, "Industrials"), (2400, 2499, "Industrials"), (3000, 3099, "Industrials"), (3200, 3299, "Industrials"),
    (3400, 3899, "Industrials"), (4000, 4799, "Industrials"), (7300, 7399, "Industrials"), (8700, 8799, "Industrials"),
]


def sector_of(sic: str | int | None) -> str:
    """Broad sector for an SEC SIC code; the first matching range wins."""
    try:
        code = int(sic)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "Other"
    for lo, hi, name in _RANGES:
        if lo <= code <= hi:
            return name
    return "Other"


def _prior(dates: list[str], vals: list[float], day: str, back: int = 0) -> float | None:
    """Value of the last observation strictly before ``day``, optionally ``back`` observations earlier."""
    i = bisect_left(dates, day) - 1 - back
    return vals[i] if i >= 0 else None


def enrich(trades: list[dict[str, Any]], vix: list[tuple[str, float]], dgs10: list[tuple[str, float]],
           spx: Bars) -> dict[str, int]:
    """Add ``sector``, ``vix``, ``vix_calm``, ``rates_falling`` and ``spx_above200`` to every trade, in place."""
    sic = load_sic()
    vd, vv = [d for d, _ in vix], [v for _, v in vix]
    rd, rv = [d for d, _ in dgs10], [v for _, v in dgs10]
    s200 = sma(spx.close, 200)
    pos = {d: i for i, d in enumerate(spx.dates)}
    n = {"sector_known": 0, "vix_known": 0, "rates_known": 0, "spx_known": 0}
    for t in trades:
        day = str(t["entry_date"])
        t["sector"] = sector_of((sic.get(t["symbol"]) or [None, None, None])[2])
        v = _prior(vd, vv, day)
        t["vix"] = None if v is None else round(v, 2)
        t["vix_calm"] = None if v is None else bool(v < VIX_CALM)
        r0, r1 = _prior(rd, rv, day), _prior(rd, rv, day, RATE_LOOKBACK)
        t["rates_falling"] = None if r0 is None or r1 is None else bool(r0 < r1)
        i = pos.get(date.fromisoformat(day))
        t["spx_above200"] = None if i is None or not np.isfinite(s200[i]) else bool(spx.close[i] > s200[i])
        n["sector_known"] += t["sector"] != "Other"
        n["vix_known"] += t["vix_calm"] is not None
        n["rates_known"] += t["rates_falling"] is not None
        n["spx_known"] += t["spx_above200"] is not None
    return n


def load_and_enrich(trades: list[dict[str, Any]]) -> dict[str, int]:
    """Fetch VIX and the 10-year yield from FRED and the S&P 500 from Yahoo, then ``enrich``."""
    from canslim.data import fetch_many  # noqa: PLC0415
    from canslim.macro import _fred  # noqa: PLC0415

    spx = fetch_many(["^GSPC"], period="10y")["^GSPC"]
    return enrich(trades, _fred("VIXCLS"), _fred("DGS10"), spx)
