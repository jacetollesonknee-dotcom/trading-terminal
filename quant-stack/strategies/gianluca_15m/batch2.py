"""Batch 2: earlier entry, ATR threshold, consolidation-zone structure, intraday momentum,
overnight vs day. PREREGISTRATION_BATCH2.md.

    cd quant-stack
    python -m strategies.gianluca_15m.batch2
"""

from __future__ import annotations

import itertools
import json
import multiprocessing as mp
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as D
from .exits import EXITS, XM
from .momentum import CUT, MMarket, summarize_periods
from .strategy import TICK

OUT = Path("docs/strategies/gianluca-15m/results/batch2_nq_fut_hf")
N_DRAWS = 100
SEED = 20261231
COMM = 0.225


@dataclass(frozen=True)
class BCfg:
    family: str  # "early" | "atr" | "cz"
    side: str
    filt: str = "none"  # none | struct | va_b | cz
    exit: str = "T1.5"
    k_atr: float = 0.0
    cz_w: int = 0
    cz_mode: str = ""  # actual | aligned
    cz_valid: bool = False
    slip_ticks: float = 1.0

    def key(self) -> str:
        return (
            f"{self.family}|{self.side}|filt={self.filt}|exit={self.exit}|k={self.k_atr:g}"
            f"|W={self.cz_w}|cz={self.cz_mode}|val={int(self.cz_valid)}|slip={self.slip_ticks:g}"
        )


# ── consolidation-zone structure ────────────────────────────────────────────
def _zones(valid_col: np.ndarray, lo: np.ndarray, hi: np.ndarray, w: int, kind: str):
    """Non-overlapping zones of 3 valid candles within w bars. Returns (first, end, level)."""
    out, last_end, idx = [], -1, []
    for k in np.flatnonzero(valid_col):
        idx = [i for i in idx if i > last_end and i > k - w] + [k]
        if len(idx) >= 3:
            f = idx[-3]
            lvl = lo[f : k + 1].min() if kind == "green" else hi[f : k + 1].max()
            out.append((f, k, lvl))
            last_end, idx = k, []
    return out


def cz_structure(mm: MMarket, w: int, validate: bool):
    """Per-bar actual and peripheral structure in {-1, 0, 1} (causal: completed bars only)."""
    b = mm.b
    o, h, l, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    body = np.abs(c - o)
    wick = np.maximum(h - np.maximum(o, c), np.minimum(o, c) - l)
    valid = body > wick
    green = _zones(valid & (c > o), l, h, w, "green")
    red = _zones(valid & (c < o), l, h, w, "red")
    n = len(b)
    va_lo, va_hi = mm.va_lo, mm.va_hi

    def layer_state(zones, side):
        """For each bar: does close sit beyond actual (layer 0) / peripheral (layer 1) zone."""
        ends = np.array([z[1] for z in zones]) if zones else np.array([], int)
        firsts = np.array([z[0] for z in zones]) if zones else np.array([], int)
        # validation bar index per zone
        okbar = np.full(len(zones), n + 1)
        for zi, (_f, e, lvl) in enumerate(zones):
            beyond = (c[e + 1 :] < lvl) if side == -1 else (c[e + 1 :] > lvl)
            hit = np.flatnonzero(beyond)
            if not len(hit):
                continue
            cb = e + 1 + hit[0]
            if not validate:
                okbar[zi] = cb
                continue
            for cand in (cb, cb + 1):
                if cand < n and not np.isnan(va_lo[cand]):
                    good = va_hi[cand] < lvl if side == -1 else va_lo[cand] > lvl
                    if good:
                        okbar[zi] = cand
                        break
        act, per = np.zeros(n, bool), np.zeros(n, bool)
        for t in range(n):
            z1 = np.searchsorted(ends, t) - 1  # most recent zone with end < t
            if z1 < 0:
                continue
            lvl1 = zones[z1][2]
            beyond1 = c[t] < lvl1 if side == -1 else c[t] > lvl1
            act[t] = beyond1 and okbar[z1] <= t
            z2 = np.searchsorted(ends, firsts[z1]) - 1
            if z2 >= 0:
                lvl2 = zones[z2][2]
                beyond2 = c[t] < lvl2 if side == -1 else c[t] > lvl2
                per[t] = beyond2 and okbar[z2] <= t
        return act, per

    sa, sp = layer_state(green, -1)
    la, lp = layer_state(red, 1)
    actual = np.where(sa & ~la, -1, np.where(la & ~sa, 1, 0))
    periph = np.where(sp & ~lp, -1, np.where(lp & ~sp, 1, 0))
    return actual, periph


# ── signals ─────────────────────────────────────────────────────────────────
def _filt_ok(mm, filt, t, side, czs=None, cfg=None) -> bool:
    if filt == "struct":
        return mm.trend[t] == side
    if filt == "va_b":
        dv, dh, pv, ph = mm.d_val[t], mm.d_vah[t], mm.p_val[t], mm.p_vah[t]
        if np.isnan(dv) or np.isnan(pv):
            return False
        return (dh > ph and dv > pv) if side == 1 else (dv < pv and dh < ph)
    if filt == "cz":
        act, per = czs
        return act[t] == side and (cfg.cz_mode == "actual" or per[t] == side)
    return True


def signals(x: XM, cfg: BCfg, czs=None, atr=None):
    """Yield (t, stop_bar) for each trigger at the close of bar t."""
    mm, b = x.mm, x.mm.b
    o, c = b["open"].to_numpy(), b["close"].to_numpy()
    sess = b["session"].to_numpy()
    side = 1 if cfg.side == "long" else -1
    body, dirn = np.abs(c - o), np.sign(c - o)
    for t in range(1, len(b)):
        if sess[t] != sess[t - 1]:
            continue
        if cfg.family == "early":
            if not (dirn[t] == side and body[t] >= 60 * TICK):
                continue
            sb = t
        else:
            mn = cfg.k_atr * atr[t] if cfg.family == "atr" else 60 * TICK
            if np.isnan(mn):
                continue
            if not (dirn[t] == side == dirn[t - 1] and body[t] >= mn and body[t - 1] >= mn):
                continue
            sb = t - 1
        if not _filt_ok(mm, cfg.filt, t, side, czs, cfg):
            continue
        yield t, sb


def atr20(b: pd.DataFrame) -> np.ndarray:
    pc = b["close"].shift(1)
    tr = np.maximum(b["high"] - b["low"], np.maximum((b["high"] - pc).abs(), (b["low"] - pc).abs()))
    return tr.rolling(20).mean().shift(2).to_numpy()  # through bar t-2


def real_trades(x: XM, cfg: BCfg, czs=None, atr=None):
    b = x.mm.b
    mode, tr = EXITS[cfg.exit]
    side = 1 if cfg.side == "long" else -1
    slip = cfg.slip_ticks * TICK
    lo, hi = b["low"].to_numpy(), b["high"].to_numpy()
    sess = b["session"].to_numpy()
    rows, busy = [], -1
    for t, sb in signals(x, cfg, czs, atr):
        if x.bend[t] <= busy:
            continue
        i0 = np.searchsorted(x.ts, x.bend[t])
        if i0 >= len(x.ts) or x.ss[i0] != x.bsess[t]:
            continue
        stop = lo[sb] if side == 1 else hi[sb]
        risk = (x.o[i0] + side * slip - stop) * side
        if risk < TICK:
            continue
        j, fill, why, entry, r = x.trade(i0, side, risk, mode, tr, slip, COMM, 60 * TICK)
        rows.append(
            {
                "session": sess[t],
                "t": t,
                "i0": i0,
                "risk_pts": risk,
                "entry": entry,
                "exit": fill,
                "exit_reason": ("stop", "target", "session_end")[why],
                "hold_min": j - i0 + 1,
                "R_net": r,
                "segment": x.mm.label,
            }
        )
        busy = x.ts[min(j, len(x.ts) - 1)]
    return rows


def placebo_c1(x: XM, rows, cfg: BCfg, rng) -> np.ndarray:
    mode, tr = EXITS[cfg.exit]
    side = 1 if cfg.side == "long" else -1
    slip = cfg.slip_ticks * TICK
    out = np.full(len(rows), np.nan)
    for n_, rw in enumerate(rows):
        i_real = rw["i0"]
        off = x.ts[i_real] - x.ts[x.sess_first[np.searchsorted(x.sess_u, x.ss[i_real])]]
        si = rng.integers(len(x.sess_u))
        i0 = np.searchsorted(x.ts, x.ts[x.sess_first[si]] + off)
        if i0 >= len(x.ts) or x.ss[i0] != x.sess_u[si]:
            continue
        out[n_] = x.trade(i0, side, rw["risk_pts"], mode, tr, slip, COMM, 60 * TICK)[4]
    return out


XS: list = []
CZ: dict = {}
ATR: list = []


def _work(cfg: BCfg):
    rng = np.random.default_rng([SEED, zlib.crc32(cfg.key().encode())])
    per = []
    for si, x in enumerate(XS):
        czs = CZ[(si, cfg.cz_w, cfg.cz_valid)] if cfg.filt == "cz" else None
        per.append((x, real_trades(x, cfg, czs, ATR[si])))
    real = pd.DataFrame([r for _, rs in per for r in rs])
    ctrl = None
    if cfg.slip_ticks == 1.0 and len(real):
        oos = (real["session"] >= CUT).to_numpy()
        ma, mo = [], []
        for _ in range(N_DRAWS):
            v = np.concatenate([placebo_c1(x, rs, cfg, rng) for x, rs in per])
            ma.append(np.nanmean(v))
            mo.append(np.nanmean(v[oos]))
        ctrl = (np.array(ma), np.array(mo))
    return cfg, real, ctrl


# ── families 4 and 5: time-based ────────────────────────────────────────────
def time_based(m1: pd.DataFrame, segs: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    et = m1.index.tz_convert("America/New_York")
    df = m1.assign(hm=et.hour * 100 + et.minute, d=et.normalize().tz_localize(None))
    seg_of = {s: lab for lab, ss in segs.items() for s in ss}
    df["seg"] = df["session"].map(seg_of)
    df = df[df["seg"].notna()]

    def px(hm, col):
        g = df[df["hm"] == hm]
        return g.groupby("session")[[col, "seg"]].last()

    o0930, c0959 = px(930, "open"), px(959, "close")
    c1529, o1530, c1559 = px(1529, "close"), px(1530, "open"), px(1559, "close")
    o1500 = px(1500, "open")
    t = pd.DataFrame(
        {
            "o0930": o0930["open"],
            "c0959": c0959["close"],
            "o1500": o1500["open"],
            "c1529": c1529["close"],
            "o1530": o1530["open"],
            "c1559": c1559["close"],
            "seg": o0930["seg"],
        }
    ).dropna(subset=["o0930", "c1559", "seg"])
    t = t.sort_index()
    t["prev_c1559"] = t.groupby("seg")["c1559"].shift(1)
    t = t.dropna(subset=["prev_c1559"])
    t.index = pd.to_datetime(t.index)

    rows = []
    for slip_t in (1.0, 2.0):
        s = slip_t * TICK
        r1 = t["c0959"] / t["prev_c1559"] - 1
        r12 = t["c1529"] / t["o1500"] - 1
        sig = {
            "S1": np.sign(r1),
            "S2": np.where(np.sign(r1) == np.sign(r12), np.sign(r1), 0),
            "S3": np.where(r1 > 0, 1, 0),
            "B": np.ones(len(t)),
        }
        for name, sg in sig.items():
            sg = pd.Series(sg, index=t.index)
            ok = (sg != 0) & t["o1530"].notna() & t["c1559"].notna()
            g = t[ok]
            side = sg[ok]
            pts = side * (g["c1559"] - g["o1530"]) - 2 * s - COMM
            rows.append(
                pd.DataFrame(
                    {
                        "family": "intraday_mom",
                        "cell": name,
                        "slip_ticks": slip_t,
                        "session": g.index,
                        "pts": pts.values,
                        "bps": (pts / g["o1530"] * 1e4).values,
                    }
                )
            )
        on = t["o0930"] - t["prev_c1559"] - 2 * s - COMM
        day = t["c1559"] - t["o0930"] - 2 * s - COMM
        for name, pts, base in (("ON", on, t["prev_c1559"]), ("DAY", day, t["o0930"])):
            rows.append(
                pd.DataFrame(
                    {
                        "family": "overnight_day",
                        "cell": name,
                        "slip_ticks": slip_t,
                        "session": t.index,
                        "pts": pts.values,
                        "bps": (pts / base * 1e4).values,
                    }
                )
            )
    bh = (t["c1559"] / t["prev_c1559"] - 1) * 1e4
    return pd.concat(rows, ignore_index=True), pd.DataFrame(
        {"session": t.index, "bh_bps": bh.values}
    )


def tb_summary(tb: pd.DataFrame, bh: pd.DataFrame) -> pd.DataFrame:
    out = []
    rng = np.random.default_rng(SEED)
    for (fam, cell, sl), g in tb.groupby(["family", "cell", "slip_ticks"]):
        for per, h in (("all", g), ("IS", g[g.session < CUT]), ("OOS", g[g.session >= CUT])):
            x = h["bps"].to_numpy()
            n = len(x)
            if n < 2:
                continue
            boots = rng.choice(x, (2000, n)).mean(1)
            eq = np.cumsum(x) / 1e4
            dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()
            out.append(
                {
                    "family": fam,
                    "cell": cell,
                    "slip_ticks": sl,
                    "period": per,
                    "n": n,
                    "mean_bps": x.mean(),
                    "ci_lo": np.percentile(boots, 2.5),
                    "ci_hi": np.percentile(boots, 97.5),
                    "t_stat": x.mean() / (x.std(ddof=1) / np.sqrt(n)),
                    "hit_rate": (x > 0).mean(),
                    "sum_pct": x.sum() / 100,
                    "ann_sharpe_252": x.mean() / x.std(ddof=1) * np.sqrt(252),
                    "max_dd_pct_additive": dd * 100,
                }
            )
    for per, h in (("all", bh), ("IS", bh[bh.session < CUT]), ("OOS", bh[bh.session >= CUT])):
        x = h["bh_bps"].to_numpy()
        out.append(
            {
                "family": "overnight_day",
                "cell": "BUY_HOLD",
                "slip_ticks": 0.0,
                "period": per,
                "n": len(x),
                "mean_bps": x.mean(),
                "t_stat": x.mean() / (x.std(ddof=1) / np.sqrt(len(x))),
                "sum_pct": x.sum() / 100,
                "ann_sharpe_252": x.mean() / x.std(ddof=1) * np.sqrt(252),
            }
        )
    return pd.DataFrame(out)


def grid() -> list[BCfg]:
    g = []
    for s, f, e in itertools.product(["long", "short"], ["none", "struct", "va_b"], ["T1.5", "T3"]):
        g.append(BCfg("early", s, f, e))
        for k in (0.75, 1.0, 1.5):
            g.append(BCfg("atr", s, f, e, k_atr=k))
    for s, w, mode, v, e in itertools.product(
        ["long", "short"], [6, 12], ["actual", "aligned"], [False, True], ["T1.5", "T3"]
    ):
        g.append(BCfg("cz", s, "cz", e, cz_w=w, cz_mode=mode, cz_valid=v))
    return g


def main() -> int:
    m1 = D.add_session(D.load_hf_nq(D.Path("data/raw/hf_nq")))
    segs = D.quarterly_segments(m1["session"].unique())
    OUT.mkdir(parents=True, exist_ok=True)
    tb, bh = time_based(m1, segs)
    tb_summary(tb, bh).to_csv(OUT / "time_based_summary.csv", index=False)
    print("time-based done", flush=True)
    for lab, s in segs.items():
        XS.append(XM(MMarket(m1[m1["session"].isin(s)], "15min", lab)))
    for si, x in enumerate(XS):
        ATR.append(atr20(x.mm.b))
        for w, v in itertools.product([6, 12], [False, True]):
            CZ[(si, w, v)] = cz_structure(x.mm, w, v)
    print("markets built", flush=True)
    g = grid()
    assert len(g) == 80, len(g)
    jobs = g + [BCfg(**{**c.__dict__, "slip_ticks": 2.0}) for c in g]
    with mp.get_context("fork").Pool(4) as pool:
        res = pool.map(_work, jobs, chunksize=1)
    summ, trades = [], []
    for cfg, real, ctrl in res:
        for per, s in summarize_periods(real):
            row = {"config": cfg.key(), **cfg.__dict__, "period": per, **s}
            if ctrl is not None and per != "IS":
                m_ = ctrl[0] if per == "all" else ctrl[1]
                row.update(
                    {
                        "C1_mean": m_.mean(),
                        "C1_p95": np.percentile(m_, 95),
                        "C1_p_value": (m_ >= s["expectancy_R"]).mean(),
                    }
                )
            summ.append(row)
        if cfg.slip_ticks == 1.0 and len(real):
            trades.append(real.assign(config=cfg.key()))
    pd.DataFrame(summ).to_csv(OUT / "summary.csv", index=False)
    pd.concat(trades).to_csv(OUT / "trades.csv.gz", index=False)
    (OUT / ".gitignore").write_text("trades.csv.gz\n")
    (OUT / "meta.json").write_text(
        json.dumps(
            {"cut": str(CUT.date()), "cells": 80 + 6, "draws": N_DRAWS, "seed": SEED}, indent=2
        )
    )
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
