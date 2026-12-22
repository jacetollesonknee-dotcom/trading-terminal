"""Sector and macro context: only values known before the breakout are used."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from canslim import context
from canslim.bars import Bars


def test_sector_ranges_put_specific_codes_before_broad_ones() -> None:
    assert context.sector_of("7372") == "Technology"
    assert context.sector_of("2834") == "Health care"
    assert context.sector_of("6022") == "Financials"
    assert context.sector_of("6798") == "Real estate"
    assert context.sector_of("1311") == "Energy"
    assert context.sector_of(None) == "Other"
    assert context.sector_of("") == "Other"


def test_macro_uses_the_session_before_the_breakout(monkeypatch) -> None:
    monkeypatch.setattr(context, "load_sic", lambda: {"X": ["X Corp", "Software", "7372"]})
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(260)]
    close = np.linspace(100.0, 200.0, 260)
    spx = Bars("^GSPC", days, close, close, close, close, np.ones(260))
    day = days[-1]
    # VIX jumps on the breakout day itself: that close was not known yet
    vix = [(d.isoformat(), 15.0) for d in days[:-1]] + [(day.isoformat(), 40.0)]
    rates = [(d.isoformat(), 5.0 - 0.01 * i) for i, d in enumerate(days)]
    t = {"symbol": "X", "entry_date": day.isoformat()}
    context.enrich([t], vix, rates, spx)
    assert t["vix"] == 15.0 and t["vix_calm"] is True
    assert t["rates_falling"] is True and t["spx_above200"] is True
    assert t["sector"] == "Technology"


def test_missing_macro_history_is_unknown(monkeypatch) -> None:
    monkeypatch.setattr(context, "load_sic", dict)
    d = [date(2025, 1, 1)]
    one = np.array([100.0])
    t = {"symbol": "X", "entry_date": "2025-01-01"}
    context.enrich([t], [], [], Bars("^GSPC", d, one, one, one, one, one))
    assert t["vix_calm"] is None and t["rates_falling"] is None and t["spx_above200"] is None
