"""Point-in-time C and A for the backtest, from SEC XBRL filing dates.

The live scan reads a company's latest figures. A backtest must not: on the
breakout day only figures already filed with the SEC were knowable. Every XBRL
fact carries the date it was filed, so for a breakout on day ``D`` this module
uses only facts filed on or before ``D``.

* quarter = a fact whose period is 80-100 days; year = 350-380 days;
* a fiscal Q4 that was never reported on its own is FY - (Q1+Q2+Q3), as live;
* for a period reported more than once (restated, or as a comparative after a
  split) the latest filing on or before ``D`` wins, so both sides of a
  year-over-year comparison are on the same share basis;
* share basis: EPS is per share, and a split changes the basis. Net income / EPS
  gives the share count each figure was stated on; a derived Q4 or a
  year-over-year pair whose counts differ by more than ~40% is treated as
  unknown rather than compared;
* GAAP diluted EPS only - adjusted EPS has no filing-dated history;
* the 10-Q/10-K date is used, which is on or after the earnings release, so the
  test never knows a number earlier than the market did (conservative).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

from canslim.fundamentals import _FACTS_URL, EPS_TAGS, REV_TAGS, EdgarClient, _growth

STALE_DAYS = 200           # latest filed quarter must have ended within this many days
C_EPS, C_REV, A_EPS = 25.0, 20.0, 25.0   # the live thresholds (scoring.score_long)

NI_TAG = "NetIncomeLoss"
BASIS_LO, BASIS_HI = 0.6, 1.67   # implied share counts further apart than this = different split basis


def slim(raw: dict[str, Any]) -> dict[str, list[list[Any]]]:
    """Keep [start, end, filed, val] for the EPS and revenue tags only."""
    g = raw.get("facts", {}).get("us-gaap", {})
    out: dict[str, list[list[Any]]] = {}
    for tag, unit in [(t, "USD/shares") for t in EPS_TAGS] + [(t, "USD") for t in (*REV_TAGS, NI_TAG)]:
        items = g.get(tag, {}).get("units", {}).get(unit, [])
        rows = [[it["start"], it["end"], it["filed"], it["val"]] for it in items
                if it.get("start") and it.get("end") and it.get("filed") and it.get("val") is not None]
        if rows:
            out[tag] = rows
    return out


def _periods(facts: dict[str, list[list[Any]]], tags: tuple[str, ...], asof: str,
             lo: int, hi: int) -> dict[date, float]:
    """end date -> value for periods ``lo``..``hi`` days long, known on ``asof``."""
    out: dict[date, float] = {}
    for tag in tags:  # earlier tags take priority; later ones only fill gaps
        best: dict[date, tuple[str, float]] = {}
        for start, end, filed, val in facts.get(tag, []):
            if filed > asof:
                continue
            e = date.fromisoformat(end)
            if not lo <= (e - date.fromisoformat(start)).days <= hi:
                continue
            if e not in best or filed > best[e][0]:
                best[e] = (filed, float(val))
        for e, (_, v) in best.items():
            if not any(abs((e - k).days) <= 10 for k in out):
                out[e] = v
    return out


def _same_basis(a: float | None, b: float | None) -> bool:
    """Two implied share counts are on the same split basis (unknown counts pass)."""
    if a is None or b is None or a <= 0 or b <= 0:
        return True
    return BASIS_LO <= a / b <= BASIS_HI


def _shares(eps: float, ni: float | None) -> float | None:
    return ni / eps if ni is not None and eps and ni / eps > 0 else None


def _near(d: dict[date, float], e: date, tol: int = 10) -> float | None:
    k = min(d, key=lambda x: abs((x - e).days), default=None)
    return d[k] if k is not None and abs((k - e).days) <= tol else None


def _quarters(facts: dict[str, list[list[Any]]], tags: tuple[str, ...], asof: str,
              per_share: bool = False) -> dict[date, float]:
    q = _periods(facts, tags, asof, 80, 100)
    ni_q = _periods(facts, (NI_TAG,), asof, 80, 100) if per_share else {}
    ni_y = _periods(facts, (NI_TAG,), asof, 350, 380) if per_share else {}
    for fy_end, total in _periods(facts, tags, asof, 350, 380).items():
        inside = [e for e in q if 0 < (fy_end - e).days < 300]
        if len(inside) != 3 or any(abs((fy_end - e).days) <= 20 for e in q):
            continue
        if per_share:
            fy_sh = _shares(total, _near(ni_y, fy_end))
            if not all(_same_basis(_shares(q[e], _near(ni_q, e)), fy_sh) for e in inside):
                continue  # a split inside the year: FY and the quarters are on different share bases
        q[fy_end] = round(total - sum(q[e] for e in inside), 4)
    return q


def _year_ago_end(q: dict[date, float], end: date) -> date | None:
    near = [e for e in q if abs((end - e).days - 365) <= 20]
    return min(near, key=lambda e: abs((end - e).days - 365)) if near else None


def _year_ago(q: dict[date, float], end: date) -> float | None:
    e = _year_ago_end(q, end)
    return q[e] if e is not None else None


def _eps_yoy(eq: dict[date, float], ni_q: dict[date, float], end: date) -> tuple[float | None, bool]:
    """(growth %, comparable). Growth is None with comparable=True when there is no year-ago
    quarter or it was a loss - the live engine fails C on those. comparable=False means the two
    quarters are on different share bases (a split), so nothing can be said."""
    prev = _year_ago_end(eq, end)
    if prev is None:
        return None, True
    if not _same_basis(_shares(eq[end], _near(ni_q, end)), _shares(eq[prev], _near(ni_q, prev))):
        return None, False
    return _growth(eq[end], eq[prev]), True


def as_of(facts: dict[str, list[list[Any]]], day: date) -> dict[str, Any]:
    """C and A as they were knowable on ``day``. Values are None when not determinable."""
    asof = day.isoformat()
    out: dict[str, Any] = {"eps_yoy": None, "rev_yoy": None, "c_pass": None, "a_pass": None, "q_end": None}
    eq = _quarters(facts, EPS_TAGS, asof, per_share=True)
    ni_q = _quarters(facts, (NI_TAG,), asof)
    if eq:
        ends = sorted(eq)
        last = ends[-1]
        if (day - last).days <= STALE_DAYS:
            out["q_end"] = last.isoformat()
            pairs = [_eps_yoy(eq, ni_q, e) for e in ends[-3:]]
            yoy = [g for g, _ in pairs]
            eps, comparable = pairs[-1]
            rq = _quarters(facts, REV_TAGS, asof)
            rev_end = min(rq, key=lambda e: abs((e - last).days), default=None)
            rev = None
            if rev_end is not None and abs((rev_end - last).days) <= 10:
                rev = _growth(rq[rev_end], _year_ago(rq, rev_end))
            out["eps_yoy"], out["rev_yoy"] = eps, rev
            if comparable:  # as live: no measurable growth (loss a year ago, no year-ago quarter) fails C
                accel = len(yoy) == 3 and all(x is not None for x in yoy) and yoy[0] < yoy[1] < yoy[2]
                out["c_pass"] = bool(eps is not None and eps >= C_EPS and (rev is None or rev >= C_REV or accel))
    ey = _periods(facts, EPS_TAGS, asof, 350, 380)
    yrs = sorted(ey)
    if yrs and (day - yrs[-1]).days <= 500:
        out["a_pass"] = False  # as live: fewer than three measurable annual growth rates fails A
        if len(yrs) >= 4 and all(abs((yrs[i] - yrs[i - 1]).days - 365) <= 20 for i in range(len(yrs) - 3, len(yrs))):
            g = [_growth(ey[yrs[i]], ey[yrs[i - 1]]) for i in range(len(yrs) - 3, len(yrs))]
            out["a_pass"] = bool(all(x is not None and x >= A_EPS for x in g))
    return out


def load_facts(edgar: EdgarClient, symbols: list[str], workers: int = 4) -> dict[str, dict[str, list[list[Any]]]]:
    """Filing-dated EPS/revenue facts per symbol (disk-cached for 30 days)."""
    def one(sym: str) -> tuple[str, dict[str, list[list[Any]]] | None]:
        cik = edgar.cik(sym)
        if cik is None:
            return sym, None
        try:
            return sym, edgar._cached_json(f"pit_{cik}", _FACTS_URL.format(cik=cik), 30 * 86400, slim=slim)
        except Exception:
            return sym, None

    edgar.cik("SPY")  # load the ticker map once, before the threads start
    with ThreadPoolExecutor(workers) as ex:
        return {s: f for s, f in ex.map(one, symbols) if f}


def enrich(trades: list[dict[str, Any]], edgar: EdgarClient) -> dict[str, int]:
    """Add point-in-time ``eps_yoy``, ``rev_yoy``, ``c_pass``, ``a_pass`` to every trade, in place."""
    facts = load_facts(edgar, sorted({t["symbol"] for t in trades}))
    n = {"trades": len(trades), "with_filings": 0, "c_known": 0, "a_known": 0}
    for t in trades:
        f = facts.get(t["symbol"])
        r = as_of(f, date.fromisoformat(str(t["entry_date"]))) if f else as_of({}, date.min.replace(year=2000))
        t["eps_yoy"] = None if r["eps_yoy"] is None else round(r["eps_yoy"], 1)
        t["rev_yoy"] = None if r["rev_yoy"] is None else round(r["rev_yoy"], 1)
        t["c_pass"], t["a_pass"], t["q_end"] = r["c_pass"], r["a_pass"], r["q_end"]
        n["with_filings"] += bool(f)
        n["c_known"] += r["c_pass"] is not None
        n["a_known"] += r["a_pass"] is not None
    return n
