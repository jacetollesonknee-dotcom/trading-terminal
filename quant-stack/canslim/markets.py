"""Which setups worked in which type of market.

Every breakout is sorted by where the S&P 500 closed that day against its own 50- and 200-day
averages (four market types that cover every day), and separately by whether the 10-year Treasury
yield was lower than 50 sessions earlier. Each chart pattern, stock type and signal is then measured
inside each market. The groupings are fixed here, not fitted to the results.
Returns are after costs, next-open entry, O'Neil's exits (exit ``h8`` in canslim.finder).
The ``why`` texts are the method's usual reasoning, not something the test proves.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.finder import FACTORS, SPLIT, interval
from canslim.indicators import sma
from canslim.playbook import best_in

T = dict[str, Any]
MIN_N, MIN_EACH = 30, 15
MARKETS: dict[str, tuple[str, str, str]] = {
    "strong": ("Strong", "S&P 500 above its 50-day and 200-day averages",
               "Most stocks are rising together, so a breakout has buyers behind it. The risk is a late, crowded rally, where new breakouts are the first to fail."),
    "pullback": ("Pullback", "S&P 500 above its 200-day average but under its 50-day",
                 "The long trend is up but funds are selling right now. New breakouts meet that selling, so many are stopped out before the market turns."),
    "recovery": ("Recovery", "S&P 500 back above its 50-day average but still under its 200-day",
                 "The market is climbing out of a sell-off. Stocks that reach new highs this early often become the next leaders, but false starts are common."),
    "weak": ("Weak", "S&P 500 under both its 50-day and 200-day averages",
             "Funds are raising cash, most stocks fall with the market and rallies often fail. The usual advice is cash, or small starter buys after a follow-through day."),
    "falling": ("Rates falling", "10-year Treasury yield lower than 50 sessions earlier",
                "Lower yields make future profits worth more today and make borrowing cheaper, which helps growth stocks and their buyers."),
    "rising": ("Rates rising", "10-year Treasury yield the same or higher than 50 sessions earlier",
               "Higher yields pull money toward bonds and lower what investors will pay for future growth."),
}
WHY: dict[str, str] = {
    "all": "Every breakout, with no selection. It shows how friendly the market itself was.",
    "cup-with-handle": "The handle shakes out nervous holders before the move, but it is the best-known pattern, so many traders buy at the same price.",
    "cup-no-handle": "Buyers bring the stock straight back to its old high and through it without a rest, a sign of strong demand.",
    "double-bottom": "The second dip scares out the last weak holders. It usually forms during a market sell-off, so it needs the market to turn up.",
    "flat-base": "A quiet sideways rest, usually after an earlier breakout. Much of the move may already be done.",
    "high-tight-flag": "The stock doubled in weeks and refused to fall. It is rare, and its profit comes from a few huge winners.",
    "Technology": "Fast earnings growth attracts funds, and those future profits are sensitive to interest rates and the mood of the market.",
    "Industrials": "Orders and profits follow the economy, so leaders tend to emerge when growth is picking up.",
    "Financials": "Profits depend on lending, trading and interest rates, so they move with the economic cycle.",
    "Health care": "News on trials and approvals can move a stock overnight, which makes a tight stop hard to hold.",
    "Consumer": "Results depend on shoppers' spending, and trends in brands and stores can reverse quickly.",
    "Energy": "Prices follow oil and gas more than the stock market, so breakouts can work when others do not.",
    "Materials": "Profits follow metal and chemical prices, which move in long cycles.",
    "Real estate": "Rents grow slowly and debt is heavy, so these stocks move with interest rates and rarely run far.",
    "Utilities": "Slow, steady growers. They seldom have the earnings surge O'Neil looks for.",
    "Communication": "A mix of media and telecom: a few fast growers among many slow ones.",
    "uptrend": "The engine's own market call: a follow-through day with few heavy-selling days since.",
    "ladder": "The Nasdaq is above its short, medium and long averages, so growth stocks are trending up on every horizon.",
    "rs80": "Large funds take weeks to build a position. A stock already leading is often one they are still buying.",
    "rshigh": "The stock is beating the market by the most ever, often before its price breaks out.",
    "accum": "More shares trade on up days than on down days, a footprint of funds buying.",
    "eps": "Fast profit growth gives funds a reason to keep buying after the breakout.",
    "vol": "Very heavy volume shows large buyers are present, though it can also mark a rush that ends quickly.",
}


def market_type(close: float, avg50: float, avg200: float) -> str:
    if close > avg200:
        return "strong" if close > avg50 else "pullback"
    return "recovery" if close > avg50 else "weak"


def enrich(trades: list[T], spx: Bars) -> dict[str, str]:
    """Add ``mkt`` to every trade, in place; returns the market type of every S&P 500 session."""
    a, b = sma(spx.close, 50), sma(spx.close, 200)
    days = {d.isoformat(): market_type(float(c), float(x), float(y))
            for d, c, x, y in zip(spx.dates, spx.close, a, b, strict=True) if np.isfinite(y)}
    for t in trades:
        t["mkt"] = days.get(str(t["entry_date"]))
    return days


def verdict(r: np.ndarray, early: np.ndarray) -> str:
    if r.size < MIN_N:
        return "too few"
    a, b = r[early], r[~early]
    if min(a.size, b.size) < MIN_EACH:
        return "made money, one period only" if r.mean() > 0 else "lost money"
    if a.mean() > 0 and b.mean() > 0:
        return "worked in both periods"
    return "mixed" if max(a.mean(), b.mean()) > 0 else "lost in both periods"


def _rows(trades: list[T]) -> list[tuple[str, str, str, Callable[[T], bool]]]:
    out: list[tuple[str, str, str, Callable[[T], bool]]] = [("all", "Every breakout", "all", lambda _t: True)]
    for b in sorted({t["base"] for t in trades}):
        name = "Cup without handle" if b == "cup-no-handle" else b.replace("-", " ").capitalize()
        out.append((b, name, "pattern", lambda t, b=b: t["base"] == b))
    for s in sorted({t.get("sector") or "Other" for t in trades} - {"Other"}):
        out.append((s, s, "stock", lambda t, s=s: t.get("sector") == s))
    out += [(k, n, "signal", f) for k, (n, f) in FACTORS.items() if k not in ("above", "yield")]
    return out


SETS: dict[str, Callable[[T], bool]] = {
    "method": lambda t: bool(t["market_ok"]) and t["rs"] >= 80,  # O'Neil's M and L: leaders in a confirmed uptrend
    "every": lambda _t: True,
}


def _in(m: str) -> Callable[[T], bool]:
    if m in ("falling", "rising"):
        return lambda t: t.get("rates_falling") is (m == "falling")
    return lambda t: t.get("mkt") == m


def index_edge(trades: list[T], n_boot: int = 4000) -> T:
    """Leaders bought in a confirmed uptrend: S&P 500 above against under its 50-day average.

    Trades that start in the same week are not independent, so the likely range resamples whole weeks.
    """
    weeks: dict[tuple[int, int], list[float]] = {}
    split = {True: [[], []], False: [[], []]}
    for t in trades:
        if not SETS["method"](t) or not t.get("mkt"):
            continue
        up, r = t["mkt"] in ("strong", "recovery"), 100 * float(t["exits"]["h8"])
        w = weeks.setdefault(date.fromisoformat(t["entry_date"]).isocalendar()[:2], [0.0, 0.0, 0.0, 0.0])
        w[0 if up else 2] += r
        w[1 if up else 3] += 1
        split[up][str(t["entry_date"]) >= SPLIT].append(r)
    a = np.array(list(weeks.values()), dtype=float).reshape(-1, 4)
    tot = a.sum(axis=0)
    if tot[1] < MIN_N or tot[3] < MIN_N:
        return {}
    rng = np.random.default_rng(5)
    b = a[rng.integers(0, len(a), size=(n_boot, len(a)))].sum(axis=1)
    b = b[(b[:, 1] > 0) & (b[:, 3] > 0)]
    gap = b[:, 0] / b[:, 1] - b[:, 2] / b[:, 3]
    m = lambda x: round(float(np.mean(x)), 2) if x else None  # noqa: E731
    return {"above": round(tot[0] / tot[1], 2), "above_n": int(tot[1]), "under": round(tot[2] / tot[3], 2), "under_n": int(tot[3]),
            "gap": round(tot[0] / tot[1] - tot[2] / tot[3], 2),
            "gap_lo": round(float(np.percentile(gap, 2.5)), 2), "gap_hi": round(float(np.percentile(gap, 97.5)), 2),
            "above1": m(split[True][0]), "above2": m(split[True][1]), "under1": m(split[False][0]), "under2": m(split[False][1])}


def build(trades: list[T], days: dict[str, str], start: date) -> dict[str, list[T]]:
    cells, years, best = [], [], []
    for (which, keep), (k, name, group, f) in itertools.product(SETS.items(), _rows(trades)):
        if which == "method" and k in ("uptrend", "rs80"):
            continue  # true of every trade in this set
        for m in MARKETS:
            g = _in(m)
            ts = [t for t in trades if keep(t) and f(t) and g(t)]
            r = 100 * np.array([t["exits"]["h8"] for t in ts])
            e = np.array([str(t["entry_date"]) < SPLIT for t in ts], dtype=bool)
            mean = lambda x: round(float(x.mean()), 2) if x.size else None  # noqa: E731
            i = f"{which}~{k}~{m}"
            cells.append({"id": i, "set": which, "row": k, "name": name, "group": group, "market": m, "n": len(ts), "avg": mean(r),
                          "n1": int(e.sum()), "avg1": mean(r[e]), "n2": int((~e).sum()), "avg2": mean(r[~e]),
                          "win": round(100 * float((r > 0).mean()), 1) if ts else None,
                          "avg_win": mean(r[r > 0]), "avg_loss": mean(r[r <= 0]),
                          "big50": round(100 * float(np.mean([t["peak"] >= 0.5 for t in ts])), 1) if ts else None,
                          "verdict": verdict(r, e), **interval(ts)})
            if len(ts) < MIN_N:
                continue
            for y in sorted({str(t["entry_date"])[:4] for t in ts}):
                v = np.array([x for x, t in zip(r, ts, strict=True) if str(t["entry_date"])[:4] == y])
                years.append({"cell": i, "year": y, "n": int(v.size), "avg": mean(v)})
            for t in sorted(ts, key=lambda t: -t["exits"]["h8"])[:3]:
                best.append({"cell": i, "symbol": t["symbol"], "date": str(t["entry_date"]), "ret": round(100 * t["exits"]["h8"], 1),
                             "peak": round(100 * t["peak"], 1)})
    span = {d: m for d, m in days.items() if d >= start.isoformat()}
    kinds, setups = [], []
    for m, (name, what, why) in MARKETS.items():
        sel = _in(m)
        here = [t for t in trades if sel(t)]
        n, (top, tried) = len(here), best_in(here)
        setups += [{**q, "id": f"{m}~{q['id']}", "market": m, "rank": i} for i, q in enumerate(top, 1)]
        share = round(100 * sum(v == m for v in span.values()) / max(1, len(span)), 1) if m not in ("falling", "rising") else None
        kinds.append({"id": m, "name": name, "what": what, "why": why, "days_pct": share, "trades": n,
                      "tried": tried, "passed": len(top)})
    last = max(trades, key=lambda t: str(t["entry_date"])) if trades else {}
    return {"mkt_cells": cells, "mkt_years": years, "mkt_best": best, "mkt_types": kinds, "mkt_setups": setups,
            "mkt_why": [{"row": k, "why": v} for k, v in WHY.items()],
            "mkt_meta": [{"rates": "falling" if last.get("rates_falling") else "rising", "rates_asof": str(last.get("entry_date", "")),
                          "min_n": MIN_N, "trades": len(trades), "cells": sum(c["n"] >= MIN_N for c in cells),
                          "both": sum(c["verdict"] == "worked in both periods" for c in cells),
                          "method": sum(SETS["method"](t) for t in trades)} | index_edge(trades)]}


def tables(out_dir: Path) -> dict[str, list[T]]:
    f = out_dir / "markets.json"
    empty: dict[str, list[T]] = {k: [] for k in ("mkt_cells", "mkt_years", "mkt_best", "mkt_types", "mkt_setups", "mkt_why", "mkt_meta")}
    return empty | (json.loads(f.read_text()) if f.exists() else {})
