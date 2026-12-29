"""What the backtest says about a setup like today's, sized to how much data there is.

``like`` finds the past breakouts most like a live setup (same chart pattern, stock type, market type
and signals) and returns their average next to a *shrunk* average: the fewer the trades, the closer it
is pulled to the average of every breakout (random-effects shrinkage; the strength is estimated from
how much the groups really differ). Which group is used never depends on how well it did: the most
specific group with MIN_N trades wins; ties go to one that keeps the chart pattern, then to more trades.

``rank`` turns that into the desk's order: half setup strength today, half history. ``check`` replays
the order on past years using only trades already closed, so the page can say whether it helped.
"""

from __future__ import annotations

import itertools
import json
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from canslim.finder import FACTORS, SPLIT, interval
from canslim.markets import MARKETS

T = dict[str, Any]
Cell = tuple[str | None, str | None, tuple[str, ...]]
MIN_N, MIN_EACH = 40, 15
SIGNALS = tuple(k for k in FACTORS if k != "above")  # nearly every breakout meets "above"


def on(t: T) -> list[str]:
    """Signals a past trade met, plus its market type."""
    return [k for k in SIGNALS if FACTORS[k][1](t)] + ([f"mkt:{t['mkt']}"] if t.get("mkt") else [])


def cells(pattern: str | None, sector: str | None, signals: Iterable[str]) -> list[Cell]:
    s = [None] + ([sector] if sector and sector != "Other" else [])
    p = [None] + ([pattern] if pattern else [])
    sig = sorted(signals)
    cs = [(), *((a,) for a in sig), *itertools.combinations(sig, 2)]
    return [(a, b, c) for a in p for b in s for c in cs]


def size(c: Cell) -> int:
    return (c[0] is not None) + (c[1] is not None) + len(c[2])


def label(c: Cell) -> str:
    out = [c[1] or "", (c[0] or "").replace("-", " ")]
    for k in c[2]:
        out.append(f"{MARKETS[k[4:]][0].lower()} market" if k.startswith("mkt:") else FACTORS[k][0])
    return ", ".join(x for x in out if x) or "Every breakout"


class Evidence:
    """Group averages of past breakouts, shrunk toward the overall average."""

    def __init__(self, trades: list[T]) -> None:
        self.trades = trades
        r = np.array([100 * t["exits"]["h8"] for t in trades])
        early = np.array([str(t["entry_date"]) < SPLIT for t in trades])
        groups: dict[Cell, list[int]] = defaultdict(list)
        for i, t in enumerate(trades):
            for c in cells(t["base"], t.get("sector"), on(t)):
                groups[c].append(i)
        self.groups = {c: np.array(v) for c, v in groups.items()
                       if len(v) >= MIN_N and min(early[v].sum(), (~early[v]).sum()) >= MIN_EACH}
        self.r, self.early = r, early
        self.mean = float(r.mean()) if r.size else 0.0
        self.k = self._strength()
        self._past = np.sort([self.expected(c) for c in map(self.pick_trade, trades)]) if trades else np.array([0.0])

    def _strength(self) -> float:
        """Trades a group needs before its own average counts as much as the overall one."""
        if not self.groups:
            return 1e9
        n = np.array([v.size for v in self.groups.values()])
        m = np.array([self.r[v].mean() for v in self.groups.values()])
        real = float(np.average((m - self.mean) ** 2 - self.r.var() / n, weights=n))
        return float(self.r.var() / max(real, 0.05))

    def pick(self, pattern: str | None, sector: str | None, signals: Iterable[str]) -> Cell:
        ok = [c for c in cells(pattern, sector, signals) if c in self.groups]
        return max(ok, key=lambda c: (size(c), c[0] is not None, self.groups[c].size, str(c)), default=(None, None, ()))

    def pick_trade(self, t: T) -> Cell:
        return self.pick(t["base"], t.get("sector"), on(t))

    def expected(self, c: Cell) -> float:
        v = self.groups.get(c)
        if v is None:
            return self.mean
        return self.mean + v.size / (v.size + self.k) * (float(self.r[v].mean()) - self.mean)

    def percentile(self, x: float) -> int:
        """Where an expected return sits among all past breakouts' expected returns, 0 to 100."""
        lo, hi = np.searchsorted(self._past, x, "left"), np.searchsorted(self._past, x, "right")
        return round(100 * (lo + hi) / 2 / self._past.size)

    def like(self, pattern: str | None, sector: str | None, signals: Iterable[str]) -> T:
        c = self.pick(pattern, sector, signals)
        v = self.groups.get(c, np.arange(self.r.size))
        r, e = self.r[v], self.early[v]
        x = self.expected(c)
        mean = lambda a: round(float(a.mean()), 2) if a.size else None  # noqa: E731
        return {"like": label(c), "n": int(v.size), "avg": mean(r), "win": round(100 * float((r > 0).mean()), 1) if r.size else None,
                "n1": int(e.sum()), "avg1": mean(r[e]), "n2": int((~e).sum()), "avg2": mean(r[~e]),
                "expected": round(x, 2), "score": self.percentile(x), **interval([self.trades[i] for i in v])}


def blend(setup: float, history: float) -> float:
    """The desk's order: half how strong the setup is today, half how setups like it did."""
    return round((setup + history) / 2, 1)


def check(trades: list[T], first: int = 2020) -> list[T]:
    """Did the order help on trades it had not seen? Each year is ranked with earlier closed trades only,
    and breakouts are compared only with others from the same month."""
    ts = sorted(trades, key=lambda t: (str(t["entry_date"]), t["symbol"]))
    cols: dict[str, list[float]] = {"setup": [], "history": [], "both": [], "ret": []}
    month: list[str] = []
    years = sorted({int(str(t["entry_date"])[:4]) for t in ts if int(str(t["entry_date"])[:4]) >= first})
    for y in years:
        ev = Evidence([t for t in ts if str(t["exit_date"]) < f"{y}-01-01"])
        for t in (t for t in ts if str(t["entry_date"]).startswith(str(y))):
            s, h = 10.0 * t["score"], float(ev.percentile(ev.expected(ev.pick_trade(t))))
            for k, v in (("setup", s), ("history", h), ("both", blend(s, h)), ("ret", 100 * t["exits"]["h8"])):
                cols[k].append(v)
            month.append(str(t["entry_date"])[:7])
    r, m = np.array(cols["ret"]), np.array(month)
    out: list[T] = []
    names = {"setup": "Setup strength today", "history": "Backtest history", "both": "Both, half and half (the desk's order)"}
    for k, name in names.items():
        x, top, bot = np.array(cols[k]), [], []
        for q in np.unique(m):
            j = np.flatnonzero(m == q)
            if j.size < 10:
                continue
            o = j[np.lexsort((j, -x[j]))]
            f = max(2, j.size // 5)
            top.append(r[o[:f]].mean())
            bot.append(r[o[-f:]].mean())
        d = np.array(top) - np.array(bot)
        sd = float(d.std(ddof=1)) if d.size > 2 else 0.0
        t = float(d.mean()) / sd * d.size**0.5 if sd else 0.0
        out.append({"id": k, "order": name, "months": int(d.size), "trades": int(r.size), "top": round(float(np.mean(top)), 2),
                    "bottom": round(float(np.mean(bot)), 2), "gap": round(float(d.mean()), 2), "t": round(t, 1),
                    "from": f"{years[0]}", "verdict": "helped" if t >= 2 else ("hurt" if t <= -2 else "no clear difference")})
    return out


def load_trades(out_dir: Path) -> list[T]:
    f = out_dir / "backtest_trades.json"
    ts = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    return ts if ts and "exits" in ts[0] and "mkt" in ts[0] else []
