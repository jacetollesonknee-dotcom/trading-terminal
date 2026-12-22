"""Market-gate test versions, tracked every day beside the live gate.

A gate only decides WHEN buying is allowed; it never changes which stocks qualify. So the
versions can be compared on the same breakouts without a second market scan:

* ``live``   - the engine's market call (Confirmed Uptrend or Power Trend);
* ``ftd``    - IBD's reading of a failed follow-through day (market.FTD_LINE_ENDS_RALLY);
* ``ladder`` - live, and the Nasdaq closed above its 21-, 50- and 200-day averages.

Research only. The live call, ideas, ledger and paper log never read this module. Trades that
enter on or after ``STARTED`` are the forward record: they did not exist when the rules were set.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from canslim import market
from canslim.bars import Bars
from canslim.indicators import ema, sma

STARTED = "2026-12-22"
NAMES = {
    "live": ("Live rule", "Confirmed uptrend"),
    "ftd": ("Failed-signal test", "IBD's reading: a close under the follow-through day's line means wait for a new one"),
    "ladder": ("Moving-average test", "Live rule, and the Nasdaq above its 21-, 50- and 200-day averages"),
}


@contextmanager
def ftd_rule() -> Iterator[None]:
    old = market.FTD_LINE_ENDS_RALLY
    market.FTD_LINE_ENDS_RALLY = True
    try:
        yield
    finally:
        market.FTD_LINE_ENDS_RALLY = old


def _averages(b: Bars) -> dict[str, np.ndarray]:
    return {"21-day": ema(b.close, 21), "50-day": sma(b.close, 50), "200-day": sma(b.close, 200)}


def ladder(nasdaq: Bars) -> np.ndarray:
    """True on each day the Nasdaq closed above all three averages (each uses only data to that day)."""
    ok = np.ones(len(nasdaq), dtype=bool)
    for a in _averages(nasdaq).values():
        ok &= np.isfinite(a) & (nasdaq.close > a)
    return ok


def ladder_gaps(nasdaq: Bars) -> list[str]:
    """The averages the latest close is NOT above."""
    return [k for k, a in _averages(nasdaq).items() if not (np.isfinite(a[-1]) and nasdaq.close[-1] > a[-1])]


def by_day(idx: list[Bars], start: int, provisional: bool = False) -> dict[str, dict[date, bool]]:
    """Whether each gate allowed buying, per session. ``idx`` = [Nasdaq, S&P 500]."""
    n = len(idx[0])

    def regimes() -> dict[date, bool]:
        return {idx[0].dates[k - 1]: market.combine(
            [market.analyze_index(b.upto(k), b.symbol, volume_provisional=provisional and k == n) for b in idx],
        ) in market.LONG_OK for k in range(start, n + 1)}

    live = regimes()
    with ftd_rule():
        ftd = regimes()
    above = dict(zip(idx[0].dates, ladder(idx[0]), strict=True))
    return {"live": live, "ftd": ftd, "ladder": {d: bool(ok and above[d]) for d, ok in live.items()}}


def _ibd_buys(status: str | None) -> bool | None:
    from canslim.ibd_log import category  # noqa: PLC0415

    c = category(status)
    return None if c is None else c == "confirmed uptrend"


def daily(idx: list[Bars], ibd_rows: list[dict[str, Any]], provisional: bool, sessions: int = 30) -> dict[str, list[dict[str, Any]]]:
    """Today's answer from each gate, and the last ``sessions`` days beside IBD's view."""
    g = by_day(idx, max(230, len(idx[0]) - sessions + 1), provisional)
    last = idx[0].dates[-1]
    gaps = ladder_gaps(idx[0])
    why = {
        "live": "market in a confirmed uptrend" if g["live"][last] else "market not in a confirmed uptrend",
        "ftd": "a follow-through day is in force" if g["ftd"][last] else "waiting for a new follow-through day",
        "ladder": ("market not in a confirmed uptrend" if not g["live"][last] else
                   "Nasdaq is above all three averages" if not gaps else f"Nasdaq is below its {' and '.join(gaps)} average"),
    }
    ibd = {r["date"]: _ibd_buys(r.get("ibd_status")) for r in ibd_rows}
    return {
        "gate_today": [{"id": k, "name": NAMES[k][0], "rule": NAMES[k][1], "asof": last.isoformat(),
                        "allowed": g[k][last], "why": why[k]} for k in NAMES],
        "gate_days": [{"d": d.isoformat(), **{k: g[k][d] for k in NAMES}, "ibd": ibd.get(d.isoformat())} for d in g["live"]],
    }


def trade_rows(trades: list[dict[str, Any]], ok: dict[str, dict[date, bool]]) -> list[dict[str, Any]]:
    """Per gate: the RS 80+ breakouts it allowed, all history and since the test began."""
    from canslim.strategy_stats import RET, compare, describe  # noqa: PLC0415

    rng = np.random.default_rng(7)
    lead = [t for t in trades if t["rs"] >= 80]
    day = lambda t: date.fromisoformat(str(t["entry_date"]))  # noqa: E731
    live = [t for t in lead if ok["live"].get(day(t))]
    out = []
    for k, (name, rule) in NAMES.items():
        kept = [t for t in lead if ok[k].get(day(t))]
        cut = [t for t in live if not ok[k].get(day(t))]
        s = describe(kept, rng)
        fwd = [t for t in kept if str(t["entry_date"]) >= STARTED]
        out.append({"id": k, "name": name, "rule": rule, "started": STARTED,
                    **{f: s.get(f) for f in ("n", "avg_ret", "ci_lo", "ci_hi", "win_rate", "profit_factor")},
                    "cut_n": len(cut), "cut_avg": describe(cut, rng).get("avg_ret"),
                    "p_value": compare([t for t in live if ok[k].get(day(t))], cut, rng)["p_value"],
                    "days_pct": round(100 * float(np.mean(list(ok[k].values()))), 1),
                    "fwd_n": len(fwd),
                    "fwd_avg": round(100 * float(np.mean([t[RET] for t in fwd])), 2) if fwd else None})
    return out


def stats(trades: list[dict[str, Any]], bars: dict[str, Bars], idx: list[Bars], start: date) -> dict[str, list[dict[str, Any]]]:
    """Backtest table for the three gates, with the same ten-slot account for each."""
    from canslim import portfolio  # noqa: PLC0415

    ok = by_day(idx, list(idx[0].dates).index(start) + 1)
    rows = trade_rows(trades, ok)
    days = [d for d in idx[1].dates if d >= start]
    for r in rows:
        allow = ok[r["id"]]
        res = portfolio.simulate(trades, bars, idx[1], start, lambda t, a=allow: t["rs"] >= 80
                                 and bool(a.get(date.fromisoformat(str(t["entry_date"])))), hold8=True)
        s = portfolio.summary(np.array([e for _, e, _ in res["curve"]]), days)
        r.update({f"acct_{f}": s[f] for f in ("total_ret", "cagr", "max_dd")})
    return {"gate_stats": rows}


def tables(out_dir: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {"gate_today": [], "gate_days": [], "gate_stats": []}
    for f in ("gates.json", "gate_days.json"):
        p = out_dir / f
        if p.exists():
            out.update(json.loads(p.read_text()))
    return out
