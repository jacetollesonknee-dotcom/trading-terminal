"""Causal 15-minute backtest of the Gian Luca setup (RULEBOOK.md), long and short.

Everything is evaluated at the CLOSE of a completed 15-minute bar using only that bar and
earlier data. Entries fill at the first source (1-minute) bar open AFTER the trigger bar
closes. Exits are simulated on source bars after entry (stop checked before target inside
a source bar = conservative).

Rule IDs refer to RULEBOOK.md. Interpretation switches live in `Config`; nothing here is
tuned.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

TICK = 0.25


@dataclass(frozen=True)
class Config:
    side: str = "long"  # "long" | "short" (short = provisional mirror, R-MS-8)
    ms_level: str = "4b"  # R-MS-4: "4a" valid-candle extreme | "4b" retracement extreme
    invalidation: str = "wick"  # S-6: "wick" | "close"
    distance_rule: str = "both"  # R-TG-3/4: "both" | "va_only" | "eng_only"
    distance_pts: float = 6.0  # S-8: 6.0 (points) | 1.5 (6 ticks)
    vol_ma: str = "sma20"  # S-9: "sma20" | "ema20"
    trend_test: str = "a"  # S-4: "a" dev VA fully beyond prev VA | "b" both edges shifted
    profile: str = "P1m"  # profile source bars: "P1m" | "P15m" (both bar-based)
    allow_continuation: bool = True  # R-CT-1..3
    target_r: float = 2.0  # R-EX-3
    slip_ticks: float = 1.0  # assumption: per market fill (entry, stop, session exit)
    commission_pts: float = 0.225  # assumption: $4.50 round turn per NQ / $20 per point

    def key(self) -> str:
        return (
            f"{self.side}|ms={self.ms_level}|inv={self.invalidation}|dist={self.distance_rule}"
            f"@{self.distance_pts:g}|vma={self.vol_ma}|trend={self.trend_test}|{self.profile}"
            f"|cont={int(self.allow_continuation)}|slip={self.slip_ticks:g}"
        )


# ── indicators ──────────────────────────────────────────────────────────────
def valid_candle(o, h, l, c):
    """R-MS-1: real body strictly larger than the longest wick."""
    body = np.abs(c - o)
    wick = np.maximum(h - np.maximum(o, c), np.minimum(o, c) - l)
    return body > wick


def atr_percentile(b: pd.DataFrame, n: int = 14, lookback: int = 200) -> np.ndarray:
    """R-RG-1 (S-10 baseline): Wilder ATR(14) on 15m bars; percent rank over last 200."""
    h, l, c = b["high"].to_numpy(), b["low"].to_numpy(), b["close"].to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.c_[h - l, np.abs(h - pc), np.abs(l - pc)], axis=1)
    atr = pd.Series(tr).ewm(alpha=1 / n, adjust=False, min_periods=n).mean().to_numpy()
    s = pd.Series(atr)
    rank = s.rolling(lookback, min_periods=lookback).apply(
        lambda w: 100.0 * np.sum(w <= w[-1]) / len(w), raw=True
    )
    return rank.to_numpy()


def regime_label(p):
    if np.isnan(p):
        return "warmup"
    return "low" if p <= 25 else "medium" if p <= 50 else "high" if p <= 75 else "extreme"


def session_label(ts_utc: pd.Timestamp) -> str:
    """S-14 baseline, America/New_York, DST-aware."""
    et = ts_utc.tz_convert("America/New_York")
    m = et.hour * 60 + et.minute
    if 3 * 60 <= m < 9 * 60 + 30:
        return "london"
    if 9 * 60 + 30 <= m < 16 * 60:
        return "new_york"
    if 16 * 60 <= m < 17 * 60:
        return "post"
    return "asia"


# ── market structure (R-MS-2..8) ─────────────────────────────────────────────
def structure(b: pd.DataFrame, ms_level: str, max_scan: int = 400) -> pd.DataFrame:
    """Valid-candle market structure, recomputed causally at each bar close.

    Break of structure (BOS) up at bar t: close[t] > reference high, where the reference
    is the running max high since the last BOS up (while trend is up) or the short-side
    structure high H (while trend is down). At a BOS up, scan backward from t-1 for the
    closest VALID BEARISH candle k (skipping green and invalid candles); the long
    structure low L is low[k] ("4a") or min(low[k..t]) ("4b"). A close below L is a BOS
    down (mirror). T_up = running max high since the last BOS up = the MS high (target).
    """
    o, h, l, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    valid = valid_candle(o, h, l, c)
    red = valid & (c < o)
    green = valid & (c > o)
    n = len(b)
    trend = np.zeros(n, dtype=np.int8)
    L = np.full(n, np.nan)
    H = np.full(n, np.nan)
    Lk = np.full(n, -1)
    Hk = np.full(n, -1)
    T_up = np.full(n, np.nan)
    T_dn = np.full(n, np.nan)
    cur_tr, cur_L, cur_H, cur_Lk, cur_Hk = 0, np.nan, np.nan, -1, -1
    run_max, run_min = h[0], l[0]
    for t in range(1, n):
        ref_up = run_max if cur_tr >= 0 or np.isnan(cur_H) else cur_H
        ref_dn = run_min if cur_tr <= 0 or np.isnan(cur_L) else cur_L
        if c[t] > ref_up:
            cur_tr = 1
            k = t - 1
            while k >= max(0, t - max_scan) and not red[k]:
                k -= 1
            if k >= max(0, t - max_scan):
                cur_Lk = k
                cur_L = l[k] if ms_level == "4a" else l[k : t + 1].min()
            else:
                cur_Lk, cur_L = -1, np.nan
            run_max = h[t]
        elif c[t] < ref_dn:
            cur_tr = -1
            k = t - 1
            while k >= max(0, t - max_scan) and not green[k]:
                k -= 1
            if k >= max(0, t - max_scan):
                cur_Hk = k
                cur_H = h[k] if ms_level == "4a" else h[k : t + 1].max()
            else:
                cur_Hk, cur_H = -1, np.nan
            run_min = l[t]
        else:
            run_max = max(run_max, h[t])
            run_min = min(run_min, l[t])
        trend[t], L[t], H[t], Lk[t], Hk[t] = cur_tr, cur_L, cur_H, cur_Lk, cur_Hk
        T_up[t], T_dn[t] = run_max, run_min
    return pd.DataFrame(
        {"trend": trend, "L": L, "H": H, "Lk": Lk, "Hk": Hk, "T_up": T_up, "T_dn": T_dn},
        index=b.index,
    )


# ── backtest ────────────────────────────────────────────────────────────────
class Market:
    """Pre-computed, config-independent inputs for one instrument/data source."""

    def __init__(self, bars15, src, profiles: dict, name: str):
        self.name = name
        self.b = bars15
        self.src = src  # 1-minute (or finest available) bars for fills/exits
        self.profiles = profiles  # {"P1m": (dev_df, prev_df), "P15m": (...)}
        self.vol = bars15["volume"].to_numpy()
        self.ma = {
            "sma20": bars15["volume"].rolling(20, min_periods=20).mean().to_numpy(),
            "ema20": bars15["volume"].ewm(span=20, adjust=False, min_periods=20).mean().to_numpy(),
        }
        self.atr_pct = atr_percentile(bars15)
        self.struct = {lvl: structure(bars15, lvl) for lvl in ("4a", "4b")}
        self.src_ts = src.index.to_numpy()
        self.src_o = src["open"].to_numpy()
        self.src_h = src["high"].to_numpy()
        self.src_l = src["low"].to_numpy()
        self.src_c = src["close"].to_numpy()
        self.src_sess = src["session"].to_numpy()
        self.bar_end = (bars15.index + pd.Timedelta(minutes=15)).to_numpy()


def _simulate_exit(m: Market, i0: int, side: int, stop: float, target: float, sess):
    """Walk source bars from i0 (entry bar). Return (exit_idx, raw_exit_price, reason)."""
    j = i0
    n = len(m.src_ts)
    while j < n and m.src_sess[j] == sess:
        hi, lo = m.src_h[j], m.src_l[j]
        if side == 1:
            if lo <= stop:
                return j, min(stop, m.src_o[j]) if j > i0 else stop, "stop"
            if hi >= target + TICK:
                return j, target, "target"
        else:
            if hi >= stop:
                return j, max(stop, m.src_o[j]) if j > i0 else stop, "stop"
            if lo <= target - TICK:
                return j, target, "target"
        j += 1
    return j - 1, m.src_c[j - 1], "session_end"


def run(m: Market, cfg: Config, audit: bool = False):
    b = m.b
    st = m.struct[cfg.ms_level]
    dev, prev = m.profiles[cfg.profile]
    h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
    sess = b["session"].to_numpy()
    vol, ma = m.vol, m.ma[cfg.vol_ma]
    trend = st["trend"].to_numpy()
    side = 1 if cfg.side == "long" else -1
    lvl = st["L" if side == 1 else "H"].to_numpy()
    Tm = st["T_up" if side == 1 else "T_dn"].to_numpy()
    p_vah, p_val = prev["prev_vah"].to_numpy(), prev["prev_val"].to_numpy()
    d_vah, d_val = dev["dev_vah"].to_numpy(), dev["dev_val"].to_numpy()
    D = cfg.distance_pts
    slip = cfg.slip_ticks * TICK

    trades, rows = [], []
    n = len(b)
    t = 1
    state = None  # per-session setup state
    while t < n:
        s = sess[t]
        if state is None or state["sess"] != s:
            state = {
                "sess": s,
                "armed": False,
                "dead": False,
                "done": False,
                "last_win": False,
                "n_trades": 0,
                "busy_until": None,
                "beyond": False,
            }
        # R-VP-3 "comes BACK into the value area": price must first have CLOSED beyond the
        # previous-session VAH (long) / VAL (short) earlier in this session.
        if t >= 1 and sess[t - 1] == s and not np.isnan(p_vah[t]):
            if (c[t - 1] > p_vah[t]) if side == 1 else (c[t - 1] < p_val[t]):
                state["beyond"] = True
        if state["dead"] or state["done"] or np.isnan(p_vah[t]):
            t += 1
            continue
        if state["busy_until"] is not None and m.bar_end[t] <= state["busy_until"]:
            t += 1
            continue
        level_va = p_vah[t] if side == 1 else p_val[t]
        # arming: pullback touch into previous-session VA (R-VP-3) with intact structure
        if not state["armed"]:
            touch = l[t] <= p_vah[t] if side == 1 else h[t] >= p_val[t]
            if state["beyond"] and trend[t] == side and not np.isnan(lvl[t]) and touch:
                tgt = Tm[t]
                room = (tgt > level_va) if side == 1 else (tgt < level_va)
                if room:
                    state.update(
                        armed=True,
                        L=lvl[t],
                        T=tgt,
                        arm_ts=b.index[t],
                        Lk=int(st["Lk" if side == 1 else "Hk"].iat[t]),
                    )
        if not state["armed"]:
            t += 1
            continue
        L, T = state["L"], state["T"]
        # invalidation (R-MS-5, S-6)
        if cfg.invalidation == "wick":
            broken = l[t] < L if side == 1 else h[t] > L
        else:
            broken = c[t] < L if side == 1 else c[t] > L
        if broken:
            state["dead"] = True
            if audit:
                rows.append({"ts": b.index[t], "event": "invalidated", "level": L})
            t += 1
            continue
        # MS target already touched -> no new trades, setup over (R-EX-4)
        if (h[t] >= T) if side == 1 else (l[t] <= T):
            state["done"] = True
            if audit:
                rows.append({"ts": b.index[t], "event": "ms_target_reached", "level": T})
            t += 1
            continue
        # trigger (R-TG-1..4, R-PE-1..3)
        eng = (
            (h[t] > h[t - 1] and c[t] > h[t - 1])
            if side == 1
            else (l[t] < l[t - 1] and c[t] < l[t - 1])
        )
        eng_dist = (c[t] - h[t - 1]) if side == 1 else (l[t - 1] - c[t])
        va_dist = (c[t] - p_vah[t]) if side == 1 else (p_val[t] - c[t])
        cont = cfg.allow_continuation and state["last_win"]
        need_va = cfg.distance_rule in ("both", "va_only")
        need_eng = cfg.distance_rule in ("both", "eng_only")
        va_ok = (va_dist >= D) if (need_va and not cont) else (va_dist > 0)
        eng_ok = (eng_dist >= D) if need_eng else True
        vol_fall = vol[t] < vol[t - 1]
        vol_low = (not np.isnan(ma[t])) and vol[t] < ma[t]
        if cfg.trend_test == "a":
            tr_ok = d_val[t] > p_vah[t] if side == 1 else d_vah[t] < p_val[t]
        else:
            tr_ok = (
                (d_vah[t] > p_vah[t] and d_val[t] > p_val[t])
                if side == 1
                else (d_vah[t] < p_vah[t] and d_val[t] < p_val[t])
            )
        room_ok = c[t] < T if side == 1 else c[t] > T
        passed = eng and eng_ok and va_ok and (vol_fall or vol_low) and tr_ok and room_ok
        if audit and eng:
            rows.append(
                {
                    "ts": b.index[t],
                    "event": "candidate",
                    "kind": "cont" if cont else "initial",
                    "close": c[t],
                    "prev_extreme": h[t - 1] if side == 1 else l[t - 1],
                    "eng_dist": eng_dist,
                    "va_dist": va_dist,
                    "prev_vah": p_vah[t],
                    "prev_val": p_val[t],
                    "dev_vah": d_vah[t],
                    "dev_val": d_val[t],
                    "vol": vol[t],
                    "vol_prev": vol[t - 1],
                    "vol_ma_value": ma[t],
                    "vol_fall": vol_fall,
                    "vol_below_ma": vol_low,
                    "eng_ok": eng_ok,
                    "va_ok": va_ok,
                    "trend_ok": tr_ok,
                    "room_ok": room_ok,
                    "struct_level": L,
                    "struct_target": T,
                    "passed": passed,
                }
            )
        if passed:
            stop = l[t] if side == 1 else h[t]
            i0 = np.searchsorted(m.src_ts, m.bar_end[t])
            if i0 < len(m.src_ts) and m.src_sess[i0] == s:
                raw_entry = m.src_o[i0]
                entry = raw_entry + side * slip
                risk = (entry - stop) * side
                if risk >= TICK:
                    tgt2 = entry + side * cfg.target_r * risk
                    eff_tgt = min(tgt2, T) if side == 1 else max(tgt2, T)
                    j, raw_exit, why = _simulate_exit(m, i0, side, stop, eff_tgt, s)
                    exit_fill = raw_exit - side * slip if why != "target" else raw_exit
                    pnl_pts = (exit_fill - entry) * side - cfg.commission_pts
                    gross_pts = (raw_exit - raw_entry) * side
                    trades.append(
                        {
                            "signal_ts": b.index[t],
                            "entry_ts": pd.Timestamp(m.src_ts[i0]),
                            "exit_ts": pd.Timestamp(m.src_ts[j]),
                            "session": s,
                            "side": cfg.side,
                            "kind": "continuation" if cont else "initial",
                            "seq_in_setup": state["n_trades"] + 1,
                            "entry": entry,
                            "stop": stop,
                            "target": eff_tgt,
                            "target_is_ms": eff_tgt != tgt2,
                            "exit": exit_fill,
                            "exit_reason": why,
                            "risk_pts": risk,
                            "R_net": pnl_pts / risk,
                            "R_gross": gross_pts / max((raw_entry - stop) * side, TICK),
                            "eng_dist": eng_dist,
                            "va_dist": va_dist,
                            "prev_vah": p_vah[t],
                            "prev_val": p_val[t],
                            "dev_vah": d_vah[t],
                            "dev_val": d_val[t],
                            "struct_level": L,
                            "struct_target": T,
                            "struct_candle_ts": b.index[state["Lk"]]
                            if state["Lk"] >= 0
                            else pd.NaT,
                            "arm_ts": state["arm_ts"],
                            "vol": vol[t],
                            "vol_prev": vol[t - 1],
                            "vol_ma_value": ma[t],
                            "vol_fall": vol_fall,
                            "vol_below_ma": vol_low,
                            "atr_pct": m.atr_pct[t],
                        }
                    )
                    state["n_trades"] += 1
                    state["busy_until"] = m.src_ts[j]
                    state["last_win"] = why == "target"
                    if why == "target" and eff_tgt == T:
                        state["done"] = True
                    t += 1
                    continue
        t += 1
    tr = pd.DataFrame(trades)
    if len(tr):
        tr["config"] = cfg.key()
        for k, v in asdict(cfg).items():
            tr[k] = v
    return tr, pd.DataFrame(rows)
