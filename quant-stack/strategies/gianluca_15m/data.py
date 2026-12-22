"""Loaders for the free data sources, and session/15-minute bar construction.

All loaders return a DataFrame indexed by bar-START time in UTC with columns
open, high, low, close, volume (float). Session convention (RULEBOOK S-2 baseline):
CME Globex day, 18:00-17:00 America/New_York; a session is labeled by its trade date
(Sunday 18:00 ET opens Monday's session). Bars in the 17:00-18:00 ET halt are dropped.
"""

from __future__ import annotations

import itertools
import json
import lzma
from pathlib import Path

import numpy as np
import pandas as pd

ET = "America/New_York"
COLS = ["open", "high", "low", "close", "volume"]


# ── raw loaders ─────────────────────────────────────────────────────────────
def load_dukascopy_1m(folder: str | Path, start: str | None = None) -> pd.DataFrame:
    """Decode cached Dukascopy BID_candles_min_1.bi5 day files (one per UTC day)."""
    rows = []
    for f in sorted(Path(folder).glob("*.bi5")):
        if start and f.stem < start:
            continue
        raw = f.read_bytes()
        if not raw:
            continue
        b = lzma.decompress(raw)
        n = len(b) // 24
        arr = np.frombuffer(b[: n * 24], dtype=">i4").reshape(n, 6)
        vol = np.frombuffer(b[: n * 24], dtype=">f4").reshape(n, 6)[:, 5]
        day = pd.Timestamp(f.stem, tz="UTC")
        df = pd.DataFrame(
            {
                "open": arr[:, 1] / 1000.0,
                "close": arr[:, 2] / 1000.0,
                "low": arr[:, 3] / 1000.0,
                "high": arr[:, 4] / 1000.0,
                "volume": vol.astype(float),
            },
            index=day + pd.to_timedelta(arr[:, 0], unit="s"),
        )
        rows.append(df)
    if not rows:
        return pd.DataFrame(columns=COLS)
    out = pd.concat(rows)[COLS]
    out = out[~out.index.duplicated(keep="first")].sort_index()
    # Dukascopy writes a flat filler candle (volume 0) for minutes with no ticks.
    return out[out["volume"] > 0]


def load_yahoo_chart(path: str | Path) -> pd.DataFrame:
    d = json.loads(Path(path).read_text())["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    df = pd.DataFrame(
        {c: q[c] for c in COLS}, index=pd.to_datetime(d["timestamp"], unit="s", utc=True)
    )
    df = df.dropna(subset=["open", "high", "low", "close"])
    df["volume"] = df["volume"].fillna(0).astype(float)
    return df[~df.index.duplicated(keep="first")].sort_index()


def load_firstrate(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"])
    idx = pd.DatetimeIndex(df["timestamp"]).tz_localize(
        ET, ambiguous="infer", nonexistent="shift_forward"
    )
    df.index = idx.tz_convert("UTC")
    return df[COLS].astype(float).sort_index()


# ── sessions and bars ───────────────────────────────────────────────────────
def add_session(df: pd.DataFrame) -> pd.DataFrame:
    """Attach the Globex session date; drop the 17:00-18:00 ET maintenance hour."""
    et = df.index.tz_convert(ET)
    hour = et.hour
    keep = hour != 17
    df = df.loc[keep].copy()
    et = et[keep]
    df["session"] = (et.tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    # Saturday-labelled sessions would be Friday-evening prints (should not exist).
    return df[df["session"].dt.dayofweek < 5]


def resample(df: pd.DataFrame, rule: str = "15min") -> pd.DataFrame:
    """Aggregate bars to `rule`, never across a session boundary."""
    g = df.groupby(["session", df.index.floor(rule)])
    out = g.agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        n_sub=("close", "size"),
    )
    out = out.reset_index(level=0)
    out.index.name = "ts"
    return out


# ── Hugging Face NQ-F 1-minute (mdelcristo/NQ-F_1min_OHLCV_Parquet) ─────────
def load_hf_nq(folder: str | Path) -> pd.DataFrame:
    """Continuous unadjusted front-month NQ, UTC timestamps (verified vs Yahoo NQ=F).

    224 duplicated minutes exist with identical prices and exactly 2x volume on one copy;
    the smaller volume is kept (conservative).
    """
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob("*.parquet"))])
    d = d.sort_values(["timestamp", "volume"]).drop_duplicates("timestamp", keep="first")
    d.index = pd.DatetimeIndex(pd.to_datetime(d["timestamp"])).tz_localize("UTC")
    return d[COLS].astype(float).sort_index()


def third_friday(year: int, month: int) -> pd.Timestamp:
    d = pd.Timestamp(year=year, month=month, day=15)
    return d + pd.Timedelta(days=(4 - d.dayofweek) % 7)


def detect_rolls(m1: pd.DataFrame) -> pd.DataFrame:
    """Find the vendor's roll session in each quarterly window of an unadjusted series.

    For each Mar/Jun/Sep/Dec, look at sessions in [third Friday - 14d, third Friday] and
    pick the one with the largest |first open - previous session's last close| gap.
    Returns the roll calendar with the gap and its ratio to the median overnight gap.
    """
    first = m1.groupby("session")["open"].first()
    last = m1.groupby("session")["close"].last()
    gap = first - last.shift(1)
    med = gap.abs().median()
    rows = []
    sessions = gap.index
    for y in range(sessions.min().year, sessions.max().year + 1):
        for mo in (3, 6, 9, 12):
            f = third_friday(y, mo)
            w = gap[(sessions >= f - pd.Timedelta(days=14)) & (sessions <= f)].dropna()
            if w.empty:
                continue
            s = w.abs().idxmax()
            rows.append(
                {
                    "expiry_friday": f.date(),
                    "roll_session": s,
                    "gap_pts": w[s],
                    "gap_vs_median": abs(w[s]) / med,
                }
            )
    return pd.DataFrame(rows)


def segments(sessions: pd.Index, roll_sessions) -> pd.Series:
    """Contract segment id per session (increments at each roll session)."""
    rs = set(pd.to_datetime(list(roll_sessions)))
    seg, k = [], 0
    for s in sorted(sessions):
        if s in rs:
            k += 1
        seg.append(k)
    return pd.Series(seg, index=sorted(sessions))


def quarterly_segments(sessions, pre_expiry_days: int = 12, post_expiry_days: int = 3):
    """Single-contract segments of a continuous front-month series (calendar rule).

    The roll date of the HF series is not documented and varies (vendor rolls seen from
    11 days before expiry to expiry itself; expiry-week volume sometimes collapses, i.e.
    the series sat on the dying contract). So each segment is restricted to sessions in
    [previous expiry Friday + 3 days, next expiry Friday - 12 days]. Every vendor must be on
    one contract there. The expiry dates are public in advance, so this is not lookahead.
    Returns {segment_label: DatetimeIndex of sessions}.
    """
    sessions = pd.DatetimeIndex(sorted(sessions))
    exp = [
        third_friday(y, m)
        for y in range(sessions.min().year - 1, sessions.max().year + 2)
        for m in (3, 6, 9, 12)
    ]
    out = {}
    for a, b in itertools.pairwise(exp):
        lo, hi = a + pd.Timedelta(days=post_expiry_days), b - pd.Timedelta(days=pre_expiry_days)
        s = sessions[(sessions >= lo) & (sessions <= hi)]
        if len(s) >= 10:
            out[f"{b.year}{'HMUZ'[(b.month // 3) - 1]}"] = s
    return out
