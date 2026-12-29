"""M — market direction.

Deterministic encoding of IBD's market-pulse rules, run as a state machine
over ~2 years of daily index bars so the *current* state is fully derived
from history (no hidden state).

Rules (documented so the operator can audit them):

* **Distribution day**: close down >= 0.2% on volume above the prior session.
  Same-day index volume from Yahoo is not final after the close (the post run saw
  -40% vs prior where the final was -2%), so on a provisional last bar a qualifying
  down day is ``DISTRIBUTION_DAY_PENDING`` (and a qualifying up day on day 4+ is
  ``FOLLOW_THROUGH_DAY_PENDING``): undecided, settled by the next run's final volume.
  Expires after 25 sessions, or once the index closes 5% above that day's close.
  A session Yahoo left blank has no volume at all (NaN): a down day on it, or on the day
  after it, is neither counted nor cleared but listed in ``unsettled_dates``, and a gain that
  would need its volume to confirm a rally in ``unsettled_ftd``.
* **Uptrend -> Under Pressure**: >= 5 active distribution days.
* **Uptrend/Under Pressure -> Correction**: close >= 10% below the uptrend's peak
  close, OR >= 6 distribution days with the close below the 50-day SMA, OR a
  prior follow-through day's rally low is undercut (failed FTD).
* **Rally attempt**: in a correction, the lowest intraday low is the anchor.
  Day 1 is the first up close after (or on) the low day. Any undercut of the
  anchor low resets the attempt.
* **Follow-through day**: day >= 4 of the attempt, index up >= 1.25% on volume
  above the prior session -> Confirmed Uptrend (distribution count resets).
  **FTD "in spirit"** (IBD, e.g. Fri 2026-11-27): on a holiday-shortened session
  (volume < 65% of the 50-day average) a gain >= 1.5% on day 4+ also counts,
  flagged as such. The FTD's low (or prior close if it gapped up) is IBD's
  "line in the sand": a close below it -> Under Pressure (no new buys).
* **Confirmed Downtrend** (overlay on Correction): close < 200-day SMA, 50-day
  SMA falling, and (50 < 200 OR drawdown from peak >= 15%).
* **Power Trend** flag: lows >= 21-EMA for 10 sessions, 21-EMA > 50-SMA for 5
  sessions, 50-SMA rising.

A follow-through on EITHER the Nasdaq or the S&P 500 confirms the uptrend
(IBD convention). Distribution pressure uses the WORSE of the two counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum

import numpy as np

from canslim.bars import Bars
from canslim.indicators import ema, sma, vol_sma

DD_THRESHOLD = -0.002
DD_EXPIRY_SESSIONS = 25
DD_EXPIRY_RALLY = 0.05
FTD_MIN_GAIN = 0.0125
FTD_MIN_DAY = 4
# Test version only (reports/canslim/shadow.json). Live: a close below the follow-through
# day's line puts the uptrend under pressure and one close back above it re-opens buying.
# When True (IBD's reading, stated on its 12/11, 12/14 and 12/18/2026 shows): that close fails the
# follow-through day and buying needs a new one, but the rally attempt itself, and its day count,
# run on from the original low until that low is undercut.
FTD_LINE_ENDS_RALLY = False
HALF_DAY_VOL = 0.65      # session volume < 65% of 50-day avg ⇒ treat as holiday-shortened
SPIRIT_MIN_GAIN = 0.015  # gain required for an FTD "in spirit" on a half-day
UNDER_PRESSURE_DD = 5
CORRECTION_DD = 6
CORRECTION_DRAWDOWN = 0.10
DOWNTREND_DRAWDOWN = 0.15


class Regime(StrEnum):
    POWER_UPTREND = "Confirmed Uptrend (Power Trend)"
    UPTREND = "Confirmed Uptrend"
    UNDER_PRESSURE = "Uptrend Under Pressure"
    CORRECTION = "Market in Correction"
    DOWNTREND = "Confirmed Downtrend"


LONG_OK = {Regime.POWER_UPTREND, Regime.UPTREND}
SHORT_OK = {Regime.DOWNTREND}


@dataclass
class IndexStatus:
    symbol: str
    name: str
    asof: date
    close: float
    change_pct: float
    volume_vs_prior_pct: float
    volume_vs_50d: float
    ema21: float
    sma50: float
    sma200: float
    ema21_rising: bool
    sma50_rising: bool
    sma200_rising: bool
    ideal_stack: bool
    state: Regime
    distribution_dates: list[date]
    peak_close: float
    peak_date: date
    drawdown_pct: float
    rally_day: int | None
    rally_low: float | None
    rally_low_date: date | None
    ftd_date: date | None
    ftd_gain_pct: float | None
    ftd_volume_vs_prior_pct: float | None
    ftd_volume_vs_50d: float | None
    ftd_quality_notes: list[str]
    power_trend: bool
    events_today: list[str] = field(default_factory=list)
    line_in_sand: float | None = None
    volume_provisional: bool = False
    unsettled_dates: list[date] = field(default_factory=list)  # down days that may be distribution days: volume unknown
    unsettled_ftd: date | None = None                          # a gain that may be a follow-through day: volume unknown

    @property
    def dd_count(self) -> int:
        return len(self.distribution_dates)


def index_volume_provisional(bar_date: date, now: datetime) -> bool:
    """True while the session's index volume may still be revised: the bar is dated
    today in New York. The next morning's run sees the final figure."""
    from zoneinfo import ZoneInfo  # noqa: PLC0415

    return bar_date >= now.astimezone(ZoneInfo("America/New_York")).date()


def analyze_index(bars: Bars, name: str, volume_provisional: bool = False) -> IndexStatus:
    c, h, lo, v = bars.close, bars.high, bars.low, bars.volume
    n = len(c)
    if n < 230:
        msg = f"{bars.symbol}: need >= 230 daily bars, got {n}"
        raise ValueError(msg)
    e21, s50, s200 = ema(c, 21), sma(c, 50), sma(c, 200)
    v50 = vol_sma(v, 50)
    blank = ~np.isfinite(v)              # days whose volume Yahoo never published
    unknown = blank.copy()               # ... and days whose volume is compared with such a day's
    unknown[1:] |= blank[:-1]

    start = 200
    uptrend = bool(c[start] > s50[start] > s200[start])
    state = "UP" if uptrend else "CORR"
    dds: list[int] = []
    unsettled: list[int] = []
    maybe_ftd: int | None = None
    peak_i = int(np.argmax(c[: start + 1]))
    rally_low_i = int(start - 20 + np.argmin(lo[start - 20 : start + 1]))
    day1: int | None = None
    ftd_i: int | None = None
    ftd_anchor_low: float | None = None
    ftd_line: float | None = None
    ftd_origin: tuple[int, int | None] = (rally_low_i, None)
    events: list[str] = []

    for i in range(start + 1, n):
        events = []
        chg = c[i] / c[i - 1] - 1.0
        # expire distribution days
        dds, unsettled = ([j for j in x if i - j < DD_EXPIRY_SESSIONS and c[i] < c[j] * (1 + DD_EXPIRY_RALLY)]
                          for x in (dds, unsettled))
        own_unknown = bool(blank[i]) or (volume_provisional and i == n - 1)
        vol_unknown = own_unknown or bool(unknown[i])
        if chg <= DD_THRESHOLD and vol_unknown:
            events.append("DISTRIBUTION_DAY_PENDING")
            if unknown[i]:
                unsettled.append(i)
        elif chg <= DD_THRESHOLD and v[i] > v[i - 1]:
            dds.append(i)
            events.append("DISTRIBUTION_DAY")

        if state in ("UP", "PRESS"):
            if c[i] > c[peak_i]:
                peak_i = i
            dd_from_peak = 1 - c[i] / c[peak_i]
            failed_ftd = ftd_anchor_low is not None and lo[i] < ftd_anchor_low
            line_fail = FTD_LINE_ENDS_RALLY and not failed_ftd and ftd_line is not None and c[i] < ftd_line
            if line_fail:
                events += ["FTD_LINE_IN_SAND_BROKEN", "FTD_FAILED"]
                state = "CORR"
                rally_low_i, day1 = ftd_origin
                ftd_i = ftd_anchor_low = ftd_line = None
            elif failed_ftd or dd_from_peak >= CORRECTION_DRAWDOWN or (
                len(dds) >= CORRECTION_DD and c[i] < s50[i]
            ):
                events.append("FTD_FAILED" if failed_ftd else "UPTREND_ENDED")
                state = "CORR"
                rally_low_i = i
                day1 = None
                ftd_i = None
                ftd_anchor_low = None
                ftd_line = None
            else:
                below_line = ftd_line is not None and c[i] < ftd_line
                if below_line and c[i - 1] >= ftd_line:  # type: ignore[operator]
                    events.append("FTD_LINE_IN_SAND_BROKEN")
                new = "PRESS" if (len(dds) >= UNDER_PRESSURE_DD or below_line) else "UP"
                if new != state:
                    events.append("UNDER_PRESSURE" if new == "PRESS" else "PRESSURE_EASED")
                state = new
        else:  # correction
            if lo[i] < lo[rally_low_i]:
                if day1 is not None:
                    events.append("RALLY_ATTEMPT_FAILED")
                rally_low_i = i
                maybe_ftd = None
                day1 = i if c[i] > c[i - 1] else None
            elif day1 is None and c[i] > c[i - 1]:
                day1 = i
                events.append("RALLY_ATTEMPT_DAY1")
            if day1 is not None:
                day_num = i - day1 + 1
                half_day = bool(np.isfinite(v50[i - 1]) and v[i] < HALF_DAY_VOL * v50[i - 1])
                classic = chg >= FTD_MIN_GAIN and v[i] > v[i - 1] and not vol_unknown
                # IBD "follow-through in spirit": a holiday-shortened session can't
                # match a full session's volume; IBD has accepted a strong gain there.
                spirit = half_day and chg >= SPIRIT_MIN_GAIN and not own_unknown
                # Partial volume can neither confirm a classic FTD nor pass for a half-day.
                if vol_unknown and not spirit and day_num >= FTD_MIN_DAY and chg >= min(FTD_MIN_GAIN, SPIRIT_MIN_GAIN):
                    events.append("FOLLOW_THROUGH_DAY_PENDING")
                    if unknown[i]:
                        maybe_ftd = i
                if day_num >= FTD_MIN_DAY and (classic or spirit):
                    events.append("FOLLOW_THROUGH_DAY" if classic else "FOLLOW_THROUGH_DAY_IN_SPIRIT")
                    state = "UP"
                    ftd_origin = (rally_low_i, day1)
                    dds, unsettled, maybe_ftd = [], [], None
                    peak_i = i
                    ftd_i = i
                    ftd_anchor_low = float(lo[rally_low_i])
                    # IBD "line in the sand": the FTD's low, or the prior close if it gapped up.
                    ftd_line = float(c[i - 1]) if lo[i] > c[i - 1] else float(lo[i])
                    day1 = None

    last = n - 1
    if state in ("UP", "PRESS"):
        regime = Regime.UNDER_PRESSURE if state == "PRESS" else Regime.UPTREND
    else:
        regime = Regime.CORRECTION
    power = bool(
        np.all(lo[-10:] >= e21[-10:])
        and np.all(e21[-5:] > s50[-5:])
        and s50[-1] > s50[-2]
    )
    if regime == Regime.UPTREND and power:
        regime = Regime.POWER_UPTREND
    hi_i = int(np.argmax(c[-260:])) + n - min(n, 260)
    drawdown = 1 - c[last] / c[hi_i]
    if regime == Regime.CORRECTION and (
        c[last] < s200[last]
        and s50[last] < s50[last - 10]
        and (s50[last] < s200[last] or drawdown >= DOWNTREND_DRAWDOWN)
    ):
        regime = Regime.DOWNTREND

    in_corr = state == "CORR"
    rally_day = (last - day1 + 1) if (in_corr and day1 is not None) else None
    ftd_gain = ftd_vol = ftd_v50 = None
    notes: list[str] = []
    if ftd_i is not None:
        ftd_gain = float(c[ftd_i] / c[ftd_i - 1] - 1) * 100
        ftd_vol = float(v[ftd_i] / v[ftd_i - 1] - 1) * 100
        ftd_v50 = float(v[ftd_i] / v50[ftd_i - 1])
        notes = ftd_quality(c, v, v50, ftd_i, lo, h, e21)
        if ftd_line is not None:
            notes.append(f"line in the sand {ftd_line:,.2f} (FTD low / prior close if gap)"
                         + (" - BROKEN" if c[last] < ftd_line else " - holding"))

    return IndexStatus(
        symbol=bars.symbol,
        name=name,
        asof=bars.dates[last],
        close=float(c[last]),
        change_pct=float(c[last] / c[last - 1] - 1) * 100,
        volume_vs_prior_pct=float(v[last] / v[last - 1] - 1) * 100 if v[last - 1] else 0.0,
        volume_vs_50d=float(v[last] / v50[last - 1]) if v50[last - 1] else 0.0,
        ema21=float(e21[last]),
        sma50=float(s50[last]),
        sma200=float(s200[last]),
        ema21_rising=bool(e21[last] > e21[last - 5]),
        sma50_rising=bool(s50[last] > s50[last - 10]),
        sma200_rising=bool(s200[last] > s200[last - 20]),
        ideal_stack=bool(c[last] > e21[last] > s50[last] > s200[last]),
        state=regime,
        distribution_dates=[bars.dates[j] for j in dds],
        peak_close=float(c[hi_i]),
        peak_date=bars.dates[hi_i],
        drawdown_pct=float(drawdown) * 100,
        rally_day=rally_day,
        rally_low=float(lo[rally_low_i]) if in_corr else None,
        rally_low_date=bars.dates[rally_low_i] if in_corr else None,
        ftd_date=bars.dates[ftd_i] if ftd_i is not None else None,
        ftd_gain_pct=ftd_gain,
        ftd_volume_vs_prior_pct=ftd_vol,
        ftd_volume_vs_50d=ftd_v50,
        ftd_quality_notes=notes,
        power_trend=power,
        events_today=events,
        line_in_sand=ftd_line if state in ("UP", "PRESS") else None,
        volume_provisional=volume_provisional or bool(unknown[last]),
        unsettled_dates=[bars.dates[j] for j in unsettled],
        unsettled_ftd=bars.dates[maybe_ftd] if in_corr and maybe_ftd is not None else None,
    )


def ftd_quality(
    c: np.ndarray, v: np.ndarray, v50: np.ndarray, i: int,
    lo: np.ndarray | None = None, h: np.ndarray | None = None, e21: np.ndarray | None = None,
) -> list[str]:
    """Human-readable quality flags for a follow-through day at index ``i``."""
    notes: list[str] = []
    if lo is not None and h is not None:
        # IBD (Webster/Nielsen) closing-range test: where the FTD closed within the
        # range from the rally low to the highest high before the FTD. < 50% = weak.
        j0 = max(0, i - 20)
        rl = int(np.argmin(lo[j0:i])) + j0
        top = float(np.max(h[rl:i])) if i > rl else float(h[i])
        rng = top - lo[rl]
        if rng > 0:
            cr = (c[i] - lo[rl]) / rng * 100
            notes.append(f"closing range {cr:.0f}% of rally range" + (" (weak <50%)" if cr < 50 else ""))
    if e21 is not None and np.isfinite(e21[i]):
        notes.append("closed above 21-day EMA" if c[i] > e21[i] else "closed BELOW 21-day EMA")
    gain = c[i] / c[i - 1] - 1
    if not np.isfinite(v[i - 1]):
        notes.append("prior session's volume unknown (blank at Yahoo)")
    elif v[i] <= v[i - 1]:
        notes.append("FTD 'in spirit' - holiday-shortened session, volume below prior day")
    notes.append(
        "strong gain (>=1.7%)" if gain >= 0.017 else "modest gain (<1.7%) - lower-odds FTD"
    )
    ratio = v[i] / v50[i - 1]
    notes.append(f"volume {ratio:.2f}x 50-day avg" + (" (above avg)" if ratio >= 1 else " (BELOW avg)"))
    if v[i - 1] < 0.7 * v50[i - 2]:
        last_full = next((j for j in range(i - 2, i - 6, -1) if v[j] >= 0.7 * v50[j - 1]), None)
        beats = last_full is not None and v[i] > v[last_full]
        notes.append(
            "prior session was light/holiday-shortened; volume "
            + ("DOES" if beats else "does NOT")
            + " beat the last full session"
        )
    return notes


_RANK = {
    Regime.DOWNTREND: 0,
    Regime.CORRECTION: 1,
    Regime.UNDER_PRESSURE: 2,
    Regime.UPTREND: 3,
    Regime.POWER_UPTREND: 4,
}


def combine(statuses: list[IndexStatus]) -> Regime:
    """Overall regime: FTD on either index confirms; pressure uses worst DD count."""
    best = max(statuses, key=lambda s: _RANK[s.state])
    # An FTD resets the distribution count market-wide: only count DDs after it.
    after = best.ftd_date
    worst_dd = max(
        sum(1 for d in s.distribution_dates if after is None or d > after) for s in statuses
    )
    if best.state in (Regime.UPTREND, Regime.POWER_UPTREND, Regime.UNDER_PRESSURE):
        if worst_dd >= UNDER_PRESSURE_DD:
            return Regime.UNDER_PRESSURE
        if best.state == Regime.UNDER_PRESSURE:
            return Regime.UNDER_PRESSURE
        return best.state
    if all(s.state == Regime.DOWNTREND for s in statuses):
        return Regime.DOWNTREND
    return Regime.CORRECTION
