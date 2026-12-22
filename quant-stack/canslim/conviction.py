"""Does betting bigger on better setups pay? Signals counted as the live engine counts them.

For every past breakout this rebuilds the ten-factor score of ``scoring.score_long`` from what was
known that day: C, A, N, S, L, Base, BreakoutVol, MAs, Group. The tenth, I (fund ownership), has no
free dated history and is never counted, exactly as live, so 9 is the most a setup can reach.

Sizes are the operator's bands (middle of each): 9-10 signals 10%, 7-8 6%, 5-6 3.5%, under 5 nothing.
"Risk-adjusted" keeps the same tiers and the same 7% stop, but scales each position by how much the
stock normally moves in a day (14-day average true range): 3% a day is neutral, a calmer stock gets up
to 1.5x, a jumpier one down to half, never above 12% of capital.
To isolate the effect of SIZING, the comparison account buys the very same trades with one equal size,
set to the average the conviction account used.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.finder import halves, interval, verdict
from canslim.indicators import ibd_style_rs_raw
from canslim.portfolio import BUY_ZONE, COST, EIGHT_WEEKS, FAST, HOLD, START, STOP, TARGET, summary
from canslim.technicals import analyze_stock, find_base

T = dict[str, Any]
TIERS = [("full", "9 to 10 signals", 9, 0.10), ("medium", "7 to 8 signals", 7, 0.06), ("starter", "5 to 6 signals", 5, 0.035)]

MAX_SIZE, NEUTRAL_ATR = 0.12, 3.0


def tier(score: int) -> tuple[str, str, float]:
    for k, name, lo, size in TIERS:
        if score >= lo:
            return k, name, size
    return "skip", "Under 5 signals", 0.0


def atr_pct(b: Bars, i: int, n: int = 14) -> float:
    """Average true range over ``n`` sessions to day ``i``, as a percent of the close."""
    lo = max(1, i - n + 1)
    tr = np.maximum(b.high[lo : i + 1], b.close[lo - 1 : i]) - np.minimum(b.low[lo : i + 1], b.close[lo - 1 : i])
    return 100 * float(np.mean(tr)) / float(b.close[i])


def risk_size(score: int, atr: float) -> float:
    return min(MAX_SIZE, tier(score)[2] * min(1.5, max(0.5, NEUTRAL_ATR / max(atr, 0.01))))


def group_strength(rs: dict[str, int], sic: dict[str, list[str]]) -> dict[str, bool]:
    """Industry -> in the top 40% by median member RS that day (three members or more), as live."""
    g: dict[str, list[int]] = defaultdict(list)
    for s, v in rs.items():
        ind = (sic.get(s) or ["", "", ""])[1]
        if ind:
            g[ind].append(v)
    ranked = sorted(((statistics.median(v), k) for k, v in g.items() if len(v) >= 3), reverse=True)
    cut = max(1, round(0.4 * len(ranked)))
    return {k: i < cut for i, (_, k) in enumerate(ranked)}


def factors(t: T, b: Bars, bench: Bars, i: int, group: bool | None) -> dict[str, bool]:
    """The live factor tests, on data up to the breakout day ``i``."""
    from canslim.scoring import RS_MIN  # noqa: PLC0415

    sub = b.upto(i + 1)
    k = sum(1 for d in bench.dates if d <= b.dates[i])
    tech = analyze_stock(sub, bench.upto(k), ibd_style_rs_raw(sub.close), session="post")
    base = find_base(b, i - 1)
    dry = bool(base and (base.volume_dryup or any("dried up" in x for x in base.notes)))
    return {
        "C": t.get("c_pass") is True, "A": t.get("a_pass") is True,
        "N": bool(base is not None and tech.pct_off_high <= 15),
        "S": bool(t["feats"]["ud"] >= 1.2),
        "L": bool(t["rs"] >= RS_MIN and (tech.rs_line_rising or tech.rs_line_new_high)),
        "Base": bool(base and base.kind != "cup-no-handle" and base.prior_uptrend_pct >= 30 and tech.base_stage <= 3 and dry),
        "BreakoutVol": bool(t["vol_ratio"] >= 1.4), "MAs": bool(tech.ma_alignment), "Group": group is True,
    }


def enrich(trades: list[T], bars: dict[str, Bars], bench: Bars, rs_day: dict[date, dict[str, int]],
           sic: dict[str, list[str]]) -> None:
    """Add ``factors`` and ``score`` to every trade, in place."""
    strong: dict[date, dict[str, bool]] = {}
    pos: dict[str, dict[date, int]] = {}
    for t in trades:
        s, d = t["symbol"], date.fromisoformat(str(t["entry_date"]))
        if d not in strong:
            strong[d] = group_strength(rs_day.get(d, {}), sic)
        pos.setdefault(s, {x: k for k, x in enumerate(bars[s].dates)})
        f = factors(t, bars[s], bench, pos[s][d], strong[d].get((sic.get(s) or ["", "", ""])[1]))
        t["factors"], t["score"] = "".join(k[0] if v else "-" for k, v in f.items()), sum(f.values())
        t["atr"] = round(atr_pct(bars[s], pos[s][d]), 2)
        t["fac"] = {k: int(v) for k, v in f.items()}


def account(trades: list[T], bars: dict[str, Bars], bench: Bars, start: date,
            size_of: Callable[[T], float], least: int = 5) -> dict[str, Any]:
    """Every signal in a confirmed uptrend with ``least``+ signals, sized by ``size_of``, highest score first."""
    pos = {s: {d: i for i, d in enumerate(bars[s].dates)} for s in {t["symbol"] for t in trades}}
    by: dict[date, list[T]] = defaultdict(list)
    for t in trades:
        if t["market_ok"] and t["score"] >= least:
            by[date.fromisoformat(str(t["entry_date"]))].append(t)
    cash, held, marks, curve, sizes, pnl = START, {}, {}, [], [], defaultdict(float)
    risked, queue = 0.0, []
    days = [d for d in bench.dates if d >= start]
    for d in days:
        eq = cash + sum(h["sh"] * marks[s] for s, h in held.items())
        for t in sorted(queue, key=lambda t: (-t["score"], -t["rs"], t["symbol"])):
            s = t["symbol"]
            i = pos[s].get(d)
            if s in held or i is None:
                continue
            px = float(bars[s].open[i])
            size = size_of(t)
            if px <= 0 or px > t["pivot"] * (1 + BUY_ZONE) or cash < eq * size * (1 + COST):
                continue
            stake = eq * size
            held[s] = {"sh": stake / px, "entry": px, "n": 0, "fast": False, "tier": tier(t["score"])[0]}
            cash -= stake * (1 + COST)
            marks[s] = px
            sizes.append(size)
            risked += stake * STOP
        for s in list(held):
            b, h, i = bars[s], held[s], pos[s].get(d)
            if i is None:
                continue
            stop, out = h["entry"] * (1.0 if h["fast"] else 1 - STOP), None
            if b.low[i] <= stop:
                out = min(float(b.open[i]), stop) if h["n"] else stop
            elif not h["fast"] and b.high[i] >= h["entry"] * (1 + TARGET):
                if h["n"] + 1 <= FAST:
                    h["fast"] = True
                else:
                    out = h["entry"] * (1 + TARGET)
            elif h["n"] + 1 >= (EIGHT_WEEKS if h["fast"] else HOLD):
                out = float(b.close[i])
            h["n"] += 1
            marks[s] = float(b.close[i])
            if out is not None:
                cash += h["sh"] * out * (1 - COST)
                pnl[h["tier"]] += h["sh"] * (out * (1 - COST) - h["entry"] * (1 + COST))
                del held[s]
        inv = sum(h["sh"] * marks[s] for s, h in held.items())
        curve.append((d, cash + inv, inv / (cash + inv)))
        queue = by.get(d, [])
    e = np.array([x for _, x, _ in curve])
    return {"curve": curve, "sizes": sizes, "pnl": dict(pnl), **summary(e, days), "trades": len(sizes),
            "avg_size": round(100 * float(np.mean(sizes)), 1) if sizes else None,
            "per_risk": round(sum(pnl.values()) / risked, 3) if risked else None,
            "exposure": round(100 * float(np.mean([x for _, _, x in curve])), 1)}


RISKS = (0.005, 0.01, 0.02, 0.05, 0.10, 0.25, 0.50)


def growth(r: np.ndarray, risk: float) -> float | None:
    """Average log growth of the whole account per trade when each trade risks ``risk`` of capital at the
    stop (position = risk / 7%). None = at least one past trade would have taken everything."""
    x = 1 + risk / STOP * r
    return None if x.min() <= 0 else float(np.mean(np.log(x)))


def best_risk(r: np.ndarray, top: float = 0.30) -> float:
    """The growth-maximizing (Kelly) share of capital to risk: where d/df E[log(1 + f/0.07 * r)] = 0.

    The derivative falls steadily in f, so bisection finds the root; 0 when even a tiny bet shrinks the account."""
    def slope(f: float) -> float:
        x = 1 + f / STOP * r
        return -1.0 if x.min() <= 0 else float(np.mean(r / STOP / x))

    if r.size == 0 or slope(0.0) <= 0:
        return 0.0
    lo, hi = 0.0, top
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if slope(mid) > 0 else (lo, mid)
    return lo


def kelly(trades: list[T]) -> dict[str, list[T]]:
    """Expected value, best bet and growth by bet size for setups with 7 or more signals."""
    ts = [t for t in trades if t["market_ok"] and t["score"] >= 7]
    if len(ts) < 30:
        return {"kelly_meta": [], "kelly_rows": [], "kelly_curve": []}
    r = np.array([t["exits"]["h8"] for t in ts])
    win, loss = r[r > 0], r[r <= 0]
    f = best_risk(r)
    weeks: dict[str, list[float]] = defaultdict(list)
    for t, x in zip(ts, r, strict=True):
        y, w, _ = date.fromisoformat(str(t["entry_date"])).isocalendar()
        weeks[f"{y}-{w}"].append(float(x))
    g, rng = [np.array(v) for v in weeks.values()], np.random.default_rng(7)
    boot = np.array([best_risk(np.concatenate([g[i] for i in rng.integers(0, len(g), len(g))])) for _ in range(500)])
    rows = []
    for k in RISKS:
        v = growth(r, k)
        rows.append({"risk": round(100 * k, 1), "position": round(100 * k / STOP), "ruin": v is None,
                     "per_trade": None if v is None else round(100 * (np.exp(v) - 1), 2),
                     "after100": 0 if v is None else round(100_000 * float(np.exp(100 * v)))})
    curve = [{"risk": round(100 * k, 2), "g": round(100 * (np.exp(v) - 1), 4)}
             for k in np.arange(0, 0.1001, 0.0025) if (v := growth(r, float(k))) is not None]
    return {"kelly_rows": rows, "kelly_curve": curve, "kelly_meta": [{
        "n": len(r), "p": round(100 * win.size / r.size, 1), "avg_win": round(100 * float(win.mean()), 1),
        "avg_loss": round(-100 * float(loss.mean()), 1), "b": round(float(win.mean() / -loss.mean()), 2),
        "ev": round(100 * float(r.mean()), 2), "ev_r": round(float(r.mean()) / STOP, 3), "best": round(100 * f, 2),
        "best_position": round(100 * f / STOP), "half": round(50 * f, 2), "best_lo": round(100 * float(np.percentile(boot, 2.5)), 1),
        "best_hi": round(100 * float(np.percentile(boot, 97.5)), 1), "zero_pct": round(100 * float(np.mean(boot == 0))),
        "worst": round(100 * float(r.min()), 1), "ruin_risk": round(-100 * STOP / float(r.min()), 1)}]}


def build(trades: list[T], bars: dict[str, Bars], bench: Bars, start: date) -> dict[str, list[T]]:
    live = [t for t in trades if t["market_ok"]]
    rows = []
    for k, name, size in [("skip", "Under 5 signals", 0.0)] + [(k, n, z) for k, n, _, z in reversed(TIERS)]:
        ts = [t for t in live if tier(t["score"])[0] == k]
        h = halves(ts)
        big = [t for t in ts if t.get("peak", 0) >= 0.5]
        rows.append({"id": k, "tier": name, "size": round(100 * size, 1), **h, **interval(ts), "verdict": verdict(h),
                     "win": round(100 * float(np.mean([t["exits"]["h8"] > 0 for t in ts])), 1) if ts else None,
                     "big50": round(100 * len(big) / len(ts), 1) if ts else None})
    by_score = [{"score": n, **halves(v), **interval(v)} for n in range(10) if (v := [t for t in live if t["score"] == n])]
    a = account(trades, bars, bench, start, lambda t: tier(t["score"])[2])
    even = float(np.mean(a["sizes"])) if a["sizes"] else 0.05
    runs = [("equal", "Equal bets on every setup", account(trades, bars, bench, start, lambda _t: even)),
            ("sized", "Bigger bets on more signals", a),
            ("risk", "Bigger bets on more signals, risk-adjusted", account(trades, bars, bench, start, lambda t: risk_size(t["score"], t["atr"]))),
            ("strong", "Only setups with 7 or more signals, 10% each", account(trades, bars, bench, start, lambda _t: 0.10, 7))]
    accts = [{"id": i, "name": n, **{k: r[k] for k in ("avg_size", "total_ret", "cagr", "max_dd", "sharpe", "per_risk", "trades", "exposure")}}
             for i, n, r in runs]
    x = np.array([t["score"] for t in live], dtype=float)
    y = np.array([t["exits"]["h8"] for t in live])
    return {**kelly(trades), "conv_tiers": rows, "conv_scores": by_score, "conv_accounts": accts,
            "conv_meta": [{"corr": round(float(np.corrcoef(x, y)[0, 1]), 3) if len(live) > 2 else None, "n": len(live),
                           "all_avg": round(100 * float(np.mean([t["exits"]["h8"] for t in trades])), 2), "all_n": len(trades)}]}


def tables(out_dir: Path) -> dict[str, list[T]]:
    f = out_dir / "conviction.json"
    empty: dict[str, list[T]] = {"conv_tiers": [], "conv_scores": [], "conv_accounts": [], "conv_meta": [],
                                 "kelly_meta": [], "kelly_rows": [], "kelly_curve": []}
    return empty | (json.loads(f.read_text()) if f.exists() else {})
