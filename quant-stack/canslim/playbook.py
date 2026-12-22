"""The most profitable setups by chart pattern, market conditions and stock type.

A setup is a pattern and/or a sector plus up to two conditions. To be listed it needs MIN_N trades,
MIN_EACH in both 2018-2022 and since 2023, a profit in both periods, and a profit even without its
single best trade. Listed setups are the best of many tried, so their past returns flatter them:
``setup_meta`` says how many were tried and what the same search finds when returns are shuffled.
Returns are after costs, next-open entry, O'Neil's exits (exit ``h8`` in canslim.finder).
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np

from canslim.finder import FACTORS, SPLIT, interval

T = dict[str, Any]
MIN_N, MIN_EACH, SOLID, SHUFFLES = 40, 15, 100, 200
SKIP = {"above"}  # nearly every breakout meets it


def _pairs(ids: list[str], most: int) -> list[tuple[str, ...]]:
    return [c for k in range(most + 1) for c in itertools.combinations(ids, k)]


def candidates(trades: list[T]) -> list[tuple[str | None, str | None, tuple[str, ...], np.ndarray]]:
    base = np.array([t["base"] for t in trades])
    sect = np.array([t.get("sector") or "Other" for t in trades])
    cond = {k: np.array([bool(f(t)) for t in trades]) for k, (_, f) in FACTORS.items() if k not in SKIP}
    out = []
    every = np.ones(len(trades), dtype=bool)
    for p in [None, *sorted(set(base))]:
        for s in [None, *sorted(set(sect) - {"Other"})]:
            if p is None and s is None:
                continue
            m0 = (every if p is None else base == p) & (every if s is None else sect == s)
            if m0.sum() < MIN_N:
                continue
            for c in _pairs(list(cond), 2):
                m = np.logical_and.reduce([m0, *(cond[k] for k in c)])
                if m.sum() >= MIN_N:
                    out.append((p, s, c, m))
    return out


def passes(r: np.ndarray, early: np.ndarray) -> bool:
    """``r`` = the setup's returns; ``early`` marks the 2018-2022 ones."""
    a, b = r[early], r[~early]
    return bool(min(a.size, b.size) >= MIN_EACH and a.mean() > 0 and b.mean() > 0 and np.sort(r)[:-1].mean() > 0)


def row(p: str | None, s: str | None, c: tuple[str, ...], ts: list[T]) -> T:
    r = 100 * np.array([t["exits"]["h8"] for t in ts])
    e = np.array([str(t["entry_date"]) < SPLIT for t in ts])
    win, loss = r[r > 0], r[r <= 0]
    return {"id": "|".join([p or "any", s or "any", *c]), "pattern": p.replace("-", " ") if p else "Any pattern",
            "sector": s or "Any sector", "when": " + ".join(FACTORS[k][0] for k in c) or "Any time",
            "n": len(ts), "avg": round(float(r.mean()), 2), "n1": int(e.sum()), "avg1": round(float(r[e].mean()), 2),
            "n2": int((~e).sum()), "avg2": round(float(r[~e].mean()), 2), "win": round(100 * win.size / r.size, 1),
            "avg_win": round(float(win.mean()), 1) if win.size else None, "avg_loss": round(float(loss.mean()), 1) if loss.size else None,
            "strength": "solid" if len(ts) >= SOLID else "early lead", **interval(ts)}


def _distinct(found: list[tuple[float, Any]], n: int) -> list[Any]:
    """Highest average first, skipping a setup whose trades are mostly in one already listed."""
    out: list[Any] = []
    for _, x in sorted(found, key=lambda y: -y[0]):
        if all((x[3] & y[3]).sum() < 0.5 * min(x[3].sum(), y[3].sum()) for y in out):
            out.append(x)
        if len(out) == n:
            break
    return out


def best_in(trades: list[T], n: int = 3) -> tuple[list[T], int]:
    """The best distinct setups inside one set of trades (say, one type of market), and how many were tried."""
    if not trades:
        return [], 0
    r = np.array([t["exits"]["h8"] for t in trades])
    early = np.array([str(t["entry_date"]) < SPLIT for t in trades])
    cs = candidates(trades)
    found = [(float(r[x[3]].mean()), x) for x in cs if passes(r[x[3]], early[x[3]])]
    return [row(x[0], x[1], x[2], [t for t, k in zip(trades, x[3], strict=True) if k]) for x in _distinct(found, n)], len(cs)


def build(trades: list[T]) -> dict[str, list[T]]:
    empty: dict[str, list[T]] = {"setup_top": [], "setup_patterns": [], "setup_sectors": [], "setup_meta": []}
    if not trades:
        return empty
    r = np.array([t["exits"]["h8"] for t in trades])
    early = np.array([str(t["entry_date"]) < SPLIT for t in trades])
    cs = candidates(trades)
    found = [(float(r[x[3]].mean()), x) for x in cs if passes(r[x[3]], early[x[3]])]
    make = lambda x: row(x[0], x[1], x[2], [t for t, k in zip(trades, x[3], strict=True) if k])  # noqa: E731

    def best(i: int) -> list[T]:
        rows = []
        for g in sorted({x[i] for x in cs if x[i] and x[1 - i] is None}):
            mine = [y for y in found if y[1][i] == g and y[1][1 - i] is None]
            if mine:
                rows.append(make(max(mine, key=lambda y: y[0])[1]))
        return sorted(rows, key=lambda q: -q["avg"])

    top = [make(x) for x in _distinct(found, 6)]
    rng, null = np.random.default_rng(3), []
    for _ in range(SHUFFLES):
        z = r.copy()
        for h in (early, ~early):
            ix = np.where(h)[0]
            z[ix] = z[rng.permutation(ix)]
        got = [(float(z[x[3]].mean()), x) for x in cs if passes(z[x[3]], early[x[3]])]
        null.append([len(got), 100 * float(np.mean([z[x[3]].mean() for x in _distinct(got, 6)])) if got else 0.0])
    nu = np.array(null)
    seen = round(float(np.mean([q["avg"] for q in top])), 2) if top else None
    return {"setup_top": [{"rank": i, **q} for i, q in enumerate(top, 1)], "setup_patterns": best(0), "setup_sectors": best(1),
            "setup_meta": [{"tried": len(cs), "passed": len(found), "luck_passed": round(float(nu[:, 0].mean())),
                            "top_avg": seen, "luck_top_avg": round(float(nu[:, 1].mean()), 2),
                            "luck_beats": round(100 * float(np.mean(nu[:, 1] >= seen))) if top else None,
                            "min_n": MIN_N, "solid": SOLID}]}


def tables(out_dir: Path) -> dict[str, list[T]]:
    f = out_dir / "playbook.json"
    return build([]) | (json.loads(f.read_text()) if f.exists() else {})
