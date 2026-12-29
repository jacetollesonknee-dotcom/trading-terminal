"""C, A (and ROE) from SEC EDGAR XBRL company facts — free, official, no key.

Caveats (printed in every report):
* EDGAR gives **GAAP diluted EPS**. IBD uses adjusted EPS that excludes
  one-time items, so a GAAP quarter can look worse (or better) than IBD's.
* Missing fiscal Q4s are derived as FY − (Q1+Q2+Q3).
* Foreign filers (20-F/40-F) usually have no quarterly XBRL → reported as n/a.
"""

from __future__ import annotations

import itertools
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date as _d
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx

from canslim import sec

# SEC asks automated clients for a descriptive User-Agent. Generic on purpose.
_UA = "quant-stack-canslim research bot (contact: operator@example.invalid)"
_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
_SUBM_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
_Q = re.compile(r"^CY(\d{4})Q([1-4])$")
_Y = re.compile(r"^CY(\d{4})$")

EPS_TAGS = ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic")
REV_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
    "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax",
)


@dataclass
class Fundamentals:
    symbol: str
    name: str = ""
    industry: str = ""          # SEC SIC description (group proxy)
    sic: str = ""
    q_labels: list[str] = field(default_factory=list)     # e.g. ["2025Q4","2026Q1",...]
    q_eps: list[float] = field(default_factory=list)
    q_eps_yoy: list[float | None] = field(default_factory=list)   # % per quarter
    q_rev_yoy: list[float | None] = field(default_factory=list)
    annual_years: list[int] = field(default_factory=list)
    annual_eps: list[float] = field(default_factory=list)
    annual_growth: list[float | None] = field(default_factory=list)
    roe_pct: float | None = None
    error: str | None = None
    last_earnings: str | None = None
    next_earnings_est: str | None = None
    # Adjusted ("street") EPS, IBD's basis, when an Alpha Vantage key is configured.
    adj_q_labels: list[str] = field(default_factory=list)
    adj_q_eps_yoy: list[float | None] = field(default_factory=list)
    adj_annual_growth: list[float | None] = field(default_factory=list)

    adj_source: str = ""
    eps_derived: bool = False
    # Why SEC's record of this company could not be read (rate limit, network error, filing budget);
    # "" when it was. Earnings are then unverified: no pass or fail, on adjusted or GAAP EPS.
    unread: str = ""

    @property
    def eps_basis(self) -> str:
        return f"adjusted ({self.adj_source})" if self.adj_q_eps_yoy else (
            "GAAP, net income / diluted shares" if self.eps_derived else "GAAP")

    @property
    def latest_eps_yoy(self) -> float | None:
        if self.adj_q_eps_yoy:
            return self.adj_q_eps_yoy[-1]
        return self.q_eps_yoy[-1] if self.q_eps_yoy else None

    @property
    def latest_rev_yoy(self) -> float | None:
        return self.q_rev_yoy[-1] if self.q_rev_yoy else None

    @property
    def accelerating(self) -> bool:
        g = [x for x in (self.adj_q_eps_yoy or self.q_eps_yoy)[-3:] if x is not None]
        return len(g) == 3 and g[0] < g[1] < g[2]

    @property
    def three_year_growth(self) -> list[float | None]:
        g = self.adj_annual_growth if len(self.adj_annual_growth) >= 3 else self.annual_growth
        return g[-3:]


def _growth(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur / prev - 1) * 100


class EdgarClient:
    def __init__(self, cache_dir: Path, *, facts_ttl_h: float = 72, subm_ttl_h: float = 24 * 30):
        self.cache = cache_dir
        self.cache.mkdir(parents=True, exist_ok=True)
        self.facts_ttl = facts_ttl_h * 3600
        self.subm_ttl = subm_ttl_h * 3600
        self.http = httpx.Client(headers={"User-Agent": _UA}, timeout=30.0, follow_redirects=True)
        self._tickers: dict[str, int] | None = None

    def close(self) -> None:
        self.http.close()

    def _cached_json(
        self, key: str, url: str, ttl: float, slim: Callable[[Any], Any] | None = None,
    ) -> Any:
        """GET + disk cache. ``slim`` trims the payload before caching (facts are MBs)."""
        f = self.cache / f"{key}.json"
        if f.exists() and time.time() - f.stat().st_mtime < ttl:
            return json.loads(f.read_text())
        data = sec.get(self.http, url).json()
        if slim is not None:
            data = slim(data)
        f.write_text(json.dumps(data))
        return data

    def cik(self, symbol: str) -> int | None:
        if self._tickers is None:
            raw = self._cached_json("company_tickers", _TICKERS_URL, 7 * 86400)
            self._tickers = {v["ticker"].upper(): int(v["cik_str"]) for v in raw.values()}
        return self._tickers.get(symbol.upper().replace(".", "-"))

    def lookup(self, symbol: str) -> tuple[str, str, str]:
        """(name, industry, SIC code); empty when SEC has no such company. Raises when SEC did not answer."""
        cik = self.cik(symbol)
        if cik is None:
            return "", "", ""
        d = self._cached_json(
            f"subm_{cik}", _SUBM_URL.format(cik=cik), self.subm_ttl,
            slim=lambda x: {k: x.get(k) for k in ("name", "sic", "sicDescription")},
        )
        return d.get("name", ""), d.get("sicDescription", ""), str(d.get("sic", ""))

    def profile(self, symbol: str) -> tuple[str, str, str]:
        """``lookup``, or empty when it failed: for display only, never to be stored."""
        try:
            return self.lookup(symbol)
        except Exception:
            return "", "", ""

    def earnings_release_dates(self, symbol: str) -> list[str]:
        """Filing dates of 8-K Item 2.02 (Results of Operations) - i.e. earnings releases.

        Raises when SEC did not answer, so an earnings date is never silently absent."""
        cik = self.cik(symbol)
        if cik is None:
            return []

        def slim(x: Any) -> Any:
            r = x.get("filings", {}).get("recent", {})
            return [d for f, it, d in zip(r.get("form", []), r.get("items", []), r.get("filingDate", []), strict=False)
                    if f in ("8-K", "6-K") and ("2.02" in (it or "") or f == "6-K")][:12]

        try:
            return list(self._cached_json(f"er_{cik}", _SUBM_URL.format(cik=cik), 86400, slim=slim))
        except Exception as e:
            if sec.why_unread(e):
                raise
            return []

    def next_earnings_estimate(self, symbol: str) -> tuple[str | None, str | None]:
        """(last release date, estimated next date) from the 8-K 2.02 cadence."""
        ds = sorted(set(self.earnings_release_dates(symbol)), reverse=True)
        if not ds:
            return None, None
        last = _d.fromisoformat(ds[0])
        gaps = [(_d.fromisoformat(a) - _d.fromisoformat(b)).days for a, b in itertools.pairwise(ds)]
        gaps = [g for g in gaps if 70 <= g <= 110]
        step = round(sum(gaps) / len(gaps)) if gaps else 91
        nxt = last + timedelta(days=step)
        return ds[0], nxt.isoformat()

    def fundamentals(self, symbol: str) -> Fundamentals:
        f = Fundamentals(symbol)
        cik = self.cik(symbol)
        if cik is None:
            f.error = "no SEC CIK (ETF/foreign/unknown)"
            return f
        f.name, f.industry, f.sic = self.profile(symbol)
        try:
            raw = self._cached_json(
                f"facts2_{cik}", _FACTS_URL.format(cik=cik), self.facts_ttl, slim=_slim_facts,
            )
        except Exception as e:
            f.error = f"EDGAR facts unavailable: {e}"
            f.unread = sec.why_unread(e)
            return f
        gaap = raw.get("facts", {}).get("us-gaap", {})
        eps_q, eps_y = _series(gaap, EPS_TAGS, "USD/shares")
        rev_q, _ = _series(gaap, REV_TAGS, "USD")
        if not eps_q:  # dual-class filers tag EPS per class, which this file omits
            eps_q, eps_y = _derived_eps(gaap)
            f.eps_derived = bool(eps_q)
        if not eps_q:
            f.error = "no quarterly EPS in XBRL (foreign filer?)"
            return f
        keys = sorted(eps_q)[-8:]
        f.q_labels = [f"{y}Q{q}" for y, q in keys]
        f.q_eps = [eps_q[k] for k in keys]
        f.q_eps_yoy = [_growth(eps_q[k], eps_q.get((k[0] - 1, k[1]))) for k in keys]
        f.q_rev_yoy = [_growth(rev_q.get(k), rev_q.get((k[0] - 1, k[1]))) for k in keys]
        years = sorted(eps_y)[-5:]
        f.annual_years = years
        f.annual_eps = [eps_y[y] for y in years]
        f.annual_growth = [None] + [
            _growth(eps_y[years[i]], eps_y[years[i - 1]]) for i in range(1, len(years))
        ]
        f.roe_pct = _roe(gaap)
        try:
            f.last_earnings, f.next_earnings_est = self.next_earnings_estimate(symbol)
        except Exception as e:
            f.unread = sec.why_unread(e)
        return f


NI_COMMON = ("NetIncomeLossAvailableToCommonStockholdersDiluted", "NetIncomeLoss")
DILUTED = "WeightedAverageNumberOfDilutedSharesOutstanding"
_KEEP = (*EPS_TAGS, *REV_TAGS, *NI_COMMON, DILUTED, "StockholdersEquity")


def _slim_facts(raw: dict[str, Any]) -> dict[str, Any]:
    g = raw.get("facts", {}).get("us-gaap", {})
    keep = {}
    for t in _KEEP:
        if t in g:
            keep[t] = {"units": {
                u: [{k: it.get(k) for k in ("frame", "filed", "val")} for it in items if it.get("frame")]
                for u, items in g[t].get("units", {}).items()
            }}
    return {"facts": {"us-gaap": keep}}


def _frames(gaap: dict[str, Any], tag: str, unit: str) -> dict[str, float]:
    out: dict[str, tuple[str, float]] = {}
    for it in gaap.get(tag, {}).get("units", {}).get(unit, []):
        fr = it.get("frame")
        if not fr:
            continue
        filed = it.get("filed", "")
        if fr not in out or filed > out[fr][0]:
            out[fr] = (filed, float(it["val"]))
    return {k: v for k, (_, v) in out.items()}


def _series(
    gaap: dict[str, Any], tags: tuple[str, ...], unit: str,
) -> tuple[dict[tuple[int, int], float], dict[int, float]]:
    q: dict[tuple[int, int], float] = {}
    y: dict[int, float] = {}
    for tag in tags:  # earlier tags take priority; later ones fill gaps
        for fr, val in _frames(gaap, tag, unit).items():
            if m := _Q.match(fr):
                q.setdefault((int(m[1]), int(m[2])), val)
            elif m := _Y.match(fr):
                y.setdefault(int(m[1]), val)
    # derive a missing quarter from the annual figure
    for yr, tot in y.items():
        have = [(yr, k) for k in range(1, 5) if (yr, k) in q]
        if len(have) == 3:
            miss = next(k for k in range(1, 5) if (yr, k) not in q)
            q[(yr, miss)] = round(tot - sum(q[h] for h in have), 4)
    return q, y


def _derived_eps(gaap: dict[str, Any]) -> tuple[dict[tuple[int, int], float], dict[int, float]]:
    """EPS = net income to common / diluted shares, for each period where both are reported."""
    shares = _frames(gaap, DILUTED, "shares")
    income: dict[str, float] = {}
    for tag in NI_COMMON:
        for fr, v in _frames(gaap, tag, "USD").items():
            income.setdefault(fr, v)
    items = [{"frame": fr, "filed": "", "val": round(income[fr] / n, 4)}
             for fr, n in shares.items() if n > 0 and fr in income]
    return _series({"EPS": {"units": {"USD/shares": items}}}, ("EPS",), "USD/shares")


def _roe(gaap: dict[str, Any]) -> float | None:
    ni_q, ni_y = _series(gaap, ("NetIncomeLoss",), "USD")
    eq = _frames(gaap, "StockholdersEquity", "USD")
    inst = sorted((k, v) for k, v in eq.items() if k.endswith("I"))
    if not inst:
        return None
    equity = inst[-1][1]
    keys = sorted(ni_q)[-4:]
    ttm = sum(ni_q[k] for k in keys) if len(keys) == 4 else (ni_y[max(ni_y)] if ni_y else None)
    if ttm is None or equity <= 0:
        return None
    return ttm / equity * 100


class AlphaVantageEPS:
    """Adjusted EPS from Alpha Vantage's EARNINGS endpoint (key in ALPHAVANTAGE_API_KEY).

    The free tier allows 25 calls/day, so results are cached for 7 days and each
    run spends at most ``budget`` calls. Caveat: Alpha Vantage does not always
    restate pre-split quarters, so a YoY figure across a split can be wrong;
    a GAAP/adjusted sign conflict is flagged in the report.
    """

    URL = "https://www.alphavantage.co/query"

    def __init__(self, cache_dir: Path, key: str | None, budget: int = 10) -> None:
        self.cache, self.key, self.budget = cache_dir, key, budget

    def enrich(self, f: Fundamentals) -> None:
        if not self.key:
            return
        cf = self.cache / f"av_{f.symbol}.json"
        data: Any = None
        if cf.exists() and time.time() - cf.stat().st_mtime < 7 * 86400:
            data = json.loads(cf.read_text())
        elif self.budget > 0:
            self.budget -= 1
            time.sleep(1.1)
            try:
                r = httpx.get(self.URL, params={"function": "EARNINGS", "symbol": f.symbol, "apikey": self.key}, timeout=30)
                data = r.json()
            except Exception:
                return
            if "quarterlyEarnings" not in data:
                return  # rate-limited or unknown symbol; don't cache
            cf.write_text(json.dumps(data))
        if not data or "quarterlyEarnings" not in data:
            return
        q = [(x["fiscalDateEnding"], _f(x.get("reportedEPS"))) for x in data["quarterlyEarnings"]][:12]
        q = q[::-1]  # oldest first
        f.adj_q_labels = [d[:7] for d, _ in q[4:]]
        f.adj_q_eps_yoy = [_growth(q[i][1], q[i - 4][1]) for i in range(4, len(q))]
        ann = data.get("annualEarnings", [])
        if len(ann) > 1 and ann[0]["fiscalDateEnding"][5:7] != ann[1]["fiscalDateEnding"][5:7]:
            ann = ann[1:]  # first row is the in-progress fiscal year
        a = [_f(x.get("reportedEPS")) for x in ann][:5][::-1]
        f.adj_annual_growth = [None] + [_growth(a[i], a[i - 1]) for i in range(1, len(a))]
        f.adj_source = "Alpha Vantage"


def _f(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None
