"""Lightweight OHLCV container used by the CAN SLIM engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np

from canslim.indicators import Arr


@dataclass(frozen=True)
class Bars:
    symbol: str
    dates: list[date]
    open: Arr
    high: Arr
    low: Arr
    close: Arr
    volume: Arr

    def __len__(self) -> int:
        return len(self.dates)

    def upto(self, n: int) -> Bars:
        """First ``n`` bars (for walk-forward tests)."""
        return Bars(
            self.symbol, self.dates[:n], self.open[:n], self.high[:n],
            self.low[:n], self.close[:n], self.volume[:n],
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
