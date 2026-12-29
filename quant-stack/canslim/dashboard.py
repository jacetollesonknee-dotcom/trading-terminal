"""Flatten a run into the JSON file the CAN SLIM dashboard artifact reads.

One file, one key per dataset; every value is a list of flat records so the
dashboard can show, mark and download each table.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from canslim.scoring import Scored


def _r(x: float | None, d: int = 2) -> float | None:
    if x is None or x != x:
        return None
    return round(float(x), d)


def _idea(s: Scored, lst: str) -> dict[str, Any]:
    t, f, z = s.tech, s.fund, s.sizing
    b = t.base if t else None
    eps_q = f.latest_eps_yoy if f else None
    return {
        "symbol": s.symbol, "list": lst, "name": (f.name if f and f.name else ""),
        "status": t.status if t else "", "close": _r(t.close) if t else None,
        "pivot": b.pivot if b else None,
        "buy_zone_top": _r(b.pivot * 1.05) if b else None,
        "pct_from_pivot": _r((t.close / b.pivot - 1) * 100, 1) if (t and b) else None,
        "volume_needed": int(1.4 * t.avg_vol50) if t else None,
        "stop": z.stop if z else None, "size_tier": z.tier if z else "", "size_pct": z.size_pct if z else None,
        "shares": z.shares if z else None, "score": s.score, "rs": s.rs_rating, "ud_grade": s.ud_grade,
        "group": s.group_rank, "base": f"{b.kind} {b.weeks:.0f}w {b.depth_pct:.0f}%" if b else "",
        "stage": t.base_stage if t else None, "eps_q_yoy": _r(eps_q, 0),
        "eps_basis": f.eps_basis if f else "", "next_earnings": (f.next_earnings_est or "") if f else "",
        "factors": " ".join(f"{k}{'✓' if v else ('✗' if v is False else '?')}" for k, v in s.factors.items()),
        "reason": s.reason, "notes": "; ".join(s.notes[:4]),
        "rs_line_high": t.rs_line_new_high if t else None, "breakout_vol": _r(t.breakout_vol_ratio) if t else None,
    }


def desk_pool(r: dict[str, Any]) -> list[dict[str, Any]]:
    """Every scored setup with 5 or more signals, for the research desk's ranking (``canslim.desk``)."""
    out: dict[str, dict[str, Any]] = {}
    groups = (("buy", r["buyable"]), ("watch", r["watchlist"]), ("screened", r.get("rejected", [])), ("screened", r.get("ranking", [])))
    for lst, xs in groups:
        for s in xs:
            if lst != "screened" or s.score >= 5:
                out.setdefault(s.symbol, _idea(s, lst))
    return list(out.values())


def _tracking(r: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    keep = ("issued", "ticker", "class", "market_status", "pivot", "buy_zone_top", "stop", "stop_max", "target1",
            "target2", "size_tier", "size_pct", "score", "status", "triggered", "trigger_date", "entry", "outcome",
            "exit_date", "ret_pct", "max_gain_pct", "reached_25", "sessions")
    out["ledger"] = [{k: row.get(k) for k in keep} for row in sorted(
        r.get("ledger") or [], key=lambda x: (x["issued"], x["ticker"]), reverse=True)][:300]
    out["ledger_stats"] = [dict(x) for x in (r.get("ledger_stats") or [])]
    out["ibd_log"] = [{
        "date": d["date"], "engine_status": d.get("engine_status"), "ibd_status": d.get("ibd_status"),
        "market_agree": d.get("market_agree"), "market_reason": d.get("market_reason") or "",
        "stocks_compared": sum(1 for x in d.get("stocks", []) if x.get("agree") is not None),
        "stocks_agree": sum(1 for x in d.get("stocks", []) if x.get("agree")),
        "disagreements": "; ".join(f"{x['ticker']}: {x.get('reason') or 'unexplained'}"
                                   for x in d.get("stocks", []) if x.get("agree") is False),
    } for d in sorted(r.get("ibd_log") or [], key=lambda d: d["date"], reverse=True)][:120]
    out["ibd_agreement"] = [dict(x) for x in (r.get("ibd_agreement") or [])]
    out["improvements"] = [dict(x) for x in (r.get("improvements") or [])][-100:]
    # full copies so a run without git access can restore its history from the dashboard
    out["ledger_raw"] = [dict(x) for x in (r.get("ledger") or [])]
    out["ibd_log_raw"] = [dict(x) for x in (r.get("ibd_log") or [])]
    return out


def build(r: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    regime = r["regime"].value
    idx = r["indexes"]
    out: dict[str, list[dict[str, Any]]] = {}
    out["summary"] = [{
        "asof": str(r["asof"]), "session": r["session"], "generated_at": r["generated_at"][:16] + "Z",
        "regime": regime, "long_allowed": r["long_allowed"], "short_allowed": r["short_allowed"],
        "stance": r["stance"], "n_buy": len(r["buyable"]), "n_watch": len(r["watchlist"]),
        "n_short": len(r["shorts"]), "scanned": r["scanned"], "rank_universe": r.get("rank_universe"),
    }]
    out["alerts"] = [{"n": i + 1, "alert": a} for i, a in enumerate(r["alerts"])]
    out["market"] = [{
        "index": s.name, "close": _r(s.close), "change_pct": _r(s.change_pct), "vol_vs_prior_pct": _r(s.volume_vs_prior_pct, 0),
        "ema21": _r(s.ema21), "sma50": _r(s.sma50), "sma200": _r(s.sma200),
        "above_21": s.close > s.ema21, "above_50": s.close > s.sma50, "above_200": s.close > s.sma200,
        "state": s.state.value, "distribution_days": s.dd_count, "off_high_pct": _r(s.drawdown_pct, 1),
        "rally_day": s.rally_day, "ftd_date": str(s.ftd_date) if s.ftd_date else "",
        "ftd_gain_pct": _r(s.ftd_gain_pct), "ftd_notes": "; ".join(s.ftd_quality_notes),
        "power_trend": s.power_trend, "line_in_sand": _r(s.line_in_sand),
        "events_today": ", ".join(s.events_today),
    } for s in idx]
    mac = r.get("macro")
    out["macro"] = [{"series": x.label, "id": x.id, "value": _r(x.value), "asof": x.asof,
                     "chg_20d": _r(x.chg_20d)} for x in (mac.series if mac else [])]
    out["events"] = [{"next_fomc": str(mac.next_fomc) if mac and mac.next_fomc else "",
                      "fomc_in_days": mac.fomc_in_days if mac else None,
                      "flags": "; ".join(mac.flags) if mac else "",
                      "auctions": ", ".join(f"{a['date']} {a['security']}" for a in (mac.auctions if mac else []))}]
    ideas = [_idea(s, "buy") for s in r["buyable"]] + [_idea(s, "watch") for s in r["watchlist"][:15]]
    ideas += [_idea(s, "screened") for s in r.get("rejected", [])[:15]]
    out["ideas"] = ideas
    out["desk_pool"] = desk_pool(r)
    out["ranking"] = []
    for i, x in enumerate(r.get("ranking", []), 1):
        t, o, pl, z = x.tech, x.odds, x.plan, x.sizing
        if not (t and o and pl):
            continue
        out["ranking"].append({
            "rank": i, "symbol": x.symbol, "status": t.status,
            "verdict": "BUY" if (x.actionable and r["long_allowed"]) else x.reason.split(" (")[0],
            "quintile": o.quintile, "p_target": o.hit_target_pct, "p_profit": o.profit_pct, "exp_return": o.avg_ret_pct,
            "close": _r(t.close), "entry_low": pl.entry_low, "entry_high": pl.entry_high,
            "trigger_volume": int(1.4 * t.avg_vol50), "stop": pl.stop, "stop_max": pl.stop_max,
            "target1": pl.target1, "target2": pl.target2, "score": x.score, "rs": x.rs_rating,
            "size": f"{z.tier} {z.size_pct:g}%" if z else "", "shares": z.shares if z else None,
            "base": f"{t.base.kind} {t.base.weeks:.0f}w {t.base.depth_pct:.0f}%" if t.base else "",
            "eps_q_yoy": _r(x.fund.latest_eps_yoy, 0) if x.fund else None,
            "next_earnings": (x.fund.next_earnings_est or "") if x.fund else "",
        })
    out["live"] = [dict(c) for c in (r.get("live_checks") or [])]
    out["scan_funnel"] = [dict(x) for x in (r.get("funnel") or [])]
    out["scan_misses"] = [dict(x) for x in (r.get("misses") or [])]
    out.update(_tracking(r))
    md = r.get("model") or {}
    v = md.get("validation") or {}
    out["calibration"] = [dict(q) for q in v.get("quintiles", [])]
    out["model_meta"] = [{"auc": v.get("auc"), "test_n": v.get("test_n"), "train_n": v.get("train_n"),
                          "test_from": v.get("test_from"), "test_to": v.get("test_to"),
                          "base_rate": v.get("test_base_rate_pct"),
                          "drivers": ", ".join(f"{d['feature']} ({d['weight']:+.2f})" for d in md.get("drivers", [])[:6])}] if v else []
    out["ibd"] = []
    for x in r.get("ibd_check", []):
        sc = x.get("scored")
        row = {"symbol": x["ticker"], "show_date": str(x["date"]), "episode": x["episode"],
               "source": x.get("source", "show"), "ibd_call": x.get("call")}
        if sc is not None:
            row |= {k: v for k, v in _idea(sc, "ibd").items() if k in (
                "status", "pivot", "score", "rs", "factors", "reason", "close", "pct_from_pivot")}
            row["strict_verdict"] = "BUYABLE" if (sc.actionable and r["long_allowed"]) else sc.reason
        out["ibd"].append(row)
    out["groups"] = [dict(g) for g in r.get("groups", [])[:15]]
    out["shorts"] = [{
        "symbol": s.symbol, "pattern": s.short.pattern if s.short else "", "score": s.score, "rs": s.rs_rating,
        "close": _r(s.short.close) if s.short else None, "off_peak_pct": _r(s.short.off_peak_pct, 0) if s.short else None,
        "entry_low": s.short.entry_low if s.short else None, "entry_high": s.short.entry_high if s.short else None,
        "stop": s.short.stop if s.short else None, "allowed": r["short_allowed"],
    } for s in (r["shorts"] or [x for x in r.get("short_radar", []) if x.score >= 5][:10])]
    bt = r.get("backtest") or {}
    sm = bt.get("summary") or {}
    rows = []
    for name, v in [("All volume breakouts", sm.get("all")), ("With M & L rules", sm.get("rules (uptrend & RS>=80)"))]:
        if v and v.get("n"):
            rows.append({"slice": name, "kind": "rule", **v})
    for k, v in (sm.get("base") or {}).items():
        if v.get("n"):
            rows.append({"slice": k, "kind": "base", **v})
    for k, v in (sm.get("rs") or {}).items():
        if v.get("n"):
            rows.append({"slice": k, "kind": "rs", **v})
    out["backtest"] = rows
    out["backtest_meta"] = [{**(bt.get("params") or {}), "caveats": "; ".join(bt.get("caveats") or [])}] if bt else []
    return out


def write(r: dict[str, Any], out_dir: Path) -> Path:
    data = build(r)
    hist_f = out_dir / "history.json"
    hist = json.loads(hist_f.read_text()) if hist_f.exists() else []
    s = data["summary"][0]
    key = (s["asof"], s["session"])
    hist = [h for h in hist if (h["asof"], h["session"]) != key]
    hist.append({"asof": s["asof"], "session": s["session"], "regime": s["regime"],
                 "n_buy": s["n_buy"], "n_watch": s["n_watch"],
                 "nasdaq": data["market"][0]["close"] if data["market"] else None})
    hist = sorted(hist, key=lambda h: (h["asof"], h["session"]))[-400:]
    hist_f.write_text(json.dumps(hist, indent=0))
    data["history"] = hist
    data.update(paper_and_shadow(out_dir))
    data.update(strategy_tables(out_dir))
    data.update(finder_tables(out_dir, data.get("ranking") or []))
    f = out_dir / "dashboard.json"
    f.write_text(json.dumps(data, default=str, separators=(",", ":")))
    return f


PORTFOLIO_KEYS = ("portfolio_stats", "portfolio_curve", "portfolio_years", "portfolio_meta")
STRATEGY_KEYS = ("strategy_rules", "strategy_stacks", "strategy_buckets", "strategy_meta")


def strategy_tables(out_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Per-rule backtest statistics (written by ``canslim backtest`` / ``strategy-stats``)."""
    f = out_dir / "strategy_stats.json"
    d = json.loads(f.read_text()) if f.exists() else {}
    out = {k: list(d.get(k) or []) for k in STRATEGY_KEYS}
    pf = out_dir / "portfolio.json"
    pd = json.loads(pf.read_text()) if pf.exists() else {}
    out.update({k: list(pd.get(k) or []) for k in PORTFOLIO_KEYS})
    from canslim import gates  # noqa: PLC0415

    out.update(gates.tables(out_dir))
    return out


def finder_tables(out_dir: Path, ranking: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    from canslim import conviction, finder, markets, playbook  # noqa: PLC0415

    f = out_dir / "ibd_lessons.json"  # short paraphrased summaries of IBD's shows, never transcript text
    ls = json.loads(f.read_text()) if f.exists() else {}
    return (finder.tables(out_dir, ranking) | conviction.tables(out_dir) | playbook.tables(out_dir) | markets.tables(out_dir)
            | {"ibd_lessons": ls.get("lessons", []), "ibd_lessons_meta": ls.get("meta", [])})


def paper_and_shadow(out_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Tables for the predictions, paper portfolio and test-version sections."""
    from canslim import ledger, paper, shadow  # noqa: PLC0415

    log = paper.load(out_dir / "paper_log.json")
    days = sorted(log["days"], key=lambda d: d["date"], reverse=True)
    preds = []
    for d in days[:10]:
        for p in d["predictions"]:
            preds.append({"date": d["date"], "id": p["id"], "prediction": p["text"], "predicted": p["predicted"],
                          "actual": p["actual"] or "pending",
                          "result": "pending" if p["correct"] is None else ("right" if p["correct"] else "wrong"),
                          "logged_before_open": d.get("logged_before_open")})
    st = paper.stats(log)
    pstats = [{"metric": k.replace("_", " "), "value": v} for k, v in st.items()]
    pos = [{k: p.get(k) for k in ("ticker", "opened", "entry", "shares", "tier", "stop", "target1", "status",
                                  "last", "exit_date", "exit", "ret_pct", "pnl", "outcome")}
           for p in sorted(log["positions"], key=lambda p: p["opened"], reverse=True)]
    plans = [{"date": d["date"], "symbol": pl["symbol"], "tier": pl["tier"], "shares": pl["shares"],
              "pivot": pl["pivot"], "status": pl["status"]} for d in days[:10] for pl in d["plans"]]
    sdoc = shadow.load(out_dir / "shadow.json")
    srows = ledger.stats(ledger.load(out_dir / "shadow" / "ledger.json"))
    sh = [{"id": p.get("id"), "created": p.get("created"), "description": p.get("description"),
           "changes": "; ".join(f"{k} = {v}" for k, v in (p.get("changes") or {}).items()), "status": p.get("status"),
           "backtest": (p.get("backtest") or {}).get("summary_line", "")} for p in sdoc.get("proposals", [])]
    rec = next((r for r in srows if r["scope"].startswith("record")), None)
    if rec and sh:
        for x in sh:
            if x["status"] == "testing":
                x["shadow_record"] = (f"{rec['issued']} issued, {rec['triggered']} triggered, hit rate "
                                      f"{rec['hit_rate_pct'] if rec['hit_rate_pct'] is not None else 'n/a'}%")
    # paper_log_raw: the full log, so a run whose predecessor could not push can restore it
    return {"predictions": preds, "paper_stats": pstats, "paper_positions": pos, "paper_plans": plans, "shadow": sh,
            "paper_log_raw": log}


def refresh_tracking(out_dir: Path) -> Path:
    """Rewrite the ledger / IBD / improvement / paper / test-version tables of an existing dashboard.json."""
    from canslim import ibd_log, ledger  # noqa: PLC0415

    f = out_dir / "dashboard.json"
    data = json.loads(f.read_text())
    data.update(paper_and_shadow(out_dir))
    data.update(strategy_tables(out_dir))
    data.update(finder_tables(out_dir, data.get("ranking") or []))
    rows = ledger.load(out_dir / "ledger.json")
    log = ibd_log.load(out_dir / "ibd_log.json")
    imp_f = out_dir / "improvements.json"
    tracked = build_tracking(rows, log, json.loads(imp_f.read_text()) if imp_f.exists() else [])
    data.update(tracked)
    f.write_text(json.dumps(data, default=str, separators=(",", ":")))
    return f


def build_tracking(rows: list[dict[str, Any]], log: list[dict[str, Any]], imp: list[dict[str, Any]]) -> dict[str, Any]:
    from canslim import ibd_log, ledger  # noqa: PLC0415

    fake = {"ledger": rows, "ledger_stats": ledger.stats(rows), "ibd_log": log,
            "ibd_agreement": ibd_log.agreement(log), "improvements": imp}
    return dict(_tracking(fake))


def numbers(obj: Any, path: str = "") -> dict[str, float]:
    """Flatten every numeric value (timestamps excluded) for change detection."""
    out: dict[str, float] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("generated_at", "updated", "at"):
                continue
            out.update(numbers(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(numbers(v, f"{path}[{i}]"))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[path] = float(obj)
    return out


def restore_tracking(src: Path, out_dir: Path) -> dict[str, int]:
    """Merge ledger / IBD log / improvements from an uploaded dashboard.json into ``out_dir``.

    Rows are matched by ledger ``id`` and log ``date``; the copy that has progressed further
    (more sessions graded, or IBD side filled) wins. Nothing is ever deleted.
    """
    from canslim import ibd_log, ledger  # noqa: PLC0415

    d = json.loads(src.read_text())
    counts = {}
    rows = {r["id"]: r for r in ledger.load(out_dir / "ledger.json")}
    for r in d.get("ledger_raw") or []:
        mine = rows.get(r["id"])
        if mine is None or (r.get("exit_date") or "", r.get("sessions") or 0) > (mine.get("exit_date") or "", mine.get("sessions") or 0):
            rows[r["id"]] = r
    ledger.save(out_dir / "ledger.json", sorted(rows.values(), key=lambda r: (r["issued"], r["ticker"])))
    counts["ledger"] = len(rows)
    log = {r["date"]: r for r in ibd_log.load(out_dir / "ibd_log.json")}
    for r in d.get("ibd_log_raw") or []:
        mine = log.get(r["date"])
        if mine is None or (mine.get("ibd_status") is None and r.get("ibd_status") is not None):
            log[r["date"]] = r
    ibd_log.save(out_dir / "ibd_log.json", sorted(log.values(), key=lambda r: r["date"]))
    counts["ibd_log"] = len(log)
    imp_f = out_dir / "improvements.json"
    imp = json.loads(imp_f.read_text()) if imp_f.exists() else []
    seen = {(x.get("date"), x.get("pr")) for x in imp}
    imp += [x for x in d.get("improvements") or [] if (x.get("date"), x.get("pr")) not in seen]
    imp_f.write_text(json.dumps(imp, indent=1))
    counts["improvements"] = len(imp)
    raw = d.get("paper_log_raw")
    if isinstance(raw, dict) and raw.get("days"):
        from canslim import paper  # noqa: PLC0415

        f = out_dir / "paper_log.json"
        merged = merge_paper(paper.load(f), raw)
        paper.save(f, merged)
        counts["paper_days"] = len(merged["days"])
    return counts


def merge_paper(mine: dict[str, Any], theirs: dict[str, Any]) -> dict[str, Any]:
    """Union of two paper logs: per day the copy with more graded predictions wins, and the
    account and positions come from whichever log has progressed further. Nothing is deleted."""
    def graded(day: dict[str, Any]) -> int:
        return sum(p.get("correct") is not None for p in day.get("predictions", []))

    def progress(log: dict[str, Any]) -> tuple[Any, ...]:
        ps = log.get("positions", [])
        return (sum(p.get("status") == "closed" for p in ps), len(ps),
                max((x["date"] for x in log.get("days", []) if graded(x)), default=""))

    days = {x["date"]: x for x in mine.get("days", [])}
    for x in theirs.get("days", []):
        if x["date"] not in days or graded(x) > graded(days[x["date"]]):
            days[x["date"]] = x
    lead = theirs if progress(theirs) > progress(mine) else mine
    other = mine if lead is theirs else theirs
    have = {(p["ticker"], p["opened"]) for p in lead.get("positions", [])}
    extra = [p for p in other.get("positions", []) if (p["ticker"], p["opened"]) not in have]
    if extra:  # never silently drop a trade; cash can't be reconciled across two diverged accounts
        import sys  # noqa: PLC0415

        print(  # noqa: T201
            f"[warn] paper log: {len(extra)} position(s) only in the other copy, kept for review", file=sys.stderr)
    out = {**lead, "days": [days[k] for k in sorted(days)]}
    if extra:
        out["unreconciled_positions"] = extra
    return out
