"""Setup-quality sizing test. PREREGISTRATION_SIZING.md.

cd quant-stack
python -m strategies.gianluca_15m.sizing
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import batch2 as B
from . import data as D
from .exits import XM
from .momentum import CUT, MMarket

OUT = Path("docs/strategies/gianluca-15m/results/sizing_nq_fut_hf")
CFG = B.BCfg("cz", "long", "cz", "T3", cz_w=6, cz_mode="actual", cz_valid=False)
N_DRAWS = 100
SEED = 20261231
BONF = 2.394


def build() -> pd.DataFrame:
    m1 = D.add_session(D.load_hf_nq(D.Path("data/raw/hf_nq")))
    segs = D.quarterly_segments(m1["session"].unique())
    rng = np.random.default_rng(SEED)
    out = []
    for lab, s in segs.items():
        x = XM(MMarket(m1[m1["session"].isin(s)], "15min", lab))
        mm, b = x.mm, x.mm.b
        atr = B.atr20(b)
        czs = B.cz_structure(mm, CFG.cz_w, CFG.cz_valid)
        rows = B.real_trades(x, CFG, czs, atr)
        if not rows:
            continue
        o, c = b["open"].to_numpy(), b["close"].to_numpy()
        body = np.abs(c - o)
        draws = np.vstack([B.placebo_c1(x, rows, CFG, rng) for _ in range(N_DRAWS)])
        for n_, r in enumerate(rows):
            t = r["t"]
            va = B._filt_ok(mm, "va_b", t, 1)
            strong = (
                (not np.isnan(atr[t])) and body[t] >= 1.5 * atr[t] and body[t - 1] >= 1.5 * atr[t]
            )
            out.append(
                {**r, "VA": bool(va), "STRONG": bool(strong), "placebo_R": np.nanmean(draws[:, n_])}
            )
    df = pd.DataFrame(out).sort_values(["session", "i0"]).reset_index(drop=True)
    df["alpha"] = df["R_net"] - df["placebo_R"]
    df["n_tags"] = df["VA"].astype(int) + df["STRONG"].astype(int)
    return df


def boot_diff(a, b, rng, n=5000):
    if len(a) < 2 or len(b) < 2:
        return np.nan, np.nan
    d = rng.choice(a, (n, len(a))).mean(1) - rng.choice(b, (n, len(b))).mean(1)
    return np.percentile(d, 2.5), np.percentile(d, 97.5)


def analyze(df: pd.DataFrame) -> dict:
    rng = np.random.default_rng(SEED)
    res = {"groups": [], "rules": []}
    df = df.assign(
        group=np.select([df.VA & df.STRONG, df.VA, df.STRONG], ["both", "VA", "STRONG"], "none")
    )
    for per, g in (("all", df), ("IS", df[df.session < CUT]), ("OOS", df[df.session >= CUT])):
        for grp, h in g.groupby("group"):
            res["groups"].append(
                {
                    "period": per,
                    "group": grp,
                    "n": len(h),
                    "R": h.R_net.mean(),
                    "placebo_R": h.placebo_R.mean(),
                    "alpha": h.alpha.mean(),
                    "alpha_se": h.alpha.std(ddof=1) / np.sqrt(len(h)) if len(h) > 1 else np.nan,
                }
            )
    rules = {
        "S1": (lambda d: np.where(d.VA, 2, 1), lambda d: d.VA),
        "S2": (lambda d: np.where(d.STRONG, 2, 1), lambda d: d.STRONG),
        "S3": (lambda d: 1 + d.n_tags, lambda d: d.n_tags > 0),
    }
    for name, (wf, tagf) in rules.items():
        row = {"rule": name}
        for per, g in (("all", df), ("IS", df[df.session < CUT]), ("OOS", df[df.session >= CUT])):
            w = np.asarray(wf(g), dtype=float)
            w = w / w.mean()  # equal average risk to flat
            tag = tagf(g).to_numpy()
            a, b = g.alpha.to_numpy()[tag], g.alpha.to_numpy()[~tag]
            diff = a.mean() - b.mean()
            se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
            lo, hi = boot_diff(a, b, rng)
            sized, flat = w * g.R_net.to_numpy(), g.R_net.to_numpy()
            keep = np.argsort(sized)[: max(1, len(sized) - len(sized) // 100)]

            def dd(x):
                e = np.cumsum(x)
                return (np.maximum.accumulate(np.r_[0, e]) - np.r_[0, e]).max()

            row.update(
                {
                    f"{per}_n_tag": int(tag.sum()),
                    f"{per}_alpha_tag": a.mean(),
                    f"{per}_alpha_untag": b.mean(),
                    f"{per}_diff": diff,
                    f"{per}_diff_t": diff / se,
                    f"{per}_diff_lo": lo,
                    f"{per}_diff_hi": hi,
                    f"{per}_flat_mean": flat.mean(),
                    f"{per}_sized_mean": sized.mean(),
                    f"{per}_flat_sharpe": flat.mean() / flat.std(ddof=1),
                    f"{per}_sized_sharpe": sized.mean() / sized.std(ddof=1),
                    f"{per}_sized_sharpe_ex_top1": sized[keep].mean() / sized[keep].std(ddof=1),
                    f"{per}_flat_sharpe_ex_top1": np.sort(flat)[: len(keep)].mean()
                    / np.sort(flat)[: len(keep)].std(ddof=1),
                    f"{per}_flat_maxdd": dd(flat),
                    f"{per}_sized_maxdd": dd(sized),
                }
            )
        row["PASS"] = bool(
            row["OOS_diff_lo"] > 0
            and row["IS_diff"] > 0
            and row["IS_sized_sharpe"] > row["IS_flat_sharpe"]
            and row["OOS_sized_sharpe"] > row["OOS_flat_sharpe"]
            and row["OOS_sized_sharpe_ex_top1"] > row["OOS_flat_sharpe_ex_top1"]
            and abs(row["OOS_diff_t"]) > BONF
        )
        res["rules"].append(row)
    return res


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    df = build()
    df.to_csv(OUT / "trades_tagged.csv", index=False)
    res = analyze(df)
    pd.DataFrame(res["groups"]).to_csv(OUT / "groups.csv", index=False)
    pd.DataFrame(res["rules"]).to_csv(OUT / "rules.csv", index=False)
    (OUT / "meta.json").write_text(
        json.dumps(
            {"draws": N_DRAWS, "seed": SEED, "bonferroni": BONF, "n_trades": len(df)}, indent=2
        )
    )
    print("done", len(df), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
