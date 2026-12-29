"""Drift control and exit variants for the momentum strategy. PREREGISTRATION_EXITS_DRIFT.md.

cd quant-stack
python -m strategies.gianluca_15m.exits
"""

from __future__ import annotations

import itertools
import json
import multiprocessing as mp
import zlib
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

from . import data as D
from .momentum import CUT, MCfg, MMarket, _trigger_ok, summarize_periods
from .strategy import TICK

OUT = Path("docs/strategies/gianluca-15m/results/exits_drift_nq_fut_hf")
EXITS = {
    "T1.5": (0, 1.5),
    "T2": (0, 2.0),
    "T3": (0, 3.0),
    "HC": (1, 0.0),
    "TR60": (2, 0.0),
    "TRbar": (3, 0.0),
}
N_DRAWS = 200
SEED = 20261229


@njit(cache=True)
def _walk(ts, o, h, l, c, ss, i0, side, stop, tgt, bend, bh, bl, bsz, bdir, k0, mode, mn, tick):
    """Return (exit_idx, raw_price, reason 0=stop 1=target 2=session_end)."""
    n, nb = len(ts), len(bend)
    sess = ss[i0]
    k = k0
    j = i0
    while j < n and ss[j] == sess:
        while k < nb and bend[k] <= ts[j]:
            if (mode == 2 and bdir[k] == side and bsz[k] >= mn) or mode == 3:
                ns = bl[k] if side == 1 else bh[k]
                stop = max(stop, ns) if side == 1 else min(stop, ns)
            k += 1
        if side == 1:
            if l[j] <= stop:
                return j, (min(stop, o[j]) if j > i0 else stop), 0
            if mode == 0 and h[j] >= tgt + tick:
                return j, tgt, 1
        else:
            if h[j] >= stop:
                return j, (max(stop, o[j]) if j > i0 else stop), 0
            if mode == 0 and l[j] <= tgt - tick:
                return j, tgt, 1
        j += 1
    return j - 1, c[j - 1], 2


class XM:
    """Arrays for one contract window."""

    def __init__(self, mm: MMarket):
        f, b = mm.fill, mm.b
        self.mm = mm
        self.ts = f.src_ts.astype("datetime64[ns]").astype(np.int64)
        self.o, self.h, self.l, self.c = f.src_o, f.src_h, f.src_l, f.src_c
        self.ss = pd.to_datetime(f.src_sess).to_numpy().astype("datetime64[ns]").astype(np.int64)
        self.bend = mm.bar_end.astype("datetime64[ns]").astype(np.int64)
        self.bh, self.bl = b["high"].to_numpy(), b["low"].to_numpy()
        bo, bc = b["open"].to_numpy(), b["close"].to_numpy()
        self.bsz, self.bdir = np.abs(bc - bo), np.sign(bc - bo)
        self.bsess = (
            pd.to_datetime(b["session"]).to_numpy().astype("datetime64[ns]").astype(np.int64)
        )
        u, first = np.unique(self.ss, return_index=True)
        self.sess_u, self.sess_first = u, first

    def trade(self, i0, side, risk, mode, tgt_r, slip, comm, mn):
        entry = self.o[i0] + side * slip
        stop = entry - side * risk
        tgt = entry + side * tgt_r * risk if mode == 0 else 0.0
        k0 = np.searchsorted(self.bend, self.ts[i0], side="right")
        j, raw, why = _walk(
            self.ts,
            self.o,
            self.h,
            self.l,
            self.c,
            self.ss,
            i0,
            side,
            stop,
            tgt,
            self.bend,
            self.bh,
            self.bl,
            self.bsz,
            self.bdir,
            k0,
            mode,
            mn,
            TICK,
        )
        fill = raw if why == 1 else raw - side * slip
        return j, fill, why, entry, ((fill - entry) * side - comm) / risk


def real_trades(x: XM, cfg: MCfg, exit_code: str):
    mm, b = x.mm, x.mm.b
    mode, tr = EXITS[exit_code]
    o, c = b["open"].to_numpy(), b["close"].to_numpy()
    sess = b["session"].to_numpy()
    side = 1 if cfg.side == "long" else -1
    size = np.abs(c - o)
    mn, slip = cfg.min_ticks * TICK, cfg.slip_ticks * TICK
    rows, busy = [], -1
    for t in range(1, len(b)):
        if sess[t] != sess[t - 1] or x.bend[t] <= busy:
            continue
        if not _trigger_ok(mm, cfg, t, o, c, size, mn, side):
            continue
        i0 = np.searchsorted(x.ts, x.bend[t])
        if i0 >= len(x.ts) or x.ss[i0] != x.bsess[t]:
            continue
        stop = b["low"].iat[t - 1] if side == 1 else b["high"].iat[t - 1]
        risk = (x.o[i0] + side * slip - stop) * side
        if risk < TICK:
            continue
        j, fill, why, entry, r = x.trade(i0, side, risk, mode, tr, slip, cfg.commission_pts, mn)
        rows.append(
            {
                "session": sess[t],
                "i0": i0,
                "risk_pts": risk,
                "entry": entry,
                "exit": fill,
                "exit_reason": ("stop", "target", "session_end")[why],
                "hold_min": j - i0 + 1,
                "R_net": r,
                "segment": mm.label,
            }
        )
        busy = x.ts[min(j, len(x.ts) - 1)]
    return rows


def placebo(x: XM, rows: list[dict], cfg: MCfg, exit_code: str, rng, kind: str) -> np.ndarray:
    """One draw: R for each real trade's placebo copy."""
    mode, tr = EXITS[exit_code]
    side = 1 if cfg.side == "long" else -1
    mn, slip = cfg.min_ticks * TICK, cfg.slip_ticks * TICK
    out = np.full(len(rows), np.nan)
    for n_, rw in enumerate(rows):
        i_real = rw["i0"]
        s_real = x.ss[i_real]
        if kind == "C1":
            off = x.ts[i_real] - x.ts[x.sess_first[np.searchsorted(x.sess_u, s_real)]]
            si = rng.integers(len(x.sess_u))
            i0 = np.searchsorted(x.ts, x.ts[x.sess_first[si]] + off)
            if i0 >= len(x.ts) or x.ss[i0] != x.sess_u[si]:
                continue
        else:
            ks = np.flatnonzero(x.bsess == s_real)[:-1]
            if len(ks) == 0:
                continue
            i0 = np.searchsorted(x.ts, x.bend[ks[rng.integers(len(ks))]])
            if i0 >= len(x.ts) or x.ss[i0] != s_real:
                continue
        out[n_] = x.trade(i0, side, rw["risk_pts"], mode, tr, slip, cfg.commission_pts, mn)[4]
    return out


XS: list = []


def _work(args):
    cfg, ex = args
    rng = np.random.default_rng([SEED, zlib.crc32(cfg.key().encode()), list(EXITS).index(ex)])
    per_seg = [(x, real_trades(x, cfg, ex)) for x in XS]
    real = pd.DataFrame([r for _, rs in per_seg for r in rs])
    ctrl = {}
    if cfg.slip_ticks == 1.0:
        for kind in ("C1", "C2"):
            means_all, means_oos = [], []
            for _ in range(N_DRAWS):
                vals = np.concatenate([placebo(x, rs, cfg, ex, rng, kind) for x, rs in per_seg])
                means_all.append(np.nanmean(vals))
                oos = (real["session"] >= CUT).to_numpy()
                means_oos.append(np.nanmean(vals[oos]))
            ctrl[kind] = (np.array(means_all), np.array(means_oos))
    return cfg, ex, real, ctrl


def main() -> int:
    m1 = D.add_session(D.load_hf_nq(D.Path("data/raw/hf_nq")))
    segs = D.quarterly_segments(m1["session"].unique())
    XS.extend(XM(MMarket(m1[m1["session"].isin(s)], "15min", lab)) for lab, s in segs.items())
    print("markets built", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    grid = [
        MCfg(side=s, tf="15min", size="body", filt=f)
        for s, f in itertools.product(["long", "short"], ["none", "struct", "va_b"])
    ]
    jobs = [(g, e) for g in grid for e in EXITS]
    jobs += [(replace(g, slip_ticks=2.0), e) for g in grid for e in EXITS]
    with mp.get_context("fork").Pool(4) as pool:
        res = pool.map(_work, jobs, chunksize=1)
    summ, trades = [], []
    for cfg, ex, real, ctrl in res:
        key = f"{cfg.key()}|exit={ex}"
        for per, s in summarize_periods(real):
            row = {
                "config": key,
                "side": cfg.side,
                "filt": cfg.filt,
                "exit": ex,
                "slip_ticks": cfg.slip_ticks,
                "period": per,
                **s,
            }
            for kind, (ma, mo) in ctrl.items():
                if per == "IS":
                    continue
                m_ = ma if per == "all" else mo
                row[f"{kind}_mean"] = m_.mean()
                row[f"{kind}_p05"], row[f"{kind}_p95"] = np.percentile(m_, [5, 95])
                row[f"{kind}_p_value"] = (m_ >= s["expectancy_R"]).mean()
            summ.append(row)
        if cfg.slip_ticks == 1.0 and len(real):
            trades.append(real.assign(config=key))
    pd.DataFrame(summ).to_csv(OUT / "summary.csv", index=False)
    pd.concat(trades).to_csv(OUT / "trades.csv.gz", index=False)
    (OUT / "meta.json").write_text(
        json.dumps(
            {"cut": str(CUT.date()), "n_cells": 36, "draws": N_DRAWS, "seed": SEED}, indent=2
        )
    )
    (OUT / ".gitignore").write_text("trades.csv.gz\n")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
