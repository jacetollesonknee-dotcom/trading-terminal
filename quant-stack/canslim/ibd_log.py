"""Daily log of the engine's market status beside IBD's, with reasons for disagreement.

The engine writes its side after each post-market run (market status, and its
strict-rule verdict on every stock IBD featured that day, with a *suggested*
reason where the cause is visible in the engine's own data). The agent layer
fills IBD's side from the day's show or IBD's market commentary with
``python -m canslim ibd-log``. The engine's market call stays authoritative;
this log only measures agreement.

Reason codes: ``GAAP vs adjusted EPS``, ``early entry``, ``base read``,
``FTD/distribution count``, ``data error``, ``other``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REASONS = ("GAAP vs adjusted EPS", "early entry", "base read", "FTD/distribution count", "data error", "other")


def load(path: Path) -> list[dict[str, Any]]:
    """The stored rows, scored again: agreement depends only on what the row records, so a row
    scored under an older reading of IBD's words corrects itself."""
    rows: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    for r in rows:
        _score(r)
    return rows


def save(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(rows, indent=1, default=str))


def category(status: str | None) -> str | None:
    if not status:
        return None
    s = status.lower()
    if "pressure" in s:
        return "uptrend under pressure"
    if "downtrend" in s or "bear" in s:
        return "downtrend"
    if "correction" in s or "rally attempt" in s:
        return "correction"
    if "uptrend" in s:
        return "confirmed uptrend"
    return s


def suggest_reason(sc: Any) -> str | None:
    """Reason visible in the engine's own data for a strict-rule 'no' on an IBD name."""
    if sc is None:
        return "data error"
    if sc.fund is not None and sc.fund.unread:
        return "data error"  # SEC did not let the scan read the company's earnings
    if "fails C" in sc.reason or "fails A" in sc.reason:
        basis = sc.fund.eps_basis if sc.fund else ""
        return "GAAP vs adjusted EPS" if basis.startswith("GAAP") else None
    if sc.tech is not None and sc.tech.status in ("NO_BASE", "BASE_FORMING", "IN_BASE", "AT_HIGHS_NO_BASE"):
        return "base read"
    return None


def record_engine_side(rows: list[dict[str, Any]], day: str, engine_status: str,
                       ibd_items: list[dict[str, Any]], long_allowed: bool) -> None:
    rec = next((r for r in rows if r["date"] == day), None)
    if rec is None:
        rec = {"date": day, "ibd_status": None, "market_reason": None, "stocks": []}
        rows.append(rec)
    rec["engine_status"] = engine_status
    known = {s["ticker"]: s for s in rec["stocks"]}
    for it in ibd_items:
        if str(it["date"]) != day:
            continue  # only stocks from that day's show
        sc = it.get("scored")
        verdict = "buy" if (sc is not None and sc.actionable and long_allowed) else "no"
        s = known.get(it["ticker"]) or {"ticker": it["ticker"], "ibd_call": None, "reason": None}
        s.update(engine_verdict=verdict, engine_reason=(sc.reason if sc else "no price data"),
                 suggested_reason=None if verdict == "buy" else suggest_reason(sc))
        known[it["ticker"]] = s
    rec["stocks"] = list(known.values())
    rows.sort(key=lambda r: r["date"])
    _score(rec)


def set_ibd_side(rows: list[dict[str, Any]], day: str, market: str | None, market_reason: str | None,
                 stocks: dict[str, tuple[str, str | None]]) -> dict[str, Any]:
    rec = next((r for r in rows if r["date"] == day), None)
    if rec is None:
        rec = {"date": day, "engine_status": None, "stocks": []}
        rows.append(rec)
    if market:
        rec["ibd_status"] = market
    if market_reason is not None:
        rec["market_reason"] = market_reason
    known = {s["ticker"]: s for s in rec.get("stocks", [])}
    for t, (call, reason) in stocks.items():
        s = known.get(t) or {"ticker": t, "engine_verdict": None, "engine_reason": None, "suggested_reason": None}
        s["ibd_call"] = call
        if reason:
            s["reason"] = reason
        known[t] = s
    rec["stocks"] = list(known.values())
    _score(rec)
    rows.sort(key=lambda r: r["date"])
    return rec


_BUY = r"(?:buy(?:s|able|ing)?|bought|actionable|add(?:s|ed|ing)?|entry|entries)\b"
_YES = re.compile(r"\b" + _BUY)
# "not", "don't" and the like only turn a buy word around ("not yet buyable"); "buyable now, not extended" is a buy.
_NO = re.compile(r"\b(?:avoid(?:s|ed|ing)?|sell(?:s|ing)?|sold|watch(?:es|ed|ing|list)?|no)\b"
                 r"|\b(?:not|non|never|nothing|don['’]?t|isn['’]?t|can['’]?t)\b[^,;.]*?\b" + _BUY)


def _ibd_says_buy(call: str | None) -> bool | None:
    """Whole words only: "no" is not in "buyable now". The call itself decides, and the detail in
    brackets ("actionable (cup base, no handle)") is read only when the call has neither kind of word."""
    if not call or not call.strip():
        return None
    c = call.lower()
    for text in (c.split("(", 1)[0], c):
        if _NO.search(text):
            return False
        if _YES.search(text):
            return True
    return False


def _score(rec: dict[str, Any]) -> None:
    e, i = category(rec.get("engine_status")), category(rec.get("ibd_status"))
    rec["market_agree"] = None if (e is None or i is None) else e == i
    for s in rec.get("stocks", []):
        ib = _ibd_says_buy(s.get("ibd_call"))
        s["agree"] = None if (ib is None or s.get("engine_verdict") is None) else (ib == (s["engine_verdict"] == "buy"))
        if s["agree"] is False and not s.get("reason"):
            s["reason"] = s.get("suggested_reason")


def agreement(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mk = [r["market_agree"] for r in rows if r.get("market_agree") is not None]
    st = [s["agree"] for r in rows for s in r.get("stocks", []) if s.get("agree") is not None]
    reasons: dict[str, int] = {}
    for r in rows:
        for s in r.get("stocks", []):
            if s.get("agree") is False:
                k = s.get("reason") or "unexplained"
                reasons[k] = reasons.get(k, 0) + 1
    return [
        {"scope": "market status (days)", "compared": len(mk), "agree": sum(mk),
         "rate_pct": round(100 * sum(mk) / len(mk), 1) if mk else None, "top_reasons": ""},
        {"scope": "featured stocks (buy / no buy)", "compared": len(st), "agree": sum(st),
         "rate_pct": round(100 * sum(st) / len(st), 1) if st else None,
         "top_reasons": ", ".join(f"{k} ({v})" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])[:4])},
    ]
