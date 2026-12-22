"""One realistic account run through the backtest signals.

Per-trade averages ignore that an account holds a limited number of positions and
that money sits in cash between trades. This replays the signals in date order:

* at most ``SLOTS`` positions, each opened at 1/SLOTS of current equity (O'Neil sizing, 10%);
* entry at the NEXT session's open, because the closing volume that confirms a breakout is
  only known after the close; skipped if that open is more than 5% above the pivot;
* when more stocks signal than there are free slots, the highest RS ratings go first;
* -7% stop (a gap fills at the open), +20% target, otherwise the close after 60 sessions;
  with ``hold8``, O'Neil's exception: a stock up 20% within 15 sessions is kept to session 40
  with its stop raised to the entry price;
* ``COST`` per side for commission and slippage; idle cash earns nothing.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date
from typing import Any

import numpy as np

from canslim.bars import Bars

SLOTS, COST, START = 10, 0.001, 100_000.0
STOP, TARGET, HOLD, BUY_ZONE = 0.07, 0.20, 60, 0.05
FAST, EIGHT_WEEKS = 15, 40
SHUFFLES = 40


def simulate(signals: list[dict[str, Any]], bars: dict[str, Bars], bench: Bars, start: date,
             take: Callable[[dict[str, Any]], bool], hold8: bool = False,
             order: Callable[[dict[str, Any]], Any] | None = None) -> dict[str, Any]:
    pos = {s: {d: i for i, d in enumerate(bars[s].dates)} for s in {t["symbol"] for t in signals} if s in bars}
    by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
    for t in signals:
        if t["symbol"] in pos and take(t):
            by_day[date.fromisoformat(str(t["entry_date"]))].append(t)
    order = order or (lambda t: (-t["rs"], t["symbol"]))
    days = [d for d in bench.dates if d >= start]
    cash, held, rets = START, {}, []
    curve: list[tuple[date, float, float]] = []
    queue: list[dict[str, Any]] = []
    marks: dict[str, float] = {}
    for d in days:
        equity_open = cash + sum(h["sh"] * marks[s] for s, h in held.items())
        for t in sorted(queue, key=order):
            s, b = t["symbol"], bars[t["symbol"]]
            i = pos[s].get(d)
            if len(held) >= SLOTS or s in held or i is None:
                continue
            px = float(b.open[i])
            if px <= 0 or px > t["pivot"] * (1 + BUY_ZONE):
                continue
            stake = min(equity_open / SLOTS, cash / (1 + COST))
            if stake <= 0:
                continue
            held[s] = {"sh": stake / px, "entry": px, "n": 0, "fast": False}
            cash -= stake * (1 + COST)
            marks[s] = px
        for s in list(held):
            b, h, i = bars[s], held[s], pos[s].get(d)
            if i is None:
                continue
            out = None
            stop = h["entry"] * (1.0 if h["fast"] else 1 - STOP)
            if b.low[i] <= stop:
                out = min(float(b.open[i]), stop) if h["n"] else stop
            elif not h["fast"] and b.high[i] >= h["entry"] * (1 + TARGET):
                if hold8 and h["n"] + 1 <= FAST:
                    h["fast"] = True
                else:
                    out = h["entry"] * (1 + TARGET)
            elif h["n"] + 1 >= (EIGHT_WEEKS if h["fast"] else HOLD):
                out = float(b.close[i])
            h["n"] += 1
            marks[s] = float(b.close[i])
            if out is not None:
                cash += h["sh"] * out * (1 - COST)
                rets.append(out * (1 - COST) / (h["entry"] * (1 + COST)) - 1)
                del held[s]
        invested = sum(h["sh"] * marks[s] for s, h in held.items())
        curve.append((d, cash + invested, invested / (cash + invested)))
        queue = by_day.get(d, [])
    return {"curve": curve, "rets": rets}


def summary(eq: np.ndarray, days: list[date]) -> dict[str, float]:
    r = eq[1:] / eq[:-1] - 1
    yrs = (days[-1] - days[0]).days / 365.25
    dd = eq / np.maximum.accumulate(eq) - 1
    sd = float(r.std(ddof=1))
    return {"total_ret": round(100 * float(eq[-1] / eq[0] - 1), 1),
            "cagr": round(100 * float((eq[-1] / eq[0]) ** (1 / yrs) - 1), 2),
            "max_dd": round(100 * float(dd.min()), 1), "vol": round(100 * sd * 252 ** 0.5, 1),
            "sharpe": round(float(r.mean()) / sd * 252 ** 0.5, 2) if sd > 0 else 0.0}


def run(signals: list[dict[str, Any]], bars: dict[str, Bars], bench: Bars, start: date) -> dict[str, Any]:
    ml = lambda t: bool(t["market_ok"]) and t["rs"] >= 80  # noqa: E731
    full = lambda t: (ml(t) and t["above50"] and t["above200"] and t["feats"]["ud"] >= 1.2  # noqa: E731
                      and t.get("c_pass") is True)
    rules: list[tuple[str, str, Callable[[dict[str, Any]], bool], bool]] = [
        ("all", "Every breakout", lambda _t: True, False),
        ("ml", "Uptrend + RS 80+", ml, False),
        ("ml8", "Uptrend + RS 80+, 8-week hold", ml, True),
        ("full", "Uptrend, RS, trend, volume and EPS", full, False),
        ("full8", "Same, 8-week hold", full, True),
    ]
    stats, eqs = [], {}
    days = [d for d in bench.dates if d >= start]
    for rid, name, take, hold8 in rules:
        res = simulate(signals, bars, bench, start, take, hold8)
        eq = np.array([e for _, e, _ in res["curve"]])
        eqs[rid] = eq
        rr = res["rets"]
        stats.append({"id": rid, "name": name, **summary(eq, days), "trades": len(rr),
                      "win_rate": round(100 * sum(x > 0 for x in rr) / len(rr), 1) if rr else None,
                      "avg_trade": round(100 * sum(rr) / len(rr), 2) if rr else None,
                      "exposure": round(100 * float(np.mean([x for _, _, x in res["curve"]])), 1)})
    b = np.array([c for d, c in zip(bench.dates, bench.close, strict=True) if d >= start], dtype=float)
    eqs["spx"] = b / b[0] * START
    stats.append({"id": "spx", "name": "S&P 500 (price only)", **summary(eqs["spx"], days), "trades": None,
                  "win_rate": None, "avg_trade": None, "exposure": 100.0})
    keep = [i for i in range(len(days)) if i % 5 == 0 or i == len(days) - 1]
    curve = [{"d": days[i].isoformat(), **{k: round(100 * float(v[i] / START - 1), 2) for k, v in eqs.items()}} for i in keep]
    yearly = []
    for y in sorted({d.year for d in days}):
        ix = [i for i, d in enumerate(days) if d.year == y]
        a = max(ix[0] - 1, 0)
        yearly.append({"year": str(y), **{k: round(100 * float(v[ix[-1]] / v[a] - 1), 1) for k, v in eqs.items()}})
    # does the answer hinge on which signals get the free slots? shuffle the queue and see
    rng = np.random.default_rng(7)
    cagr = []
    for _ in range(SHUFFLES):
        key = {(t["symbol"], str(t["entry_date"])): float(x) for t, x in zip(signals, rng.random(len(signals)), strict=True)}
        res = simulate(signals, bars, bench, start, ml, True, lambda t, k=key: k[(t["symbol"], str(t["entry_date"]))])
        cagr.append(summary(np.array([e for _, e, _ in res["curve"]]), days)["cagr"])
    meta = [{"slots": SLOTS, "cost_pct": round(100 * COST, 2), "start": START, "from": days[0].isoformat(), "to": days[-1].isoformat(),
             "shuffles": SHUFFLES, "shuffle_median": round(float(np.median(cagr)), 2),
             "shuffle_lo": round(float(np.percentile(cagr, 5)), 2), "shuffle_hi": round(float(np.percentile(cagr, 95)), 2)}]
    return {"portfolio_stats": stats, "portfolio_curve": curve, "portfolio_years": yearly, "portfolio_meta": meta}
