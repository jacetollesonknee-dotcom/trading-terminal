"""Setup features measured identically in the backtest and in the live scan.

Everything is point-in-time: computed from bars up to and including day ``i``
(the breakout day in the backtest, the latest session live).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from canslim.bars import Bars
from canslim.indicators import ema, rsi, sma, up_down_volume_ratio
from canslim.technicals import Base, rs_line
from canslim.weekly import base_stage, tight_closes, to_weekly

BASE_KINDS = ("flat-base", "cup-with-handle", "cup-no-handle", "double-bottom", "high-tight-flag")


def setup_features(b: Bars, bench: Bars, i: int, base: Base, rs: int, vol_ratio: float, market_ok: bool) -> dict[str, Any]:
    c = b.close[: i + 1]
    sub = b.upto(i + 1)
    e21, s50, s200 = ema(c, 21), sma(c, 50), sma(c, 200)
    n = len(c)
    have200 = n >= 220 and np.isfinite(s200[-1])
    align = bool(have200 and c[-1] > e21[-1] > s50[-1] > s200[-1] and e21[-1] > e21[-6]
                 and s50[-1] > s50[-11] and s200[-1] > s200[-21])
    rl = rs_line(sub, bench)
    w = min(252, n)
    rs_hi = bool(np.isfinite(rl[-1]) and rl[-1] >= 0.99 * np.nanmax(rl[-w:]))
    hi52 = float(np.max(b.high[max(0, i + 1 - 252): i + 1]))
    wk = to_weekly(sub)
    stage, _ = base_stage(wk)
    r = rsi(c, 14)
    ud = up_down_volume_ratio(c, b.volume[: i + 1])
    return {
        "rs": float(rs),
        "log_vol": math.log(max(1.0, min(vol_ratio, 8.0))),
        "depth": float(base.depth_pct),
        "log_weeks": math.log(max(1.0, base.weeks)),
        "stage": float(min(stage, 5)),
        "ma_align": float(align),
        "ext50": float(min(60.0, (c[-1] / s50[-1] - 1) * 100)) if np.isfinite(s50[-1]) else 0.0,
        "ud": float(min(3.0, ud)) if np.isfinite(ud) else 3.0,
        "rs_new_high": float(rs_hi),
        "off_high": float((1 - c[-1] / hi52) * 100),
        "market_ok": float(market_ok),
        "prior_up": float(min(300.0, base.prior_uptrend_pct)),
        "tight": float(tight_closes(wk)),
        "rsi": float(r[-1]) if np.isfinite(r[-1]) else 50.0,
        **{f"base_{k}": float(base.kind == k) for k in BASE_KINDS},
    }


FEATURES = [
    "rs", "log_vol", "depth", "log_weeks", "stage", "ma_align", "ext50", "ud", "rs_new_high",
    "off_high", "market_ok", "prior_up", "tight", "rsi", *[f"base_{k}" for k in BASE_KINDS],
]
