"""Macro & event-risk panel (free, official sources; no keys).

* FRED (St. Louis Fed): 10y & 2y Treasury yields, 10y-2y curve, high-yield
  credit spread (ICE BofA OAS), effective fed funds, VIX.
* Federal Reserve: next FOMC meeting (parsed from the official calendar).
* U.S. Treasury Fiscal Data API: upcoming coupon auctions.

None of this changes a buy/sell rule. It flags *event risk* (e.g. no new pilot
buys the day before the Fed) and stress that often precedes distribution
(credit spreads widening, yields spiking).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

import httpx

_UA = "quant-stack-canslim/0.1 (macro panel)"
FRED = {
    "DGS10": "10y Treasury yield",
    "DGS2": "2y Treasury yield",
    "T10Y2Y": "10y-2y curve",
    "BAMLH0A0HYM2": "High-yield credit spread (OAS)",
    "DFF": "Effective fed funds",
    "VIXCLS": "VIX",
}
_MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August",
     "September", "October", "November", "December"], 1)}


@dataclass
class Series:
    id: str
    label: str
    asof: str
    value: float
    chg_20d: float | None


@dataclass
class Macro:
    series: list[Series] = field(default_factory=list)
    next_fomc: date | None = None
    fomc_in_days: int | None = None
    auctions: list[dict[str, str]] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _fred(sid: str) -> list[tuple[str, float]]:
    r = httpx.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid},
                  headers={"User-Agent": _UA}, timeout=20)
    out = []
    for line in r.text.splitlines()[1:]:
        d, _, v = line.partition(",")
        try:
            out.append((d, float(v)))
        except ValueError:
            continue
    return out


def _fomc_dates(today: date) -> list[date]:
    html = httpx.get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
                     headers={"User-Agent": _UA}, timeout=20).text
    out: list[date] = []
    parts = re.split(r"(\d{4}) FOMC Meetings", html)
    for i in range(1, len(parts) - 1, 2):
        year = int(parts[i])
        for mon_raw, days in re.findall(
            r'fomc-meeting__month[^>]*><strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>([^<]+)<',
            parts[i + 1], re.S,
        ):
            mon = mon_raw.split("/")[-1]
            nums = re.findall(r"\d+", days)
            if mon in _MONTHS and nums and "notation" not in days:
                out.append(date(year, _MONTHS[mon], int(nums[-1])))  # decision day
    return sorted(d for d in out if d >= today)


def _auctions(today: date) -> list[dict[str, str]]:
    r = httpx.get(
        "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/upcoming_auctions",
        params={"sort": "-record_date", "page[size]": "50"}, headers={"User-Agent": _UA}, timeout=20,
    )
    rows = r.json().get("data", [])
    keep = [
        {"date": x["auction_date"], "security": f"{x['security_term']} {x['security_type']}",
         "size_bn": (f"{float(x['offering_amt']) / 1e9:.0f}" if (x.get("offering_amt") or "null") != "null" else "?")}
        for x in rows
        if x.get("auction_date", "") >= today.isoformat() and x.get("security_type") in ("Note", "Bond", "TIPS")
    ]
    return sorted(keep, key=lambda x: x["date"])[:6]


def build(today: date | None = None) -> Macro:
    today = today or datetime.now().date()
    m = Macro()
    for sid, label in FRED.items():
        try:
            obs = _fred(sid)
            if obs:
                chg = obs[-1][1] - obs[-21][1] if len(obs) > 21 else None
                m.series.append(Series(sid, label, obs[-1][0], obs[-1][1], chg))
        except Exception as e:
            m.errors.append(f"FRED {sid}: {e}")
    try:
        f = _fomc_dates(today)
        if f:
            m.next_fomc = f[0]
            m.fomc_in_days = (f[0] - today).days
    except Exception as e:
        m.errors.append(f"FOMC calendar: {e}")
    try:
        m.auctions = _auctions(today)
    except Exception as e:
        m.errors.append(f"Treasury auctions: {e}")
    s = {x.id: x for x in m.series}
    if m.fomc_in_days is not None and m.fomc_in_days <= 2:
        m.flags.append(f"FOMC decision {m.next_fomc} - avoid new pilot buys into the announcement")
    if "BAMLH0A0HYM2" in s and (s["BAMLH0A0HYM2"].chg_20d or 0) >= 0.50:
        m.flags.append(f"credit stress: HY spread +{s['BAMLH0A0HYM2'].chg_20d * 100:.0f}bp in 20 sessions")
    if "DGS10" in s and abs(s["DGS10"].chg_20d or 0) >= 0.30:
        m.flags.append(f"rate shock: 10y {s['DGS10'].chg_20d * 100:+.0f}bp in 20 sessions")
    if "T10Y2Y" in s and s["T10Y2Y"].value < 0:
        m.flags.append("yield curve inverted")
    if "VIXCLS" in s and s["VIXCLS"].value >= 30:
        m.flags.append(f"VIX {s['VIXCLS'].value:.0f} - high volatility regime")
    return m
