"""The CAN SLIM feed for the research desk: at most five trades, ranked, with the reason for each.

Reads one scan's ``dashboard.json`` and the backtest trades; writes ``desk.json`` (the desk's
"CAN SLIM Trades" tab), ``verdicts`` for the desk's decision step, and a short markdown note.

Order: names that pass every rule and are in the buy zone come first, then names that pass and wait
for the breakout, then the closest names that fail a rule (shown so the five slots teach something,
never as buys). Inside each group the order is ``evidence.blend``: half setup strength today, half how
past setups like it did. Shorts join the five only when the engine's market call allows shorts.
Nothing here changes a rule, a verdict or a size.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from canslim.context import sector_of
from canslim.evidence import Evidence, blend, check, load_trades
from canslim.finder import FACTORS
from canslim.markets import MARKETS, market_type
from canslim.meta_store import is_fund, load_sic

T = dict[str, Any]
SLOTS, NEAR = 5, (-8.0, 5.0)  # percent from the buy point for a name that fails a rule to be shown
TTL_H = 30
HOME = "canslim_engine"  # the engine's folder inside the research desk
SIGNALS = {"C": "Latest quarter: EPS up 25%+ and sales up 20%+ (or speeding up)", "A": "EPS up 25%+ in each of 3 years",
           "N": "Within 15% of its high, out of a base", "S": "More volume on up days than down days",
           "L": "Relative strength 80+ and its line rising", "I": "Fund ownership (checked by hand)",
           "Base": "Proper base after a prior run-up", "BreakoutVol": "Broke out on 1.4x normal volume",
           "MAs": "Price above rising 21-, 50- and 200-day lines", "Group": "Industry group in the top 40%"}
STATES = {"BUY": "Buy zone now", "WAIT": "Waiting for breakout", "SHORT": "Short setup", "NO": "Not a buy"}


def _why_not(reason: str) -> str:
    r = reason or ""
    if r.startswith("fails C"):
        return "Latest quarter misses the growth rule (EPS up 25%, sales up 20%)."
    if r.startswith("fails A"):
        return "Yearly earnings growth misses the rule (25% in each of the last 3 years)."
    if r.startswith("fails L"):
        return "Not a market leader: relative strength is too low or fading."
    if "unverif" in r:
        return "Earnings could not be verified, so it cannot pass."
    if "earnings due" in r:
        return "Earnings are due soon, and O'Neil avoids buying just before a report."
    if "moving average" in r:
        return "Under a key moving average."
    if r.startswith("chart status"):
        return "The chart is not in a buy position (" + r.removeprefix("chart status ").replace("_", " ").lower() + ")."
    if r.startswith("only"):
        return "Fewer than 5 signals line up."
    return r[:1].upper() + r[1:] if r else "Fails a rule."


def _marks(factors: str) -> dict[str, bool | None]:
    """'C✓ A✗ I?' -> {'C': True, 'A': False, 'I': None}"""
    return {k: {"✓": True, "✗": False}.get(v) for k, v in re.findall(r"(\w+)([✓✗?])", factors or "")}


def market(dash: T, rates: str | None = None) -> T:
    s = (dash.get("summary") or [{}])[0]
    ix = {("nasdaq" if "asdaq" in str(m["index"]) else "spx"): m for m in dash.get("market") or []}
    spx, nas = ix.get("spx"), ix.get("nasdaq")
    kind = market_type(spx["close"], spx["sma50"], spx["sma200"]) if spx else None
    meta = (dash.get("mkt_meta") or [{}])[0]
    return {"regime": s.get("regime"), "long_allowed": bool(s.get("long_allowed")), "short_allowed": bool(s.get("short_allowed")),
            "stance": s.get("stance"), "type": kind, "type_name": MARKETS[kind][0] if kind else None,
            "type_what": MARKETS[kind][1] if kind else None, "rates": rates or meta.get("rates"),
            "ladder": bool(nas and nas["above_21"] and nas["above_50"] and nas["above_200"]),
            "indexes": [{k: m.get(k) for k in ("index", "close", "change_pct", "sma50", "sma200", "above_21", "above_50",
                                               "above_200", "distribution_days", "ftd_date")} for m in dash.get("market") or []]}


def signals_now(row: T, mk: T) -> list[str]:
    """The backtest's signals, read from a live row. A signal the scan does not record is left out."""
    f = _marks(row.get("factors", ""))
    yes = {"uptrend": mk["long_allowed"], "ladder": mk["ladder"], "rs80": (row.get("rs") or 0) >= 80,
           "rshigh": row.get("rs_line_high") is True, "accum": f.get("S") is True, "eps": f.get("C") is True,
           "vol": (row.get("breakout_vol") or 0) >= 2.5, "yield": mk["rates"] == "falling"}
    return [k for k in FACTORS if yes.get(k)] + ([f"mkt:{mk['type']}"] if mk["type"] else [])


def best_match(row_signals: list[str], pattern: str, sector: str, tops: list[T]) -> T | None:
    """The best listed setup this name fits, if any (``playbook.setup_top`` ids: pattern|sector|signals)."""
    for s in tops:
        p, sec, *need = str(s["id"]).split("|")
        if p in ("any", pattern) and sec in ("any", sector) and all(k in row_signals for k in need):
            return {k: s.get(k) for k in ("pattern", "sector", "when", "n", "avg", "avg1", "avg2", "win", "ci_lo", "ci_hi")}
    return None


def _scores(state: str, setup: float, history: float) -> T:
    """``score`` orders the list. ``conviction`` is the same number, but 0 for a name that fails a rule."""
    x = blend(setup, history)
    return {"score": x, "conviction": x if state != "NO" else 0.0}


def _pool(dash: T) -> list[T]:
    """Every long the scan scored with a base, newest lists first (older files carry only ideas and ranking)."""
    rows: dict[str, T] = {}
    for r in [*(dash.get("ideas") or []), *(dash.get("desk_pool") or [])]:
        rows.setdefault(r["symbol"], r)
    return [r for r in rows.values() if r.get("base") and r.get("pivot")]


def _long(row: T, mk: T, ev: Evidence, tops: list[T], sic: dict[str, list[str]]) -> T:
    sector, pattern = sector_of((sic.get(row["symbol"]) or [None] * 3)[2]), row["base"].split(" ")[0]
    sig = signals_now(row, mk)
    hist = ev.like(pattern, sector, sig)
    state = {"buy": "BUY", "watch": "WAIT"}.get(row.get("list", ""), "NO")
    if state == "BUY" and not mk["long_allowed"]:
        state = "WAIT"
    setup = 10.0 * (row.get("score") or 0)
    piv, vol = row["pivot"], row.get("volume_needed")
    marks = _marks(row.get("factors", ""))
    trig = f"a close above ${piv:,.2f} on at least {vol / 1e6:,.1f} million shares" if vol else f"a close above ${piv:,.2f}"
    if state == "BUY":
        why = f"In the buy zone (${piv:,.2f} to ${row['buy_zone_top']:,.2f}) after a high-volume breakout, with {row['score']} of 10 signals lined up."
    elif state == "WAIT":
        why = f"Passes the earnings rules with {row['score']} of 10 signals lined up. It needs {trig}."
    else:
        why = _why_not(row.get("reason", ""))
    return {
        "ticker": row["symbol"], "name": row.get("name") or "", "side": "long", "state": state, "state_text": STATES[state],
        "why": why, **_scores(state, setup, hist["score"]), "setup_score": setup, "history_score": hist["score"],
        "signals": row.get("score"), "marks": [{"k": k, "ok": v, "what": SIGNALS.get(k, k)} for k, v in marks.items()],
        "pattern": pattern.replace("-", " "), "sector": sector, "group": row.get("group"), "rs": row.get("rs"),
        "eps_q_yoy": row.get("eps_q_yoy"), "close": row.get("close"), "pct_from_pivot": row.get("pct_from_pivot"),
        "trigger": piv, "buy_zone_top": row.get("buy_zone_top"), "volume_needed": vol, "trigger_text": trig,
        "stop": row.get("stop"), "target1": round(piv * 1.20, 2), "target2": round(piv * 1.25, 2),
        "size_pct": row.get("size_pct") if state != "NO" else None, "size_tier": row.get("size_tier") if state != "NO" else None,
        "next_earnings": row.get("next_earnings") or None, "history": hist, "top_setup": best_match(sig, pattern, sector, tops),
        "wrong_if": (f"it closes under ${row['stop']:,.2f}, 7% below the buy point" if state != "NO" and row.get("stop")
                     else "n/a: this is not a trade under the rules"),
    }


def short_history(rows: list[T], pattern: str, allowed: bool) -> T | None:
    by = {r["id"]: r for r in rows}
    k = "climax" if pattern == "climax top" else "hs" if pattern.startswith("head") else "high"
    r = by.get(k)
    if not r or not r.get("n"):
        return None
    mk = by.get("allowed" if allowed else "blocked") or {}
    return {k2: r.get(k2) for k2 in ("name", "n", "avg", "win", "n1", "avg1", "n2", "avg2", "ci_lo", "ci_hi")} | {
        "market_name": mk.get("name"), "market_n": mk.get("n"), "market_avg": mk.get("avg")}


def _short(row: T, mk: T, rows: list[T], sic: dict[str, list[str]]) -> T:
    h = short_history(rows, row.get("pattern") or "", mk["short_allowed"])
    setup = 10.0 * (row.get("score") or 0)
    # 50 = break-even; each percent a trade moves it 10 points, shrunk like the longs' history
    x = 0.0 if not h else h["avg"] * h["n"] / (h["n"] + 225)
    hs = round(min(100.0, max(0.0, 50 + 10 * x)))
    ok = mk["short_allowed"]
    e = row.get("entry_high") or row.get("close")
    return {"ticker": row["symbol"], "name": (sic.get(row["symbol"]) or [""])[0], "side": "short", "state": "SHORT" if ok else "NO",
            "state_text": STATES["SHORT"] if ok else "Market call blocks shorts",
            "why": (f"A former leader breaking down ({row.get('pattern')}), {row.get('off_peak_pct'):.0f}% off its high. "
                    + ("" if ok else "The engine allows shorts only in a confirmed downtrend, so this is a watch name.")).strip(),
            **_scores("SHORT" if ok else "NO", setup, hs), "setup_score": setup, "history_score": hs, "signals": row.get("score"),
            "pattern": row.get("pattern"), "rs": row.get("rs"), "close": row.get("close"), "trigger": row.get("entry_low"),
            "entry_low": row.get("entry_low"), "entry_high": row.get("entry_high"), "stop": row.get("stop"),
            "target1": round(e * 0.80, 2) if e else None, "target2": round(e * 0.70, 2) if e else None, "history": h,
            "trigger_text": f"a weak rally into ${row.get('entry_low'):,.2f} to ${row.get('entry_high'):,.2f} that fails",
            "wrong_if": f"it closes above ${row.get('stop'):,.2f}"}


ORDER = {"BUY": 0, "SHORT": 0, "WAIT": 1, "NO": 2}


def build(dash: T, trades: list[T], short_rows: list[T], sic: dict[str, list[str]], *, rates: str | None = None,
          coverage: T | None = None, checks: list[T] | None = None) -> T:
    s = (dash.get("summary") or [{}])[0]
    mk = market(dash, rates)
    ev = Evidence(trades)
    tops = [*(dash.get("setup_top") or []), *(dict(x, id=str(x["id"]).split("~", 1)[1]) for x in dash.get("mkt_setups") or []
                                               if x.get("market") in (mk["type"], mk["rates"]))]
    longs = [_long(r, mk, ev, tops, sic) for r in _pool(dash)]
    shorts = sorted((_short(r, mk, short_rows, sic) for r in dash.get("shorts") or []
                     if not is_fund(r["symbol"], sic)), key=lambda x: (-x["score"], x["ticker"]))
    near = [x for x in longs if x["state"] != "NO" or ((x["signals"] or 0) >= 5 and NEAR[0] <= (x["pct_from_pivot"] or 0) <= NEAR[1])]
    field = near + [x for x in shorts if x["state"] == "SHORT"]
    field.sort(key=lambda x: (ORDER[x["state"]], -x["score"], -(x["rs"] or 0), x["ticker"]))
    top = [{"rank": i, **x} for i, x in enumerate(field[:SLOTS], 1)]
    real = [x for x in top if x["state"] in ("BUY", "SHORT")]
    wait = [x for x in top if x["state"] == "WAIT"]
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return {
        "asOf": s.get("generated_at"), "date": s.get("asof"), "session": s.get("session"), "generated": now, "updatedAt": now,
        "headline": headline(real, wait), "market": mk, "trades": top, "n_real": len(real), "n_wait": len(wait),
        "next": [{k: x[k] for k in ("ticker", "state", "state_text", "why", "score", "trigger", "side")} for x in field[SLOTS:SLOTS + 10]],
        "short_list": [x for x in shorts if x["state"] != "SHORT"][:SLOTS],
        "setups_now": [{k: x.get(k) for k in ("pattern", "sector", "when", "market", "n", "avg", "avg1", "avg2", "win", "ci_lo", "ci_hi")}
                       for x in dash.get("mkt_setups") or [] if x.get("market") in (mk["type"], mk["rates"])],
        "setup_top": dash.get("setup_top") or [], "setup_meta": (dash.get("setup_meta") or [{}])[0],
        "order_check": checks if checks is not None else check(trades) if trades else [], "short_test": short_rows,
        "ibd": ibd_view(dash, coverage), "record": dash.get("ledger_stats") or [], "alerts": [a["alert"] for a in dash.get("alerts") or []],
        "backtest": {"trades": len(trades), "avg": round(ev.mean, 2), "from": min((str(t["entry_date"]) for t in trades), default=None),
                     "to": max((str(t["entry_date"]) for t in trades), default=None)},
        "sources": [HOME, "dashboard.json", "backtest_trades.json", "shorts.json"],
        "dashboard": "https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv",
        "tabHealth": {"asOf": _iso(s.get("generated_at")), "ageH": _age(s.get("generated_at")), "ttlH": TTL_H,
                      "state": "OK" if (_age(s.get("generated_at")) or 999) <= TTL_H else "STALE",
                      "source": f"{HOME}: dashboard.json", "failed": []},
    }


def headline(real: list[T], wait: list[T]) -> str:
    n = len(real)
    a = "Nothing to buy or short today." if not n else f"{n} trade{'s' if n > 1 else ''} ready today: " + ", ".join(x["ticker"] for x in real) + "."
    if len(wait) == 1:
        a += f" {wait[0]['ticker']} passes the rules and is waiting for a breakout: {wait[0]['trigger_text']}."
    elif wait:
        a += f" {len(wait)} pass the rules and are waiting for a breakout. First in line: {wait[0]['ticker']}, on {wait[0]['trigger_text']}."
    return a


def ibd_view(dash: T, coverage: T | None) -> T:
    """What IBD said next to what the rules say, newest first, and any show not reviewed yet."""
    rows = []
    for d in sorted(dash.get("ibd_log_raw") or [], key=lambda d: d["date"], reverse=True)[:5]:
        for x in d.get("stocks") or []:
            if x.get("ibd_call"):
                rows.append({"date": d["date"], "ticker": x["ticker"], "ibd": x["ibd_call"],
                             "ours": "Buy" if x.get("engine_verdict") == "buy" else _why_not(x.get("engine_reason") or ""),
                             "agree": x.get("agree"), "reason": x.get("reason")})
    last = max((d["date"] for d in dash.get("ibd_log_raw") or [] if d.get("ibd_status")), default=None)
    site = [r for r in dash.get("ibd") or [] if r.get("source") in ("site", "youtube")]
    return {"last_show": last, "calls": rows[:15], "agreement": dash.get("ibd_agreement") or [], "site": site[:30],
            "lessons": (dash.get("ibd_lessons") or [])[:9], "coverage": coverage or {}}


def _iso(x: str | None) -> str | None:
    return x if not x or len(x) != 17 else x[:-1] + ":00+00:00"  # '2026-12-29T13:39Z'


def _age(x: str | None) -> float | None:
    try:
        return round((datetime.now(UTC) - datetime.fromisoformat(_iso(x) or "")).total_seconds() / 3600, 1)
    except ValueError:
        return None


# ── for the desk's decision step ────────────────────────────────────────────

STANCE = {"BUY": "long", "SHORT": "short", "WAIT": "long_if_triggered", "NO": "none"}


def verdict(x: T, d: T) -> T:
    """One subagent answer in a fixed shape, so the desk can weigh it beside its other seats."""
    h = x.get("history") or {}
    signed = {"BUY": 1, "SHORT": -1}.get(x["state"], 0) * x["conviction"] / 100
    return {"seat": "canslim-momentum", "ticker": x["ticker"], "as_of": d["date"], "signed_score": round(signed, 2), "stance": STANCE[x["state"]] if x["side"] == "long" or x["state"] == "SHORT" else "none",
            "passes_rules": x["state"] in ("BUY", "SHORT", "WAIT"), "conviction": x["conviction"], "rank_score": x["score"], "setup_score": x["setup_score"],
            "history_score": x["history_score"], "why": x["why"], "trigger": x.get("trigger_text"), "stop": x.get("stop"),
            "targets": [x.get("target1"), x.get("target2")], "max_size_pct": x.get("size_pct"), "horizon_sessions": 60,
            "history": {"like": h.get("like") or h.get("name"), "trades": h.get("n"), "avg_pct": h.get("avg"), "win_pct": h.get("win")},
            "wrong_if": x["wrong_if"], "market_call": d["market"]["regime"], "next_earnings": x.get("next_earnings")}


def verdicts(d: T) -> list[T]:
    return [verdict(x, d) for x in [*d["trades"], *d["short_list"]]]


def note(d: T) -> str:
    """The seat's markdown note (desk convention: signals/<date>-<subject>-<seat>.md)."""
    m = d["market"]
    out = [f"# CAN SLIM momentum: {d['date']}", "", d["headline"], "",
           f"Market call: **{m['regime']}** (longs {'allowed' if m['long_allowed'] else 'not allowed'}, shorts "
           f"{'allowed' if m['short_allowed'] else 'not allowed'}). S&P 500 type: {m['type_name']}.", "",
           "| # | Ticker | Side | Status | Score | Setup / history | Trigger | Stop | Past setups like it |", "|---|---|---|---|---|---|---|---|---|"]
    for x in d["trades"]:
        h = x.get("history") or {}
        past = f"{h.get('like') or h.get('name')}: {h['avg']:+.1f}% over {h['n']} trades" if h.get("n") else "none"
        out.append(f"| {x['rank']} | {x['ticker']} | {x['side']} | {x['state_text']} | {int(x['score'] + 0.5)} | {x['setup_score']:.0f} / {x['history_score']:.0f} "
                   f"| {x['trigger_text']} | {x['stop'] if x['state'] != 'NO' else 'n/a'} | {past} |")
    out += ["", *(f"- **{x['ticker']}**: {x['why']}" for x in d["trades"]), "",
            "Research and paper trading only. A name marked \"Not a buy\" stays that way whatever another seat says."]
    return "\n".join(out) + "\n"


def load(out_dir: Path) -> T:
    return json.loads((out_dir / "dashboard.json").read_text(encoding="utf-8"))


def weekly_through(dash: T) -> str | None:
    """Date of the last weekly show the IBD lessons were taken from."""
    return (dash.get("ibd_lessons_meta") or [{}])[0].get("asof")


def rates_now() -> str | None:
    """10-year yield against 50 sessions earlier, as the backtest defines it; None when FRED cannot be read."""
    from canslim.context import RATE_LOOKBACK  # noqa: PLC0415
    from canslim.macro import _fred  # noqa: PLC0415

    try:
        v = [x for _, x in _fred("DGS10")]
        return None if len(v) <= RATE_LOOKBACK else "falling" if v[-1] < v[-1 - RATE_LOOKBACK] else "rising"
    except Exception:
        return None


def write(out_dir: Path, *, live: bool = True) -> Path:
    from canslim import ibd_sources  # noqa: PLC0415
    from canslim.shorts import tables  # noqa: PLC0415

    dash, trades = load(out_dir), load_trades(out_dir)
    cf = out_dir / "order_check.json"
    checks = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else check(trades) if trades else []
    d = build(dash, trades, tables(out_dir)["short_rows"], load_sic(), rates=rates_now() if live else None,
              coverage=ibd_sources.coverage(out_dir, dash.get("ibd_log_raw") or [], live=live,
                                              weekly_through=weekly_through(dash)), checks=checks)
    f = out_dir / "desk.json"
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str, allow_nan=False), encoding="utf-8")
    (out_dir / "desk_verdicts.json").write_text(json.dumps(verdicts(d), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "desk_note.md").write_text(note(d), encoding="utf-8")
    return f


def lookup(out_dir: Path, ticker: str) -> T:
    """What CAN SLIM says about any stock in the last scan (``python -m canslim verdict TICKER``)."""
    d, sym = json.loads((out_dir / "desk.json").read_text(encoding="utf-8")), ticker.upper().replace(".", "-")
    for x in [*d["trades"], *d["short_list"]]:
        if x["ticker"] == sym:
            return verdict(x, d)
    dash = load(out_dir)
    row = next((r for r in _pool(dash) if r["symbol"] == sym), None)
    if row:
        ev = Evidence(load_trades(out_dir))
        return verdict(_long(row, d["market"], ev, d["setup_top"], load_sic()), d)
    f = out_dir / "scan_all.json"
    scan = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    a = scan.get(sym)
    base = {"seat": "canslim-momentum", "ticker": sym, "as_of": d["date"], "stance": "none", "passes_rules": False, "conviction": None,
            "market_call": d["market"]["regime"]}
    if a:
        return base | {"why": f"No buyable setup: chart status {str(a.get('status')).replace('_', ' ').lower()}, relative strength {a.get('rs')}."
                       + (" Relative strength must be 80 or more." if (a.get("rs") or 0) < 80 else ""), **a}
    if not scan:
        return base | {"why": "Not among the names the last scan listed. The next full scan saves a verdict for every stock."}
    return base | {"why": "Not in the last scan: too small, too thinly traded, a fund, or no price data."}
