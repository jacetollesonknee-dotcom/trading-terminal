"""Walk-forward backtest of the breakout rules (technical + market rules).

For every liquid stock and every session in the test window:

* signal = close clears a base pivot (base detected on data up to the PRIOR day),
  close within the 5% buy zone, volume >= 1.4x the 50-day average;
* context recorded point-in-time: market regime (index state machine run on
  data up to that day), RS percentile across the whole rankable market on that
  day, base type, breakout-volume ratio;
* trade = buy the close; exit at -7% stop (checked first, conservative) or
  +20% target, else at the close after 60 sessions.

Which stocks are tested is decided point-in-time too: price >= $10 and 50-day dollar
volume >= $10M on the day BEFORE the breakout, and an RS pool of stocks at $2+ that day.
(Until 2026-12-21 the filter used today's price and volume, which favours past winners.)

Known biases (stated in the output): survivorship (delisted companies are missing).
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.features import setup_features
from canslim.indicators import sma, vol_sma
from canslim.market import LONG_OK, analyze_index, combine
from canslim.portfolio import COST
from canslim.technicals import BREAKOUT_VOL, BUY_ZONE, find_base
from canslim.universe import MIN_DOLLAR_VOL, MIN_PRICE, MIN_RS_PRICE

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
    days: int = 0
    mfe: float = 0.0               # best gain reached while open
    ret_oneil: float = 0.0         # O'Neil exit variant (8-week hold rule)
    outcome_oneil: str = ""
    feats: dict[str, float] | None = None
    bench_ret: float = 0.0         # S&P 500 over the same entry-to-exit window
    above50: bool = False          # close above the 50-day average on the breakout day
    above200: bool = False         # close above the 200-day average on the breakout day
    pivot: float = 0.0
    ret_next: float = 0.0          # bought at the NEXT open, gap fills, 0.1% cost per side
    ret_fill: float = 0.0          # as ``ret``, but a stop that gaps below -7% fills at the open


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
            if d in pos and c >= MIN_RS_PRICE:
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


def simulate(b: Bars, i: int) -> tuple[int, float, str, float]:
    """-7% stop / +20% target / 60 sessions. Returns (exit idx, return, how, max gain)."""
    entry = b.close[i]
    mfe = 0.0
    for j in range(i + 1, min(len(b), i + 1 + HOLD)):
        if b.low[j] <= entry * (1 - STOP):
            return j, -STOP, "stop", mfe
        mfe = max(mfe, b.high[j] / entry - 1)
        if b.high[j] >= entry * (1 + TARGET):
            return j, TARGET, "target", mfe
    j = min(len(b) - 1, i + HOLD)
    return j, float(b.close[j] / entry - 1), "time", mfe


def simulate_oneil(b: Bars, i: int) -> tuple[float, str]:
    """O'Neil's sell rules: -7% stop; take +20-25% profits, EXCEPT a stock that gains
    20% within 3 weeks of the breakout is held for 8 weeks (then a stop at breakeven).
    Otherwise exit after 60 sessions. A stop that gaps down fills at that day's open."""
    entry = b.close[i]
    fast = None
    end = min(len(b) - 1, i + HOLD)
    for j in range(i + 1, end + 1):
        if fast is None:
            if b.low[j] <= entry * (1 - STOP):
                return float(min(-STOP, b.open[j] / entry - 1)), "stop"  # a gap down fills at the open
            if b.high[j] >= entry * (1 + TARGET):
                if j - i <= 15:
                    fast = j  # 8-week hold rule kicks in
                else:
                    return TARGET, "target"
        else:
            if b.low[j] <= entry:
                return float(min(0.0, b.open[j] / entry - 1)), "breakeven stop (8-wk hold)"
            if j - i >= 40:
                return float(b.close[j] / entry - 1), "8-week hold"
    return float(b.close[end] / entry - 1), "time" if fast is None else "8-week hold"


def run_backtest(bars: dict[str, Bars], liquid: list[str], idx_bars: list[Bars], window: int = 250,
                 sink: dict[str, Any] | None = None) -> dict[str, Any]:
    dates = idx_bars[0].dates
    bench = idx_bars[-1]
    start = max(230, len(dates) - window)
    regime = regime_by_date(idx_bars, start)
    rsd = rs_by_date(bars, dates)
    if sink is not None:
        sink["rs"] = rsd  # for the signal count in canslim.conviction
    test_dates = set(dates[start - 1 :])
    trades: list[Trade] = []
    bench_pos = {d: k for k, d in enumerate(bench.dates)}
    for s in liquid:
        b = bars[s]
        v50 = vol_sma(b.volume, 50)
        dv50 = vol_sma(b.close * b.volume, 50)
        last_exit = -1
        for i in range(260, len(b) - 1):
            d = b.dates[i]
            if d not in test_dates or i <= last_exit:
                continue
            if not (b.close[i - 1] >= MIN_PRICE and dv50[i - 1] >= MIN_DOLLAR_VOL):
                continue  # liquid on the day before, not merely today
            if not (b.close[i] > b.close[i - 1] and np.isfinite(v50[i - 1]) and b.volume[i] >= BREAKOUT_VOL * v50[i - 1]):
                continue
            base = find_base(b, i - 1)
            if base is None or not (b.close[i - 1] < base.pivot <= b.close[i] <= base.pivot * (1 + BUY_ZONE)):
                continue
            j, r, how, mfe = simulate(b, i)
            r2, how2 = simulate_oneil(b, i)
            last_exit = j
            vr = float(b.volume[i] / v50[i - 1])
            rs_i = rsd.get(d, {}).get(s, 0)
            mk = regime.get(d, False)
            feats = setup_features(b, bench, i, base, rs_i, vr, mk)
            s50, s200 = sma(b.close[: i + 1], 50)[-1], sma(b.close[: i + 1], 200)[-1]
            trades.append(Trade(s, d, float(b.close[i]), b.dates[j], r, how, base.kind, vr, rs_i, mk,
                                j - i, mfe, r2, how2, feats, _bench_ret(bench_pos, bench, d, b.dates[j]),
                                bool(np.isfinite(s50) and b.close[i] > s50),
                                bool(np.isfinite(s200) and b.close[i] > s200),
                                float(base.pivot), _next_open(b, i),
                                _gap_fill(b, i, j, r, how)))
    return {"params": {"stop": STOP, "target": TARGET, "hold_days": HOLD, "window_days": window,
                       "from": str(dates[start - 1]), "to": str(dates[-1]), "stocks": len(liquid),
                       "universe": "point-in-time"},
            "summary": summarize(trades),
            "summary_2022_on": summarize([t for t in trades if t.entry_date >= date(2022, 1, 1)]),
            "trades": [asdict(t) for t in trades],
            "caveats": ["survivorship: companies since delisted are missing",
                        "per-trade returns before costs; the portfolio test includes them",
                        "recent signals may still be open (exit = latest close)"]}


def _gap_fill(b: Bars, i: int, j: int, r: float, how: str) -> float:
    """Realistic stop fill: if the stock opens below the stop, the sale happens at the open."""
    if how != "stop":
        return r
    return float(min(-STOP, b.open[j] / b.close[i] - 1))


def _next_open(b: Bars, i: int) -> float:
    """The same exits when the stock is bought at the next session's open, after costs."""
    e = float(b.open[i + 1])
    out = None
    for j in range(i + 1, min(len(b), i + 1 + HOLD)):
        if b.low[j] <= e * (1 - STOP):
            out = min(float(b.open[j]), e * (1 - STOP)) if j > i + 1 else e * (1 - STOP)
            break
        if b.high[j] >= e * (1 + TARGET):
            out = e * (1 + TARGET)
            break
    if out is None:
        out = float(b.close[min(len(b) - 1, i + HOLD)])
    return out * (1 - COST) / (e * (1 + COST)) - 1


def _bench_ret(pos: dict[date, int], bench: Bars, d0: date, d1: date) -> float:
    """Benchmark close-to-close return between two sessions (0 if either date is missing)."""
    a, z = pos.get(d0), pos.get(d1)
    if a is None or z is None:
        return 0.0
    return float(bench.close[z] / bench.close[a] - 1)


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
        "avg_days": round(statistics.mean(t.days for t in ts), 1),
        "oneil_avg_ret": round(100 * statistics.mean(t.ret_oneil for t in ts), 2),
        "oneil_profit_factor": _pf([t.ret_oneil for t in ts]),
    }


def _pf(rets: list[float]) -> float | None:
    w = sum(r for r in rets if r > 0)
    lo = -sum(r for r in rets if r <= 0)
    return round(w / lo, 2) if lo > 0 else None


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
