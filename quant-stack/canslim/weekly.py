"""Weekly-chart analysis (how O'Neil and IBD actually read bases).

* ``to_weekly``: daily -> weekly bars (week ends on the last session of the ISO week).
* ``base_stage``: which base this is in the current advance. Stage 1–2 bases work
  best; stage 3 is late; stage 4+ bases usually fail (*How to Make Money in Stocks*).
  The count resets when a base undercuts the prior base's low or corrects >= 40%.
* ``tight_closes``: 3+ weekly closes within ~1.5% of each other (constructive).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from canslim.bars import Bars
from canslim.indicators import Arr, sma, vol_mean
from canslim.technicals import Base, find_base


def _week_volume(v: Arr) -> float:
    """The week's total; a day of unknown volume counts as an average day of that week."""
    return float(np.sum(v)) if np.isfinite(v).all() else vol_mean(v) * len(v)


def to_weekly(b: Bars) -> Bars:
    keys = [d.isocalendar()[:2] for d in b.dates]
    rows = []
    i = 0
    n = len(keys)
    while i < n:
        j = i
        while j + 1 < n and keys[j + 1] == keys[i]:
            j += 1
        rows.append((b.dates[j], float(b.open[i]), float(np.max(b.high[i : j + 1])),
                     float(np.min(b.low[i : j + 1])), float(b.close[j]), _week_volume(b.volume[i : j + 1])))
        i = j + 1
    return Bars.from_rows(b.symbol, rows)


def base_stage(w: Bars, lookback: int = 104) -> tuple[int, bool]:
    """(stage, in_base). Stage counts bases since the start of the current advance."""
    h, lo, c = w.high, w.low, w.close
    n = len(c)
    if n < 20:
        return 0, False
    s0 = max(0, n - lookback)
    start = int(np.argmin(lo[s0:])) + s0
    count = 0
    peak, peak_i = float(h[start]), start
    in_base = False
    base_low = float("inf")
    prev_low: float | None = None
    for j in range(start + 1, n):
        if not in_base:
            if h[j] > peak:
                peak, peak_i = float(h[j]), j
            elif lo[j] <= peak * 0.90:
                in_base, base_low = True, float(lo[j])
        else:
            base_low = min(base_low, float(lo[j]))
            if base_low <= peak * 0.60 or (prev_low is not None and base_low < prev_low):
                count, prev_low = 0, None  # deep correction / undercut -> reset
            if c[j] > peak:
                if j - peak_i >= 5:
                    count += 1
                    prev_low = base_low
                in_base, peak, peak_i, base_low = False, float(h[j]), j, float("inf")
    return (count + 1 if in_base else max(count, 1)), in_base


def tight_closes(w: Bars, n: int = 3, tol: float = 0.015) -> bool:
    if len(w) < n:
        return False
    last = w.close[-n:]
    return bool(np.max(last) / np.min(last) - 1 <= tol)


@dataclass
class WeeklyRead:
    base: Base | None
    stage: int
    in_base: bool
    tight: bool
    above_10wk: bool
    ten_week: float


def analyze_weekly(b: Bars) -> WeeklyRead:
    w = to_weekly(b)
    ten = sma(w.close, 10)
    stage, in_base = base_stage(w)
    return WeeklyRead(
        base=find_base(w, bpw=1) if len(w) >= 15 else None,
        stage=stage, in_base=in_base, tight=tight_closes(w),
        above_10wk=bool(np.isfinite(ten[-1]) and w.close[-1] > ten[-1]),
        ten_week=float(ten[-1]) if np.isfinite(ten[-1]) else float("nan"),
    )
