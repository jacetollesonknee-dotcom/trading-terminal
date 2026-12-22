"""Dual-class companies (Airbnb) tag EPS per share class, which SEC's facts file omits."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from canslim import run
from canslim.fundamentals import EdgarClient, _slim_facts


def _usd(vals: dict[str, float], unit: str = "USD") -> dict[str, Any]:
    items = [{"frame": k, "filed": "2026-11-05", "val": v} for k, v in vals.items()]
    return {"units": {unit: items}}


NI = {"CY2025Q1": 154e6, "CY2025Q2": 642e6, "CY2025Q3": 1374e6, "CY2025": 2511e6,
      "CY2026Q1": 160e6, "CY2026Q2": 816e6, "CY2026Q3": 1890e6}
SH = {"CY2025Q1": 640e6, "CY2025Q2": 630e6, "CY2025Q3": 620e6, "CY2025": 623e6,
      "CY2026Q1": 608e6, "CY2026Q2": 597e6, "CY2026Q3": 597e6}


def _client(tmp_path: Path, gaap: dict[str, Any], monkeypatch: Any) -> EdgarClient:
    e = EdgarClient(tmp_path)
    monkeypatch.setattr(e, "cik", lambda _s: 1)
    monkeypatch.setattr(e, "profile", lambda _s: ("Airbnb, Inc.", "Services", "7340"))
    monkeypatch.setattr(e, "next_earnings_estimate", lambda _s: (None, None))
    facts = _slim_facts({"facts": {"us-gaap": gaap}})
    monkeypatch.setattr(e, "_cached_json", lambda *_a, **_k: facts)
    return e


def test_eps_is_net_income_over_diluted_shares_when_not_reported(tmp_path, monkeypatch) -> None:
    gaap = {"NetIncomeLoss": _usd(NI),
            "WeightedAverageNumberOfDilutedSharesOutstanding": _usd(SH, "shares")}
    f = _client(tmp_path, gaap, monkeypatch).fundamentals("ABNB")
    assert not f.error and f.q_labels[-1] == "2026Q3"
    assert abs(f.q_eps[-1] - 1890 / 597) < 1e-3
    assert round(f.latest_eps_yoy) == round(((1890 / 597) / (1374 / 620) - 1) * 100)
    assert "diluted shares" in f.eps_basis


def test_reported_eps_is_never_replaced(tmp_path, monkeypatch) -> None:
    gaap = {"NetIncomeLoss": _usd(NI),
            "WeightedAverageNumberOfDilutedSharesOutstanding": _usd(SH, "shares"),
            "EarningsPerShareDiluted": _usd({"CY2025Q3": 1.0, "CY2026Q3": 1.5}, "USD/shares")}
    f = _client(tmp_path, gaap, monkeypatch).fundamentals("X")
    assert f.latest_eps_yoy == 50.0 and f.eps_basis == "GAAP"


def test_missing_shares_stays_unverified(tmp_path, monkeypatch) -> None:
    f = _client(tmp_path, {"NetIncomeLoss": _usd(NI)}, monkeypatch).fundamentals("X")
    assert f.error


def test_commodity_funds_are_not_stock_candidates() -> None:
    sic = {"USO": ["United States Oil Fund, LP", "Commodity Contracts Brokers & Dealers", "6221"],
           "NVDA": ["NVIDIA CORP", "Semiconductors & Related Devices", "3674"]}
    sic |= {"SPY": ["SPDR S&P 500 ETF TRUST", "", ""], "MAIN": ["Main Street Capital CORP", "", ""], "NTRS": ["NORTHERN TRUST CORP", "State Commercial Banks", "6022"]}  # noqa: E501
    assert run.is_fund("SPY", sic) and not run.is_fund("MAIN", sic) and not run.is_fund("NTRS", sic)
    assert run.is_fund("USO", sic) and not run.is_fund("NVDA", sic) and not run.is_fund("NEW", sic)
