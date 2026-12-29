"""Paper log: the morning's predictions and paper trades, graded after the close.

Research and paper trading only. Nothing here places, builds or suggests a broker order.

Morning (``paper-open``, must run before the 9:30 ET open):
  * market predictions:
    - the engine's market status is unchanged at the close;
    - each index closes above its follow-through day's line in the sand (when one exists);
    - distribution day or not on each index (predicted "yes" only when index futures are
      down >= 0.5% pre-market, else "no");
  * a trigger prediction for every buyable, ready-list and top-ranked setup:
    "triggers today" (close in the buy zone on >= 1.4x volume) is predicted only when the
    pre-market price is already at or above the pivot;
  * paper trade plans, only for ideas that pass every rule (buyable or ready list), each filled
    only if its trigger is met at the close.

After the close (``paper-grade``): every prediction is graded on the completed session; planned
trades whose trigger was met at the close (with the market still in a confirmed uptrend) open
at the closing price; open positions are graded like the ledger (-7% stop, a gap below -8%
records the open, +20% target, 60-session limit).
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from canslim.bars import Bars
from canslim.indicators import vol_mean

START_CASH = 100_000.0
STOP, STOP_MAX, TARGET, HOLD = 0.07, 0.08, 0.20, 60
FUT_DD_THRESHOLD = -0.5


def load(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text())
    return {"account": {"start": START_CASH, "cash": START_CASH, "realized": 0.0}, "days": [], "positions": []}


def save(path: Path, log: dict[str, Any]) -> None:
    path.write_text(json.dumps(log, indent=1, default=str))
    path.with_suffix(".md").write_text(render_md(log))


def before_open(ts: datetime) -> bool:
    et = ts.astimezone(ZoneInfo("America/New_York"))
    return (et.hour, et.minute) < (9, 30)


def open_day(log: dict[str, Any], dash: dict[str, Any], pre: dict[str, Any] | None, now: datetime | None = None) -> dict[str, Any]:
    """Build today's entry from the pre-market run's dashboard.json (+ its report JSON)."""
    now = now or datetime.now(UTC)
    day = now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    if any(d["date"] == day for d in log["days"]):
        msg = f"paper log already has an entry for {day}; predictions are logged once, before the open"
        raise ValueError(msg)
    summ = dash["summary"][0]
    preds: list[dict[str, Any]] = [{"id": "regime", "kind": "market", "text": f"Market status at the close: {summ['regime']}",
                                    "predicted": summ["regime"], "actual": None, "correct": None}]
    fut = {}
    for k, v in ((pre or {}).get("premarket") or {}).items():
        if k != "gaps" and isinstance(v, dict):
            fut[k] = v.get("change_pct")
    fut_map = {"Nasdaq Composite": fut.get("NQ=F"), "S&P 500": fut.get("ES=F")}
    for m in dash.get("market", []):
        if m.get("line_in_sand"):
            preds.append({"id": f"line:{m['index']}", "kind": "market",
                          "text": f"{m['index']} closes above its line in the sand {m['line_in_sand']:,.2f}",
                          "predicted": "yes", "level": m["line_in_sand"], "actual": None, "correct": None})
        f = fut_map.get(m["index"])
        dd = "yes" if (f is not None and f <= FUT_DD_THRESHOLD) else "no"
        preds.append({"id": f"dd:{m['index']}", "kind": "market",
                      "text": f"{m['index']} distribution day today",
                      "predicted": dd, "basis": f"futures {f:+.2f}% pre-market" if f is not None else "futures n/a",
                      "actual": None, "correct": None})
    gaps = {g["symbol"]: g for g in ((pre or {}).get("premarket") or {}).get("gaps", [])}
    ideas: list[dict[str, Any]] = []
    for x in dash.get("ideas", []):
        if x["list"] in ("buy", "watch") and x.get("pivot"):
            ideas.append({"symbol": x["symbol"], "class": "buy" if x["list"] == "buy" else "ready", "pivot": x["pivot"],
                          "zone_top": x.get("buy_zone_top"), "tier": x.get("size_tier"), "size_pct": x.get("size_pct"),
                          "shares": x.get("shares"), "p_target": None})
    have = {i["symbol"] for i in ideas}
    for x in dash.get("ranking", [])[:10]:
        if x["symbol"] not in have:
            ideas.append({"symbol": x["symbol"], "class": "ranked", "pivot": x["entry_low"], "zone_top": x["entry_high"],
                          "tier": x.get("size") or "", "size_pct": None, "shares": None, "p_target": x.get("p_target")})
    for i in ideas:
        g = gaps.get(i["symbol"])
        last = g["last"] if g else None
        i["premarket"] = last
        i["predicted"] = "trigger" if (last is not None and last >= i["pivot"]) else "no trigger"
        preds.append({"id": f"trig:{i['symbol']}", "kind": "trigger",
                      "text": f"{i['symbol']} triggers today (close {i['pivot']:,.2f}-{i['zone_top']:,.2f} on >= 1.4x volume)",
                      "predicted": i["predicted"], "actual": None, "correct": None})
    plans = [{"symbol": i["symbol"], "pivot": i["pivot"], "zone_top": i["zone_top"], "tier": i["tier"],
              "size_pct": i["size_pct"], "shares": i["shares"], "status": "planned"}
             for i in ideas if i["class"] in ("buy", "ready") and i["shares"]]
    entry = {"date": day, "logged_at": now.isoformat(), "logged_before_open": before_open(now),
             "data_through": summ["asof"], "regime_am": summ["regime"], "long_allowed": summ["long_allowed"],
             "futures": fut, "predictions": preds, "ideas": ideas, "plans": plans, "graded": False, "score": None}
    log["days"].append(entry)
    return entry


def _trigger_today(b: Bars, pivot: float, top: float) -> tuple[bool, float]:
    """(triggered, volume against the 50-day average); the ratio is NaN when today's volume is unknown."""
    avg = vol_mean(b.volume[-51:-1]) if len(b) > 51 else vol_mean(b.volume[:-1])
    vr = float(b.volume[-1] / avg) if avg else 0.0
    return bool(pivot <= b.close[-1] <= top and vr >= 1.4), vr


def grade_day(log: dict[str, Any], day: str, regime_close: str, long_ok: bool,
              idx: dict[str, Any], bars: dict[str, Bars]) -> dict[str, Any]:
    """``idx``: {index name: IndexStatus at the close}. ``bars``: daily bars through the close."""
    e = next((d for d in log["days"] if d["date"] == day), None)
    if e is None:
        msg = f"no paper log entry for {day}"
        raise ValueError(msg)
    for p in e["predictions"]:
        if p["id"] == "regime":
            p["actual"] = regime_close
            p["correct"] = regime_close == p["predicted"]
        elif p["id"].startswith("line:"):
            s = idx.get(p["id"][5:])
            if s is not None:
                p["actual"] = "yes" if s.close > p["level"] else "no"
                p["correct"] = p["actual"] == p["predicted"]
        elif p["id"].startswith("dd:"):
            s = idx.get(p["id"][3:])
            if s is not None and s.asof.isoformat() == day:
                if getattr(s, "volume_provisional", False):
                    # Same-day index volume is not final; settle_pending_dd grades it next run.
                    p["actual"] = "pending (index volume not final)"
                    p["correct"] = None
                else:
                    p["actual"] = "yes" if "DISTRIBUTION_DAY" in s.events_today else "no"
                    p["correct"] = p["actual"] == p["predicted"]
        elif p["id"].startswith("trig:"):
            sym = p["id"][5:]
            i = next(x for x in e["ideas"] if x["symbol"] == sym)
            b = bars.get(sym)
            if b is not None and b.dates[-1].isoformat() == day:
                hit, vr = _trigger_today(b, i["pivot"], i["zone_top"])
                p["close"] = round(float(b.close[-1]), 2)
                if math.isnan(vr) and i["pivot"] <= b.close[-1] <= i["zone_top"]:
                    p["actual"], p["correct"] = "unknown (no volume published for the session)", None
                    continue
                p["actual"] = "trigger" if hit else "no trigger"
                p["vol_ratio"] = None if math.isnan(vr) else round(vr, 2)
                p["correct"] = p["actual"] == p["predicted"]
    for pl in e["plans"]:
        b = bars.get(pl["symbol"])
        if b is None or b.dates[-1].isoformat() != day:
            pl["status"] = "no data"
            continue
        hit, vr = _trigger_today(b, pl["pivot"], pl["zone_top"])
        if not hit:
            vol = "volume unknown" if math.isnan(vr) else f"{vr:.2f}x volume"
            pl["status"] = f"not filled: trigger not met (close {b.close[-1]:.2f}, {vol})"
        elif not long_ok:
            pl["status"] = "not filled: market no longer in a confirmed uptrend at the close"
        else:
            px = float(b.close[-1])
            sh = int(pl["shares"])
            if sh * px > log["account"]["cash"]:
                sh = math.floor(log["account"]["cash"] / px)
            if sh <= 0:
                pl["status"] = "not filled: no paper cash"
                continue
            log["account"]["cash"] -= sh * px
            log["positions"].append({"id": f"{day}-{pl['symbol']}", "ticker": pl["symbol"], "opened": day, "entry": round(px, 2),
                                     "shares": sh, "tier": pl["tier"], "stop": round(px * (1 - STOP), 2),
                                     "stop_max": round(px * (1 - STOP_MAX), 2), "target1": round(px * (1 + TARGET), 2),
                                     "target2": round(px * 1.25, 2), "status": "open", "exit_date": None, "exit": None,
                                     "ret_pct": None, "pnl": None, "outcome": None, "last": round(px, 2)})
            pl["status"] = f"filled {sh} sh at {px:.2f} (paper)"
    _score(e)
    e["graded"] = True
    e["regime_close"] = regime_close
    return e


def _score(e: dict[str, Any]) -> None:
    graded = [p for p in e["predictions"] if p["correct"] is not None]
    e["score"] = {"correct": sum(p["correct"] for p in graded), "graded": len(graded),
                  "pct": round(100 * sum(p["correct"] for p in graded) / len(graded), 1) if graded else None}


def settle_pending_dd(log: dict[str, Any], index_bars: dict[str, Bars], now: datetime | None = None) -> int:
    """Grade distribution-day predictions left pending on provisional volume, once ``now`` is
    past the point where that session's index volume is final (``index_bars``: {index name:
    daily bars from a fresh fetch})."""
    from canslim.market import analyze_index, index_volume_provisional  # noqa: PLC0415

    now = now or datetime.now(UTC)
    n = 0
    for e in log["days"]:
        changed = False
        for p in e["predictions"]:
            if not (p["id"].startswith("dd:") and p["correct"] is None
                    and str(p.get("actual") or "").startswith("pending")):
                continue
            b = index_bars.get(p["id"][3:])
            k = next((j for j, d in enumerate(b.dates) if d.isoformat() == e["date"]), None) if b else None
            if b is None or k is None or index_volume_provisional(b.dates[k], now):
                continue
            st = analyze_index(b.upto(k + 1), p["id"][3:])
            if "DISTRIBUTION_DAY_PENDING" in st.events_today:
                continue  # Yahoo has not published this session's volume, or the one before it
            p["actual"] = "yes" if "DISTRIBUTION_DAY" in st.events_today else "no"
            p["correct"] = p["actual"] == p["predicted"]
            p["settled_later"] = True
            changed = True
            n += 1
        if changed:
            _score(e)
    return n


def grade_positions(log: dict[str, Any], bars: dict[str, Bars]) -> None:
    for pos in log["positions"]:
        if pos["status"] != "open":
            continue
        b = bars.get(pos["ticker"])
        if b is None:
            continue
        start = next((k for k, d in enumerate(b.dates) if d.isoformat() == pos["opened"]), None)
        if start is None:
            continue
        e = pos["entry"]
        for k in range(start + 1, len(b)):
            exit_px, how = None, None
            if b.low[k] <= e * (1 - STOP):
                exit_px = float(b.open[k]) if b.open[k] < e * (1 - STOP_MAX) else e * (1 - STOP)
                how = "stopped"
            elif b.high[k] >= e * (1 + TARGET):
                exit_px, how = e * (1 + TARGET), "target +20%"
            elif k - start >= HOLD:
                exit_px, how = float(b.close[k]), "time (60 sessions)"
            if exit_px is not None:
                pos.update(status="closed", exit_date=b.dates[k].isoformat(), exit=round(exit_px, 2), outcome=how,
                           ret_pct=round(100 * (exit_px / e - 1), 2), pnl=round(pos["shares"] * (exit_px - e), 2))
                log["account"]["cash"] += pos["shares"] * exit_px
                log["account"]["realized"] = round(log["account"]["realized"] + pos["pnl"], 2)
                break
        else:
            pos["last"] = round(float(b.close[-1]), 2)
            pos["ret_pct"] = round(100 * (b.close[-1] / e - 1), 2)


def stats(log: dict[str, Any]) -> dict[str, Any]:
    acct = log["account"]
    open_val = sum(p["shares"] * (p.get("last") or p["entry"]) for p in log["positions"] if p["status"] == "open")
    closed = [p for p in log["positions"] if p["status"] == "closed"]
    days = [d for d in log["days"] if d.get("score") and d["score"]["graded"]]
    n_c = sum(d["score"]["correct"] for d in days)
    n_g = sum(d["score"]["graded"] for d in days)
    return {
        "equity": round(acct["cash"] + open_val, 2), "cash": round(acct["cash"], 2),
        "return_pct": round(100 * ((acct["cash"] + open_val) / acct["start"] - 1), 2),
        "realized": acct["realized"], "open_positions": sum(p["status"] == "open" for p in log["positions"]),
        "closed_trades": len(closed), "win_rate_pct": round(100 * sum((p["pnl"] or 0) > 0 for p in closed) / len(closed), 1) if closed else None,
        "days_logged": len(log["days"]), "days_graded": len(days),
        "prediction_accuracy_pct": round(100 * n_c / n_g, 1) if n_g else None,
        "all_logged_before_open": all(d.get("logged_before_open") for d in log["days"]) if log["days"] else None,
    }


def render_md(log: dict[str, Any]) -> str:
    st = stats(log)
    out = ["# CAN SLIM paper log (research and paper trading only)", "",
           f"Equity ${st['equity']:,.2f} ({st['return_pct']:+.2f}%), cash ${st['cash']:,.2f}, "
           f"{st['open_positions']} open, {st['closed_trades']} closed, prediction accuracy "
           f"{st['prediction_accuracy_pct'] if st['prediction_accuracy_pct'] is not None else 'n/a'}%.", ""]
    for d in sorted(log["days"], key=lambda d: d["date"], reverse=True)[:30]:
        sc = d.get("score") or {}
        out.append(f"## {d['date']} (logged {d['logged_at'][:16]}Z, before open: {d['logged_before_open']}) "
                   f"- score {sc.get('correct', '-')}/{sc.get('graded', '-')}")
        for p in d["predictions"]:
            mark = "" if p["correct"] is None else (" ✓" if p["correct"] else " ✗")
            out.append(f"- {p['text']}: predicted **{p['predicted']}**, actual {p['actual'] or 'pending'}{mark}")
        for pl in d["plans"]:
            out.append(f"- Paper plan {pl['symbol']} ({pl['tier']}, {pl['shares']} sh): {pl['status']}")
        out.append("")
    if log["positions"]:
        out += ["## Positions", "", "| Ticker | Opened | Entry | Shares | Stop | Target | Status | Result |", "|---|---|---|---|---|---|---|---|"]
        out += [f"| {p['ticker']} | {p['opened']} | {p['entry']} | {p['shares']} | {p['stop']} | {p['target1']} | "
                f"{p['status']}{' (' + p['outcome'] + ')' if p['outcome'] else ''} | {p['ret_pct'] if p['ret_pct'] is not None else '-'}% |"
                for p in log["positions"]]
    return "\n".join(out) + "\n"
