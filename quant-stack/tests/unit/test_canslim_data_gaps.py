# ruff: noqa: E501
"""Sessions Yahoo's daily history leaves blank (2026-12-22, every symbol). No network."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from canslim import data, ledger, paper, run
from canslim.bars import Bars
from canslim.fundamentals import Fundamentals
from canslim.indicators import sma, up_down_volume_ratio, vol_mean, vol_sma
from canslim.market import analyze_index
from canslim.technicals import analyze_stock
from canslim.universe import is_liquid
from canslim.weekly import to_weekly

NY = ZoneInfo("America/New_York")
BLANK, NEXT = date(2026, 12, 22), date(2026, 12, 23)
NOW = datetime(2026, 12, 24, 1, 0, tzinfo=UTC)


def _days(n: int, last: date = NEXT) -> list[date]:
    out: list[date] = []
    d = last
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def _ts(d: date, h: int, m: int = 30) -> int:
    return int(datetime(d.year, d.month, d.day, h, m, tzinfo=NY).timestamp())


def _payload(ts: list[int], rows: list[tuple[Any, ...]], **meta: Any) -> dict[str, Any]:
    q = {k: [r[i] for r in rows] for i, k in enumerate(("open", "high", "low", "close", "volume"))}
    return {"timestamp": ts, "indicators": {"quote": [q]}, "meta": meta}


HOURS = [(100.0, 103.0, 99.5, 102.0, 5.0), (102.0, 102.5, 97.0, 98.0, 4.0), (98.0, 99.0, 96.5, 97.5, 6.0)]


def _hourly(d: date = BLANK, end: int = 16, **meta: Any) -> dict[str, Any]:
    """Three regular-session bars, with a pre-market bar before them and an after-hours bar after."""
    ts = [_ts(d, 8), _ts(d, 9), _ts(d, 10), _ts(d, 11), _ts(d, end, 0)]
    period = [{"start": _ts(d, 9), "end": _ts(d, end, 0)}]
    return _payload(ts, [(90.0, 200.0, 1.0, 90.0, 1.0), *HOURS, (50.0, 300.0, 2.0, 50.0, 1.0)], tradingPeriods=[period], **meta)


class FakeYahoo:
    """Daily closes per symbol; ``blank`` sessions have a row without values, ``absent`` ones no row."""

    def __init__(self, daily: dict[str, list[tuple[date, float]]], blank: set[date] | None = None,
                 absent: dict[str, set[date]] | None = None, hourly: Any = None, official: float | None = None) -> None:
        self.daily, self.blank, self.absent = daily, blank or set(), absent or {}
        self.hourly, self.official, self.calls = hourly, official, []

    def __enter__(self) -> FakeYahoo:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def _chart(self, symbol: str, *, period: str, interval: str, events: str | None, start: date | None = None) -> dict[str, Any]:
        self.calls.append((symbol, interval if start is None else "official"))
        if start is not None:
            return {"meta": {"chartPreviousClose": self.official}}
        if interval == "1h":
            if self.hourly is None:
                msg = "hourly down"
                raise RuntimeError(msg)
            return self.hourly(symbol) if callable(self.hourly) else self.hourly
        rows = [(d, c) for d, c in self.daily[symbol] if d not in self.absent.get(symbol, set())]
        return _payload([_ts(d, 9) for d, _ in rows],
                        [(None,) * 5 if d in self.blank else (c, c * 1.01, c * 0.99, c, 1_000_000) for d, c in rows])


def _use(monkeypatch: pytest.MonkeyPatch, y: FakeYahoo) -> FakeYahoo:
    monkeypatch.setattr(data, "YahooClient", lambda **_k: y)
    return y


def _flat(n: int = 80, px: float = 100.0) -> list[tuple[date, float]]:
    return [(d, px) for d in _days(n)]


def test_blank_session_is_rebuilt_from_hourly_bars(monkeypatch) -> None:
    y = _use(monkeypatch, FakeYahoo({"AAA": _flat(), "BBB": _flat()}, {BLANK}, hourly=_hourly()))
    b = data.fetch_many(["AAA", "BBB"], now=NOW)["AAA"]
    i = b.dates.index(BLANK)
    assert (b.open[i], b.high[i], b.low[i], b.close[i]) == (100.0, 103.0, 96.5, 97.5)  # regular session only
    assert math.isnan(b.volume[i]) and np.isfinite(np.delete(b.volume, i)).all()
    assert b.restored == (BLANK,) and b.missing == () and b.dates[-1] == NEXT
    assert sorted(y.calls) == [("AAA", "1d"), ("AAA", "1h"), ("BBB", "1d"), ("BBB", "1h")]  # hourly once each


def test_no_hourly_request_when_nothing_is_blank(monkeypatch) -> None:
    y = _use(monkeypatch, FakeYahoo({"AAA": _flat()}, hourly=_hourly()))
    assert data.fetch_many(["AAA"], now=NOW)["AAA"].restored == ()
    assert y.calls == [("AAA", "1d")]


def test_a_session_only_one_symbol_lacks_is_rebuilt(monkeypatch) -> None:
    y = _use(monkeypatch, FakeYahoo({s: _flat() for s in ("AAA", "BBB", "CCC")}, absent={"CCC": {BLANK}}, hourly=_hourly()))
    got = data.fetch_many(["AAA", "BBB", "CCC"], now=NOW)
    assert got["CCC"].restored == (BLANK,) and got["CCC"].close[-2] == 97.5
    assert got["AAA"].restored == () and ("AAA", "1h") not in y.calls


def test_stocks_and_indexes_fill_each_others_gaps(monkeypatch) -> None:
    _use(monkeypatch, FakeYahoo({"AAA": _flat()}, absent={"AAA": {BLANK}}, hourly=_hourly()))
    assert data.fetch_many(["AAA"], now=NOW)["AAA"].restored == ()               # nothing to compare with
    assert data.fetch_many(["AAA"], known=[BLANK], now=NOW)["AAA"].restored == (BLANK,)
    c = np.full(79, 100.0)
    ix = Bars("^GSPC", [d for d in _days(80) if d != NEXT], c, c, c, c, c)        # the index lags by one session
    _use(monkeypatch, FakeYahoo({}, hourly=_hourly(NEXT)))
    out = data.align({"^GSPC": ix}, _days(60), NOW)["^GSPC"]
    assert out.dates[-1] == NEXT and out.restored == (NEXT,) and math.isnan(out.volume[-1])


def test_only_recent_finished_sessions_are_rebuilt(monkeypatch) -> None:
    old, today = _days(80)[5], NEXT
    y = _use(monkeypatch, FakeYahoo({"AAA": _flat()}, {old, today}, hourly=_hourly(today)))
    during = datetime(2026, 12, 23, 18, 0, tzinfo=UTC)
    b = data.fetch_many(["AAA"], now=during)["AAA"]
    assert y.calls == [("AAA", "1d")] and b.restored == b.missing == ()           # too old, and still trading
    assert data.fetch_many(["AAA"], now=NOW)["AAA"].restored == (today,)


def test_half_day_ends_at_yahoos_closing_time(monkeypatch) -> None:
    _use(monkeypatch, FakeYahoo({"AAA": _flat()}, {BLANK}, hourly=_hourly(end=13)))
    assert data.fetch_many(["AAA"], now=NOW)["AAA"].close[-2] == 97.5             # not the 13:00 after-hours bar


@pytest.mark.parametrize(("official", "close"), [(97.55, 97.55), (100.0, 97.5), (None, 97.5), (90.0, 97.5)])
def test_index_takes_the_official_close_only_if_it_is_that_sessions(monkeypatch, official, close) -> None:
    """100.0 is the close before the gap (Yahoo skipped the day here too); 90.0 is not credible."""
    _use(monkeypatch, FakeYahoo({"^GSPC": _flat()}, {BLANK}, hourly=_hourly(), official=official))
    assert data.fetch_many(["^GSPC"], now=NOW)["^GSPC"].close[-2] == close


def test_failed_hourly_request_still_raises_the_alert(monkeypatch) -> None:
    _use(monkeypatch, FakeYahoo({"^GSPC": _flat(), "AAA": _flat()}, {BLANK}))
    got = data.fetch_many(["^GSPC", "AAA"], now=NOW)
    assert got["AAA"].missing == (BLANK,) and BLANK not in got["AAA"].dates
    (a,) = data.gap_alerts({"S&P 500": got["^GSPC"]}, {"AAA": got["AAA"]})
    assert a.startswith("DATA:") and "2026-12-22" in a and "could not be rebuilt" in a and "were rebuilt" not in a


def test_hourly_requests_stop_after_repeated_failures(monkeypatch) -> None:
    syms = [f"S{i}" for i in range(data.GIVE_UP + 15)]
    y = _use(monkeypatch, FakeYahoo({s: _flat(70) for s in syms}, {BLANK}))
    got = data.fetch_many(syms, workers=1, now=NOW)
    assert sum(c[1] == "1h" for c in y.calls) == data.GIVE_UP and all(b.missing == (BLANK,) for b in got.values())


def test_price_without_volume_is_unknown_not_zero(monkeypatch) -> None:
    y = FakeYahoo({"AAA": _flat()})
    daily = y._chart("AAA", period="2y", interval="1d", events=None)
    daily["indicators"]["quote"][0]["volume"][-2] = None
    monkeypatch.setattr(y, "_chart", lambda *_a, **_k: daily)
    b = data.fetch_many(["AAA"], now=NOW) if _use(monkeypatch, y) else {}
    assert math.isnan(b["AAA"].volume[-2]) and b["AAA"].close[-2] == 100.0


# --- every reader of volume ------------------------------------------------------------------


def _bars(c: list[float], v: list[float], sym: str = "X") -> Bars:
    a = np.array(c, dtype=float)
    return Bars(sym, _days(len(a)), a, a * 1.002, a * 0.998, a, np.array(v, dtype=float))


def test_unknown_volume_never_poisons_an_average() -> None:
    v = np.arange(1.0, 121.0)
    assert np.array_equal(vol_sma(v, 50), sma(v, 50), equal_nan=True)              # no change without a gap
    v[100] = np.nan
    a = vol_sma(v, 50)
    assert np.isfinite(a[49:]).all() and a[-1] == pytest.approx(np.nanmean(v[-50:]))
    assert vol_mean(np.array([np.nan])) != vol_mean(np.array([np.nan]))            # nothing known: NaN, no warning
    c = [100.0 + (i % 2) for i in range(80)]
    vol = [2e6 if i % 2 else 1e6 for i in range(80)]
    vol[-2] = math.nan
    b = _bars(c, vol)
    assert up_down_volume_ratio(b.close, b.volume) == pytest.approx(2.0, rel=0.05)
    assert is_liquid(b) and np.isfinite(to_weekly(b).volume).all()


def _index_with(chg: list[float], vol: list[float]) -> Bars:
    c = list(np.linspace(100, 160, 240))
    v = [1e9] * 240
    for g, x in zip(chg, vol, strict=True):
        c.append(c[-1] * (1 + g))
        v.append(x)
    return _bars(c, v, "^GSPC")


def test_down_day_on_unknown_volume_is_undecided() -> None:
    nan = math.nan
    known = analyze_index(_index_with([-0.01, 0.002], [2e9, 1e9]), "S&P 500")
    assert known.dd_count == 1 and known.unsettled_dates == [] and not known.volume_provisional
    s = analyze_index(_index_with([-0.01, 0.002], [nan, 1e9]), "S&P 500")
    assert s.dd_count == 0 and s.unsettled_dates == [BLANK]                        # neither counted nor cleared
    after = analyze_index(_index_with([0.001, -0.01], [nan, 5e9]), "S&P 500")     # the day compared with it
    assert after.unsettled_dates == [NEXT] and "DISTRIBUTION_DAY_PENDING" in after.events_today
    assert after.dd_count == 0 and after.volume_provisional and np.isfinite(after.sma50)
    old = analyze_index(_index_with([-0.01] + [0.0005] * 25, [nan] + [1e9] * 25), "S&P 500")
    assert old.unsettled_dates == []                                               # expires like a distribution day


def test_follow_through_day_on_unknown_volume_is_undecided() -> None:
    down, dv = [-0.015] * 12, [1e9 * 1.05**i for i in range(12)]
    rally = [0.004, 0.004, 0.004, 0.02]
    s = analyze_index(_index_with(down + rally, [*dv, 9e8, 9e8, 9e8, math.nan]), "S&P 500")
    assert s.ftd_date is None and s.unsettled_ftd == NEXT and "FOLLOW_THROUGH_DAY_PENDING" in s.events_today
    ok = analyze_index(_index_with(down + rally, [*dv, 9e8, 9e8, 9e8, 1e9]), "S&P 500")
    assert ok.ftd_date == NEXT and ok.unsettled_ftd is None


def test_breakout_on_unknown_volume_is_neither_confirmed_nor_weak() -> None:
    base = list(np.linspace(50, 100, 220)) + [100 - 6 * abs(math.sin(i / 5)) for i in range(40)]
    last = base[219] * 1.002 + 0.10
    for vol, status in ((3e6, "BREAKOUT"), (1e6, "WEAK_VOLUME_BREAKOUT"), (math.nan, "ABOVE_PIVOT_NO_TRIGGER")):
        b = _bars([*base, last * 1.01], [1e6] * len(base) + [vol])
        t = analyze_stock(b, _bars([100.0] * len(b), [1e9] * len(b)), 0.5, session="post")
        assert t.status == status and np.isfinite(t.avg_vol50)
    assert t.breakout_vol_ratio is None and any("unknown volume" in n for n in t.notes)


def test_ledger_and_paper_do_not_call_unknown_volume_a_miss() -> None:
    row = {"issued": _days(70)[-4].isoformat(), "status": "pending", "pivot": 100.0, "buy_zone_top": 105.0, "triggered": False}
    b = _bars([98.0] * 67 + [101.0, 102.0, 107.0], [1e6] * 67 + [math.nan, 1e6, 1e6])
    ledger.grade_row(row, b)
    assert row["status"] == "not_triggered" and "2026-12-21, volume unknown" in row["outcome"]
    log = {"account": {"start": 1e5, "cash": 1e5, "realized": 0.0}, "positions": [], "days": [{
        "date": NEXT.isoformat(), "ideas": [{"symbol": "X", "pivot": 100.0, "zone_top": 105.0}],
        "plans": [{"symbol": "X", "pivot": 100.0, "zone_top": 105.0, "tier": "FULL", "shares": 10, "status": "planned"}],
        "predictions": [{"id": "trig:X", "predicted": "trigger", "actual": None, "correct": None}]}]}
    paper.grade_day(log, NEXT.isoformat(), "x", True, {}, {"X": _bars([98.0] * 69 + [101.0], [1e6] * 69 + [math.nan])})
    d = log["days"][0]
    assert d["predictions"][0]["correct"] is None and "volume unknown" in d["plans"][0]["status"] and not log["positions"]
    assert "NaN" not in json.dumps(log)


def test_paper_distribution_day_stays_pending_while_volume_is_unknown() -> None:
    p = {"id": "dd:S&P 500", "predicted": "yes", "actual": "pending (index volume not final)", "correct": None}
    log = {"days": [{"date": NEXT.isoformat(), "predictions": [p]}]}
    later = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)
    assert paper.settle_pending_dd(log, {"S&P 500": _index_with([0.001, -0.01], [math.nan, 5e9])}, later) == 0
    assert p["correct"] is None
    assert paper.settle_pending_dd(log, {"S&P 500": _index_with([0.001, -0.01], [1e9, 5e9])}, later) == 1


# --- the whole scan ----------------------------------------------------------------------------


class _Edgar:
    def __init__(self, *_a: Any) -> None: ...
    def cik(self, _s: str) -> int:
        return 1

    def lookup(self, s: str) -> tuple[str, str, str]:
        return s, "Software", "7372"

    def fundamentals(self, s: str) -> Fundamentals:
        return Fundamentals(s, q_eps_yoy=[30.0, 40.0, 60.0], annual_growth=[None, 30.0, 35.0, 40.0], unread="HTTP 429")

    def close(self) -> None: ...


def test_run_names_the_restored_session_and_the_unread_earnings(monkeypatch, tmp_path: Path) -> None:
    days = _days(300)
    up = [(d, 100 + 0.2 * i) for i, d in enumerate(days)]
    slow = [(d, 100 + 0.02 * i) for i, d in enumerate(days)]
    base = [(d, 50 + 0.25 * i if i < 260 else 115 - 6 * abs(math.sin((i - 260) / 5))) for i, d in enumerate(days)]
    daily = {"^IXIC": up, "^GSPC": up, "AAA": slow, "BBB": base, "CCC": slow}

    def hourly(s: str) -> dict[str, Any]:  # every symbol falls 0.6% in the blank session
        px = daily[s][-3][1] * 0.994
        return _payload([_ts(BLANK, 9)], [(px, px, px, px, 1.0)])

    y = _use(monkeypatch, FakeYahoo(daily, {BLANK}, hourly=hourly))
    monkeypatch.setattr(run, "EdgarClient", _Edgar)
    monkeypatch.setattr(run, "AdjustedEPS", lambda max_fetch: type("A", (), {"budget": max_fetch, "save": lambda self, every_s=0: None, "close": lambda _s: None})())
    monkeypatch.setattr(run, "build_profile", lambda _a, _c: None)
    monkeypatch.setattr(run, "build_macro", lambda _d: None)
    monkeypatch.setattr(run, "update_sic", lambda _e, t, limit: {s: [s, "Software", "7372"] for s in t})
    monkeypatch.delenv("ALPHAVANTAGE_API_KEY", raising=False)
    uni = tmp_path / "u.txt"
    uni.write_text("AAA BBB CCC")
    out = run.run("post", uni, tmp_path / "out", 1e5, use_ibd=False)
    alerts = [a for a in out["alerts"] if a.startswith("DATA:")]
    assert "2026-12-22" in alerts[0] and "Nasdaq Composite, S&P 500, 3 of 3 stocks" in alerts[0]
    assert any("S&P 500 fell on 12/22 on unknown volume" in a for a in alerts)
    assert any("SEC filings could not be read" in a and "HTTP 429" in a for a in alerts)
    assert out["indexes"][0].unsettled_dates == [BLANK]
    assert [x.symbol for x in out["ranking"]] == ["BBB"]
    assert all(x.reason.startswith("earnings unverified") for x in out["ranking"]) and not out["buyable"]
    text = Path(out["markdown_path"]).read_text()
    assert "undecided, volume unknown: 12/22" in text and "nan" not in text.lower().replace("nancial", "")
    assert sum(c == ("AAA", "1h") for c in y.calls) == 1
