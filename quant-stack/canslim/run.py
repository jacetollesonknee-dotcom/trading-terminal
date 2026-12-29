"""Orchestrator: ``python -m canslim run --session pre|post``.

Writes ``reports/canslim/<date>-<session>.md`` + ``.json`` and updates
``reports/canslim/state.json`` (used to emit *changes* as alerts).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import statistics
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

from canslim import ibd_log as ibdlog_mod
from canslim import ledger as ledger_mod
from canslim import sec
from canslim.adjusted_eps import AdjustedEPS, build_profile
from canslim.bars import Bars
from canslim.dashboard import write as write_dashboard
from canslim.data import (
    align,
    drop_open_session,
    fetch_extended_quote,
    fetch_many,
    gap_alerts,
    sessions,
)
from canslim.features import setup_features
from canslim.fundamentals import AlphaVantageEPS, EdgarClient, Fundamentals
from canslim.indicators import (
    ibd_style_rs_raw,
    percentile_ranks,
    ud_grade,
    up_down_volume_ratio,
    vol_mean,
)
from canslim.macro import build as build_macro
from canslim.market import (
    LONG_OK,
    SHORT_OK,
    IndexStatus,
    Regime,
    analyze_index,
    combine,
    index_volume_provisional,
)
from canslim.meta_store import is_fund, load_sic, update_sic
from canslim.model import calibrated as model_calibrated
from canslim.model import load as load_model
from canslim.model import predict as model_predict
from canslim.report import render_markdown
from canslim.scoring import Odds, Scored, score_long, score_short
from canslim.technicals import StockTech, analyze_short, analyze_stock
from canslim.universe import is_liquid, rankable, sec_listed

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "reports" / "canslim"
CACHE = ROOT / "data" / "canslim" / "cache"
INDEXES = {"^IXIC": "Nasdaq Composite", "^GSPC": "S&P 500"}
LONG_STATUSES = {"BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE", "SETTING_UP", "ABOVE_PIVOT_NO_TRIGGER", "IN_BASE"}


def load_universe(path: Path) -> list[str]:
    out: list[str] = []
    for raw in path.read_text().splitlines():
        body = raw.split("#", 1)[0]
        out.extend(tok.strip().upper() for tok in body.split() if tok.strip())
    return list(dict.fromkeys(out))


def _jsonable(o: Any) -> Any:
    if is_dataclass(o) and not isinstance(o, type):
        return {k: _jsonable(v) for k, v in asdict(o).items()}
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):  # numpy scalar
        o = o.item()
    if isinstance(o, float) and (o != o or o in (float("inf"), float("-inf"))):
        return None
    return o


RANK_STATUSES = {"BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE", "SETTING_UP", "ABOVE_PIVOT_NO_TRIGGER", "IN_BASE"}


def odds_for(model: dict[str, Any], b: Bars, bench: Bars, t: StockTech, rs: int, market_ok: bool) -> Odds | None:
    """Model odds for a live setup. Not yet broken out -> assume it triggers on the minimum 1.4x volume."""
    if t.base is None:
        return None
    broke = t.status in ("BREAKOUT", "IN_BUY_ZONE", "BACK_IN_BUY_ZONE") and t.breakout_vol_ratio
    vr = float(t.breakout_vol_ratio) if broke else 1.4
    if not broke:
        # Score the setup as it would look on its breakout day: closing at the pivot
        # on the minimum 1.4x volume (the model was fit on breakout-day features).
        piv = t.base.pivot
        hi = b.high.copy()
        lo = b.low.copy()
        cl = b.close.copy()
        vo = b.volume.copy()
        cl[-1], hi[-1], lo[-1] = piv, max(hi[-1], piv), min(lo[-1], piv)
        vo[-1] = 1.4 * t.avg_vol50
        b = Bars(b.symbol, b.dates, b.open, hi, lo, cl, vo)
    try:
        f = setup_features(b, bench, len(b) - 1, t.base, rs, vr, market_ok)
    except Exception:
        return None
    p = model_predict(model, f)
    q = int(np.digitize([p], model["ev_edges"])[0]) + 1  # 1..5
    hit, win, ret = model_calibrated(model, p)
    return Odds(q, round(hit, 1), round(win, 1), round(ret, 2), p)


def _model_summary(model: dict[str, Any] | None) -> dict[str, Any] | None:
    if not model:
        return None
    return {k: model.get(k) for k in ("trained_on", "base_rate_pct", "validation", "drivers")}


def apply_release_eps(f: Fundamentals, adj: AdjustedEPS, cik: int | None) -> None:
    """Fill adjusted EPS growth from the company's own earnings releases (SEC 8-K/6-K Ex-99)."""
    if cik is None:
        return
    p = build_profile(adj, cik)
    if p is not None and p.unread:
        f.unread = f.unread or p.unread  # no verdict: GAAP stands in only when the company reports no adjusted EPS
        return
    if p is None or not p.current or not p.q_yoy or p.q_yoy[-1] is None:
        if p is not None and not p.current:
            f.adj_source = "stale"  # newest release not parsed: keep GAAP rather than an old quarter
        return
    f.adj_q_labels = p.q_dates[-4:]
    f.adj_q_eps_yoy = p.q_yoy[-4:]
    if len(p.annual) == 3 and all(x is not None for x in p.annual):
        f.adj_annual_growth = [None, *p.annual]
    f.adj_source = f"company releases, {p.method}"
    if f.error and not f.unread:
        f.error = None  # foreign filer rescued by its own releases


def read_earnings(s: str, edgar: EdgarClient, adj: AdjustedEPS, av: AlphaVantageEPS) -> Fundamentals:
    """C and A for one stock: the company's adjusted EPS, GAAP when it reports none, ``unread`` when SEC did not answer."""
    try:
        f, cik = edgar.fundamentals(s), edgar.cik(s)
    except Exception as e:
        return Fundamentals(s, error=str(e), unread=sec.why_unread(e))
    apply_release_eps(f, adj, cik)
    if not f.adj_q_eps_yoy:
        with _AV_TURN:  # Alpha Vantage allows one call at a time
            av.enrich(f)
        if f.adj_q_eps_yoy and len(f.adj_annual_growth) >= 3 and not f.error:
            f.unread = ""  # both rules can be judged on Alpha Vantage's adjusted EPS
    if f.error and f.adj_q_eps_yoy and not f.unread:
        f.error = None  # foreign filer rescued by adjusted EPS
    return f


_AV_TURN = threading.Lock()


def read_all_earnings(syms: list[str], edgar: EdgarClient, adj: AdjustedEPS, av: AlphaVantageEPS,
                      workers: int = 4) -> dict[str, Fundamentals]:
    """``read_earnings`` for every stock, a few at a time. ``sec`` still spaces the requests for all of them
    together. Share classes of one company stay in one worker, since they share cache files."""
    companies: dict[Any, list[str]] = {}
    for s in syms:
        try:
            cik = edgar.cik(s)
        except Exception:
            cik = None
        companies.setdefault(cik or s, []).append(s)

    def one(group: list[str]) -> list[tuple[str, Fundamentals]]:
        got = [(s, read_earnings(s, edgar, adj, av)) for s in group]
        adj.save(every_s=60)
        return got

    with ThreadPoolExecutor(workers) as ex:
        done = dict(x for g in ex.map(one, companies.values()) for x in g)
    return {s: done[s] for s in syms}


def data_alerts(idx: list[IndexStatus], idx_bars: dict[str, Bars], bars: dict[str, Bars],
                funds: dict[str, Fundamentals]) -> list[str]:
    """What this scan could not know: blank price sessions, and earnings SEC did not hand over."""
    out = gap_alerts({n: idx_bars[s] for s, n in INDEXES.items()}, bars)
    for x in idx:
        if x.unsettled_dates:
            n = len(x.unsettled_dates)
            out.append(f"DATA: {x.name} fell on {', '.join(f'{d:%m/%d}' for d in x.unsettled_dates)} on unknown volume: "
                       f"undecided, not cleared. Distribution days: {x.dd_count}, or up to {x.dd_count + n}.")
        if x.unsettled_ftd:
            out.append(f"DATA: {x.name} may have had a follow-through day on {x.unsettled_ftd:%m/%d}; its volume is unknown.")
    unread = {s: f.unread for s, f in funds.items() if f.unread}
    if unread:
        why = ", ".join(f"{k} ({n})" for k, n in Counter(unread.values()).most_common(3))
        names = ", ".join(list(unread)[:12]) + (f" and {len(unread) - 12} more" if len(unread) > 12 else "")
        out.append(f"DATA: SEC filings could not be read for {len(unread)} of {len(funds)} stocks checked - {why}. They are "
                   f"'earnings unverified', not judged on GAAP EPS: {names}")
    return out


def _load_backtest(out_dir: Path) -> dict[str, Any] | None:
    f = out_dir / "backtest.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    return {k: d.get(k) for k in ("params", "summary", "summary_2022_on", "caveats", "generated_at")}


def stance(regime: Regime, idx: list[IndexStatus], n_long: int, n_short: int) -> str:
    fresh_ftd = any(s.ftd_date and (idx[0].asof - s.ftd_date).days <= 10 for s in idx)
    if regime in LONG_OK:
        if fresh_ftd:
            return ("New uptrend (fresh follow-through) - start with 1-2 pilot buys in the best "
                    "setups only; add exposure in steps (20% -> 40% -> 60%+) only as pilots work "
                    "and the FTD holds.")
        if regime == Regime.POWER_UPTREND and n_long >= 3:
            return "Aggressive long - Power Trend with multiple quality setups."
        return "Long - selective; buy only proper breakouts." if n_long else (
            "Uptrend but no qualifying setups today - patience; cash is a position.")
    if regime == Regime.UNDER_PRESSURE:
        return ("Selective only / defensive - no new buys; tighten stops, take profits in "
                "extended winners, cut laggards.")
    if regime in SHORT_OK:
        return "Short-biased - " + (f"{n_short} short setup(s)" if n_short else "cash until short setups form") + "."
    return "Mostly cash - wait for a follow-through day."


def ibd_focus(edgar: EdgarClient, n: int = 5) -> list[dict[str, Any]]:
    """Stocks IBD featured in its last ``n`` daily shows (empty list on failure)."""
    from canslim.ibd_feed import fetch_episodes  # noqa: PLC0415

    try:
        edgar.cik("AAPL")  # loads + caches the SEC ticker list
        raw = edgar._cached_json(
            "company_tickers", "https://www.sec.gov/files/company_tickers.json", 7 * 86400,
        )
        titles: dict[str, str] = {}
        for v in raw.values():
            titles.setdefault(v["title"], v["ticker"].upper())
        eps = fetch_episodes(n, titles)
    except Exception as e:
        print(f"[warn] IBD feed unavailable: {e}", file=sys.stderr)
        return []
    return [
        {"ticker": tic, "name": name, "date": ep.day, "episode": ep.title}
        for ep in eps for name, tic in ep.tickers.items()
    ]


def run(session: str, universe_file: Path | None, out_dir: Path, portfolio: float,
        max_fund: int = 250, use_ibd: bool = True) -> dict[str, Any]:
    """``universe_file=None`` scans the whole market (default)."""
    started = datetime.now(UTC)
    edgar = EdgarClient(CACHE)
    universe = load_universe(universe_file) if universe_file else sec_listed(CACHE)
    ibd = ibd_focus(edgar) if use_ibd else []
    if use_ibd:  # stocks added from IBD's website or other IBD videos, checked like the shows' stocks
        from canslim import ibd_sources  # noqa: PLC0415

        have = {x["ticker"] for x in ibd}
        ibd += [x for x in ibd_sources.recent(out_dir, started.date()) if x["ticker"] not in have]
    ibd_tickers = list(dict.fromkeys(x["ticker"] for x in ibd))
    universe = list(dict.fromkeys(universe + ibd_tickers))
    idx_bars = fetch_many(list(INDEXES))
    missing = [s for s in INDEXES if s not in idx_bars]
    if missing:
        msg = f"index data unavailable: {missing}"
        raise RuntimeError(msg)
    # a session both indexes have but a stock lacks is a gap in Yahoo's history, and the other way round below
    allbars = fetch_many(universe, known=set.intersection(*(set(b.dates) for b in idx_bars.values())))
    # Intraday run: today's bar is incomplete. Keep it aside for live trigger checks
    # and run every rule on completed sessions only.
    live_today: dict[str, tuple[float, float, float]] = {}  # sym -> (last, volume so far, day high)
    elapsed = 0.0
    if session == "intraday":
        now = datetime.now(ZoneInfo("America/New_York"))
        today = now.date()
        elapsed = min(1.0, max(0.05, ((now.hour * 60 + now.minute) - 570) / 390))
        for s, b in list(allbars.items()):
            if b.dates and b.dates[-1] == today:
                live_today[s] = (float(b.close[-1]), float(b.volume[-1]), float(b.high[-1]))
                allbars[s] = b.upto(len(b) - 1)
        for s, b in list(idx_bars.items()):
            if b.dates and b.dates[-1] == today:
                idx_bars[s] = b.upto(len(b) - 1)
    # The session date is the last date most stocks agree on. Yahoo sometimes
    # publishes index bars a session ahead of (or behind) stock bars; line the
    # indexes up to the stocks instead of dropping the stocks.
    last_dates = Counter(b.dates[-1] for b in allbars.values() if len(b))
    asof = last_dates.most_common(1)[0][0] if last_dates else idx_bars["^GSPC"].dates[-1]
    idx_bars = align(idx_bars, [d for d in sessions(allbars.values()) if d <= asof])
    for s, b in list(idx_bars.items()):
        k = sum(1 for d in b.dates if d <= asof)
        idx_bars[s] = b.upto(k)
    # After the close Yahoo's same-day index volume is still incomplete: volume-dependent
    # calls on today's bar (distribution day, FTD) stay pending until the next run.
    run_now = datetime.now(UTC)
    idx = [analyze_index(idx_bars[s], n, volume_provisional=session == "post"
                         and index_volume_provisional(idx_bars[s].dates[-1], run_now))
           for s, n in INDEXES.items()]
    regime = combine(idx)
    bench = idx_bars["^GSPC"]
    macro = build_macro(asof)
    allbars = {s: b for s, b in allbars.items() if len(b) and b.dates[-1] == asof}
    rankset = {s: b for s, b in allbars.items() if rankable(b)}
    rs_raw = {s: ibd_style_rs_raw(b.close) for s, b in rankset.items()}
    rs = percentile_ranks(rs_raw)
    bars = {s: b for s, b in rankset.items() if is_liquid(b) or s in ibd_tickers}
    techs: dict[str, StockTech] = {}
    for s, b in bars.items():
        try:
            techs[s] = analyze_stock(b, bench, rs_raw[s], session=session)
        except Exception as e:
            print(f"[warn] {s}: technicals failed: {e}", file=sys.stderr)
    ud = {s: up_down_volume_ratio(b.close, b.volume) for s, b in bars.items()}

    try:
        # industry group proxy: SEC SIC description, ranked by median member RS
        sic = update_sic(edgar, list(bars), limit=400)
        groups: dict[str, list[int]] = {}
        sym_group: dict[str, str] = {}
        for s in bars:
            ind = (sic.get(s) or ["", "", ""])[1]
            if ind:
                sym_group[s] = ind
                groups.setdefault(ind, []).append(rs[s])
        ranked = sorted(
            ((statistics.median(v), g) for g, v in groups.items() if len(v) >= 3), reverse=True,
        )
        g_rank = {g: i + 1 for i, (_, g) in enumerate(ranked)}
        n_groups = len(ranked)
        group_table = [
            {"rank": i + 1, "group": g, "median_rs": round(m), "members": len(groups[g])}
            for i, (m, g) in enumerate(ranked)
        ]

        def group_info(s: str) -> tuple[bool | None, bool | None, str]:
            g = sym_group.get(s)
            if g is None or g not in g_rank:
                return None, None, (g or "n/a") + " (unranked)"
            r = g_rank[g]
            return r <= max(1, round(0.4 * n_groups)), r > n_groups / 2, f"{g} #{r}/{n_groups}"

        long_c = [
            s for s, t in techs.items()
            if not is_fund(s, sic) and t.status in LONG_STATUSES and rs[s] >= 80 and t.base is not None
            and (t.status != "IN_BASE" or t.close >= t.base.pivot * 0.90)
        ]
        long_c.sort(key=lambda s: -rs[s])
        # setup odds for every live setup, from the backtest-fitted model
        model = load_model(DEFAULT_OUT / "model.json")
        odds: dict[str, Odds] = {}
        if model is not None:
            for s, t in techs.items():
                if is_fund(s, sic) or t.base is None or t.status not in RANK_STATUSES or rs[s] < 70:
                    continue
                if t.status == "IN_BASE" and t.close < t.base.pivot * 0.90:
                    continue
                o = odds_for(model, bars[s], bench, t, rs[s], regime in LONG_OK)
                if o is not None:
                    odds[s] = o
        ranked_syms = sorted(odds, key=lambda s: (-odds[s].raw_score, -rs[s]))[:40]
        shorts_raw = {}
        for s, b in bars.items():
            try:
                ss = analyze_short(b, bench)
            except Exception:
                ss = None
            if ss is not None:
                shorts_raw[s] = ss
        ibd_in = [t for t in ibd_tickers if t in techs]
        short_pool = sorted(shorts_raw, key=lambda s: rs[s])[: 20 if regime in SHORT_OK else 8]
        need_f = list(dict.fromkeys(ibd_in + ranked_syms + long_c[:max_fund] + short_pool))
        av = AlphaVantageEPS(CACHE, os.environ.get("ALPHAVANTAGE_API_KEY"), budget=10)
        adj = AdjustedEPS(max_fetch=3000)
        funds = read_all_earnings(need_f, edgar, adj, av)
    finally:
        edgar.close()
        with contextlib.suppress(Exception):
            adj.close()

    longs: list[Scored] = []
    for s in long_c[:max_fund]:
        gs, _, gl = group_info(s)
        longs.append(score_long(techs[s], funds.get(s), rs[s], ud[s], ud_grade(ud[s]), gs, gl, portfolio, odds.get(s)))
    longs.sort(key=lambda x: (not x.actionable, -x.score, -x.rs_rating))
    by_sym = {x.symbol: x for x in longs}
    ranking: list[Scored] = []
    for s in ranked_syms:
        sc = by_sym.get(s)
        if sc is None:
            gs, _, gl = group_info(s)
            sc = score_long(techs[s], funds.get(s), rs[s], ud[s], ud_grade(ud[s]), gs, gl, portfolio, odds.get(s))
        ranking.append(sc)
    # strict passes first, then by setup odds
    def tier(x: Scored) -> int:
        return 3 if x.score >= 9 else 2 if x.score >= 7 else 1 if x.score >= 5 else 0

    live_checks = []
    if session == "intraday":
        for x in ranking:
            t = x.tech
            if t is None or t.base is None or x.symbol not in live_today:
                continue
            last, vol, dhi = live_today[x.symbol]
            # simple volume pace: projects today's volume linearly from the share of the
            # session elapsed, with the open-hour surge discounted (U-shaped day).
            pace = vol / max(1.0, t.avg_vol50 * (0.25 + 0.75 * elapsed if elapsed < 1 else 1.0))
            piv = t.base.pivot
            if last >= piv * 1.05:
                state = "extended past buy zone"
            elif last >= piv and pace >= 1.4:
                state = "TRIGGERING: above pivot on strong volume pace"
            elif last >= piv:
                state = "above pivot, volume pace too light so far"
            elif dhi >= piv:
                state = "tested pivot intraday, now below"
            else:
                state = f"{(1 - last / piv) * 100:.1f}% below pivot"
            live_checks.append({"symbol": x.symbol, "last": round(last, 2), "pivot": piv,
                                "vol_so_far": int(vol), "pace_x_avg": round(pace, 2), "state": state,
                                "buy_ok": bool(x.actionable and "TRIGGERING" in state and regime in LONG_OK)})
    # strict passes first, then by signal alignment tier (your sizing tiers), then by backtested odds
    ranking.sort(key=lambda x: (not (x.actionable and regime in LONG_OK), -tier(x), -(x.odds.raw_score if x.odds else 0)))
    ibd_check = []
    for item in ibd:
        tic = item["ticker"]
        if tic not in techs:
            ibd_check.append({**item, "verdict": "no price data", "scored": None})
            continue
        sc = by_sym.get(tic)
        if sc is None:
            gs, _, gl = group_info(tic)
            sc = score_long(techs[tic], funds.get(tic), rs[tic], ud[tic], ud_grade(ud[tic]), gs, gl, portfolio, odds.get(tic))
        ibd_check.append({**item, "scored": sc})
    shorts: list[Scored] = []
    for s, ss in shorts_raw.items():
        _, gw, gl = group_info(s)
        shorts.append(score_short(ss, funds.get(s), rs[s], gw, gl, portfolio))
    shorts.sort(key=lambda x: (-x.score, x.rs_rating))

    long_ok = regime in LONG_OK
    short_ok = regime in SHORT_OK
    buyable = [x for x in longs if x.actionable and x.sizing] if long_ok else []
    watch = [x for x in longs if not x.actionable and x.reason.startswith("watchlist") and x.sizing]
    short_ideas = [x for x in shorts if x.actionable and x.sizing] if short_ok else []
    rejected = [x for x in longs if x not in buyable and x not in watch]
    forming = sorted(
        (t for s, t in techs.items() if t.status == "BASE_FORMING" and rs[s] >= 85 and t.ma_alignment),
        key=lambda t: -rs[t.symbol],
    )

    # ── pre-market extras ──────────────────────────────────────────────────
    premarket: dict[str, Any] = {}
    if session == "pre":
        for fut in ("ES=F", "NQ=F"):
            q = fetch_extended_quote(fut)
            if q:
                premarket[fut] = q
        gaps = []
        for x in (buyable + watch)[:40]:
            q = fetch_extended_quote(x.symbol)
            if q and x.tech and x.tech.base and abs(q.change_pct) >= 1.0:
                piv = x.tech.base.pivot
                tag = "above pivot" if q.last >= piv else ("below stop" if x.sizing and q.last <= x.sizing.stop else "")
                gaps.append({"symbol": x.symbol, "last": q.last, "change_pct": q.change_pct, "pivot": piv, "tag": tag})
        premarket["gaps"] = gaps

    # ── alerts vs previous state ───────────────────────────────────────────
    out_dir.mkdir(parents=True, exist_ok=True)
    state_f = out_dir / "state.json"
    prev = json.loads(state_f.read_text()) if state_f.exists() else {}
    alerts: list[str] = []
    if prev.get("regime") and prev["regime"] != regime.value:
        alerts.append(f"REGIME CHANGE: {prev['regime']} -> {regime.value}")
    alerts += data_alerts(idx, idx_bars, bars, funds)
    if prev.get("last_bar") != asof.isoformat():
        for s in idx:
            for ev in s.events_today:
                alerts.append(f"{s.name}: {ev.replace('_', ' ')} ({s.change_pct:+.2f}%, "
                              + ("volume unknown)" if np.isnan(s.volume_vs_prior_pct) else f"vol {s.volume_vs_prior_pct:+.0f}% vs prior)"))
    prev_watch = set(prev.get("watch", []))
    for x in buyable:
        if x.tech and x.tech.status == "BREAKOUT":
            alerts.append(f"BREAKOUT: {x.symbol} cleared {x.tech.base.pivot if x.tech.base else '?'} on {x.tech.vol_ratio:.1f}x volume - score {x.score}/10")
    for x in watch:
        if x.symbol not in prev_watch and x.tech and x.tech.status == "SETTING_UP":
            alerts.append(f"NEW SETUP: {x.symbol} within 5% of pivot {x.tech.base.pivot if x.tech.base else '?'}")
    for x in short_ideas:
        if x.symbol not in set(prev.get("shorts", [])):
            alerts.append(f"NEW SHORT SETUP: {x.symbol} ({x.short.pattern if x.short else ''})")
    for g in premarket.get("gaps", []):
        if g["tag"]:
            alerts.append(f"PRE-MARKET: {g['symbol']} {g['change_pct']:+.1f}% to {g['last']:.2f} ({g['tag']} {g['pivot']})")

    # optional open positions → sell-rule alerts
    pos_f = out_dir / "positions.json"
    positions_report = []
    if pos_f.exists():
        for p in json.loads(pos_f.read_text()):
            sym, entry = p["symbol"].upper(), float(p["entry"])
            t = techs.get(sym)
            if t is None:
                continue
            gain = (t.close / entry - 1) * 100
            action = "hold"
            if gain <= -7:
                action = "SELL - 7-8% loss rule"
            elif gain >= 20:
                action = "consider profits (20-25% rule; hold 8 wks if +20% came within 3 wks of breakout)"
            elif t.close < t.sma50 and t.volume > 1.4 * t.avg_vol50:
                action = "SELL signal - heavy-volume break of 50-day"
            elif t.close < t.sma50 and np.isnan(t.volume):
                action = "hold - below the 50-day on unknown volume: check whether it was a heavy-volume break"
            positions_report.append({"symbol": sym, "entry": entry, "close": t.close, "gain_pct": gain, "action": action})
            if action != "hold":
                alerts.append(f"POSITION {sym}: {action} ({gain:+.1f}%)")

    # ── scan review: the funnel, and today's volume breakouts the lists did not carry ──
    gate = Counter()
    for x in longs:
        if x.actionable or x.reason.startswith("watchlist"):
            continue
        key = ("C" if "fails C" in x.reason else "A" if "fails A" in x.reason else
               "L" if "fails L" in x.reason else "earnings unverified" if "unverified" in x.reason else
               "earnings date" if "earnings due" in x.reason else "chart/MAs")
        gate[key] += 1
    funnel = [
        {"step": "SEC-listed NYSE/Nasdaq stocks", "count": len(universe)},
        {"step": "priced through the session (RS ranking pool)", "count": len(rankset)},
        {"step": "liquid (price >= $10, $10M+/day)", "count": len(bars)},
        {"step": "with a base, RS >= 80, near or in a buy zone", "count": len(long_c)},
        {"step": "scored on all 10 factors", "count": len(longs)},
        *[{"step": f"removed by {k}", "count": v} for k, v in gate.most_common()],
        {"step": "ready list", "count": len(watch)},
        {"step": "buyable", "count": len(buyable)},
    ]
    listed_now = {x.symbol for x in buyable} | {x.symbol for x in watch}
    scored_now = {x.symbol: x for x in longs + ranking}
    misses = []
    if session == "post":
        for sym, b in bars.items():
            if len(b) < 60 or sym in listed_now:
                continue
            avg = vol_mean(b.volume[-51:-1])
            vr = float(b.volume[-1] / avg) if avg else 0.0
            if not (b.close[-1] > b.close[-2] and vr >= 1.4 and b.close[-1] > float(np.max(b.close[-26:-1]))):
                continue
            t = techs.get(sym)
            engine_issue = False
            if t is None:
                why, engine_issue = "technical analysis failed", True
            elif rs[sym] < 80:
                why = f"RS {rs[sym]} < 80 (fails L)"
            elif t.base is None:
                why = f"no proper base ({t.status})"
            elif t.status == "EXTENDED":
                why = "already extended past the buy zone"
            elif sym in scored_now:
                why = scored_now[sym].reason
            elif sym in long_c:
                why, engine_issue = "outside the fundamentals budget (not scored)", True
            else:
                why = f"status {t.status}: not a buy-zone breakout under the rules"
            misses.append({"symbol": sym, "close": round(float(b.close[-1]), 2),
                           "change_pct": round(float(b.close[-1] / b.close[-2] - 1) * 100, 2),
                           "vol_ratio": round(vr, 2), "rs": rs[sym], "status": t.status if t else "",
                           "pivot": t.base.pivot if t and t.base else None, "why_not_listed": why,
                           "engine_issue": engine_issue})
        misses.sort(key=lambda m: (not m["engine_issue"], -m["vol_ratio"]))
        misses = misses[:30]

    # ── graded ledger + IBD agreement log (written by the post-market run only) ──
    ledger_f, ibdlog_f = out_dir / "ledger.json", out_dir / "ibd_log.json"
    ledger_rows = ledger_mod.load(ledger_f)
    ibd_rows = ibdlog_mod.load(ibdlog_f)
    if session == "post":
        need = [r["ticker"] for r in ledger_rows if r["status"] in ("pending", "open") and r["ticker"] not in allbars]
        lbars = dict(allbars)
        if need:
            lbars.update(fetch_many(list(dict.fromkeys(need))))
        ledger_mod.grade(ledger_rows, lbars)
        listed = {x.symbol for x in buyable} | {x.symbol for x in watch}
        ideas = [("buy", x) for x in buyable] + [("ready", x) for x in watch]
        ideas += [("ranked", x) for x in ranking if x.symbol not in listed][:10]
        ledger_mod.issue(ledger_rows, asof, regime.value, ideas)
        ledger_mod.save(ledger_f, ledger_rows)
        ibdlog_mod.record_engine_side(ibd_rows, asof.isoformat(), regime.value, ibd_check, long_ok)
        ibdlog_mod.save(ibdlog_f, ibd_rows)
    try:  # market-gate test versions: recorded beside the live call, never used by it
        from canslim import gates  # noqa: PLC0415

        gd = gates.daily([idx_bars[s] for s in INDEXES], ibd_rows, session == "post"
                         and index_volume_provisional(bench.dates[-1], run_now))
        (out_dir / "gate_days.json").write_text(json.dumps(gd, indent=1))
    except Exception as e:
        print(f"[warn] gate test versions not updated: {e}", file=sys.stderr)
    imp_f = out_dir / "improvements.json"
    improvements = json.loads(imp_f.read_text()) if imp_f.exists() else []

    result = {
        "generated_at": started.isoformat(), "session": session, "asof": asof,
        "regime": regime, "long_allowed": long_ok, "short_allowed": short_ok,
        "indexes": idx, "alerts": alerts, "buyable": buyable, "watchlist": watch,
        "shorts": short_ideas, "rejected": rejected, "ibd_check": ibd_check, "ranking": ranking, "live_checks": live_checks, "funnel": funnel, "misses": misses,
        "ledger": ledger_rows, "ledger_stats": ledger_mod.stats(ledger_rows),
        "ibd_log": ibd_rows, "ibd_agreement": ibdlog_mod.agreement(ibd_rows), "improvements": improvements,
        "model": _model_summary(model),
        "macro": macro, "groups": group_table[:40], "backtest": _load_backtest(out_dir), "n_groups": n_groups,
        "rank_universe": len(rankset), "liquid_universe": len(bars),
        "forming": [{"symbol": t.symbol, "rs": rs[t.symbol], "note": "; ".join(t.notes)} for t in forming[:15]],
        "short_radar": shorts if not short_ok else [],
        "stance": stance(regime, idx, len(buyable), len(short_ideas)),
        "premarket": premarket, "positions": positions_report,
        "universe_size": len(universe), "scanned": len(techs), "portfolio": portfolio,
    }
    (out_dir / "scan_all.json").write_text(json.dumps(
        {s: {"status": str(t.status), "rs": rs.get(s)} for s, t in sorted(techs.items())}, separators=(",", ":")))
    stem = f"{asof.isoformat()}-{session}"
    (out_dir / f"{stem}.json").write_text(json.dumps(_jsonable(result), indent=1))
    md = render_markdown(result)
    (out_dir / f"{stem}.md").write_text(md)
    (out_dir / "LATEST.md").write_text(md)
    state_f.write_text(json.dumps({
        "regime": regime.value, "last_bar": asof.isoformat(), "session": session,
        "watch": [x.symbol for x in watch], "buyable": [x.symbol for x in buyable],
        "shorts": [x.symbol for x in short_ideas], "updated": started.isoformat(),
    }, indent=1))
    result["markdown_path"] = str(out_dir / f"{stem}.md")
    result["dashboard_path"] = str(write_dashboard(result, out_dir))
    return result


def _tracking_cmd(cmd: str) -> int:
    from canslim import paper  # noqa: PLC0415
    from canslim.dashboard import refresh_tracking  # noqa: PLC0415

    out = DEFAULT_OUT
    dash = json.loads((out / "dashboard.json").read_text())
    summ = dash["summary"][0]
    plog_f = out / "paper_log.json"
    plog = paper.load(plog_f)
    if cmd == "paper-open":
        if summ["session"] != "pre":
            print(f"dashboard.json is from a '{summ['session']}' run; run `canslim run --session pre` first")
            return 1
        pre_f = out / f"{summ['asof']}-pre.json"
        pre = json.loads(pre_f.read_text()) if pre_f.exists() else None
        e = paper.open_day(plog, dash, pre)
        paper.save(plog_f, plog)
        refresh_tracking(out)
        print(f"logged {len(e['predictions'])} predictions and {len(e['plans'])} paper plans for {e['date']} "
              f"at {e['logged_at'][:19]}Z (before open: {e['logged_before_open']})")
        return 0
    if cmd == "paper-grade":
        from zoneinfo import ZoneInfo  # noqa: PLC0415

        day = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        e = next((d for d in plog["days"] if d["date"] == day), None)
        ib = fetch_many(list(INDEXES))
        now_utc = datetime.now(UTC)
        idx = {n: analyze_index(ib[s], n, volume_provisional=index_volume_provisional(ib[s].dates[-1], now_utc))
               for s, n in INDEXES.items()}
        regime_close = combine(list(idx.values()))
        settled = paper.settle_pending_dd(plog, {n: ib[s] for s, n in INDEXES.items()}, now_utc)
        if settled:
            print(f"settled {settled} distribution-day prediction(s) from earlier sessions on final volume")
        syms = sorted({i["symbol"] for i in (e["ideas"] if e else [])}
                      | {p["ticker"] for p in plog["positions"] if p["status"] == "open"})
        bars_t = fetch_many(syms, period="6mo") if syms else {}
        if e is not None:
            paper.grade_day(plog, day, regime_close.value, regime_close in LONG_OK, idx, bars_t)
        paper.grade_positions(plog, bars_t)
        paper.save(plog_f, plog)
        refresh_tracking(out)
        st = paper.stats(plog)
        if e is None:
            print(f"no morning entry for {day} (morning run missed); open positions graded")
        else:
            print(f"{day}: {e['score']['correct']}/{e['score']['graded']} predictions correct; "
                  f"equity ${st['equity']:,.2f} ({st['return_pct']:+.2f}%), {st['open_positions']} open")
        for p in (e or {}).get("predictions", []):
            if p["correct"] is False:
                print(f"  wrong: {p['text']} (predicted {p['predicted']}, actual {p['actual']})")
        return 0
    if cmd == "scan-review":
        print("Funnel:")
        for f in dash.get("scan_funnel", []):
            print(f"  {f['count']:>6,}  {f['step']}")
        print("Volume breakouts today (>= 1.4x, new 25-day closing high) not on the lists:")
        for m in dash.get("scan_misses", []):
            flag = "  ENGINE ISSUE" if m["engine_issue"] else ""
            print(f"  {m['symbol']:6} {m['change_pct']:+.1f}% {m['vol_ratio']:.1f}x RS {m['rs']}: {m['why_not_listed']}{flag}")
        if not dash.get("scan_misses"):
            print("  none (or this dashboard.json is not from a post-market run)")
        return 0
    if cmd == "handoff":
        f = write_handoff(out, dash, plog)
        print(f)
        return 0
    return 1


def write_handoff(out: Path, dash: dict[str, Any], plog: dict[str, Any]) -> Path:
    """Draft of tomorrow's handoff from the latest data; the agent adds its notes below it."""
    from canslim import paper, shadow  # noqa: PLC0415

    summ = dash["summary"][0]
    st = paper.stats(plog)
    last = max(plog["days"], key=lambda d: d["date"]) if plog["days"] else None
    L = [f"# CAN SLIM handoff - written after the {summ['asof']} close", "",
         f"**Market:** {summ['regime']} (longs allowed: {summ['long_allowed']}). Stance: {summ['stance']}", ""]
    for m in dash.get("market", []):
        L.append(f"- {m['index']}: {m['close']:,.2f} ({m['change_pct']:+.2f}%), distribution days {m['distribution_days']}, "
                 f"line in the sand {m.get('line_in_sand') or 'n/a'}{', events: ' + m['events_today'] if m.get('events_today') else ''}")
    ev = (dash.get("events") or [{}])[0]
    L += [f"- Next FOMC: {ev.get('next_fomc') or 'n/a'} ({ev.get('fomc_in_days')} days); flags: {ev.get('flags') or 'none'}", "",
          "## Tomorrow's triggers (buy only on a close in the zone on >= 1.4x volume, and only if every rule passes)"]
    trig = [x for x in dash.get("ideas", []) if x["list"] in ("buy", "watch")]
    for x in trig:
        L.append(f"- {x['symbol']} ({x['list']}): pivot {x['pivot']}, zone to {x['buy_zone_top']}, volume >= {x['volume_needed']:,}, stop {x['stop']}")
    for x in dash.get("ranking", [])[:5]:
        L.append(f"- watch only: {x['symbol']} pivot {x['entry_low']} (fails: {x['verdict']}), volume >= {x['trigger_volume']:,}")
    if not trig and not dash.get("ranking"):
        L.append("- none")
    L += ["", "## Paper portfolio",
          f"Equity ${st['equity']:,.2f} ({st['return_pct']:+.2f}%), {st['open_positions']} open, accuracy to date "
          f"{st['prediction_accuracy_pct'] if st['prediction_accuracy_pct'] is not None else 'n/a'}%."]
    for p in plog["positions"]:
        if p["status"] == "open":
            L.append(f"- {p['ticker']}: entry {p['entry']}, stop {p['stop']} (max {p['stop_max']}), target {p['target1']}, last {p.get('last')}")
    if last:
        sc = last.get("score") or {}
        L += ["", f"## Last graded day ({last['date']}): {sc.get('correct', '-')}/{sc.get('graded', '-')} predictions correct"]
        L += [f"- wrong: {p['text']} (predicted {p['predicted']}, actual {p['actual']})" for p in last["predictions"] if p["correct"] is False]
    misses = dash.get("scan_misses", [])
    if misses:
        L += ["", "## Scan review"]
        L += [f"- {m['symbol']}: {m['why_not_listed']}{' (ENGINE ISSUE)' if m['engine_issue'] else ''}" for m in misses[:8]]
    imp = json.loads((out / "improvements.json").read_text()) if (out / "improvements.json").exists() else []
    today_imp = [i for i in imp if i.get("date") == datetime.now(UTC).date().isoformat()]
    L += ["", "## Today's improvement"] + ([f"- {i['item']} -> {i['fix']} ({i['status']})" for i in today_imp] or ["- none recorded"])
    pend = [p for p in shadow.load(out / "shadow.json").get("proposals", []) if p.get("status") == "testing"]
    L += ["", "## Waiting for your approval"] + ([f"- test version {p['id']}: {p['description']}" for p in pend] or ["- nothing"])
    L += ["", "## Agent notes", "", "_(the post-close session adds data problems and anything the morning run must check)_", ""]
    text = "\n".join(L)
    (out / "HANDOFF.md").write_text(text)
    hd = out / "handoffs"
    hd.mkdir(exist_ok=True)
    f = hd / f"{summ['asof']}.md"
    f.write_text(text)
    return out / "HANDOFF.md"


def _desk_cmd(a: argparse.Namespace) -> int:
    """Commands the research desk uses (see desk_package/INSTALL.md)."""
    from canslim import desk, evidence, ibd_sources  # noqa: PLC0415

    out = DEFAULT_OUT
    if a.cmd == "desk":
        (out / "order_check.json").write_text(json.dumps(evidence.check(evidence.load_trades(out)), indent=1))
        print(desk.write(out, live=not a.no_live))
        print((out / "desk_note.md").read_text(encoding="utf-8"))
    elif a.cmd == "verdict":
        print(json.dumps(desk.lookup(out, a.ticker), indent=1, ensure_ascii=False))
    elif a.cmd == "ibd-gaps":
        dash = desk.load(out)
        print(json.dumps(ibd_sources.coverage(out, ibdlog_mod.load(out / "ibd_log.json"),
                                              weekly_through=desk.weekly_through(dash)), indent=1, ensure_ascii=False))
    elif a.cmd == "ibd-add":
        names = {t: call for t, _, call in (x.partition("=") for x in a.stock)}
        d = ibd_sources.add(out, a.date, a.source, a.where, names)
        print(f"{len(names)} stocks added from {a.where}; {len(d['names'])} on file. The next scan checks them.")
    else:
        from canslim import shorts  # noqa: PLC0415
        from canslim.backtest import rs_by_date  # noqa: PLC0415

        known = load_sic()
        bars = {s: b for s, b in drop_open_session(fetch_many(sec_listed(CACHE), period="10y")).items() if len(b) >= 120}
        ib = drop_open_session(fetch_many(list(INDEXES), period="10y"))
        liquid = [s for s, b in bars.items() if len(b) > 301 and not is_fund(s, known)]
        idx = [ib[s] for s in INDEXES]
        d = shorts.run(bars, liquid, idx, rs_by_date(bars, idx[0].dates), workers=a.workers)
        (out / "shorts.json").write_text(json.dumps({k: d[k] for k in ("rows", "meta")}, indent=1))
        print(json.dumps(d["rows"][:3], indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m canslim")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the daily CAN SLIM scan")
    r.add_argument("--session", choices=["pre", "intraday", "post"], required=True)
    r.add_argument("--universe", type=Path, default=None,
                   help="ticker file; default = whole NYSE/Nasdaq market")
    r.add_argument("--out", type=Path, default=DEFAULT_OUT)
    r.add_argument("--portfolio", type=float, default=100_000.0, help="account value for share counts")
    r.add_argument("--max-fundamentals", type=int, default=250)
    r.add_argument("--no-ibd", action="store_true", help="skip the IBD daily-show cross-check")
    r.add_argument("--shadow", action="store_true",
                   help="run the test version (reports/canslim/shadow.json) into reports/canslim/shadow/")
    t = sub.add_parser("ibd", help="list recent IBD shows; optionally transcribe them")
    t.add_argument("--episodes", type=int, default=1)
    t.add_argument("--transcribe", action="store_true", help="needs faster-whisper + ffmpeg")
    t.add_argument("--weekly", action="store_true", help="the weekly Investing With IBD show instead of the daily one")
    bt = sub.add_parser("backtest", help="walk-forward backtest of the breakout rules (5y data)")
    bt.add_argument("--out", type=Path, default=DEFAULT_OUT)
    bt.add_argument("--window", type=int, default=2250, help="test window in sessions")
    bt.add_argument("--period", default="10y", help="price history to fetch")
    bt.add_argument("--no-model", action="store_true", help="evaluate only; don't refit or overwrite model.json")
    dw = sub.add_parser("dashboard-writes", help="print the ArtifactData batch that points the dashboard at a new upload")
    dw.add_argument("--blob", required=True, help="the /_blob/<id> url the upload returned")
    dw.add_argument("--versions", required=True, type=Path, help="JSON {dataset_id: version} from a list of 'datasets'")
    dw.add_argument("--session", default="post-market")
    il = sub.add_parser("ibd-log", help="record IBD's side of the day's comparison")
    il.add_argument("--date", required=True, help="session date YYYY-MM-DD")
    il.add_argument("--market", help="IBD's market status, e.g. 'Confirmed uptrend'")
    il.add_argument("--market-reason", help="why it differs from the engine, if it does")
    il.add_argument("--stock", action="append", default=[],
                    help="TICKER=IBD call[|reason], e.g. 'VIK=watch|base read'")
    il.add_argument("--out", type=Path, default=DEFAULT_OUT)
    rt = sub.add_parser("restore-tracking", help="merge ledger/IBD log/improvements from an uploaded dashboard.json")
    rt.add_argument("src", type=Path)
    sub.add_parser("dashboard-rebuild", help="refresh ledger/IBD/improvement tables in dashboard.json (no rescan)")
    dd = sub.add_parser("dashboard-diff", help="did any number change between two dashboard.json files?")
    dd.add_argument("before", type=Path)
    dd.add_argument("after", type=Path)
    sub.add_parser("paper-open", help="log today's predictions and paper plans (run after the pre-market scan, before the open)")
    sub.add_parser("paper-grade", help="grade today's predictions and paper trades (run after the post-market scan)")
    sub.add_parser("scan-review", help="print the scan funnel and today's missed volume breakouts")
    sub.add_parser("strategy-stats", help="recompute the per-rule return statistics from backtest_trades.json")
    dk = sub.add_parser("desk", help="write desk.json, the research desk's top-5 feed (after a scan)")
    dk.add_argument("--no-live", action="store_true", help="skip the FRED and show-feed checks")
    vd = sub.add_parser("verdict", help="what CAN SLIM says about one stock in the last scan, as JSON")
    vd.add_argument("ticker")
    sub.add_parser("ibd-gaps", help="IBD shows not reviewed yet, and when the site and YouTube were last checked")
    ia = sub.add_parser("ibd-add", help="add stocks seen on IBD's website or in an IBD video, so the next scan checks them")
    ia.add_argument("--date", required=True, help="YYYY-MM-DD")
    ia.add_argument("--source", required=True, choices=["site", "youtube"])
    ia.add_argument("--where", required=True, help="page or video title")
    ia.add_argument("--stock", action="append", default=[], help="TICKER=a few words, e.g. 'VIK=near a buy point'")
    st = sub.add_parser("short-test", help="replay the short screen on past years (reports/canslim/shorts.json)")
    st.add_argument("--workers", type=int, default=4)
    sub.add_parser("handoff", help="write HANDOFF.md (and handoffs/<date>.md) for tomorrow's morning run")
    a = ap.parse_args(argv)
    if a.cmd in ("paper-open", "paper-grade", "scan-review", "handoff"):
        return _tracking_cmd(a.cmd)
    if a.cmd in ("desk", "verdict", "ibd-gaps", "ibd-add", "short-test"):
        return _desk_cmd(a)
    if a.cmd == "restore-tracking":
        from canslim.dashboard import restore_tracking  # noqa: PLC0415

        print(json.dumps(restore_tracking(a.src, DEFAULT_OUT)))
        return 0
    if a.cmd == "strategy-stats":
        from canslim import strategy_stats  # noqa: PLC0415

        d = strategy_stats.write(DEFAULT_OUT)
        print(json.dumps(d["strategy_stacks"] if d else None, indent=1))
        return 0
    if a.cmd == "dashboard-rebuild":
        from canslim.dashboard import refresh_tracking  # noqa: PLC0415

        print(refresh_tracking(DEFAULT_OUT))
        return 0
    if a.cmd == "dashboard-diff":
        from canslim.dashboard import numbers  # noqa: PLC0415

        x, y = numbers(json.loads(a.before.read_text())), numbers(json.loads(a.after.read_text()))
        changed = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
        print(("CHANGED " + str(len(changed))) if changed else "UNCHANGED")
        for k in changed[:40]:
            print(f"  {k}: {x.get(k)} -> {y.get(k)}")
        return 0
    if a.cmd == "ibd-log":
        f = a.out / "ibd_log.json"
        rows = ibdlog_mod.load(f)
        stocks: dict[str, tuple[str, str | None]] = {}
        for item in a.stock:
            tic, _, rest = item.partition("=")
            call, _, reason = rest.partition("|")
            if reason and reason not in ibdlog_mod.REASONS:
                print(f"[warn] reason '{reason}' is not one of {ibdlog_mod.REASONS}", file=sys.stderr)
            stocks[tic.strip().upper()] = (call.strip(), reason.strip() or None)
        rec = ibdlog_mod.set_ibd_side(rows, a.date, a.market, a.market_reason, stocks)
        ibdlog_mod.save(f, rows)
        print(json.dumps(rec, indent=1))
        print(json.dumps(ibdlog_mod.agreement(rows), indent=1))
        return 0
    if a.cmd == "dashboard-writes":
        vers = json.loads(a.versions.read_text())
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        writes = [
            {"op": "update", "collection": "datasets", "doc_id": k, "if_version": int(v),
             "data": {"source": {"url": a.blob}, "updated": {"at": now, "by": f"CAN SLIM scan ({a.session})"}}}
            for k, v in sorted(vers.items())
        ]
        print(json.dumps(writes))
        return 0
    if a.cmd == "backtest":
        from canslim.backtest import run_backtest  # noqa: PLC0415

        tick = sec_listed(CACHE)
        bars5 = drop_open_session(fetch_many(tick, period=a.period))
        # every stock with enough history; liquidity and price are judged on each day inside the test
        rank5 = {s: b for s, b in bars5.items() if len(b) >= 120}
        known = load_sic()  # companies only: no commodity, currency, crypto or index funds
        liq5 = [s for s, b in rank5.items() if len(b) > 261 and not is_fund(s, known)]
        ib = drop_open_session(fetch_many(list(INDEXES), period=a.period))
        sink: dict[str, Any] = {}
        res = _jsonable(run_backtest(rank5, liq5, [ib[s] for s in INDEXES], window=a.window, sink=sink))
        res["generated_at"] = datetime.now(UTC).isoformat()
        a.out.mkdir(parents=True, exist_ok=True)
        from canslim.model import train  # noqa: PLC0415

        if not a.no_model:
            model = train(res["trades"])
            model["generated_at"] = res["generated_at"]
            (a.out / "model.json").write_text(json.dumps(model, indent=1))
        # every trade, compact, with point-in-time C and A, for the per-rule statistics
        from canslim import pit, strategy_stats  # noqa: PLC0415

        all_trades = _jsonable(res["trades"])
        try:
            print("point-in-time fundamentals:", pit.enrich(all_trades, EdgarClient(CACHE)), file=sys.stderr)
        except Exception as e:  # the price statistics still stand without C and A
            print(f"point-in-time fundamentals unavailable: {e}", file=sys.stderr)
        try:
            from canslim import context  # noqa: PLC0415

            print("sector and macro context:", context.load_and_enrich(all_trades), file=sys.stderr)
        except Exception as e:
            print(f"sector and macro context unavailable: {e}", file=sys.stderr)
        from datetime import date as _date  # noqa: PLC0415

        from canslim import portfolio  # noqa: PLC0415

        pf = portfolio.run(all_trades, rank5, ib["^GSPC"], _date.fromisoformat(res["params"]["from"]))
        (a.out / "portfolio.json").write_text(json.dumps(pf, separators=(",", ":")))
        from canslim import gates  # noqa: PLC0415

        gs = gates.stats(all_trades, rank5, [ib[s] for s in INDEXES], _date.fromisoformat(res["params"]["from"]))
        (a.out / "gates.json").write_text(json.dumps(gs, indent=1))
        from canslim import finder  # noqa: PLC0415

        finder.enrich(all_trades, rank5, ib["^IXIC"])
        from canslim import conviction, markets, playbook  # noqa: PLC0415

        conviction.enrich(all_trades, rank5, ib["^GSPC"], sink["rs"], load_sic())
        cv = conviction.build(all_trades, rank5, ib["^GSPC"], _date.fromisoformat(res["params"]["from"]))
        (a.out / "conviction.json").write_text(json.dumps(cv, indent=1))
        days = markets.enrich(all_trades, ib["^GSPC"])
        (a.out / "markets.json").write_text(json.dumps(markets.build(
            all_trades, days, _date.fromisoformat(res["params"]["from"])), indent=1))
        (a.out / "playbook.json").write_text(json.dumps(playbook.build(all_trades), indent=1))
        (a.out / "finder.json").write_text(json.dumps(finder.build(all_trades), indent=1))
        for t in all_trades:  # the committed file keeps only the features the statistics read
            t["feats"] = {k: round(float(t["feats"][k]), 4) for k in ("ma_align", "ud", "rs_new_high", "rsi")}
        (a.out / "backtest_trades.json").write_text(json.dumps(all_trades, separators=(",", ":")))
        res["trades"] = res["trades"][-300:]
        (a.out / "backtest.json").write_text(json.dumps(_jsonable(res), indent=1))
        strategy_stats.write(a.out)
        print(json.dumps({"full": res["summary"], "2022_on": res["summary_2022_on"], "params": res["params"]}, indent=1))
        return 0
    if a.cmd == "ibd":
        from canslim.ibd_feed import WEEKLY_URL, fetch_episodes, transcribe  # noqa: PLC0415

        for ep in fetch_episodes(a.episodes, url=WEEKLY_URL if a.weekly else None):
            print(f"{ep.day}  {ep.title}")
            if a.transcribe:
                print("   transcript:", transcribe(ep, ROOT / "data" / "canslim" / ("ibd_weekly" if a.weekly else "ibd")))
        return 0
    out_dir = a.out
    if a.shadow:
        from canslim import shadow  # noqa: PLC0415

        changes = shadow.active_changes(shadow.load(a.out / "shadow.json"))
        if not changes:
            print("no test version is active (reports/canslim/shadow.json has no 'testing' proposal)")
            return 0
        print("test version:", "; ".join(shadow.apply(changes)))
        out_dir = a.out / "shadow"
        out_dir.mkdir(parents=True, exist_ok=True)
        for f in ("model.json", "backtest.json"):
            src = a.out / f
            if src.exists() and not (out_dir / f).exists():
                (out_dir / f).write_text(src.read_text())
    res = run(a.session, a.universe, out_dir, a.portfolio, a.max_fundamentals, use_ibd=not a.no_ibd)
    print(Path(res["markdown_path"]).read_text())
    return 0
