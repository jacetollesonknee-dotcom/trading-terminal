"""Signal alignment (conviction layer), position sizing and stops.

Ten factors, each scored strong (True) / weak (False) / unknown-or-pending (None):

    C  A  N  S  L  I  base  breakout-volume  MA-alignment  group

``I`` (institutional sponsorship) has no free, timely source, so the engine
leaves it ``None`` for the agent layer to verify. Breakout volume is ``None``
("pending") for setups that have not broken out yet.

Sizing (strong factors): 9–10 → full (10%, band 8–12%), 7–8 → medium (6%,
band 5–7%), 5–6 → starter (3.5%, band 3–4%), < 5 → skip. Every position is
capped so that (size × stop distance) <= 1.0% of capital. Stops are 7% below
the buy point (8% absolute max).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from canslim.fundamentals import Fundamentals
from canslim.technicals import ShortSetup, StockTech

STOP_PCT = 0.07
STOP_MAX_PCT = 0.08
MAX_RISK_PCT = 1.0
RS_MIN = 80
EARNINGS_BLACKOUT_DAYS = 10


@dataclass
class Sizing:
    tier: str
    size_pct: float
    band: str
    entry: float
    stop: float
    stop_max: float
    risk_pct_of_capital: float
    shares: int


@dataclass
class Scored:
    symbol: str
    side: str                      # "long" | "short"
    factors: dict[str, bool | None]
    score: int
    actionable: bool
    reason: str
    sizing: Sizing | None
    rs_rating: int = 0
    ud_grade: str = "?"
    group_rank: str = ""
    tech: StockTech | None = None
    short: ShortSetup | None = None
    fund: Fundamentals | None = None
    notes: list[str] = field(default_factory=list)


def size_for(score: int, entry: float, portfolio: float, *, stop_pct: float = STOP_PCT, short: bool = False) -> Sizing | None:
    if score >= 9:
        tier, pct, band = "FULL", 10.0, "8-12%"
    elif score >= 7:
        tier, pct, band = "MEDIUM", 6.0, "5-7%"
    elif score >= 5:
        tier, pct, band = "STARTER", 3.5, "3-4%"
    else:
        return None
    pct = min(pct, MAX_RISK_PCT / stop_pct)
    stop = entry * (1 + stop_pct) if short else entry * (1 - stop_pct)
    stop_max = entry * (1 + STOP_MAX_PCT) if short else entry * (1 - STOP_MAX_PCT)
    shares = math.floor(portfolio * pct / 100 / entry) if entry > 0 else 0
    return Sizing(tier, pct, band, round(entry, 2), round(stop, 2), round(stop_max, 2),
                  round(pct * stop_pct, 2), shares)


def score_long(
    t: StockTech, f: Fundamentals | None, rs: int, ud: float, ud_g: str,
    group_strong: bool | None, group_label: str, portfolio: float,
) -> Scored:
    eps = f.latest_eps_yoy if f else None
    rev = f.latest_rev_yoy if f else None
    c_ok: bool | None = None if f is None or f.error else bool(
        eps is not None and eps >= 25 and (rev is None or rev >= 20 or f.accelerating)
    )
    a_ok: bool | None = None
    if f is not None and not f.error:
        g3 = f.three_year_growth
        a_ok = len(g3) == 3 and all(x is not None and x >= 25 for x in g3)
    b = t.base
    n_ok = bool(b is not None and t.pct_off_high <= 15)
    s_ok = bool(ud >= 1.2)
    l_ok = bool(rs >= RS_MIN and (t.rs_line_rising or t.rs_line_new_high))
    base_ok = bool(
        b is not None and b.kind != "cup-no-handle" and b.prior_uptrend_pct >= 30
        and t.base_stage <= 3
        and (b.volume_dryup or any("dried up" in x for x in b.notes))
    )
    if t.status in ("BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE"):
        bo_ok: bool | None = bool((t.breakout_vol_ratio or 0) >= 1.4)
    elif t.status in ("SETTING_UP", "IN_BASE", "ABOVE_PIVOT_NO_TRIGGER"):
        bo_ok = None
    else:
        bo_ok = False
    factors: dict[str, bool | None] = {
        "C": c_ok, "A": a_ok, "N": n_ok, "S": s_ok, "L": l_ok, "I": None,
        "Base": base_ok, "BreakoutVol": bo_ok, "MAs": t.ma_alignment, "Group": group_strong,
    }
    score = sum(1 for v in factors.values() if v)
    if t.status in ("BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE"):
        entry = t.close
    elif b is not None:
        entry = b.pivot
    else:
        entry = t.close
    reason = ""
    actionable = False
    if c_ok is None:
        reason = "earnings unverified (no SEC quarterly EPS - foreign filer?) - verify C/A before buying"
    elif c_ok is False:
        reason = f"fails C (current-quarter EPS, {f.eps_basis if f else 'n/a'})"
    elif a_ok is False:
        reason = f"fails A (3-yr annual EPS growth, {f.eps_basis if f else 'n/a'})"
    elif a_ok is None and not (f is not None and f.accelerating):
        reason = "A unverifiable (< 3 yrs of annual EPS) and quarters not accelerating"
    elif not l_ok:
        reason = f"fails L (RS proxy {rs} / RS line)"
    elif t.status in ("EXTENDED", "FAILED_BREAKOUT", "NO_BASE", "WEAK_VOLUME_BREAKOUT"):
        reason = f"chart status {t.status}"
    elif not t.above_all_mas:
        reason = "below a key moving average"
    elif score < 5:
        reason = f"only {score} strong alignments"
    elif f is not None and f.next_earnings_est and 0 <= (
        date.fromisoformat(f.next_earnings_est) - t.asof
    ).days <= EARNINGS_BLACKOUT_DAYS:
        reason = f"earnings due ~{f.next_earnings_est} (est.) - O'Neil avoids buying just before a report"
    else:
        actionable = t.status in ("BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE")
        reason = "buyable now (in buy zone)" if actionable else "watchlist - needs volume breakout"
    sz = size_for(score, entry, portfolio) if score >= 5 else None
    notes = list(t.notes)
    if f and f.roe_pct is not None and f.roe_pct < 17:
        notes.append(f"ROE {f.roe_pct:.0f}% < 17%")
    if f and f.next_earnings_est:
        notes.append(f"next earnings ~{f.next_earnings_est} (estimated from SEC 8-K cadence)")
    if t.rsi14 > 85 and t.status == "BREAKOUT":
        notes.append("RSI > 85 on breakout - climax risk")
    return Scored(t.symbol, "long", factors, score, actionable, reason, sz, rs, ud_g,
                  group_label, tech=t, fund=f, notes=notes)


def score_short(s: ShortSetup, f: Fundamentals | None, rs: int, group_weak: bool | None,
                group_label: str, portfolio: float) -> Scored:
    decel = None
    if f and not f.error:
        g = [x for x in f.q_eps_yoy[-3:] if x is not None]
        decel = len(g) >= 2 and g[-1] < g[-2]
    factors: dict[str, bool | None] = {
        "PriorLeader(100%+)": s.prior_run_pct >= 100,
        "ToppingPattern": s.pattern != "breakdown from highs",
        "HeavyVolBreak50": s.broke_50_on_volume is not None,
        "Below50": True,
        "RSLineLowerLows": s.rs_line_lower_lows,
        "LowRS(<50)": rs < 50,
        "GroupWeak": group_weak,
        "EPSDecel": decel,
        "OffPeak>=20%": s.off_peak_pct >= 20,
        "I(selling)": None,
    }
    score = sum(1 for v in factors.values() if v)
    stop_pct = max(0.03, min(STOP_MAX_PCT, s.stop / s.entry_high - 1))
    sz = size_for(score, s.entry_high, portfolio, stop_pct=stop_pct, short=True)
    actionable = score >= 5
    return Scored(s.symbol, "short", factors, score, actionable,
                  "short candidate" if actionable else f"only {score} alignments", sz, rs,
                  group_rank=group_label, short=s, fund=f, notes=list(s.notes))
