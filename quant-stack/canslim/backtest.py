"""Walk-forward backtest of the breakout rules (technical + market rules).

For every liquid stock and every session in the test window:

* signal = close clears a base pivot (base detected on data up to the PRIOR day),
  close within the 5% buy zone, volume >= 1.4x the 50-day average;
* context recorded point-in-time: market regime (index state machine run on
  data up to that day), RS percentile across the whole rankable market on that
  day, base type, breakout-volume ratio;
* trade = buy the close; exit at -7% stop (checked first, conservative) or
  +20% target, else at the close after 60 sessions.

Known biases (stated in the output): survivorship (today's listed, liquid
names), no point-in-time fundamentals (C/A/I not tested), no slippage/fees.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.indicators import sma
from canslim.market import LONG_OK, analyze_index, combine
from canslim.technicals import BREAKOUT_VOL, BUY_ZONE, find_base

STOP, TARGET, HOLD = 0.07, 0.20, 60


@dataclass
class Trade:
    symbol: str
    entry_date: date
    entry: float
    exit_date: date
    ret: float
    outcome: str        # target / stop / time
    base: str
    vol_ratio: float
    rs: int
    market_ok: bool


def regime_by_date(idx_bars: list[Bars], start: int) -> dict[date, bool]:
    out: dict[date, bool] = {}
    n = len(idx_bars[0])
    for k in range(start, n + 1):
        sts = [analyze_index(b.upto(k), b.symbol) for b in idx_bars]
        out[idx_bars[0].dates[k - 1]] = combine(sts) in LONG_OK
    return out


def rs_by_date(bars: dict[str, Bars], dates: list[date]) -> dict[date, dict[str, int]]:
    """Point-in-time RS percentile (IBD-style weighted 12-mo return) per date."""
    pos = {d: i for i, d in enumerate(dates)}
    syms = list(bars)
    m = np.full((len(syms), len(dates)), np.nan)
    for r, s in enumerate(syms):
        b = bars[s]
        for d, c in zip(b.dates, b.close, strict=True):
            if d in pos:
                m[r, pos[d]] = c

    def ret(lag: int) -> np.ndarray:
        out = np.full_like(m, np.nan)
        out[:, lag:] = m[:, lag:] / m[:, :-lag] - 1
        return out

    raw = 0.4 * ret(63) + 0.2 * ret(126) + 0.2 * ret(189) + 0.2 * ret(252)
    res: dict[date, dict[str, int]] = {}
    for j, d in enumerate(dates):
        col = raw[:, j]
        ok = np.isfinite(col)
        if ok.sum() < 50:
            continue
        order = np.argsort(np.argsort(col[ok]))
        pct = 1 + 98 * order / max(1, ok.sum() - 1)
        res[d] = {syms[i]: round(p) for i, p in zip(np.where(ok)[0], pct, strict=True)}
    return res


def simulate(b: Bars, i: int) -> tuple[int, float, str]:
    entry = b.close[i]
    for j in range(i + 1, min(len(b), i + 1 + HOLD)):
        if b.low[j] <= entry * (1 - STOP):
            return j, -STOP, "stop"
        if b.high[j] >= entry * (1 + TARGET):
            return j, TARGET, "target"
    j = min(len(b) - 1, i + HOLD)
    return j, float(b.close[j] / entry - 1), "time"


def run_backtest(bars: dict[str, Bars], liquid: list[str], idx_bars: list[Bars], window: int = 250) -> dict[str, Any]:
    dates = idx_bars[0].dates
    start = max(230, len(dates) - window)
    regime = regime_by_date(idx_bars, start)
    rsd = rs_by_date(bars, dates)
    test_dates = set(dates[start - 1 :])
    trades: list[Trade] = []
    for s in liquid:
        b = bars[s]
        v50 = sma(b.volume, 50)
        last_exit = -1
        for i in range(260, len(b) - 1):
            d = b.dates[i]
            if d not in test_dates or i <= last_exit:
                continue
            if not (b.close[i] > b.close[i - 1] and np.isfinite(v50[i - 1]) and b.volume[i] >= BREAKOUT_VOL * v50[i - 1]):
                continue
            base = find_base(b, i - 1)
            if base is None or not (b.close[i - 1] < base.pivot <= b.close[i] <= base.pivot * (1 + BUY_ZONE)):
                continue
            j, r, how = simulate(b, i)
            last_exit = j
            trades.append(Trade(s, d, float(b.close[i]), b.dates[j], r, how, base.kind,
                                float(b.volume[i] / v50[i - 1]), rsd.get(d, {}).get(s, 0), regime.get(d, False)))
    return {"params": {"stop": STOP, "target": TARGET, "hold_days": HOLD, "window_days": window,
                       "from": str(dates[start - 1]), "to": str(dates[-1]), "stocks": len(liquid)},
            "summary": summarize(trades), "trades": [asdict(t) for t in trades[-300:]],
            "caveats": ["survivorship bias (today's listed, liquid stocks)",
                        "no point-in-time fundamentals: C, A, I not tested",
                        "no slippage/commissions; stop assumed filled at -7%",
                        "recent signals may still be open (exit = latest close)"]}


def _stats(ts: list[Trade]) -> dict[str, Any]:
    if not ts:
        return {"n": 0}
    rets = [t.ret for t in ts]
    wins = [r for r in rets if r > 0]
    losses = [-r for r in rets if r <= 0]
    return {
        "n": len(ts), "win_rate": round(100 * len(wins) / len(ts), 1),
        "avg_ret": round(100 * statistics.mean(rets), 2),
        "hit_target": round(100 * sum(t.outcome == "target" for t in ts) / len(ts), 1),
        "stopped": round(100 * sum(t.outcome == "stop" for t in ts) / len(ts), 1),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses and sum(losses) > 0 else None,
    }


def summarize(ts: list[Trade]) -> dict[str, Any]:
    by: dict[str, dict[str, list[Trade]]] = defaultdict(lambda: defaultdict(list))
    for t in ts:
        by["market"]["uptrend" if t.market_ok else "not uptrend"].append(t)
        by["rs"]["RS>=90" if t.rs >= 90 else "RS 80-89" if t.rs >= 80 else "RS<80"].append(t)
        by["base"][t.base].append(t)
        by["volume"][">=2.5x" if t.vol_ratio >= 2.5 else "1.4-2.5x"].append(t)
    full_rules = [t for t in ts if t.market_ok and t.rs >= 80]
    out: dict[str, Any] = {"all": _stats(ts), "rules (uptrend & RS>=80)": _stats(full_rules)}
    for k, groups in by.items():
        out[k] = {g: _stats(v) for g, v in sorted(groups.items())}
    return out
