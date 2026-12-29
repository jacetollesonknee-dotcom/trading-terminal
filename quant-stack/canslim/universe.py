"""Full-market universe: every NYSE / Nasdaq / Cboe common stock in SEC's list.

IBD ranks RS across the whole market, so the RS percentile is computed over
every stock with usable prices (>= $2); candidates must then pass O'Neil-style
liquidity: price >= $10 and 50-day average dollar volume >= $10M.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx

from canslim import sec
from canslim.bars import Bars
from canslim.indicators import vol_mean

_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
_UA = "quant-stack-canslim research bot (contact: operator@example.invalid)"
_OK = re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")
MIN_PRICE = 10.0
MIN_DOLLAR_VOL = 10e6
MIN_RS_PRICE = 2.0


def sec_listed(cache: Path, ttl_s: float = 7 * 86400) -> list[str]:
    f = cache / "company_tickers_exchange.json"
    if f.exists() and time.time() - f.stat().st_mtime < ttl_s:
        d = json.loads(f.read_text())
    else:
        cache.mkdir(parents=True, exist_ok=True)
        with httpx.Client(headers={"User-Agent": _UA}, timeout=30) as http:
            d = sec.get(http, _URL).json()
        f.write_text(json.dumps(d))
    out = []
    for _cik, _name, tic, exch in d["data"]:
        if exch not in ("Nasdaq", "NYSE", "CBOE") or not tic or not _OK.match(tic):
            continue
        # crude filter for warrants / units / rights (5-letter tickers ending W/U/R)
        if len(tic) == 5 and tic[-1] in "WUR":
            continue
        out.append(tic)
    return list(dict.fromkeys(out))


def is_liquid(b: Bars) -> bool:
    if len(b) < 60:
        return False
    px = float(b.close[-1])
    dv = vol_mean(b.close[-50:] * b.volume[-50:])
    return px >= MIN_PRICE and dv >= MIN_DOLLAR_VOL


def rankable(b: Bars) -> bool:
    return len(b) >= 120 and float(b.close[-1]) >= MIN_RS_PRICE
