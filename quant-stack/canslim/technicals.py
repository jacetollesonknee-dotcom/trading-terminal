"""Chart analysis: base detection, pivots, breakouts, RS line, MA structure.

Base rules (O'Neil, *How to Make Money in Stocks*):

* Prior uptrend of >= 30% into the base's left-side high.
* **Flat base**: >= 5 weeks, <= 15% deep. Pivot = left-side high + $0.10.
* **Cup with handle**: >= 7 weeks, <= 35% deep; handle >= 1 week, <= 15% deep,
  in the upper half of the cup and near the old high. Pivot = handle high + $0.10.
* **Cup (no handle)**: as above without a valid handle. Pivot = left high + $0.10.
* **Double bottom**: second low undercuts (or matches within 5%) the first.
  Pivot = middle-peak high + $0.10.
* **High tight flag**: >= 90% run in <= 8 weeks, then a 2–5 week flag <= 25% deep.
  Pivot = flag high + $0.10.
* Buy zone = pivot to pivot +5%. Breakout volume must be >= 40% above the
  50-day average.

These are deterministic heuristics; a human (or the agent layer) should still
eyeball the chart before committing capital.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np

from canslim.bars import Bars
from canslim.indicators import Arr, ema, rsi, sma, vol_mean, vol_sma

PIVOT_TICK = 0.10
BUY_ZONE = 0.05
BREAKOUT_VOL = 1.40
MAX_LOOKBACK = 325  # 65 weeks


@dataclass
class Base:
    kind: str
    start_date: date
    weeks: float
    depth_pct: float
    pivot: float
    left_high: float
    low: float
    handle_depth_pct: float | None
    volume_dryup: bool
    prior_uptrend_pct: float
    notes: list[str] = field(default_factory=list)


def find_base(b: Bars, e: int | None = None, bpw: int = 5) -> Base | None:
    """Detect the current base using bars[0..e] inclusive (default: all).

    ``bpw`` = bars per week: 5 for daily bars, 1 for weekly bars. All rule
    lengths are expressed in weeks, as in O'Neil's book.
    """

    def wk(weeks: float) -> int:
        return max(1, round(weeks * bpw))

    h, lo, c, v = b.high, b.low, b.close, b.volume
    if e is None:
        e = len(c) - 1
    if e < wk(12):
        return None
    v50 = vol_sma(v[: e + 1], wk(10))
    avg50 = float(v50[e]) if np.isfinite(v50[e]) else vol_mean(v[max(0, e - wk(10) + 1) : e + 1])
    dry = bool(vol_mean(v[e - wk(2) + 1 : e + 1]) < 0.85 * avg50)

    # ── High tight flag (checked first) ────────────────────────────────────
    w0 = max(0, e - wk(13))
    top = int(np.argmax(h[w0 : e + 1])) + w0
    if wk(2) <= e - top <= wk(5) and top >= wk(8):
        pole_low = float(np.min(lo[top - wk(8) : top]))
        flag_low = float(np.min(lo[top : e + 1]))
        gain = h[top] / pole_low - 1
        fdepth = 1 - flag_low / h[top]
        if gain >= 0.90 and fdepth <= 0.25:
            return Base(
                "high-tight-flag", b.dates[top], (e - top) / bpw, fdepth * 100,
                round(float(h[top]) + PIVOT_TICK, 2), float(h[top]), flag_low, None, dry,
                gain * 100, [f"pole +{gain * 100:.0f}% in <=8 wks"],
            )

    w0 = max(0, e - wk(65))
    p = int(np.argmax(h[w0 : e + 1])) + w0
    length = e - p
    if length < wk(5):
        return None  # at/near highs with no base long enough
    left_high = float(h[p])
    prior_low = float(np.min(lo[max(0, p - wk(26)) : p])) if p > 0 else float(lo[0])
    prior_up = left_high / prior_low - 1 if prior_low > 0 else 0.0
    bl = int(np.argmin(lo[p : e + 1])) + p
    base_low = float(lo[bl])
    depth = 1 - base_low / left_high
    notes: list[str] = []
    if prior_up < 0.30:
        notes.append(f"weak prior uptrend (+{prior_up * 100:.0f}% < 30%)")

    def mk(kind: str, pivot: float, hd: float | None = None, extra: list[str] | None = None) -> Base:
        return Base(
            kind, b.dates[p], length / bpw, depth * 100, round(pivot + PIVOT_TICK, 2),
            left_high, base_low, hd, dry, prior_up * 100, notes + (extra or []),
        )

    if depth <= 0.15:
        return mk("flat-base", left_high)
    if depth > 0.35 or length < wk(7):
        return None

    # cup with handle. The handle starts at the FIRST bar after the cup low whose
    # high is within 0.5% of the right-side peak (a retest of the same high inside
    # the handle does not restart it). Upper-half test uses closing prices, as
    # IBD's charts do: handle-low close must sit above the midpoint between the
    # left-high close and the cup-low close.
    if bl < e - wk(1):
        rpk = float(np.max(h[bl : e + 1]))
        r = next(i for i in range(bl, e + 1) if h[i] >= 0.995 * rpk)
        if e - r < wk(1):
            # The newest high may be only an intraday poke inside the handle: if no bar
            # since the earlier handle high has CLOSED above it, that handle and its
            # pivot still stand (a close above the pivot is the breakout, judged by the
            # breakout check on the bars before it).
            for j in range(1, wk(2) + 1):
                if e + 1 - j <= bl:
                    break
                prior = float(np.max(h[bl : e + 1 - j]))
                if float(np.max(c[e + 1 - j : e + 1])) <= prior:
                    r2 = next(i for i in range(bl, e + 1 - j) if h[i] >= 0.995 * prior)
                    if e - r2 >= wk(1):
                        rpk, r = prior, r2
                    break
        if wk(1) <= e - r <= wk(8) and r - bl >= wk(1):
            hlow = float(np.min(lo[r : e + 1]))
            hdepth = 1 - hlow / rpk
            mid_close = (float(np.max(c[p : p + max(1, wk(0.6))])) + float(np.min(c[p : e + 1]))) / 2
            hlow_close = float(np.min(c[r : e + 1]))
            if rpk >= 0.85 * left_high and hdepth <= 0.15 and hlow_close > mid_close:
                hv = vol_mean(v[r : e + 1])
                ex = [f"handle {(e - r) / bpw:.1f} wks, {hdepth * 100:.1f}% deep"]
                if hv < avg50:
                    ex.append("volume dried up in handle")
                if hdepth < 0.05:
                    ex.append("shallow handle (<5%)")
                if rpk < 0.95 * left_high:
                    ex.append(f"handle {(1 - rpk / left_high) * 100:.0f}% below left-side high (overhead supply)")
                return mk("cup-with-handle", rpk, hdepth * 100, ex)

    # double bottom: later low (bl) undercuts/matches an earlier low
    if bl - p >= wk(4) and bl - wk(2) + 1 > p:
        a = int(np.argmin(lo[p : bl - wk(2) + 1])) + p
        m = int(np.argmax(h[a:bl])) + a
        if lo[a] <= base_low * 1.05 and h[m] >= lo[a] * 1.10 and h[m] < left_high:
            return mk("double-bottom", float(h[m]), extra=["2nd low undercuts 1st" if base_low < lo[a] else "lows roughly equal"])

    return mk("cup-no-handle", left_high, extra=["no valid handle yet - higher-risk entry"])


@dataclass
class StockTech:
    symbol: str
    asof: date
    close: float
    change_pct: float
    volume: float
    avg_vol50: float
    vol_ratio: float
    ema21: float
    sma50: float
    sma200: float
    ma_alignment: bool          # close > 21 > 50 > 200, all rising
    above_all_mas: bool
    rsi14: float
    high52: float
    pct_off_high: float
    ext_from_50_pct: float
    rs_raw: float
    rs_line_new_high: bool
    rs_line_rising: bool
    rs_line_leading: bool
    base: Base | None
    status: str                 # BREAKOUT / IN_BUY_ZONE / SETTING_UP / EXTENDED / ...
    breakout_date: date | None
    breakout_vol_ratio: float | None
    notes: list[str] = field(default_factory=list)
    base_stage: int = 0
    tight_weekly_closes: bool = False
    above_10wk: bool = False
    weekly_base: str = ""


def rs_line(b: Bars, bench: Bars) -> Arr:
    m = dict(zip(bench.dates, bench.close, strict=True))
    out = np.array([c / m[d] if d in m else np.nan for d, c in zip(b.dates, b.close, strict=True)])
    # forward-fill gaps
    for i in range(1, len(out)):
        if not np.isfinite(out[i]):
            out[i] = out[i - 1]
    return out


def analyze_stock(b: Bars, bench: Bars, rs_raw: float, *, session: str) -> StockTech:
    """Full technical read. ``session`` = 'pre' (base includes last bar) or 'post'."""
    c, v = b.close, b.volume
    n = len(c)
    t = n - 1
    e21, s50, s200 = ema(c, 21), sma(c, 50), sma(c, 200)
    v50 = vol_sma(v, 50)
    avg50 = float(v50[t - 1]) if n > 51 else vol_mean(v)
    r = rsi(c, 14)
    rl = rs_line(b, bench)
    w = min(252, n)
    rl52 = float(np.nanmax(rl[-w:]))
    hi52 = float(np.max(b.high[-w:]))
    rl50 = sma(rl, 50)
    rs_new_high = bool(rl[-1] >= 0.99 * rl52)
    rs_rising = bool(n > 22 and rl[-1] > rl[-22] and np.isfinite(rl50[-1]) and rl[-1] > rl50[-1])
    rs_leading = rs_new_high and c[-1] < 0.97 * hi52

    have200 = n >= 220
    align = bool(
        have200
        and c[t] > e21[t] > s50[t] > s200[t]
        and e21[t] > e21[t - 5]
        and s50[t] > s50[t - 10]
        and s200[t] > s200[t - 20]
    )
    above = bool(have200 and c[t] > e21[t] and c[t] > s50[t] and c[t] > s200[t])

    status, bo_date, bo_vol = "NO_BASE", None, None
    notes: list[str] = []
    base: Base | None = None
    # Look for a volume breakout in the last 5 sessions (today first).
    for k in range(0, 5):
        i = t - k
        bk = find_base(b, i - 1)
        if bk is None:
            continue
        crossed = c[i] >= bk.pivot and c[i - 1] < bk.pivot
        if crossed:
            vr = float(v[i] / v50[i - 1]) if np.isfinite(v50[i - 1]) else 0.0
            if c[t] < bk.pivot:
                status = "FAILED_BREAKOUT"
                notes.append(f"broke out {b.dates[i]} but closed back below pivot")
            elif c[t] > bk.pivot * (1 + BUY_ZONE):
                status = "EXTENDED"
            elif vr >= BREAKOUT_VOL:
                status = "BREAKOUT" if k == 0 else "IN_BUY_ZONE"
            elif not np.isfinite(vr):  # volume unknown: neither a breakout nor a weak one
                status = "ABOVE_PIVOT_NO_TRIGGER"
                notes.append(f"closed above the pivot {b.dates[i]} on unknown volume (blank at Yahoo): breakout unconfirmed")
            else:
                status = "WEAK_VOLUME_BREAKOUT"
                notes.append(f"breakout volume only {vr:.2f}x avg (need >= {BREAKOUT_VOL}x)")
            base, bo_date, bo_vol = bk, b.dates[i], vr if np.isfinite(vr) else None
            break
    if base is None:
        # A recent volume breakout that pulled back and is now back in the buy zone.
        for k in range(5, 26):
            i = t - k
            bk = find_base(b, i - 1)
            if bk is None or not (c[i] >= bk.pivot > c[i - 1]):
                continue
            vr = float(v[i] / v50[i - 1]) if np.isfinite(v50[i - 1]) else 0.0
            if vr >= BREAKOUT_VOL and bk.pivot <= c[t] <= bk.pivot * (1 + BUY_ZONE) and c[t] > s50[t]:
                status, base, bo_date, bo_vol = "BACK_IN_BUY_ZONE", bk, b.dates[i], vr
                notes.append(f"broke out {b.dates[i]} on {vr:.1f}x vol, pulled back, now back in buy zone")
            break
    if base is None:
        # Keep yesterday's pivot if today merely probed it (pivot must not drift up
        # with every intraday poke above the handle high).
        prev = find_base(b, t - 1)
        base = prev if prev is not None and c[t] < prev.pivot else find_base(b, t)
        _ = session
        if base is None:
            w0 = max(0, t - MAX_LOOKBACK)
            pk = int(np.argmax(b.high[w0 : t + 1])) + w0
            since = t - pk
            if since < 5:
                status = "AT_HIGHS_NO_BASE"
            elif since < 25:
                dep = 1 - float(np.min(b.low[pk : t + 1])) / float(b.high[pk])
                status = "BASE_FORMING"
                notes.append(f"base forming: {since / 5:.1f} wks, {dep * 100:.0f}% deep (needs >= 5 wks)")
        if base is not None:
            if c[t] >= base.pivot * (1 + BUY_ZONE):
                status = "EXTENDED"
            elif c[t] >= base.pivot:
                status = "ABOVE_PIVOT_NO_TRIGGER"
            elif c[t] >= base.pivot * 0.95:
                status = "SETTING_UP"
            else:
                status = "IN_BASE"
    from canslim.weekly import analyze_weekly  # noqa: PLC0415  (avoid import cycle)

    wk = analyze_weekly(b)
    if base is None and wk.base is not None and status in ("NO_BASE", "BASE_FORMING"):
        base = wk.base  # weekly chart sees a base the daily read missed
        if c[t] >= base.pivot * (1 + BUY_ZONE):
            status = "EXTENDED"
        elif c[t] >= base.pivot:
            status = "ABOVE_PIVOT_NO_TRIGGER"
        elif c[t] >= base.pivot * 0.95:
            status = "SETTING_UP"
        else:
            status = "IN_BASE"
        notes.append("base identified on the weekly chart")
    if wk.stage >= 4:
        notes.append(f"late-stage base (stage {wk.stage}) - higher failure rate")
    elif wk.stage == 3:
        notes.append("stage-3 base - getting late")
    if wk.tight:
        notes.append("tight weekly closes")
    ext50 = float(c[t] / s50[t] - 1) * 100 if np.isfinite(s50[t]) else float("nan")
    if ext50 > 15 and status not in ("BREAKOUT", "IN_BUY_ZONE"):
        notes.append(f"extended {ext50:.0f}% above 50-day")
    if np.isfinite(r[t]) and r[t] > 80:
        notes.append(f"RSI {r[t]:.0f} overbought")
    return StockTech(
        symbol=b.symbol, asof=b.dates[t], close=float(c[t]),
        change_pct=float(c[t] / c[t - 1] - 1) * 100,
        volume=float(v[t]), avg_vol50=avg50, vol_ratio=float(v[t] / avg50) if avg50 else 0.0,
        ema21=float(e21[t]), sma50=float(s50[t]),
        sma200=float(s200[t]) if have200 else float("nan"),
        ma_alignment=align, above_all_mas=above, rsi14=float(r[t]),
        high52=hi52, pct_off_high=float(1 - c[t] / hi52) * 100, ext_from_50_pct=ext50,
        rs_raw=rs_raw, rs_line_new_high=rs_new_high, rs_line_rising=rs_rising,
        rs_line_leading=rs_leading, base=base, status=status, breakout_date=bo_date,
        breakout_vol_ratio=bo_vol, notes=notes,
        base_stage=wk.stage, tight_weekly_closes=wk.tight, above_10wk=wk.above_10wk,
        weekly_base=f"{wk.base.kind} {wk.base.weeks:.0f}w {wk.base.depth_pct:.0f}%" if wk.base else "",
    )


@dataclass
class ShortSetup:
    symbol: str
    close: float
    prior_run_pct: float
    peak: float
    peak_date: date
    off_peak_pct: float
    pattern: str
    broke_50_on_volume: date | None
    rs_line_lower_lows: bool
    entry_low: float
    entry_high: float
    stop: float
    target_20: float
    target_30: float
    notes: list[str] = field(default_factory=list)


def analyze_short(b: Bars, bench: Bars) -> ShortSetup | None:
    """O'Neil short-sale screen: former big leader breaking down."""
    c, h, lo, v = b.close, b.high, b.low, b.volume
    n = len(c)
    if n < 300:
        return None
    s50, e21 = sma(c, 50), ema(c, 21)
    v50 = vol_sma(v, 50)
    pk = int(np.argmax(c[-252:])) + n - 252
    base_lo = float(np.min(lo[max(0, pk - 252) : pk])) if pk > 0 else float(lo[0])
    run = c[pk] / base_lo - 1
    off = 1 - c[-1] / c[pk]
    if run < 1.0 or off < 0.12 or c[-1] >= s50[-1] or s50[-1] >= s50[-11]:
        return None
    brk = None
    for i in range(n - 15, n):
        if c[i] < s50[i] and c[i - 1] >= s50[i - 1] and v[i] >= BREAKOUT_VOL * v50[i - 1]:
            brk = b.dates[i]
    rl = rs_line(b, bench)
    rs_ll = bool(rl[-1] <= np.min(rl[-63:]) * 1.02 and rl[-1] < sma(rl, 50)[-1])
    if brk is None and not rs_ll:
        return None
    # pattern heuristics
    rr = rsi(c, 14)
    pre = slice(max(0, pk - 15), pk + 1)
    climax = bool(np.nanmax(rr[pre]) > 80 and np.nanmax(v[pre]) >= 2.0 * v50[pk - 16])
    rs_hi = float(np.max(h[-15:]))
    pattern = "climax top" if climax else (
        "head-and-shoulders / late-stage base breakdown" if rs_hi < c[pk] * 0.95 else "breakdown from highs"
    )
    entry_high = float(min(s50[-1], max(e21[-1], c[-1])))
    entry_low = float(min(c[-1], entry_high * 0.97))
    stop = float(min(rs_hi * 1.01, entry_high * 1.08))
    notes = []
    if brk:
        notes.append(f"broke 50-day on {BREAKOUT_VOL:.1f}x+ volume {brk}")
    notes.append("best entry: a weak rally back into the 21-day/50-day line that fails")
    return ShortSetup(
        b.symbol, float(c[-1]), run * 100, float(c[pk]), b.dates[pk], off * 100, pattern,
        brk, rs_ll, round(entry_low, 2), round(entry_high, 2), round(stop, 2),
        round(entry_high * 0.80, 2), round(entry_high * 0.70, 2), notes,
    )
