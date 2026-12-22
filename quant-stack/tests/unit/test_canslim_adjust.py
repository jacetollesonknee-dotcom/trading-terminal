"""Splits and special dividends must not look like losses; notes and funds are not companies."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np

from canslim.bars import Bars
from canslim.data import adjust, drop_open_session
from canslim.meta_store import is_fund, load_sic

D = [date(2026, 11, 9) + timedelta(days=i) for i in range(6)]


def _bars(c: list[float], v: float = 100.0) -> Bars:
    a = np.array(c, dtype=float)
    return Bars("X", D[: len(a)], a, a * 1.01, a * 0.99, a, np.full(len(a), v))


def test_a_listed_but_unapplied_split_is_applied() -> None:
    b = adjust(_bars([76.0, 77.0, 78.73, 18.9, 18.7]), [(D[2], 4.0, None), (D[3], 4.0, None)])
    assert abs(b.close[2] - 78.73 / 4) < 1e-9 and b.close[3] == 18.9 and b.volume[0] == 400.0
    assert abs(b.high[0] - 76 * 1.01 / 4) < 1e-9


def test_an_already_applied_split_is_left_alone() -> None:
    raw = _bars([19.0, 19.2, 19.7, 18.9, 18.7])
    assert adjust(raw, [(D[3], 4.0, None)]) is raw


def test_reverse_split_and_real_crash() -> None:
    b = adjust(_bars([1.0, 1.0, 10.2]), [(D[2], 0.1, None)])
    assert abs(b.close[0] - 10.0) < 1e-9 and abs(b.volume[0] - 10.0) < 1e-9
    crash = _bars([51.0, 51.0, 4.5])
    assert adjust(crash, []) is crash


def test_only_special_dividends_are_adjusted() -> None:
    raw = _bars([28.0, 28.42, 17.15])
    assert abs(adjust(raw, [(D[2], None, 12.0)]).close[1] - 16.42) < 1e-9
    assert adjust(raw, [(D[2], None, 0.4)]) is raw


def test_unfinished_session_is_dropped() -> None:
    b = {"X": _bars([1.0, 2.0, 3.0])}                      # last bar 2026-11-11
    assert len(drop_open_session(b, datetime(2026, 11, 11, 17, 0, tzinfo=UTC))["X"]) == 2
    assert len(drop_open_session(b, datetime(2026, 11, 11, 21, 30, tzinfo=UTC))["X"]) == 3
    assert len(drop_open_session(b, datetime(2026, 11, 12, 17, 0, tzinfo=UTC))["X"]) == 3


def test_bank_issued_notes_are_not_companies() -> None:
    sic = load_sic()
    assert is_fund("GDXU", sic) and is_fund("FNGU", sic) and is_fund("DGP", sic)
    assert not is_fund("BMO", sic) and not is_fund("DB", sic) and not is_fund("NVDA", sic)
