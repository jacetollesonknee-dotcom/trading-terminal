"""Setup probability model, fitted on the backtest's own trades.

Target: the breakout reaches +20% before the -7% stop (within 60 sessions).
Model: L2 logistic regression on the point-in-time setup features in
``features.py``. Validation is walk-forward: fit on the oldest 70% of trades,
score the newest 30% it never saw, and report discrimination (AUC), calibration
by quintile and the realized return per quintile. The production model is then
refit on all trades and saved to ``reports/canslim/model.json``.

Fundamentals (C, A) are not in the model because point-in-time EPS history is
not available for the backtest; they stay as hard gates instead.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from canslim.features import FEATURES

TARGET_HIT = "target"


def _xy(trades: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rows = [t for t in trades if t.get("feats")]
    x = np.array([[t["feats"][f] for f in FEATURES] for t in rows], dtype=float)
    y = np.array([1.0 if t["outcome"] == TARGET_HIT else 0.0 for t in rows])
    r = np.array([t.get("ret_fill", t["ret"]) for t in rows])
    r2 = np.array([t.get("ret_oneil", t["ret"]) for t in rows])
    return x, y, r, r2


def _fit(x: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    from sklearn.linear_model import LogisticRegression  # noqa: PLC0415

    mu, sd = x.mean(0), x.std(0)
    sd[sd == 0] = 1.0
    m = LogisticRegression(C=0.5, max_iter=2000).fit((x - mu) / sd, y)
    return {"features": FEATURES, "mean": mu.tolist(), "std": sd.tolist(),
            "coef": m.coef_[0].tolist(), "intercept": float(m.intercept_[0])}


def predict(model: dict[str, Any], feats: dict[str, float]) -> float:
    z = model["intercept"]
    for f, mu, sd, w in zip(model["features"], model["mean"], model["std"], model["coef"], strict=True):
        z += w * (feats.get(f, mu) - mu) / sd
    return 1.0 / (1.0 + math.exp(-z))


def _auc(p: np.ndarray, y: np.ndarray) -> float:
    pos, neg = p[y == 1], p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    ranks = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def train(trades: list[dict[str, Any]], split: float = 0.7) -> dict[str, Any]:
    trades = sorted((t for t in trades if t.get("feats")), key=lambda t: t["entry_date"])
    x, y, r, r2 = _xy(trades)
    k = int(len(y) * split)
    m_tr = _fit(x[:k], y[:k])
    p_te = np.array([predict(m_tr, dict(zip(FEATURES, row, strict=True))) for row in x[k:]])
    y_te, r_te, r2_te = y[k:], r[k:], r2[k:]
    edges = np.quantile(p_te, [0.2, 0.4, 0.6, 0.8]).tolist()
    q = np.digitize(p_te, edges)
    buckets = []
    for b in range(5):
        sel = q == b
        if sel.sum() == 0:
            continue
        rr = r_te[sel]
        buckets.append({
            "quintile": b + 1, "n": int(sel.sum()),
            "pred_hit_pct": round(100 * float(p_te[sel].mean()), 1),
            "actual_hit_pct": round(100 * float(y_te[sel].mean()), 1),
            "avg_ret_pct": round(100 * float(rr.mean()), 2),
            "oneil_avg_ret_pct": round(100 * float(r2_te[sel].mean()), 2),
            "win_rate_pct": round(100 * float((rr > 0).mean()), 1),
        })
    # Platt calibration on the out-of-sample predictions: maps the raw model score
    # to the hit rate (and profit rate) actually observed on trades it never saw.
    from sklearn.linear_model import LogisticRegression  # noqa: PLC0415

    lg = np.log(np.clip(p_te, 1e-4, 1 - 1e-4) / (1 - np.clip(p_te, 1e-4, 1 - 1e-4))).reshape(-1, 1)
    c_hit = LogisticRegression(C=1.0).fit(lg, y_te)
    c_win = LogisticRegression(C=1.0).fit(lg, (r2_te > 0).astype(float))
    c_ret = np.polyfit(lg[:, 0], r2_te * 100, 1)  # linear fit of O'Neil-exit return on the logit
    model = _fit(x, y)  # production: all trades
    p_all = np.array([predict(model, dict(zip(FEATURES, row, strict=True))) for row in x])
    model.update({
        "trained_on": len(y), "base_rate_pct": round(100 * float(y.mean()), 1),
        "validation": {
            "train_n": k, "test_n": len(y) - k,
            "test_from": str(trades[k]["entry_date"]), "test_to": str(trades[-1]["entry_date"]),
            "auc": round(_auc(p_te, y_te), 3),
            "brier": round(float(np.mean((p_te - y_te) ** 2)), 4),
            "test_base_rate_pct": round(100 * float(y_te.mean()), 1),
            "quintiles": buckets, "quintile_edges": edges,
        },
        # production quintile edges + realized averages (all trades) for EV lookup
        "calibration": {"logit_range": [float(np.quantile(lg, 0.02)), float(np.quantile(lg, 0.98))],
                        "hit": [float(c_hit.coef_[0][0]), float(c_hit.intercept_[0])],
                        "win": [float(c_win.coef_[0][0]), float(c_win.intercept_[0])],
                        "ret": [float(c_ret[0]), float(c_ret[1])]},
        "ev_edges": np.quantile(p_all, [0.2, 0.4, 0.6, 0.8]).tolist(),
        "ev_by_quintile": [round(100 * float(r[np.digitize(p_all, np.quantile(p_all, [0.2, 0.4, 0.6, 0.8])) == b].mean()), 2)
                           for b in range(5)],
        "drivers": sorted(
            ({"feature": f, "weight": round(w, 3)} for f, w in zip(FEATURES, model["coef"], strict=True)),
            key=lambda d: -abs(d["weight"]))[:8],
    })
    return model


def calibrated(model: dict[str, Any], p: float) -> tuple[float, float, float]:
    """(P(+20% before -7%), P(profit), expected return % with O'Neil exits), out-of-sample calibrated."""
    lg = math.log(min(max(p, 1e-4), 1 - 1e-4) / (1 - min(max(p, 1e-4), 1 - 1e-4)))
    cal = model.get("calibration")
    if not cal:
        return p * 100, float("nan"), float("nan")
    lo, hi = cal.get("logit_range", [lg, lg])
    lg = min(max(lg, lo), hi)  # never extrapolate beyond what was validated
    sig = lambda a, b: 100 / (1 + math.exp(-(a * lg + b)))  # noqa: E731
    ret = cal["ret"][0] * lg + cal["ret"][1]
    return sig(*cal["hit"]), sig(*cal["win"]), ret


def expected_return(model: dict[str, Any], p: float) -> float:
    """Average realized return (%) of past breakouts in the same probability quintile."""
    q = int(np.digitize([p], model["ev_edges"])[0])
    return float(model["ev_by_quintile"][q])


def load(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path.exists() else None
