"""Strategy A on ES, an independent market test. PREREGISTRATION_ES.md.

cd quant-stack
python -m strategies.gianluca_15m.es_test
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import batch2 as B
from . import data as D
from .exits import EXITS, XM
from .momentum import MMarket, summarize_periods
from .strategy import TICK

SRC = Path("data/raw/hf_es_msj21/es_continuous_1m.parquet")
OUT = Path("docs/strategies/gianluca-15m/results/es_test")
COMM = 0.09
THR_TICKS = 13
N_DRAWS = 200
SEED = 20261231
CELLS = {  # name: (side, filter, exit, threshold ticks)
    "A_primary": ("long", "cz", "T3", THR_TICKS),
    "B_va_b_1.5R": ("long", "va_b", "T1.5", THR_TICKS),
    "base_none_1.5R": ("long", "none", "T1.5", THR_TICKS),
    "A_unscaled_60t": ("long", "cz", "T3", 60),
    "A_short": ("short", "cz", "T3", THR_TICKS),
}


def load() -> list[XM]:
    es = pd.read_parquet(SRC)
    es = D.add_session(es[["open", "high", "low", "close", "volume", "instrument_id"]])
    xs = []
    for iid, g in es.groupby("instrument_id"):
        g = g.drop(columns="instrument_id").sort_index()
        if g["session"].nunique() < 5:
            continue
        xs.append(XM(MMarket(g, "15min", str(iid))))
    return xs


def trades(x: XM, side: str, filt: str, exit_code: str, thr: int, czs, slip_ticks=1.0):
    mm, b = x.mm, x.mm.b
    o, c = b["open"].to_numpy(), b["close"].to_numpy()
    lo, hi = b["low"].to_numpy(), b["high"].to_numpy()
    sess = b["session"].to_numpy()
    s = 1 if side == "long" else -1
    body, dirn = np.abs(c - o), np.sign(c - o)
    mn, slip = thr * TICK, slip_ticks * TICK
    mode, tr = EXITS[exit_code]
    cfg = B.BCfg("cz", side, filt, exit_code, cz_w=6, cz_mode="actual")
    rows, busy = [], -1
    for t in range(1, len(b)):
        if sess[t] != sess[t - 1] or x.bend[t] <= busy:
            continue
        if not (dirn[t] == s == dirn[t - 1] and body[t] >= mn and body[t - 1] >= mn):
            continue
        if not B._filt_ok(mm, filt, t, s, czs, cfg):
            continue
        i0 = np.searchsorted(x.ts, x.bend[t])
        if i0 >= len(x.ts) or x.ss[i0] != x.bsess[t]:
            continue
        stop = lo[t - 1] if s == 1 else hi[t - 1]
        risk = (x.o[i0] + s * slip - stop) * s
        if risk < TICK:
            continue
        j, fill, why, entry, r = x.trade(i0, s, risk, mode, tr, slip, COMM, mn)
        rows.append(
            {
                "session": sess[t],
                "t": t,
                "i0": i0,
                "risk_pts": risk,
                "R_net": r,
                "exit_reason": ("stop", "target", "session_end")[why],
                "segment": mm.label,
            }
        )
        busy = x.ts[min(j, len(x.ts) - 1)]
    return rows


def placebo(x: XM, rows, side, exit_code, thr, rng):
    mode, tr = EXITS[exit_code]
    s = 1 if side == "long" else -1
    out = np.full(len(rows), np.nan)
    for n_, rw in enumerate(rows):
        i_real = rw["i0"]
        off = x.ts[i_real] - x.ts[x.sess_first[np.searchsorted(x.sess_u, x.ss[i_real])]]
        si = rng.integers(len(x.sess_u))
        i0 = np.searchsorted(x.ts, x.ts[x.sess_first[si]] + off)
        if i0 >= len(x.ts) or x.ss[i0] != x.sess_u[si]:
            continue
        out[n_] = x.trade(i0, s, rw["risk_pts"], mode, tr, TICK, COMM, thr * TICK)[4]
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    xs = load()
    czs = [B.cz_structure(x.mm, 6, False) for x in xs]
    rng = np.random.default_rng(SEED)
    summ, allt = [], []
    for name, (side, filt, ex, thr) in CELLS.items():
        per = [(x, trades(x, side, filt, ex, thr, cz)) for x, cz in zip(xs, czs)]
        real = pd.DataFrame([r for _, rs in per for r in rs])
        if real.empty:
            summ.append({"cell": name, "n": 0})
            continue
        slip2 = pd.DataFrame(
            [
                r
                for x, cz in zip(xs, czs)
                for r in trades(x, side, filt, ex, thr, cz, slip_ticks=2.0)
            ]
        )
        draws = np.vstack(
            [
                np.concatenate([placebo(x, rs, side, ex, thr, rng) for x, rs in per])
                for _ in range(N_DRAWS)
            ]
        )
        means = np.nanmean(draws, axis=1)
        s = dict(summarize_periods(real))["all"]
        mean_r = s["expectancy_R"]
        summ.append(
            {
                "cell": name,
                "side": side,
                "filt": filt,
                "exit": ex,
                "thr_ticks": thr,
                **s,
                "R_slip2": slip2["R_net"].mean(),
                "C1_mean": means.mean(),
                "C1_p05": np.percentile(means, 5),
                "C1_p95": np.percentile(means, 95),
                "alpha": mean_r - means.mean(),
                "C1_p_value": (means >= mean_r).mean(),
            }
        )
        real["year"] = pd.to_datetime(real["session"]).dt.year
        allt.append(real.assign(cell=name))
    sm = pd.DataFrame(summ)
    prim = sm.set_index("cell").loc["A_primary"]
    verdict = (
        "confirms"
        if prim["R_slip2"] > 0 and prim["alpha"] > 0 and prim["C1_p_value"] < 0.05
        else "supports"
        if prim["alpha"] > 0
        else "contradicts"
    )
    sm.to_csv(OUT / "summary.csv", index=False)
    pd.concat(allt).to_csv(OUT / "trades.csv", index=False)
    (OUT / "meta.json").write_text(
        json.dumps(
            {
                "threshold_ticks": THR_TICKS,
                "commission_pts": COMM,
                "draws": N_DRAWS,
                "seed": SEED,
                "verdict": verdict,
                "windows": len(xs),
            },
            indent=2,
        )
    )
    print("verdict", verdict, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
