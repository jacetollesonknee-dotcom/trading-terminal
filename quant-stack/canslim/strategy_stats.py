"""What each CAN SLIM rule was worth, measured on the walk-forward backtest trades.

Input: ``backtest_trades.json`` (every volume breakout from a proper base in the
test window, with point-in-time context). Output: one row per rule with the
trades that passed it, the trades that failed it, and the difference.

Statistics
----------
* return per trade = the fixed exit plan (-7% stop, +20% target, 60 sessions), with a
  stop that gaps below -7% filled at that day's open (``ret_fill``), not at -7%;
* excess return = that return minus the S&P 500 over the same entry-to-exit window;
* 95% interval and p-value = cluster bootstrap by entry week. Breakouts bunch in
  time and share the market's move, so trades in one week are resampled together;
  treating them as independent would overstate the precision;
* nothing here is fitted: every threshold is the live engine's.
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

T = dict[str, Any]
N_BOOT, SEED = 4000, 7
MIN_N = 30                    # below this a slice is reported but flagged as too thin
UD_MIN, RS_MIN = 1.2, 80      # live gates: scoring.score_long
RET = "ret_fill"              # the return every statistic uses


def _week(t: T) -> str:
    y, w, _ = date.fromisoformat(str(t["entry_date"])).isocalendar()
    return f"{y}-{w:02d}"


def _boot(groups: list[tuple[np.ndarray, np.ndarray]], rng: np.random.Generator) -> np.ndarray:
    """Bootstrap of mean(a) - mean(b) resampling whole weeks. ``groups`` = per-week (a, b) values;
    with every ``b`` empty this is the bootstrap of mean(a)."""
    sa = np.array([g[0].sum() for g in groups])
    na = np.array([len(g[0]) for g in groups], dtype=float)
    sb = np.array([g[1].sum() for g in groups])
    nb = np.array([len(g[1]) for g in groups], dtype=float)
    idx = rng.integers(0, len(groups), size=(N_BOOT, len(groups)))
    ta, ca, tb, cb = sa[idx].sum(1), na[idx].sum(1), sb[idx].sum(1), nb[idx].sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        ma = np.where(ca > 0, ta / ca, np.nan)
        mb = np.where(cb > 0, tb / cb, 0.0) if nb.sum() > 0 else 0.0
    out = ma - mb
    return out[np.isfinite(out)]


def _by_week(on: list[T], off: list[T], key: str) -> list[tuple[np.ndarray, np.ndarray]]:
    a: dict[str, list[float]] = defaultdict(list)
    b: dict[str, list[float]] = defaultdict(list)
    for t in on:
        a[_week(t)].append(float(t[key]))
    for t in off:
        b[_week(t)].append(float(t[key]))
    return [(np.array(a.get(w, [])), np.array(b.get(w, []))) for w in sorted(set(a) | set(b))]


def describe(ts: list[T], rng: np.random.Generator) -> dict[str, Any]:
    """Return statistics for one set of trades (percent units)."""
    n = len(ts)
    if n == 0:
        return {"n": 0}
    r = [float(t[RET]) for t in ts]
    wins = sum(x for x in r if x > 0)
    losses = -sum(x for x in r if x <= 0)
    bs = _boot(_by_week(ts, [], RET), rng)
    ex = [float(t[RET]) - float(t.get("bench_ret") or 0.0) for t in ts]
    return {
        "n": n,
        "win_rate": round(100 * sum(x > 0 for x in r) / n, 1),
        "avg_ret": round(100 * statistics.fmean(r), 2),
        "ci_lo": round(100 * float(np.percentile(bs, 2.5)), 2),
        "ci_hi": round(100 * float(np.percentile(bs, 97.5)), 2),
        "median_ret": round(100 * statistics.median(r), 2),
        "hit_target": round(100 * sum(t["outcome"] == "target" for t in ts) / n, 1),
        "stopped": round(100 * sum(t["outcome"] == "stop" for t in ts) / n, 1),
        "profit_factor": round(wins / losses, 2) if losses > 0 else None,
        "avg_days": round(statistics.fmean(float(t["days"]) for t in ts), 1),
        "excess_ret": round(100 * statistics.fmean(ex), 2),
        "oneil_avg_ret": round(100 * statistics.fmean(float(t["ret_oneil"]) for t in ts), 2),
        "thin": n < MIN_N,
    }


def compare(on: list[T], off: list[T], rng: np.random.Generator) -> dict[str, Any]:
    """Difference in average return, rule passed minus rule failed, with interval and p-value."""
    if not on or not off:
        return {"edge": None, "edge_lo": None, "edge_hi": None, "p_value": None}
    d = statistics.fmean(float(t[RET]) for t in on) - statistics.fmean(float(t[RET]) for t in off)
    bs = _boot(_by_week(on, off, RET), rng)
    p = 2 * min(float(np.mean(bs <= 0)), float(np.mean(bs >= 0)))
    return {"edge": round(100 * d, 2), "edge_lo": round(100 * float(np.percentile(bs, 2.5)), 2),
            "edge_hi": round(100 * float(np.percentile(bs, 97.5)), 2), "p_value": round(min(1.0, max(p, 1 / N_BOOT)), 4)}


def _f(t: T, k: str) -> float:
    return float((t.get("feats") or {}).get(k, float("nan")))


# (id, letter, short label, rule as the engine applies it, predicate -> True / False / None for unknown)
RULES: list[tuple[str, str, str, str, Callable[[T], bool | None]]] = [
    ("uptrend", "M", "Confirmed uptrend", "Market in a confirmed uptrend on the breakout day",
     lambda t: bool(t["market_ok"])),
    ("rs80", "L", "RS rating 80+", "Relative Strength rating 80 or higher", lambda t: t["rs"] >= RS_MIN),
    ("above_ma", "Trend", "Above 50- and 200-day", "Price above its 50- and 200-day averages",
     lambda t: bool(t["above50"] and t["above200"])),
    ("ma_stack", "Trend", "Averages stacked, rising", "Price > 21-day > 50-day > 200-day, all three rising",
     lambda t: _f(t, "ma_align") == 1.0),
    ("accum", "S / I", "Institutional buying", "Up/down volume ratio 1.2 or higher over 50 sessions",
     lambda t: _f(t, "ud") >= UD_MIN),
    ("c_eps", "C", "Quarterly EPS +25%", "Latest quarter EPS up 25%+ on sales up 20%+ (as filed before the breakout)",
     lambda t: t.get("c_pass")),
    ("a_eps", "A", "Annual EPS +25% x3", "Annual EPS up 25%+ three years running (as filed before the breakout)",
     lambda t: t.get("a_pass")),
    ("cup_handle", "Base", "Cup with handle", "Cup with handle, against every other base",
     lambda t: t["base"] == "cup-with-handle"),
    ("rs_line", "L", "RS line at new high", "RS line at a new high on the breakout day",
     lambda t: _f(t, "rs_new_high") == 1.0),
    ("vol25", "S", "Volume 2.5x or more", "Breakout volume 2.5x average or more (1.4x is the minimum to count)",
     lambda t: t["vol_ratio"] >= 2.5),
    ("vix_calm", "Macro", "VIX under 20", "VIX closed under 20 the session before the breakout (not an O'Neil rule)",
     lambda t: t.get("vix_calm")),
    ("rates_falling", "Macro", "10-year yield falling",
     "10-year Treasury yield lower than 50 sessions earlier (not an O'Neil rule)", lambda t: t.get("rates_falling")),
    ("spx200", "Macro", "S&P 500 above 200-day", "S&P 500 above its own 200-day average (not an O'Neil rule)",
     lambda t: t.get("spx_above200")),
]

STACKS: list[tuple[str, str, str, Callable[[T], bool | None]]] = [
    ("all", "Every breakout", "Every volume breakout from a base, no other rule", lambda _t: True),
    ("ml", "M + L", "Confirmed uptrend and RS 80+", lambda t: bool(t["market_ok"]) and t["rs"] >= RS_MIN),
    ("ml_trend_i", "M + L + trend + I",
     "Confirmed uptrend, RS 80+, above the 50- and 200-day, institutional buying",
     lambda t: bool(t["market_ok"]) and t["rs"] >= RS_MIN and t["above50"] and t["above200"] and _f(t, "ud") >= UD_MIN),
    ("full", "Full stack with C",
     "Confirmed uptrend, RS 80+, above the 50- and 200-day, institutional buying, quarterly EPS +25%",
     lambda t: (None if t.get("c_pass") is None else bool(
         t["market_ok"] and t["rs"] >= RS_MIN and t["above50"] and t["above200"]
         and _f(t, "ud") >= UD_MIN and t["c_pass"]))),
]

BUCKETS: list[tuple[str, str, Callable[[T], str | None]]] = [
    ("base", "Base pattern", lambda t: str(t["base"])),
    ("rs", "RS rating", lambda t: "RS 90-99" if t["rs"] >= 90 else "RS 80-89" if t["rs"] >= 80 else "RS below 80"),
    ("rsi", "RSI(14) on the breakout day", lambda t: (
        "RSI 70+" if _f(t, "rsi") >= 70 else "RSI 60-70" if _f(t, "rsi") >= 60 else "RSI below 60")),
    ("year", "Year of the breakout", lambda t: str(t["entry_date"])[:4]),
    ("sector", "Sector, every breakout", lambda t: t.get("sector")),
    ("sectorml", "Sector, uptrend + RS 80+",
     lambda t: t.get("sector") if t["market_ok"] and t["rs"] >= RS_MIN else None),
]


def build(trades: list[T]) -> dict[str, list[dict[str, Any]]]:
    rng = np.random.default_rng(SEED)
    rules = []
    for rid, letter, short, label, pred in RULES:
        on = [t for t in trades if pred(t) is True]
        off = [t for t in trades if pred(t) is False]
        a, b = describe(on, rng), describe(off, rng)
        rules.append({
            "id": rid, "letter": letter, "short": short, "rule": label, "unknown": len(trades) - len(on) - len(off),
            **{f"pass_{k}": v for k, v in a.items()}, **{f"fail_{k}": v for k, v in b.items()},
            **compare(on, off, rng),
        })
    stacks = []
    for sid, short, label, pred in STACKS:
        on = [t for t in trades if pred(t) is True]
        rest = [t for t in trades if pred(t) is False]
        stacks.append({"id": sid, "short": short, "strategy": label, **describe(on, rng),
                       **(compare(on, rest, rng) if sid != "all" else
                          {"edge": None, "edge_lo": None, "edge_hi": None, "p_value": None})})
    buckets = []
    for bid, title, fn in BUCKETS:
        groups: dict[str, list[T]] = defaultdict(list)
        for t in trades:
            g = fn(t)
            if g is not None:
                groups[g].append(t)
        for g in sorted(groups):
            buckets.append({"id": f"{bid}:{g}", "group": title, "slice": g, **describe(groups[g], rng)})
    return {"strategy_rules": rules, "strategy_stacks": stacks, "strategy_buckets": buckets}


def write(out_dir: Path) -> dict[str, list[dict[str, Any]]] | None:
    src = out_dir / "backtest_trades.json"
    if not src.exists():
        return None
    trades = json.loads(src.read_text())
    data = build(trades)
    bt = json.loads((out_dir / "backtest.json").read_text()) if (out_dir / "backtest.json").exists() else {}
    p = bt.get("params") or {}
    known_c = sum(t.get("c_pass") is not None for t in trades)
    data["strategy_meta"] = [{
        "trades": len(trades), "stocks": p.get("stocks"), "from": p.get("from"), "to": p.get("to"),
        "symbols_traded": len({t["symbol"] for t in trades}),
        "stop_pct": round(100 * float(p.get("stop", 0.07)), 1), "target_pct": round(100 * float(p.get("target", 0.20)), 1),
        "hold_days": p.get("hold_days", 60), "c_known": known_c,
        "c_known_pct": round(100 * known_c / len(trades), 1) if trades else None,
        "bootstrap_draws": N_BOOT, "min_n": MIN_N,
        "gap_stops": sum(t["outcome"] == "stop" and float(t[RET]) < float(t["ret"]) - 1e-9 for t in trades),
        "stops": sum(t["outcome"] == "stop" for t in trades),
        "open_trades": sum(t["outcome"] == "time" and int(t["days"]) < int(p.get("hold_days", 60)) for t in trades),
        "avg_ret_no_gap": round(100 * statistics.fmean(float(t["ret"]) for t in trades), 2) if trades else None,
        "avg_bench_ret": round(100 * statistics.fmean(float(t.get("bench_ret") or 0.0) for t in trades), 2) if trades else None,
    }]
    (out_dir / "strategy_stats.json").write_text(json.dumps(data, indent=1))
    return data
