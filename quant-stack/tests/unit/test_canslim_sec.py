# ruff: noqa: E501
"""SEC busy answers (HTTP 429): wait, retry, and never judge a company on GAAP because of them. No network."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from canslim import adjusted_eps, meta_store, run, sec
from canslim.adjusted_eps import AdjustedEPS, build_profile
from canslim.fundamentals import AlphaVantageEPS, EdgarClient, Fundamentals
from canslim.ibd_log import suggest_reason
from canslim.scoring import score_long
from canslim.technicals import Base, StockTech


class Clock:
    """Time that only moves when the code sleeps."""

    def __init__(self) -> None:
        self.t, self.slept = 1000.0, []

    def monotonic(self) -> float:
        return self.t

    def time(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.t += s


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    c = Clock()
    monkeypatch.setattr(sec, "time", c)
    monkeypatch.setattr(sec, "_next_at", 0.0)
    monkeypatch.setattr(sec, "_failed", 0)
    return c


def _http(answers: list[int | Exception], headers: dict[str, str] | None = None, body: Any = None) -> tuple[httpx.Client, list[str]]:
    """A client giving ``answers`` in turn (the last one repeats)."""
    seen: list[str] = []

    def handle(req: httpx.Request) -> httpx.Response:
        a = answers[min(len(seen), len(answers) - 1)]
        seen.append(str(req.url))
        if isinstance(a, Exception):
            raise a
        return httpx.Response(a, headers=headers if a != 200 else None, json=body if body is not None else {"ok": 1})

    return httpx.Client(transport=httpx.MockTransport(handle)), seen


def test_busy_answers_are_retried_with_growing_waits(clock: Clock) -> None:
    h, seen = _http([429, 503, httpx.ConnectError("reset"), 200])
    assert sec.get(h, "https://www.sec.gov/x").status_code == 200
    assert len(seen) == 4 and [round(s) for s in clock.slept] == [2, 4, 8]


@pytest.mark.parametrize("date_form", [False, True])
def test_retry_after_is_honoured(clock: Clock, date_form: bool) -> None:
    after = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True) if date_form else "30"
    h, _ = _http([429, 200], {"Retry-After": after})
    sec.get(h, "https://www.sec.gov/x")
    assert 28 <= sum(clock.slept) <= 30


def test_requests_stay_under_ten_a_second(clock: Clock) -> None:
    h, _ = _http([200])
    t0 = clock.t
    for _ in range(50):
        sec.get(h, "https://www.sec.gov/x")
    assert 50 / (clock.t - t0) < 10


def test_missing_documents_are_not_retried_and_a_long_outage_stops_the_waiting(clock: Clock) -> None:
    h, seen = _http([404])
    with pytest.raises(httpx.HTTPStatusError) as e:
        sec.get(h, "https://www.sec.gov/x")
    assert len(seen) == 1 and sec.why_unread(e.value) == ""       # no such document is an answer
    h, seen = _http([429])
    for _ in range(sec.GIVE_UP_AFTER + 2):
        with pytest.raises(httpx.HTTPStatusError) as e:
            sec.get(h, "https://www.sec.gov/x")
    assert sec.why_unread(e.value) == "HTTP 429"
    assert len(seen) == sec.GIVE_UP_AFTER * sec.TRIES + 2


# --- adjusted EPS: unread is not "reports none" --------------------------------------------------

N = 16
FILED = [(date(2026, 11, 5) - timedelta(days=91 * i)).isoformat() for i in range(N)]


class FakeSEC(AdjustedEPS):
    """16 quarterly releases, each stating adjusted EPS up 40%; ``bad`` ones answer HTTP 429."""

    def __init__(self, bad: set[int] | None = None, text: str = "Adjusted diluted EPS of $1.40, up 40%", budget: int = 100,
                 listing: bool = True) -> None:
        self.cache, self.budget, self.dirty = {}, budget, False
        self.bad, self.text, self.listing = bad or set(), text, listing

    def _get(self, url: str) -> httpx.Response:
        req = httpx.Request("GET", url)
        if "submissions" in url:
            code = 200 if self.listing else 429
            return httpx.Response(code, request=req, json={"filings": {"recent": {
                "accessionNumber": [f"A-{i}" for i in range(N)], "form": ["8-K"] * N, "items": ["2.02"] * N,
                "filingDate": FILED}}}).raise_for_status()
        if url.endswith("-index.html"):
            i = int(url.rsplit("A-", 1)[1].split("-", 1)[0])
            return httpx.Response(429 if i in self.bad else 200, request=req,
                                  text='<tr><td>EX-99.1</td><a href="/d.htm">x</a></tr>'.replace("EX", ">EX", 1)).raise_for_status()
        return httpx.Response(200, request=req, text=self.text)


def test_a_release_that_could_not_be_read_leaves_the_stock_unverified() -> None:
    ok = build_profile(FakeSEC(), 1)
    assert ok is not None and not ok.unread and ok.q_yoy[-1] == 40 and ok.annual == [40, 40, 40]
    src = FakeSEC(bad={0})
    p = build_profile(src, 1)
    assert p is not None and p.unread == "HTTP 429"
    assert "1:A-0" not in src.cache and "1:A-1" in src.cache       # asked again next run
    assert build_profile(FakeSEC(budget=0), 1).unread == "filing budget used up"
    assert build_profile(FakeSEC(listing=False), 1).unread == "HTTP 429"
    assert build_profile(FakeSEC(bad={1, 2}), 1).unread            # quarters inside the 3 years
    assert not build_profile(FakeSEC(bad={15}), 1).unread          # an old release no rule needs


def test_gaap_stands_in_only_when_the_company_reports_no_adjusted_eps() -> None:
    def gaap() -> Fundamentals:
        return Fundamentals("X", q_eps_yoy=[30, 40, 60], q_rev_yoy=[25, 25, 30], annual_growth=[None, 30, 35, 40])

    none = gaap()
    run.apply_release_eps(none, FakeSEC(text="Net income rose."), 1)
    assert not none.unread and none.eps_basis == "GAAP" and _score(none).actionable
    unread = gaap()
    run.apply_release_eps(unread, FakeSEC(bad={0}), 1)
    s = _score(unread)
    assert unread.unread == "HTTP 429" and s.factors["C"] is None and s.factors["A"] is None
    assert not s.actionable and s.reason.startswith("earnings unverified (SEC filings could not be read: HTTP 429)")
    assert suggest_reason(s) == "data error"


def _score(f: Fundamentals) -> Any:
    base = Base("flat-base", date(2024, 1, 1), 6, 10, 100.1, 100, 90, None, True, 50)
    t = StockTech("X", date(2024, 3, 1), 101, 2, 3e6, 1e6, 3, 98, 95, 80, True, True, 60,
                  102, 1, 6, 1, True, True, False, base, "BREAKOUT", date(2024, 3, 1), 3.0)
    return score_long(t, f, 95, 1.6, "A", True, "g", 1e5)


def test_unread_company_facts_are_not_rescued_by_a_good_release(tmp_path: Path) -> None:
    """Without the facts the sales growth is unknown, and C must not pass because of that."""
    e = EdgarClient(tmp_path)
    e.http, _ = _http([429])
    e._tickers = {"X": 1}
    f = run.read_earnings("X", e, FakeSEC(), AlphaVantageEPS(tmp_path, None))
    assert f.unread == "HTTP 429" and f.error and not _score(f).actionable


def test_alpha_vantage_adjusted_eps_still_verifies_an_unread_release(tmp_path: Path, monkeypatch) -> None:
    e = SimpleNamespace(fundamentals=lambda s: Fundamentals(s, q_eps_yoy=[1.0], annual_growth=[None, 1, 1, 1]), cik=lambda _s: 1)

    def enrich(f: Fundamentals) -> None:
        f.adj_q_eps_yoy, f.adj_annual_growth = [50.0], [None, 30.0, 30.0, 30.0]

    av = AlphaVantageEPS(tmp_path, None)
    monkeypatch.setattr(av, "enrich", enrich)
    assert not run.read_earnings("X", e, FakeSEC(bad={0}), av).unread


def test_failed_industry_lookup_is_not_stored(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(meta_store, "SIC_FILE", tmp_path / "sic.json")
    e = EdgarClient(tmp_path / "cache")
    e._tickers = {"BUSY": 1, "GOOD": 2}
    e.http, _ = _http([429])
    assert "BUSY" not in meta_store.update_sic(e, ["BUSY"]) and not meta_store.SIC_FILE.exists()
    assert e.profile("BUSY") == ("", "", "")
    e.http, _ = _http([200], body={"name": "Good Inc", "sic": "7372", "sicDescription": "Software"})
    m = meta_store.update_sic(e, ["BUSY", "GOOD"])
    assert m["BUSY"][0] == m["GOOD"][0] == "Good Inc"              # asked again, and stored this time
    assert json.loads(meta_store.SIC_FILE.read_text()) == m


def test_the_scan_reads_up_to_3000_filings() -> None:
    assert "AdjustedEPS(max_fetch=3000)" in Path(run.__file__).read_text()
    assert adjusted_eps.CACHE_FILE.name == "adj_eps.json"


def test_earnings_are_read_a_few_at_a_time_in_order_and_saved_as_they_come(tmp_path, monkeypatch):
    monkeypatch.setattr(adjusted_eps, "CACHE_FILE", tmp_path / "adj.json")
    adj = adjusted_eps.AdjustedEPS()
    adj.cache, adj.dirty, adj._saved_at = {"1:a": {"eps": 1.0}}, True, time.monotonic() - 100
    busy, top, lock = {"GOOG": 0, "all": 0}, {"GOOG": 0, "all": 0}, threading.Lock()

    def slow(s, *_):
        k = "GOOG" if s.startswith("GOOG") else None
        with lock:
            for x in filter(None, (k, "all")):
                busy[x] += 1
                top[x] = max(top[x], busy[x])
        time.sleep(0.02)
        with lock:
            for x in filter(None, (k, "all")):
                busy[x] -= 1
        return Fundamentals(s)

    class Edgar:
        def cik(self, s):
            return 1652044 if s.startswith("GOOG") else None

    monkeypatch.setattr(run, "read_earnings", slow)
    syms = ["GOOG", "A", "B", "GOOGL", "C", "D", "E"]
    got = run.read_all_earnings(syms, Edgar(), adj, None)
    assert list(got) == syms
    assert all(got[s].symbol == s for s in syms)
    assert 1 < top["all"] <= 4
    assert top["GOOG"] == 1  # share classes of one company never read the same files at once
    assert (tmp_path / "adj.json").exists()  # saved during the scan, not only at its end
