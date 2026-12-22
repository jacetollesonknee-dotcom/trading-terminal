"""What worked best for which stocks - and whether it kept working.

Every breakout is bought at the next open and sold by O'Neil's rules (7% stop, +20% target, 8-week
hold for fast winners), after costs. History is split in two: a result counts as having held up only
if it made money in the earlier period AND in the later one. Searching hundreds of combinations always
turns up something that looked great, so ``meta`` also reports how the early winners did afterwards and
how many double winners shuffled (meaningless) returns would have produced.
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
from canslim.gates import ladder
from canslim.indicators import sma
from canslim.portfolio import COST

SPLIT = "2023-01-01"
MIN_HALF = 50          # trades needed in EACH period before a combination is ranked
GOOD = 1.0             # percent a trade, in both periods
SHUFFLES = 200
STOP, TARGET, HOLD = 0.07, 0.20, 60
T = dict[str, Any]

EXITS = {
    "t20": "Sell at +20% (or after 60 sessions)",
    "h8": "O'Neil: +20%, but hold fast winners 8 weeks",
    "ma50": "No target: hold until a close below the 50-day line",
    "hold60": "No target: sell after 60 sessions",
}
FACTORS: dict[str, tuple[str, Callable[[T], bool]]] = {
    "uptrend": ("Confirmed uptrend", lambda t: bool(t["market_ok"])),
    "ladder": ("Nasdaq above its 21-, 50- and 200-day", lambda t: bool(t["ladder"])),
    "rs80": ("RS rating 80 or more", lambda t: t["rs"] >= 80),
    "rshigh": ("RS line at a new high", lambda t: t["feats"]["rs_new_high"] == 1),
    "above": ("Stock above its 50- and 200-day", lambda t: bool(t["above50"] and t["above200"])),
    "accum": ("Institutional buying", lambda t: t["feats"]["ud"] >= 1.2),
    "eps": ("Quarterly EPS up 25%", lambda t: t.get("c_pass") is True),
    "vol": ("Breakout volume 2.5x or more", lambda t: t["vol_ratio"] >= 2.5),
    "yield": ("10-year yield falling", lambda t: t.get("rates_falling") is True),
}


def exit_returns(b: Bars, i: int) -> dict[str, float]:
    """Return of the same entry (next open after day ``i``) under each way of selling, after costs."""
    e, n = float(b.open[i + 1]), len(b)
    s50 = sma(b.close, 50)

    def run(kind: str, limit: int) -> float:
        fast = False
        for j in range(i + 1, min(n, i + 1 + limit)):
            stop = e if fast else e * (1 - STOP)
            if b.low[j] <= stop:
                return min(float(b.open[j]), stop) if j > i + 1 else stop
            if kind in ("t20", "h8") and not fast and b.high[j] >= e * (1 + TARGET):
                if kind == "t20" or j - i > 15:
                    return e * (1 + TARGET)
                fast = True
            if fast and j - i >= 40:
                return float(b.close[j])
            if kind == "ma50" and j > i + 5 and b.close[j] < s50[j]:
                return float(b.close[j])
        return float(b.close[min(n - 1, i + limit)])

    lim = {"t20": HOLD, "h8": HOLD, "ma50": 250, "hold60": HOLD}
    return {k: run(k, m) * (1 - COST) / (e * (1 + COST)) - 1 for k, m in lim.items()}


def peak_gain(b: Bars, i: int, sessions: int = 126) -> float:
    """Highest gain from the next open, within about six months, before a 7% loss would have sold it."""
    e, top = float(b.open[i + 1]), 0.0
    for j in range(i + 1, min(len(b), i + 1 + sessions)):
        if b.low[j] <= e * (1 - STOP):
            break
        top = max(top, float(b.high[j]) / e - 1)
    return top


def enrich(trades: list[T], bars: dict[str, Bars], nasdaq: Bars) -> None:
    """Add ``exits`` and ``ladder`` to every trade, in place."""
    up = dict(zip(nasdaq.dates, ladder(nasdaq), strict=True))
    pos: dict[str, dict[date, int]] = {}
    for t in trades:
        s, d = t["symbol"], date.fromisoformat(str(t["entry_date"]))
        pos.setdefault(s, {x: k for k, x in enumerate(bars[s].dates)})
        t["exits"] = {k: round(v, 5) for k, v in exit_returns(bars[s], pos[s][d]).items()}
        t["ladder"] = bool(up.get(d, False))
        t["peak"] = round(peak_gain(bars[s], pos[s][d]), 4)


def _pct(ts: list[T], k: str = "h8") -> float | None:
    return round(100 * float(np.mean([t["exits"][k] for t in ts])), 2) if ts else None


def halves(ts: list[T], k: str = "h8") -> T:
    a = [t for t in ts if str(t["entry_date"]) < SPLIT]
    b = [t for t in ts if str(t["entry_date"]) >= SPLIT]
    return {"n1": len(a), "avg1": _pct(a, k), "n2": len(b), "avg2": _pct(b, k), "n": len(ts), "avg": _pct(ts, k)}


def verdict(r: T, need: int = 30) -> str:
    if min(r["n1"], r["n2"]) < need:
        return "too few"
    return {2: "held up", 1: "one period only", 0: "lost in both"}[(r["avg1"] > 0) + (r["avg2"] > 0)]


def search(trades: list[T]) -> tuple[list[T], T]:
    """Every combination of up to three conditions, ranked by its WEAKER period."""
    cond: dict[str, np.ndarray] = {n: np.array([bool(f(t)) for t in trades]) for n, f in FACTORS.values()}
    for b in sorted({t["base"] for t in trades}):
        cond["Base: " + b.replace("-", " ")] = np.array([t["base"] == b for t in trades])
    for s in sorted({t.get("sector") or "Other" for t in trades} - {"Other"}):
        cond["Sector: " + s] = np.array([t.get("sector") == s for t in trades])
    r = 100 * np.array([t["exits"]["h8"] for t in trades])
    early = np.array([str(t["entry_date"]) < SPLIT for t in trades])
    rows, masks = [], []
    for k in (1, 2, 3):
        for c in itertools.combinations(cond, k):
            m = np.logical_and.reduce([cond[x] for x in c])
            n1, n2 = int((m & early).sum()), int((m & ~early).sum())
            if min(n1, n2) >= MIN_HALF:
                rows.append({"combo": " + ".join(c), "n1": n1, "avg1": float(r[m & early].mean()),
                             "n2": n2, "avg2": float(r[m & ~early].mean())})
                masks.append(m)
    if not rows:
        return [], {"combos": 0}
    a = np.array(masks, dtype=float)
    top = np.argsort([-x["avg1"] for x in rows])[:50]
    double = lambda x, y: int(((x > GOOD) & (y > GOOD)).sum())  # noqa: E731
    seen = double(np.array([x["avg1"] for x in rows]), np.array([x["avg2"] for x in rows]))
    rng, null = np.random.default_rng(1), []
    for _ in range(SHUFFLES):
        z = r.copy()
        for h in (early, ~early):
            ix = np.where(h)[0]
            z[ix] = z[rng.permutation(ix)]
        null.append(double((a @ (z * early)) / (a @ early), (a @ (z * ~early)) / (a @ ~early)))
    meta = {"combos": len(rows), "top": len(top), "top_avg1": round(float(np.mean([rows[i]["avg1"] for i in top])), 2),
            "top_avg2": round(float(np.mean([rows[i]["avg2"] for i in top])), 2), "double": seen,
            "double_luck": round(float(np.mean(null)), 1), "good": GOOD, "split": SPLIT[:4], "min_half": MIN_HALF}
    rows.sort(key=lambda x: -min(x["avg1"], x["avg2"]))
    best = [{"rank": i, **{k: round(v, 2) if isinstance(v, float) else v for k, v in x.items()},
             "n": x["n1"] + x["n2"]} for i, x in enumerate(rows[:12], 1)]
    return best, meta


def interval(ts: list[T]) -> T:
    """95% interval of the average, resampling whole weeks (breakouts bunch together)."""
    from canslim.strategy_stats import _boot, _by_week  # noqa: PLC0415

    if not ts:
        return {"ci_lo": None, "ci_hi": None}
    flat = [{"entry_date": t["entry_date"], "x": t["exits"]["h8"]} for t in ts]
    b = _boot(_by_week(flat, [], "x"), np.random.default_rng(7))
    return {"ci_lo": round(100 * float(np.percentile(b, 2.5)), 2), "ci_hi": round(100 * float(np.percentile(b, 97.5)), 2)}


def best_when(rows: list[T], total: int) -> T:
    """The condition whose WEAKER period was strongest, ignoring ones nearly every trade meets."""
    ok = [r for r in rows if min(r["n1"], r["n2"]) >= 30 and r["n"] <= 0.9 * total]
    if not ok:
        return {"best_when": None}
    b = max(ok, key=lambda r: min(r["avg1"], r["avg2"]))
    return {"best_when": b["when"], "best_avg1": b["avg1"], "best_avg2": b["avg2"], "best_n": b["n"]}


def outcomes(ts: list[T]) -> T:
    r = [t["exits"]["h8"] for t in ts]
    n = max(1, len(ts))
    return {"win": round(100 * sum(x > 0 for x in r) / n, 1),
            "stopped": round(100 * sum(t["outcome"] == "stop" for t in ts) / n, 1),
            "hit": round(100 * sum(t["outcome"] == "target" for t in ts) / n, 1)}


def guide(trades: list[T]) -> dict[str, list[T]]:
    """One row per chart pattern and breakout type, and each pattern under every condition."""
    good = lambda t: bool(t["market_ok"]) and t["rs"] >= 80  # noqa: E731
    kinds: dict[str, tuple[str, Callable[[T], bool]]] = {b: ("pattern", lambda t, b=b: t["base"] == b)
                                                         for b in sorted({t["base"] for t in trades})}
    kinds |= {"Heavy volume (2.5x or more)": ("breakout", lambda t: t["vol_ratio"] >= 2.5),
              "Normal volume (1.4x to 2.5x)": ("breakout", lambda t: t["vol_ratio"] < 2.5),
              "RS line at a new high": ("breakout", lambda t: t["feats"]["rs_new_high"] == 1),
              "RS line not at a new high": ("breakout", lambda t: t["feats"]["rs_new_high"] != 1)}
    rows, when = [], []
    for k, (group, f) in kinds.items():
        ts = [t for t in trades if f(t)]
        rules = [t for t in ts if good(t)]
        h, g = halves(ts), halves(rules)
        mine = []
        if group == "pattern":
            for fid, (name, cond) in FACTORS.items():
                yes = halves([t for t in ts if cond(t)])
                mine.append({"id": f"{k}|{fid}", "pattern": k, "when": name, **yes, "verdict": verdict(yes),
                             "without": halves([t for t in ts if not cond(t)])["avg"]})
        when += mine
        rows.append({"id": k, "name": k.replace("-", " ") if group == "pattern" else k, "group": group, **h, **outcomes(ts),
                     **interval(ts), "verdict": verdict(h), **best_when(mine, len(ts)),
                     **{"rules_" + a: b for a, b in g.items()}, "rules_verdict": verdict(g)})
    cond_rows = []
    for fid, (name, cond) in FACTORS.items():
        yes, no = halves([t for t in trades if cond(t)]), halves([t for t in trades if not cond(t)])
        cond_rows.append({"id": fid, "when": name, **yes, "verdict": verdict(yes), "without": no["avg"],
                          "gap1": round((yes["avg1"] or 0) - (no["avg1"] or 0), 2), "gap2": round((yes["avg2"] or 0) - (no["avg2"] or 0), 2)})
    return {"guide_patterns": rows, "guide_when": when, "guide_conditions": cond_rows}


def winners(trades: list[T]) -> dict[str, list[T]]:
    """How rare the big winners are, by year, and this year's largest."""
    years = []
    for y in sorted({str(t["entry_date"])[:4] for t in trades}):
        v = [t for t in trades if str(t["entry_date"])[:4] == y]
        years.append({"year": y, "n": len(v), "avg": _pct(v), "big50": sum(t["peak"] >= 0.5 for t in v),
                      "share50": round(100 * sum(t["peak"] >= 0.5 for t in v) / len(v), 1)})
    last = years[-1]["year"] if years else ""
    top = sorted((t for t in trades if str(t["entry_date"])[:4] == last), key=lambda t: -t["peak"])[:10]
    return {"guide_years": years, "guide_winners": [
        {"id": f"{t['symbol']}|{t['entry_date']}", "symbol": t["symbol"], "date": str(t["entry_date"]), "pattern": t["base"].replace("-", " "),
         "sector": t.get("sector"), "rs": t["rs"], "peak": round(100 * t["peak"], 1), "rule": round(100 * t["exits"]["h8"], 1),
         "uptrend": bool(t["market_ok"])} for t in top]}


def build(trades: list[T]) -> dict[str, list[T]]:
    lead = [t for t in trades if t["market_ok"] and t["rs"] >= 80]
    best, meta = search(trades)
    meta["base_avg1"], meta["base_avg2"] = halves(trades)["avg1"], halves(trades)["avg2"]
    return {**guide(trades), **winners(trades), "finder_best": best, "finder_meta": [meta],
            "finder_exits": [{"id": k, "exit": n, **halves(lead, k)} for k, n in EXITS.items()]}


def match(ranking: list[T], trades: list[T], sector: Callable[[str], str]) -> list[T]:
    """For each setup today: how past breakouts of the same kind did, in both periods.

    Most specific group first; it widens until each period has 30 trades."""
    out = []
    for r in ranking:
        s = sector(r["symbol"])
        kind = str(r.get("base") or "").split(" ")[0]
        strong = [t for t in trades if (t["rs"] >= 80) == (int(r.get("rs") or 0) >= 80)]
        rs = "RS 80+" if int(r.get("rs") or 0) >= 80 else "RS under 80"
        tries = [(f"{s}, {kind.replace('-', ' ')}, {rs}", [t for t in strong if t.get("sector") == s and t["base"] == kind]),
                 (f"{s}, {rs}", [t for t in strong if t.get("sector") == s and s != "Other"]),
                 (f"{kind.replace('-', ' ')}, {rs}", [t for t in strong if t["base"] == kind]), (rs, strong)]
        like, h = tries[0][0], halves(tries[0][1])
        for name, ts in tries:
            like, h = name, halves(ts)
            if min(h["n1"], h["n2"]) >= 30:
                break
        out.append({"symbol": r["symbol"], "like": like, **h, "verdict": verdict(h)})
    return out


def tables(out_dir: Path, ranking: list[T]) -> dict[str, list[T]]:
    from canslim.context import sector_of  # noqa: PLC0415
    from canslim.meta_store import load_sic  # noqa: PLC0415

    f, tf = out_dir / "finder.json", out_dir / "backtest_trades.json"
    out: dict[str, list[T]] = {"finder_best": [], "finder_meta": [], "finder_exits": [], "finder_match": [],
                               "guide_patterns": [], "guide_when": [], "guide_conditions": [],
                               "guide_years": [], "guide_winners": []}
    if f.exists():
        out.update(json.loads(f.read_text()))
    if tf.exists():
        ts = json.loads(tf.read_text())
        if ts and "exits" in ts[0]:
            sic = load_sic()
            out["finder_match"] = match(ranking, ts, lambda s: sector_of((sic.get(s) or [None] * 3)[2]))
    return out
