"""Lightweight OHLCV container used by the CAN SLIM engine."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

import numpy as np

from canslim.indicators import Arr


@dataclass(frozen=True)
class Bars:
    """Daily bars, oldest first.

    ``volume`` is NaN where the day's volume is unknown (Yahoo left the session blank). NaN never
    compares as higher or lower, so read averages with ``indicators.vol_sma`` / ``vol_mean``, which
    skip unknown days; a plain mean or sum over an unknown day is NaN.
    """

    symbol: str
    dates: list[date]
    open: Arr
    high: Arr
    low: Arr
    close: Arr
    volume: Arr
    restored: tuple[date, ...] = ()   # blank sessions whose prices were rebuilt from hourly bars
    missing: tuple[date, ...] = ()    # blank sessions that could not be rebuilt (no bar here)

    def __len__(self) -> int:
        return len(self.dates)

    def upto(self, n: int) -> Bars:
        """First ``n`` bars (for walk-forward tests)."""
        if n >= len(self):
            return self
        d = self.dates[:n]
        return replace(
            self, dates=d, open=self.open[:n], high=self.high[:n], low=self.low[:n],
            close=self.close[:n], volume=self.volume[:n],
            restored=tuple(x for x in self.restored if d and x <= d[-1]),
            missing=tuple(x for x in self.missing if d and x <= d[-1]),
        )

    @staticmethod
    def from_rows(symbol: str, rows: list[tuple[date, float, float, float, float, float]]) -> Bars:
        rows = sorted(rows, key=lambda r: r[0])
        return Bars(
            symbol,
            [r[0] for r in rows],
            np.array([r[1] for r in rows], dtype=float),
            np.array([r[2] for r in rows], dtype=float),
            np.array([r[3] for r in rows], dtype=float),
            np.array([r[4] for r in rows], dtype=float),
            np.array([r[5] for r in rows], dtype=float),
        )
