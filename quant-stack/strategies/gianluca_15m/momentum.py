"""Momentum scalp ("prop strategy") from the face-off video. PREREGISTRATION_MOMENTUM.md.

    cd quant-stack
    python -m strategies.gianluca_15m.momentum

Two consecutive same-direction bars, each >= 60 ticks; entry after the second closes; stop
at the first bar's far extreme; 1.5R target. Evaluated only on completed bars.
"""

from __future__ import annotations

import itertools
import json
import multiprocessing as mp
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

from . import data as D
from . import metrics as M
from . import profile as P
from .profile import _value_area
from .strategy import TICK, Market, _simulate_exit, structure

OUT = Path("docs/strategies/gianluca-15m/results/momentum_nq_fut_hf")
CUT = pd.Timestamp("2022-05-20")


@dataclass(frozen=True)
class MCfg:
    side: str = "short"
    tf: str = "15min"
    size: str = "body"  # "body" | "range"
    filt: str = "none"  # "none" | "struct" | "va_a" | "va_b" (session value areas)
    candle_va: bool = False
    min_ticks: int = 60
    target_r: float = 1.5
    slip_ticks: float = 1.0
    commission_pts: float = 0.225

    def key(self) -> str:
        return (
            f"{self.side}|{self.tf}|size={self.size}|filt={self.filt}|cva={int(self.candle_va)}"
            f"|min={self.min_ticks}t|slip={self.slip_ticks:g}"
        )


@njit(cache=True)
def _bar_va_kernel(grp, lo_t, hi_t, vol, n_bars, va_pct):
    """Per-bar value area from sub-bars. grp: bar index of each sub-bar (sorted)."""
    val = np.full(n_bars, np.nan)
    vah = np.full(n_bars, np.nan)
    i = 0
    n = grp.shape[0]
    while i < n:
        g = grp[i]
        j = i
        lo = lo_t[i]
        hi = hi_t[i]
        while j < n and grp[j] == g:
            lo = min(lo, lo_t[j])
            hi = max(hi, hi_t[j])
            j += 1
        hist = np.zeros(hi - lo + 1)
        for k in range(i, j):
            a = lo_t[k] - lo
            b = hi_t[k] - lo
            hist[a : b + 1] += vol[k] / (b - a + 1)
        _, a, b = _value_area(hist, va_pct)
        val[g] = (lo + a) * 0.25
        vah[g] = (lo + b) * 0.25
        i = j
    return val, vah


def bar_value_areas(src: pd.DataFrame, bars: pd.DataFrame, rule: str) -> tuple[np.ndarray, ...]:
    pos = pd.Series(np.arange(len(bars)), index=bars.index)
    key = src.index.floor(rule)
    g = pos.reindex(key).to_numpy()
    ok = ~np.isnan(g)
    return _bar_va_kernel(
        g[ok].astype(np.int64),
        np.round(src["low"].to_numpy()[ok] / TICK).astype(np.int64),
        np.round(src["high"].to_numpy()[ok] / TICK).astype(np.int64),
        src["volume"].to_numpy()[ok].astype(np.float64),
        len(bars),
        0.70,
    )


class MMarket:
    """Bars at one timeframe plus 1-minute source for fills (reuses Market's fill arrays)."""

    def __init__(self, src: pd.DataFrame, rule: str, label: str):
        b = D.resample(src, rule)
        self.b = b
        self.label = label
        self.va_lo, self.va_hi = bar_value_areas(src, b, rule)
        self.trend = structure(b, "4b")["trend"].to_numpy()
        dev, fin = P.developing_profiles(src, b, rule=rule)
        prev = P.previous_session_levels(b, fin)
        self.d_val, self.d_vah = dev["dev_val"].to_numpy(), dev["dev_vah"].to_numpy()
        self.p_val, self.p_vah = prev["prev_val"].to_numpy(), prev["prev_vah"].to_numpy()
        # borrow fill arrays without building profiles
        m = Market.__new__(Market)
        m.src_ts = src.index.to_numpy()
        m.src_o, m.src_h = src["open"].to_numpy(), src["high"].to_numpy()
        m.src_l, m.src_c = src["low"].to_numpy(), src["close"].to_numpy()
        m.src_sess = src["session"].to_numpy()
        self.fill = m
        self.bar_end = (b.index + pd.Timedelta(rule)).to_numpy()


def run_m(mm: MMarket, cfg: MCfg, threshold: bool = True) -> list[dict]:
    b = mm.b
    o, h, l, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    sess = b["session"].to_numpy()
    side = 1 if cfg.side == "long" else -1
    size = np.abs(c - o) if cfg.size == "body" else (h - l)
    mn = cfg.min_ticks * TICK if threshold else 0.0
    slip = cfg.slip_ticks * TICK
    m = mm.fill
    rows, busy = [], None
    for t in range(1, len(b)):
        if sess[t] != sess[t - 1]:
            continue
        if busy is not None and mm.bar_end[t] <= busy:
            continue
        d1, d2 = np.sign(c[t - 1] - o[t - 1]), np.sign(c[t] - o[t])
        if not (d1 == side and d2 == side and size[t - 1] >= mn and size[t] >= mn):
            continue
        if cfg.filt == "struct" and mm.trend[t] != side:
            continue
        if cfg.filt in ("va_a", "va_b"):
            dv, dh, pv, ph = mm.d_val[t], mm.d_vah[t], mm.p_val[t], mm.p_vah[t]
            if np.isnan(dv) or np.isnan(pv):
                continue
            if cfg.filt == "va_a":  # developing VA entirely beyond previous VA
                ok = dv > ph if side == 1 else dh < pv
            else:  # both edges shifted in the trade direction
                ok = (dh > ph and dv > pv) if side == 1 else (dv < pv and dh < ph)
            if not ok:
                continue
        if cfg.candle_va:
            if np.isnan(mm.va_lo[t]) or np.isnan(mm.va_lo[t - 1]):
                continue
            ok = mm.va_hi[t] < mm.va_lo[t - 1] if side == -1 else mm.va_lo[t] > mm.va_hi[t - 1]
            if not ok:
                continue
        i0 = np.searchsorted(m.src_ts, mm.bar_end[t])
        if i0 >= len(m.src_ts) or m.src_sess[i0] != sess[t]:
            continue
        stop = l[t - 1] if side == 1 else h[t - 1]
        entry = m.src_o[i0] + side * slip
        risk = (entry - stop) * side
        if risk < TICK:
            continue
        tgt = entry + side * cfg.target_r * risk
        j, raw, why = _simulate_exit(m, i0, side, stop, tgt, sess[t])
        fill = raw if why == "target" else raw - side * slip
        rows.append(
            {
                "signal_ts": b.index[t],
                "session": sess[t],
                "entry_ts": m.src_ts[i0],
                "exit_ts": m.src_ts[min(j, len(m.src_ts) - 1)],
                "entry": entry,
                "stop": stop,
                "target": tgt,
                "exit": fill,
                "exit_reason": why,
                "risk_pts": risk,
                "size1": size[t - 1],
                "size2": size[t],
                "R_gross": (fill - entry) * side / risk,
                "R_net": ((fill - entry) * side - cfg.commission_pts) / risk,
                "segment": mm.label,
            }
        )
        busy = m.src_ts[min(j, len(m.src_ts) - 1)]
    return rows


MK: dict = {}


def _work(args):
    cfg, thr = args
    rows = []
    for mm in MK[cfg.tf]:
        rows += run_m(mm, cfg, thr)
    return cfg, thr, pd.DataFrame(rows)


def summarize_periods(tr: pd.DataFrame):
    out = []
    for per, g in (
        ("all", tr),
        ("IS", tr[tr.session < CUT] if len(tr) else tr),
        ("OOS", tr[tr.session >= CUT] if len(tr) else tr),
    ):
        s = M.summarize(g)
        if len(g) > 100:
            r = np.sort(g["R_net"].to_numpy())[::-1]
            s["exp_ex_top1pct"] = r[max(1, len(r) // 100) :].mean()
        out.append((per, s))
    return out


def main() -> int:
    m1 = D.add_session(D.load_hf_nq(D.Path("data/raw/hf_nq")))
    segs = D.quarterly_segments(m1["session"].unique())
    for tf in ("15min", "5min"):
        MK[tf] = [MMarket(m1[m1["session"].isin(s)], tf, lab) for lab, s in segs.items()]
    print("markets built", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    axes = (
        ["long", "short"],
        ["15min", "5min"],
        ["body", "range"],
        ["none", "struct", "va_a", "va_b"],
        [False, True],
    )
    grid = [
        MCfg(side=a, tf=b, size=c, filt=d, candle_va=e)
        for a, b, c, d, e in itertools.product(*axes)
    ]
    jobs = [(g, True) for g in grid]
    jobs += [(g, False) for g in grid if g.filt == "none" and not g.candle_va]  # benchmark
    jobs += [(replace(g, slip_ticks=2.0), True) for g in grid]  # cost stress
    with mp.get_context("fork").Pool(4) as pool:
        res = pool.map(_work, jobs, chunksize=1)
    summ, trades = [], []
    for cfg, thr, tr in res:
        tag = "strategy" if thr else "benchmark_no_threshold"
        for per, s in summarize_periods(tr):
            summ.append({"config": cfg.key(), "kind": tag, **asdict(cfg), "period": per, **s})
        if thr and cfg.slip_ticks == 1.0 and len(tr):
            trades.append(tr.assign(config=cfg.key()))
    pd.DataFrame(summ).to_csv(OUT / "summary.csv", index=False)
    pd.concat(trades).to_csv(OUT / "trades.csv.gz", index=False)
    (OUT / "meta.json").write_text(
        json.dumps(
            {"cut": str(CUT.date()), "n_configs": len(grid), "segments": len(segs)}, indent=2
        )
    )
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
