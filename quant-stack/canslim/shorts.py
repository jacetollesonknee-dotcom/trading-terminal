"""How O'Neil-style short sales did in the past.

The live short screen (``technicals.analyze_short``) is replayed on every session: a former leader
that at least doubled, is 12% or more off its high, sits under a falling 50-day average, and either
broke that average on heavy volume or has a weak relative-strength line. A stock is "new" on the first
day it passes the screen after a day it did not.

* sold short at the NEXT session's open, 0.1% cost per side (borrowing fees are not included);
* stop as live: 1% above the 15-day high, never more than 8% above the entry (at least 3%);
  a gap over the stop is covered at that open;
* covered at a 20% gain, otherwise after 60 sessions;
* which stocks qualify is decided on the day before: price $10+ and $10M+ traded a day.

Companies that were later delisted are missing from the price history. Many of those fell a long
way, so real shorts may have done somewhat better than this shows.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.finder import halves, interval, verdict
from canslim.indicators import sma, vol_sma
from canslim.market import SHORT_OK, Regime, analyze_index, combine
from canslim.markets import MARKETS, market_type
from canslim.portfolio import COST
from canslim.technicals import analyze_short
from canslim.universe import MIN_DOLLAR_VOL, MIN_PRICE

T = dict[str, Any]
STOP_MIN, STOP_MAX, TARGET, HOLD = 0.03, 0.08, 0.20, 60
RULES = ("Short at the next open after a former leader first passes the short screen; stop 1% above the 15-day high (3% to 8%), "
         "cover at 20% or after 60 sessions, 0.1% cost per side, no borrowing fee.")


def regimes(idx_bars: list[Bars], start: int) -> dict[date, Regime]:
    """The engine's market call on every session from ``start``."""
    n = len(idx_bars[0])
    return {idx_bars[0].dates[k - 1]: combine([analyze_index(b.upto(k), b.symbol) for b in idx_bars])
            for k in range(start, n + 1)}


def cover(b: Bars, i: int, stop: float) -> tuple[int, float, str]:
    """Short at the open after day ``i``: (exit index, return after costs, how it ended)."""
    e = float(b.open[i + 1])
    s = e * (1 + min(STOP_MAX, max(STOP_MIN, stop / e - 1)))
    end = min(len(b) - 1, i + HOLD)
    out, how, j = float(b.close[end]), "time", end
    for k in range(i + 1, end + 1):
        if b.high[k] >= s:
            out, how, j = (max(float(b.open[k]), s) if k > i + 1 else s), "stop", k
            break
        if b.low[k] <= e * (1 - TARGET):
            out, how, j = e * (1 - TARGET), "target", k
            break
    return j, (e * (1 - COST) - out * (1 + COST)) / e, how


def candidates(b: Bars) -> np.ndarray:
    """Days that can pass the screen, checked in bulk; the screen itself then decides."""
    c, s50 = b.close, sma(b.close, 50)
    ok = np.zeros(len(b), dtype=bool)
    with np.errstate(invalid="ignore"):
        ok[10:] = (c[10:] < s50[10:]) & (s50[10:] < s50[:-10])
    ok[:300] = False
    return np.flatnonzero(ok)


def signals(b: Bars, bench: Bars, test: set[date], rs: dict[date, dict[str, int]]) -> list[T]:
    """First-day short signals in one stock, one position at a time."""
    dv50 = vol_sma(b.close * b.volume, 50)
    bpos = {d: k for k, d in enumerate(bench.dates)}
    out: list[T] = []
    last_pass, busy = -2, -1
    for i in candidates(b):
        d = b.dates[i]
        if i >= len(b) - 1 or d not in test or d not in bpos:
            continue
        if not (b.close[i - 1] >= MIN_PRICE and dv50[i - 1] >= MIN_DOLLAR_VOL):
            continue
        # the peak and run-up tests are the cheap part of the screen; do them before the full one
        w = b.close[i - 251 : i + 1]
        if 1 - b.close[i] / w.max() < 0.12:
            continue
        s = analyze_short(_window(b, i), _window(bench, bpos[d]))
        if s is None:
            continue
        new, last_pass = last_pass != i - 1, i
        if not new or i <= busy:
            continue
        j, r, how = cover(b, i, s.stop)
        busy = j
        out.append({"symbol": b.symbol, "entry_date": d.isoformat(), "exit_date": b.dates[j].isoformat(),
                    "ret": round(r, 5), "exits": {"h8": round(r, 5)}, "outcome": how, "days": int(j - i),
                    "pattern": s.pattern, "rs": rs.get(d, {}).get(b.symbol), "off": round(s.off_peak_pct, 1),
                    "vol_break": s.broke_50_on_volume is not None, "rs_low": s.rs_line_lower_lows})
    return out


def _many(job: tuple[list[Bars], Bars, set[date], dict[date, dict[str, int]]]) -> list[T]:
    stocks, bench, test, rs = job
    return [t for b in stocks for t in signals(b, bench, test, rs)]


def _window(b: Bars, i: int, n: int = 520) -> Bars:
    a = max(0, i + 1 - n)
    return Bars(b.symbol, b.dates[a : i + 1], b.open[a : i + 1], b.high[a : i + 1], b.low[a : i + 1],
                b.close[a : i + 1], b.volume[a : i + 1])


SLICES: dict[str, tuple[str, str, Callable[[T], bool]]] = {
    "all": ("Every short setup", "all", lambda _: True),
    "allowed": ("Engine's market call: downtrend (shorts allowed)", "market", lambda t: t["allowed"]),
    "blocked": ("Any other market call (shorts not allowed)", "market", lambda t: not t["allowed"]),
    **{m: ("S&P 500 type: " + MARKETS[m][0].lower(), "market", lambda t, m=m: t["mkt"] == m)
       for m in ("strong", "pullback", "recovery", "weak")},
    "climax": ("After a climax top", "pattern", lambda t: t["pattern"] == "climax top"),
    "hs": ("Late-stage base breakdown", "pattern", lambda t: t["pattern"].startswith("head")),
    "high": ("Breakdown from highs", "pattern", lambda t: t["pattern"] == "breakdown from highs"),
    "volume": ("Broke the 50-day on heavy volume", "signal", lambda t: t["vol_break"]),
    "rs50": ("RS rating under 50", "signal", lambda t: (t["rs"] or 99) < 50),
    "off20": ("20% or more off its high", "signal", lambda t: t["off"] >= 20),
}


def summarize(ts: list[T]) -> list[T]:
    rows = []
    for k, (name, group, f) in SLICES.items():
        v = [t for t in ts if f(t)]
        h = halves(v)
        r = [t["ret"] for t in v]
        rows.append({"id": k, "name": name, "group": group, **h, **interval(v), "verdict": verdict(h),
                     "win": round(100 * sum(x > 0 for x in r) / len(r), 1) if r else None,
                     "stopped": round(100 * sum(t["outcome"] == "stop" for t in v) / len(v), 1) if v else None,
                     "hit": round(100 * sum(t["outcome"] == "target" for t in v) / len(v), 1) if v else None})
    return rows


def run(bars: dict[str, Bars], liquid: list[str], idx_bars: list[Bars], rs: dict[date, dict[str, int]],
        window: int = 2250, workers: int = 1) -> dict[str, Any]:
    """``idx_bars`` ends with the S&P 500, as in ``backtest.run_backtest``."""
    dates, spx = idx_bars[0].dates, idx_bars[-1]
    start = max(230, len(dates) - window)
    reg = regimes(idx_bars, start)
    a, b2 = sma(spx.close, 50), sma(spx.close, 200)
    mkt = {d: market_type(float(c), float(x), float(y)) for d, c, x, y in zip(spx.dates, spx.close, a, b2, strict=True)}
    test = set(dates[start - 1 :])
    jobs = [([bars[s] for s in liquid[i::64]], spx, test, rs) for i in range(64)]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            got = list(pool.map(_many, jobs))
    else:
        got = [_many(j) for j in jobs]
    out = [t for g in got for t in g]
    for t in out:
        d = date.fromisoformat(t["entry_date"])
        t["allowed"], t["mkt"] = reg.get(d) in SHORT_OK, mkt.get(d)
    out.sort(key=lambda t: (t["entry_date"], t["symbol"]))
    days = [v in SHORT_OK for v in reg.values()]
    return {"trades": out, "rows": summarize(out), "meta": [{
        "from": dates[start - 1].isoformat(), "to": dates[-1].isoformat(), "trades": len(out),
        "stocks": len({t["symbol"] for t in out}), "days_allowed_pct": round(100 * sum(days) / max(1, len(days)), 1),
        "rules": RULES}]}


def tables(out_dir: Path) -> dict[str, list[T]]:
    f = out_dir / "shorts.json"
    d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return {"short_rows": d.get("rows", []), "short_meta": d.get("meta", [])}
