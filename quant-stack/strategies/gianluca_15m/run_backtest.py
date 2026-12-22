"""Run every pre-registered interpretation (PREREGISTRATION.md) on one dataset.

    cd quant-stack
    python -m strategies.gianluca_15m.run_backtest --dataset nq_fut_hf

A dataset is a list of single-contract Markets; trades never span two Markets.

Outputs go to docs/strategies/gianluca-15m/results/<dataset>/:
  grid_summary.csv           one row per (config, period all/IS/OOS) with all metrics
  trades_all.csv.gz          every trade of every config (config key in column `config`)
  trades_reference.csv       trades of the 16 pre-declared reference cells
  candidates_reference.csv.gz  candidate-signal audit for the reference cells
  breakdowns_reference.csv   by year / vol regime / session / kind / market regime / exit / period
  cost_stress.csv, benchmarks.csv, buy_and_hold.csv, monte_carlo.csv, equity_*.png, meta.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import multiprocessing as mp
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import metrics as M
from .datasets import BUILDERS
from .strategy import (
    TICK,
    Config,
    _simulate_exit,
    regime_label,
    run,
    session_label,
)

OUT = Path("docs/strategies/gianluca-15m/results")
IS_FRAC = 0.70

GRID = {
    "side": ["long", "short"],
    "ms_level": ["4a", "4b"],
    "invalidation": ["wick", "close"],
    "distance_rule": ["both", "va_only", "eng_only"],
    "distance_pts": [6.0, 1.5],
    "vol_ma": ["sma20", "ema20"],
    "trend_test": ["a", "b"],
    "profile": ["P1m", "P15m"],
    "allow_continuation": [True, False],
}

MARKETS: list = []  # set before forking workers
DAILY: pd.Series | None = None


def reference_cells() -> list[Config]:
    """Pre-declared rulebook-baseline family (PREREGISTRATION.md section 3)."""
    return [
        Config(side=side, ms_level=ms, vol_ma=vma, distance_pts=dpts)
        for side, ms, vma, dpts in itertools.product(
            ["long", "short"], ["4a", "4b"], ["sma20", "ema20"], [6.0, 1.5]
        )
    ]


def all_configs() -> list[Config]:
    keys = list(GRID)
    return [Config(**dict(zip(keys, v, strict=True))) for v in itertools.product(*GRID.values())]


def annotate(tr: pd.DataFrame) -> pd.DataFrame:
    if not len(tr):
        return tr
    tr = tr.sort_values("entry_ts").reset_index(drop=True)
    tr["year"] = tr["entry_ts"].dt.tz_convert("America/New_York").dt.year
    tr["vol_regime"] = [regime_label(p) for p in tr["atr_pct"]]
    tr["tsession"] = [session_label(t) for t in tr["entry_ts"]]
    # Market regime (C, research label only): PRIOR session close vs its 20-session SMA.
    sma = DAILY.rolling(20).mean()
    reg = np.where(sma < DAILY, "uptrend", np.where(sma > DAILY, "downtrend", "warmup"))
    reg = pd.Series(reg, index=DAILY.index).shift(1).fillna("warmup")
    tr["mkt_regime"] = reg.reindex(tr["session"]).to_numpy()
    return tr


def run_all(cfg: Config, audit: bool = False):
    trs, aus = [], []
    for m in MARKETS:
        tr, au = run(m, cfg, audit=audit)
        if len(tr):
            tr["segment"] = getattr(m, "segment", m.name)
            trs.append(tr)
        if audit and len(au):
            aus.append(au)
    tr = pd.concat(trs, ignore_index=True) if trs else pd.DataFrame()
    au = pd.concat(aus, ignore_index=True) if aus else pd.DataFrame()
    return annotate(tr), au


def _grid_worker(cfg: Config):
    tr, _ = run_all(cfg)
    return cfg, tr


def periods(tr: pd.DataFrame, cut):
    if not len(tr):
        return [("all", tr), ("IS", tr), ("OOS", tr)]
    return [("all", tr), ("IS", tr[tr.session < cut]), ("OOS", tr[tr.session >= cut])]


def benchmarks(cut, distance: float, cost: Config) -> pd.DataFrame:
    """Simple comparison strategies: same fills, stop at the signal bar's extreme, 2R target."""
    slip = cost.slip_ticks * TICK
    rows = []
    for m in MARKETS:
        b = m.b
        h, l, c = (b[x].to_numpy() for x in ("high", "low", "close"))
        sess = b["session"].to_numpy()
        pv = m.profiles["P1m"][1]["prev_vah"].to_numpy()
        pl = m.profiles["P1m"][1]["prev_val"].to_numpy()
        for name in ("bar_breakout", "prev_va_breakout"):
            for side in (1, -1):
                busy = None
                for t in range(1, len(b)):
                    if busy is not None and m.bar_end[t] <= busy:
                        continue
                    if sess[t - 1] != sess[t]:
                        continue
                    if name == "bar_breakout":
                        sig = (
                            (c[t] - h[t - 1] >= distance)
                            if side == 1
                            else (l[t - 1] - c[t] >= distance)
                        )
                    else:
                        if np.isnan(pv[t]):
                            continue
                        sig = (
                            (c[t] - pv[t] >= distance and c[t - 1] <= pv[t])
                            if side == 1
                            else (pl[t] - c[t] >= distance and c[t - 1] >= pl[t])
                        )
                    if not sig:
                        continue
                    i0 = np.searchsorted(m.src_ts, m.bar_end[t])
                    if i0 >= len(m.src_ts) or m.src_sess[i0] != sess[t]:
                        continue
                    stop = l[t] if side == 1 else h[t]
                    entry = m.src_o[i0] + side * slip
                    risk = (entry - stop) * side
                    if risk < TICK:
                        continue
                    tgt = entry + side * 2 * risk
                    j, raw, why = _simulate_exit(m, i0, side, stop, tgt, sess[t])
                    fill = raw - side * slip if why != "target" else raw
                    rows.append(
                        {
                            "bench": name,
                            "side": "long" if side == 1 else "short",
                            "session": sess[t],
                            "R_net": ((fill - entry) * side - cost.commission_pts) / risk,
                        }
                    )
                    busy = m.src_ts[min(j, len(m.src_ts) - 1)]
    bt = pd.DataFrame(rows)
    out = []
    for (bn, sd), g in bt.groupby(["bench", "side"]):
        for per, gg in periods(g, cut):
            out.append({"bench": bn, "side": sd, "period": per, **M.summarize(gg)})
    return pd.DataFrame(out)


def buy_and_hold(cut) -> pd.DataFrame:
    """Front-contract price return chained within single-contract segments (no roll gaps)."""
    rows = []
    for per in ("all", "IS", "OOS"):
        logs = []
        for m in MARKETS:
            d = m.b.groupby("session")["close"].last()
            if per == "IS":
                d = d[d.index < cut]
            elif per == "OOS":
                d = d[d.index >= cut]
            if len(d) > 1:
                logs.append(np.log(d).diff().dropna())
        if not logs:
            continue
        lr = pd.concat(logs).sort_index()
        eq = np.exp(lr.cumsum())
        dd = (eq / eq.cummax() - 1).min()
        yrs = max((lr.index[-1] - lr.index[0]).days / 365.25, 1e-9)
        rows.append(
            {
                "period": per,
                "sessions": len(lr),
                "total_return_pct": 100 * (eq.iloc[-1] - 1),
                "cagr_pct": 100 * (eq.iloc[-1] ** (1 / yrs) - 1),
                "max_dd_pct": 100 * dd,
                "note": "within-segment price return only; excludes expiry windows, roll "
                "gaps, overnight gap into each segment's first session; no costs",
            }
        )
    return pd.DataFrame(rows)


def equity_chart(tr: pd.DataFrame, title: str, path: Path, cut=None):
    fig, (a1, a2) = plt.subplots(
        2, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [3, 1]}
    )
    r = tr["R_net"].to_numpy()
    eq = np.cumsum(r)
    dd = eq - np.maximum.accumulate(np.r_[0, eq])[1:]
    x = tr["entry_ts"].dt.tz_convert("America/New_York")
    a1.plot(x, eq, lw=1.3, color="#1f4e79")
    a1.axhline(0, color="#999", lw=0.8)
    if cut is not None:
        xc = pd.Timestamp(cut).tz_localize("America/New_York")
        for ax in (a1, a2):
            ax.axvline(xc, color="#c77c00", lw=1, ls="--")
        a1.text(xc, a1.get_ylim()[1], " out-of-sample →", va="top", color="#c77c00", fontsize=9)
    a1.set_ylabel("Cumulative net R")
    a1.set_title(title, fontsize=9)
    a2.fill_between(x, dd, 0, color="#b23b3b", alpha=0.5, step="post")
    a2.set_ylabel("Drawdown (R)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main() -> int:
    global MARKETS, DAILY
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, choices=list(BUILDERS))
    ap.add_argument("--workers", type=int, default=max(1, mp.cpu_count()))
    a = ap.parse_args()
    built = BUILDERS[a.dataset]()
    MARKETS = built if isinstance(built, list) else [built]
    DAILY = pd.concat([m.b.groupby("session")["close"].last() for m in MARKETS]).sort_index()
    out = OUT / a.dataset
    out.mkdir(parents=True, exist_ok=True)

    sessions = np.sort(np.unique(np.concatenate([m.b["session"].unique() for m in MARKETS])))
    cut = pd.Timestamp(sessions[int(len(sessions) * IS_FRAC)])
    meta = {
        "dataset": a.dataset,
        "n_markets": len(MARKETS),
        "first_session": str(pd.Timestamp(sessions[0]).date()),
        "last_session": str(pd.Timestamp(sessions[-1]).date()),
        "n_sessions": len(sessions),
        "oos_from_session": str(cut.date()),
        "is_frac": IS_FRAC,
    }
    print(json.dumps(meta, indent=2), flush=True)

    cfgs = all_configs()
    with mp.get_context("fork").Pool(a.workers) as pool:
        res = pool.map(_grid_worker, cfgs, chunksize=4)
    summary, all_trades = [], []
    for cfg, tr in res:
        if len(tr):
            all_trades.append(tr.assign(config=cfg.key()))
        for per, g in periods(tr, cut):
            summary.append({"config": cfg.key(), **cfg.__dict__, "period": per, **M.summarize(g)})
    meta["n_configs_tested"] = len(cfgs)
    pd.DataFrame(summary).to_csv(out / "grid_summary.csv", index=False)
    if all_trades:
        pd.concat(all_trades).to_csv(out / "trades_all.csv.gz", index=False)
    print("grid done", flush=True)

    ref_tr, ref_aud, brk, mc = [], [], [], []
    for cfg in reference_cells():
        tr, au = run_all(cfg, audit=True)
        if len(au):
            ref_aud.append(au.assign(config=cfg.key()))
        if not len(tr):
            continue
        tr = tr.assign(config=cfg.key(), period=np.where(tr.session < cut, "IS", "OOS"))
        ref_tr.append(tr)
        for key in (
            "year",
            "vol_regime",
            "tsession",
            "kind",
            "mkt_regime",
            "exit_reason",
            "period",
        ):
            g = M.by_group(tr, key)
            g.insert(0, "group", key)
            g.insert(0, "config", cfg.key())
            brk.append(g.reset_index(names="value"))
        r = tr["R_net"].to_numpy()
        if len(r) >= 30:
            mc.append({"config": cfg.key(), "n": len(r), **M.monte_carlo(r, n_sims=10_000)})
        equity_chart(
            tr,
            f"{a.dataset}  {cfg.key()}  (net R, n={len(tr)})",
            out / f"equity_{cfg.side}_{cfg.ms_level}_{cfg.vol_ma}_{cfg.distance_pts:g}.png",
            cut=cut,
        )
    if ref_tr:
        pd.concat(ref_tr).to_csv(out / "trades_reference.csv", index=False)
    if ref_aud:
        pd.concat(ref_aud).to_csv(out / "candidates_reference.csv.gz", index=False)
    if brk:
        pd.concat(brk).to_csv(out / "breakdowns_reference.csv", index=False)
    pd.DataFrame(mc).to_csv(out / "monte_carlo.csv", index=False)
    print("reference done", flush=True)

    stress = []
    for cfg in reference_cells():
        for slip in (0.0, 1.0, 2.0):
            tr, _ = run_all(replace(cfg, slip_ticks=slip))
            for per, g in periods(tr, cut):
                stress.append(
                    {"config": cfg.key(), "slip_ticks": slip, "period": per, **M.summarize(g)}
                )
    pd.DataFrame(stress).to_csv(out / "cost_stress.csv", index=False)

    bench = pd.concat([benchmarks(cut, d, Config()).assign(distance_pts=d) for d in (6.0, 1.5)])
    bench.to_csv(out / "benchmarks.csv", index=False)
    buy_and_hold(cut).to_csv(out / "buy_and_hold.csv", index=False)
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print("all done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
