"""Markdown rendering in the strict 4-part CAN SLIM report format."""

from __future__ import annotations

from typing import Any

from canslim.scoring import Scored


def _f(x: float | None, d: int = 1, pct: bool = False) -> str:
    if x is None or x != x:
        return "n/a"
    return f"{x:+.{d}f}%" if pct else f"{x:,.{d}f}"


def _factors(s: Scored) -> str:
    sym = {True: "✓", False: "✗", None: "?"}
    return " ".join(f"{k}{sym[v]}" for k, v in s.factors.items())


def _long_block(i: int, s: Scored, live: bool) -> list[str]:
    t, f, z = s.tech, s.fund, s.sizing
    assert t is not None
    b = t.base
    L = [f"#### {i}. {s.symbol}{' - ' + f.name if f and f.name else ''}"]
    if f and not f.error:
        q = ", ".join(
            f"{lab}: {_f(g, 0, True)}" for lab, g in zip(f.q_labels[-4:], f.q_eps_yoy[-4:], strict=False)
        )
        ann = ", ".join(
            f"{y}: {_f(g, 0, True)}" for y, g in zip(f.annual_years[-3:], f.three_year_growth, strict=False)
        )
        if f.adj_q_eps_yoy:
            qa = ", ".join(f"{lab}: {_f(g, 0, True)}" for lab, g in zip(f.adj_q_labels[-4:], f.adj_q_eps_yoy[-4:], strict=False))
            L.append(f"- **Adjusted EPS YoY (IBD basis, Alpha Vantage):** {qa}")
        L.append(f"- **Fundamentals (GAAP, SEC EDGAR):** Qtr EPS YoY {q} | Sales YoY latest {_f(f.latest_rev_yoy, 0, True)}"
                 f"{' | accelerating' if f.accelerating else ''} | Annual EPS {ann} | ROE {_f(f.roe_pct, 0)}%")
    else:
        L.append(f"- **Fundamentals:** unavailable ({f.error if f else 'not fetched'}) - verify C/A manually")
    L.append(f"- **Ratings (proxies):** RS {s.rs_rating} | Up/Down-vol grade {s.ud_grade} | Group {s.group_rank}")
    if b:
        L.append(
            f"- **Chart:** {b.kind}, {b.weeks:.0f} wks, {b.depth_pct:.0f}% deep (prior uptrend +{b.prior_uptrend_pct:.0f}%), "
            f"pivot **{b.pivot:,.2f}**; {'; '.join(b.notes) or 'no flags'}"
        )
    L.append(
        f"- **Today:** close {t.close:,.2f} ({_f(t.change_pct, 2, True)}), {f'vol {t.vol_ratio:.2f}x 50-day avg' if t.vol_ratio == t.vol_ratio else 'volume unknown'}"
        f"{f', breakout {t.breakout_date} on {t.breakout_vol_ratio:.2f}x' if t.breakout_date and t.breakout_vol_ratio else ''} | "
        f"21EMA {t.ema21:,.2f} / 50SMA {t.sma50:,.2f} / 200SMA {t.sma200:,.2f} "
        f"({'ideal stack, all rising' if t.ma_alignment else 'stack NOT ideal'}) | RSI {t.rsi14:.0f} | "
        f"{t.ext_from_50_pct:.1f}% vs 50-day | RS line {'NEW HIGH' if t.rs_line_new_high else ('rising' if t.rs_line_rising else 'lagging')}"
        f"{' (leading price)' if t.rs_line_leading else ''}"
    )
    L.append(f"- **Weekly:** base stage {t.base_stage or '?'}"
             f"{' · tight weekly closes' if t.tight_weekly_closes else ''} · "
             f"{'above' if t.above_10wk else 'BELOW'} 10-week line"
             f"{' · weekly base: ' + t.weekly_base if t.weekly_base else ''}")
    L.append(f"- **Status:** `{t.status}` | Alignment **{s.score}/10**: {_factors(s)}")
    if s.odds:
        o = s.odds
        L.append(f"- **Odds (backtest model, out-of-sample):** setup quintile **{o.quintile}/5** · "
                 f"P(+20% before -7%) **{o.hit_target_pct:.0f}%** · P(profit) {o.profit_pct:.0f}% · "
                 f"expected return with O'Neil exits {o.avg_ret_pct:+.1f}%")
    if s.plan:
        pl = s.plan
        L.append(f"- **Plan:** entry {pl.entry_low:,.2f}-{pl.entry_high:,.2f} · trigger: {pl.trigger} · "
                 f"stop {pl.stop:,.2f} (max {pl.stop_max:,.2f}) · targets {pl.target1:,.2f} (+20%) / {pl.target2:,.2f} (+25%)")
    if z and b:
        zone_hi = b.pivot * 1.05
        if live:
            L.append(f"- **Size:** {z.tier} {z.size_pct:.1f}% (band {z.band}) ≈ {z.shares} sh | **Buy zone {b.pivot:,.2f}-{zone_hi:,.2f}** "
                     f"| **Stop {z.stop:,.2f}** (7%; never below {z.stop_max:,.2f}) | risk {z.risk_pct_of_capital:.2f}% of capital")
        else:
            need = 1.4 * t.avg_vol50
            L.append(f"- **Trigger:** buy {b.pivot:,.2f}-{zone_hi:,.2f} only on volume ≥ {need:,.0f} sh (1.4x avg) "
                     f"| if triggered: {z.tier} {z.size_pct:.1f}% ≈ {z.shares} sh, stop {z.stop:,.2f} (max {z.stop_max:,.2f})")
    risks = list(s.notes)
    if f and f.error is None and s.factors.get("A") is False:
        risks.append("A (3-yr EPS growth) not met")
    risks.append("invalidated by a close back below the pivot / 7-8% stop, or the market losing its uptrend")
    L.append(f"- **Risks / invalidation:** {'; '.join(risks)}")
    return L


def render_markdown(r: dict[str, Any]) -> str:
    regime = r["regime"]
    L: list[str] = [
        f"# CAN SLIM {({'pre': 'Pre-Market', 'intraday': 'Intraday'}).get(r['session'], 'Post-Market')} Report - data through {r['asof']}",
        "",
        f"_Generated {r['generated_at'][:16]}Z · scanned {r['scanned']}/{r['universe_size']} stocks · "
        f"portfolio basis ${r['portfolio']:,.0f}_",
        "",
        "## ⚡ Alerts / triggers",
    ]
    L += [f"- {a}" for a in r["alerts"]] or ["- none (no state changes since last run)"]
    L += ["", f"## 1. Market Direction: **{regime.value}**", ""]
    L.append("| Index | Close | Day | Vol vs prior | 21 EMA | 50 SMA | 200 SMA | Stack | Dist. days | Off high | Rally day | Last FTD |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in r["indexes"]:
        arrows = lambda up: "↑" if up else "↓"  # noqa: E731
        L.append(
            f"| {s.name} | {s.close:,.2f} | {_f(s.change_pct, 2, True)} | {_f(s.volume_vs_prior_pct, 0, True)}{' (provisional)' if getattr(s, 'volume_provisional', False) else ''} | "
            f"{s.ema21:,.0f}{arrows(s.ema21_rising)} | {s.sma50:,.0f}{arrows(s.sma50_rising)} | {s.sma200:,.0f}{arrows(s.sma200_rising)} | "
            f"{'ideal' if s.ideal_stack else 'no'} | {s.dd_count} | {s.drawdown_pct:.1f}% | {s.rally_day or '-'} | "
            f"{s.ftd_date or '-'} |"
        )
    L.append("")
    for s in r["indexes"]:
        bits = [f"**{s.name}** - {s.state.value}"]
        if s.distribution_dates:
            bits.append("distribution: " + ", ".join(d.strftime("%m/%d") for d in s.distribution_dates))
        if s.unsettled_dates:
            bits.append("undecided, volume unknown: " + ", ".join(d.strftime("%m/%d") for d in s.unsettled_dates))
        if s.unsettled_ftd:
            bits.append(f"possible follow-through day {s.unsettled_ftd:%m/%d}, volume unknown")
        if s.rally_day:
            bits.append(f"rally attempt day {s.rally_day} off {s.rally_low:,.2f} low ({s.rally_low_date}); "
                        f"FTD needs >= +1.25% on higher volume, low must hold")
        if s.ftd_date:
            bits.append(f"FTD {s.ftd_date}: {_f(s.ftd_gain_pct, 2, True)}, vol {_f(s.ftd_volume_vs_prior_pct, 0, True)} vs prior "
                        f"({'; '.join(s.ftd_quality_notes)})")
        if s.power_trend:
            bits.append("POWER TREND conditions met")
        L.append("- " + " · ".join(bits))
    pm = r.get("premarket") or {}
    if r["session"] == "pre" and pm:
        fut = [f"{k} {v.change_pct:+.2f}%" for k, v in pm.items() if k != "gaps"]
        if fut:
            L.append(f"- **Futures (pre-market):** {', '.join(fut)}")
    mac = r.get("macro")
    if mac is not None:
        L += ["", "### Macro & event risk (FRED · Federal Reserve · Treasury)", "",
              "| Series | Latest | 20-session change |", "|---|---|---|"]
        for x in mac.series:
            unit = "" if x.id == "VIXCLS" else "%"
            chg = "n/a" if x.chg_20d is None else (f"{x.chg_20d:+.2f}" if x.id == "VIXCLS" else f"{x.chg_20d * 100:+.0f} bp")
            L.append(f"| {x.label} | {x.value:.2f}{unit} ({x.asof}) | {chg} |")
        if mac.next_fomc:
            L.append(f"\n- **Next FOMC decision:** {mac.next_fomc} ({mac.fomc_in_days} days)")
        if mac.auctions:
            L.append("- **Coupon auctions:** " + ", ".join(f"{a['date']} {a['security']}" for a in mac.auctions))
        L.append("- **Flags:** " + ("; ".join(mac.flags) if mac.flags else "none"))
        if mac.errors:
            L.append("- _data gaps: " + "; ".join(mac.errors) + "_")
    if r.get("groups"):
        L += ["", f"### Leading industry groups (SEC SIC, ranked by median RS; top 10 of {r.get('n_groups', '?')})",
              "", "| # | Group | Median RS | Members |", "|---|---|---|---|"]
        L += [f"| {g['rank']} | {g['group']} | {g['median_rs']} | {g['members']} |" for g in r["groups"][:10]]
    L += ["", "> _Headline commentary (IBD Big Picture / Market Wrap) is added by the agent layer._", ""]

    lc = r.get("live_checks")
    if lc:
        L += ["## Live trigger check (intraday prices)", "",
              "Rules run on completed sessions; this table checks today's live price and volume pace against each ranked pivot. "
              "Pace = volume so far vs. the volume normally done by this time of day (needs >= 1.4x).", "",
              "| Stock | Last | Pivot | Volume so far | Pace vs avg | Live state | Buy allowed |", "|---|---|---|---|---|---|---|"]
        for c in sorted(lc, key=lambda c: ("TRIGGERING" not in c["state"], c["last"] < c["pivot"], c["symbol"])):
            L.append(f"| {c['symbol']} | {c['last']:,.2f} | {c['pivot']:,.2f} | {c['vol_so_far']:,} | {c['pace_x_avg']:.2f}x | "
                     f"{c['state']} | {'**YES**' if c['buy_ok'] else 'no'} |")
        L.append("")
    rk = r.get("ranking") or []
    if rk:
        L += ["## Setup ranking - best chart setups in the market, ranked by backtested odds", "",
              "Order: strict CAN SLIM passes first, then by signals aligned (your sizing tiers), then by odds. Rows that aren't "
              "buys show the trigger to watch and the rule they fail. Setups below their pivot are scored as if they broke out there. "
              "Odds come from a model fitted on 4 years of breakouts and calibrated on trades it never saw; expected return uses "
              "O'Neil's exits. The model sees only the chart and market (C/A are hard gates instead).", "",
              "| # | Stock | Status | Verdict | Signals | Quintile | P(+20% first) | P(profit) | Exp. return | Entry zone | Trigger volume | Stop | Target +20% / +25% | Size if it qualifies |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, x in enumerate(rk, 1):
            t, o, pl, z = x.tech, x.odds, x.plan, x.sizing
            verdict = "**BUY**" if (x.actionable and r["long_allowed"]) else x.reason.split(" (")[0]
            vol = f"{1.4 * t.avg_vol50:,.0f}" if t else "-"
            size = f"{z.tier} {z.size_pct:g}% ≈ {z.shares} sh" if z else "no position (< 5 signals)"
            L.append(
                f"| {i} | {x.symbol} | `{t.status if t else ''}` | {verdict} | {x.score}/10 | {o.quintile if o else '-'} | "
                f"{o.hit_target_pct:.0f}% | {o.profit_pct:.0f}% | {o.avg_ret_pct:+.1f}% | "
                f"{pl.entry_low:,.2f}-{pl.entry_high:,.2f} | {vol} | {pl.stop:,.2f} | {pl.target1:,.2f} / {pl.target2:,.2f} | {size} |"
                if o and pl else f"| {i} | {x.symbol} | - | {verdict} | {x.score}/10 | - | - | - | - | - | - | - | - | - |")
        L += ["", "**Exit rules for every position:** sell at the 7% stop (never more than 8%); take most profits at +20-25%, "
              "except a stock up 20% within 3 weeks of its breakout is held 8 weeks; sell on a heavy-volume close below the "
              "50-day or a breakout that falls back under the pivot.", ""]
    L.append("## 2. Long Ideas")
    if not r["long_allowed"]:
        L.append(f"**Not allowed** - market is *{regime.value}*. Longs only in a Confirmed Uptrend.")
    elif not r["buyable"]:
        L.append("**None qualify today.** Better zero ideas than weak ones.")
    for i, s in enumerate(r["buyable"], 1):
        L += [*_long_block(i, s, live=True), ""]
    L += ["", "### Ready list - proper bases near pivots (NOT buys until they break out on volume"
          + ("" if r["long_allowed"] else " AND the market confirms") + ")"]
    if not r["watchlist"]:
        L.append("- none")
    for i, s in enumerate(r["watchlist"][:12], 1):
        L += [*_long_block(i, s, live=False), ""]

    if r.get("rejected"):
        L += ["", "<details><summary>Screened out (top-RS names with bases)</summary>", "",
              "| Symbol | RS | Status | Score | Why |", "|---|---|---|---|---|"]
        L += [f"| {s.symbol} | {s.rs_rating} | {s.tech.status if s.tech else ''} | {s.score}/10 | {s.reason} |"
              for s in r["rejected"][:15]]
        L += ["", "</details>"]
    if r.get("forming"):
        L += ["", "**Leaders building new bases (too young to buy - revisit):** "
              + "; ".join(f"{x['symbol']} (RS {x['rs']}, {x['note'].replace('base forming: ', '')})" for x in r["forming"])]
    if r.get("ibd_check"):
        L += ["", "### IBD cross-check - stocks featured on IBD's *Stock Market Today* (last 5 shows) vs. the strict rules",
              "| Ticker | IBD show | Status | Pivot | Score | Strict-rule verdict |", "|---|---|---|---|---|---|"]
        for x in r["ibd_check"]:
            sc = x.get("scored")
            if sc is None or sc.tech is None:
                L.append(f"| {x['ticker']} | {x['date']:%m/%d} | - | - | - | {x.get('verdict', 'n/a')} |")
                continue
            t = sc.tech
            piv = f"{t.base.pivot:,.2f}" if t.base else "-"
            verdict = ("**BUYABLE**" if sc.actionable and r["long_allowed"] else sc.reason)
            fails = [k for k, v in sc.factors.items() if v is False]
            if fails:
                verdict += f" (fails: {', '.join(fails)})"
            L.append(f"| {x['ticker']} | {x['date']:%m/%d} | `{t.status}` | {piv} | {sc.score}/10 | {verdict} |")
        L.append("")
        L.append("<sub>IBD often takes earlier/discretionary entries (trendline breaks, 'in spirit' signals) that the strict "
                 "O'Neil rules here do not; disagreement is information, not an error.</sub>")
    L += ["", "## 3. Short Ideas"]
    if not r["short_allowed"]:
        L.append(f"**Not allowed** - market is *{regime.value}*. Shorts only in a Confirmed Downtrend.")
        rad = [s for s in r["short_radar"] if s.score >= 5][:8]
        if rad:
            L.append("Short radar (former leaders breaking down - monitor only): "
                     + ", ".join(f"{s.symbol} ({s.score}/10)" for s in rad))
    elif not r["shorts"]:
        L.append("**None qualify today.**")
    for i, s in enumerate(r["shorts"], 1):
        sh, z = s.short, s.sizing
        assert sh is not None
        L.append(f"#### {i}. {s.symbol}{' - ' + s.fund.name if s.fund and s.fund.name else ''}")
        L.append(f"- Prior run +{sh.prior_run_pct:.0f}% to {sh.peak:,.2f} ({sh.peak_date}); now {sh.close:,.2f}, "
                 f"{sh.off_peak_pct:.0f}% off peak · pattern: {sh.pattern} · RS {s.rs_rating} · group {s.group_rank}")
        L.append(f"- Alignment **{s.score}/10**: {_factors(s)}")
        if z:
            L.append(f"- **Entry zone {sh.entry_low:,.2f}-{sh.entry_high:,.2f}** (short a failed rally into the 21/50-day) | "
                     f"**Stop {sh.stop:,.2f}** | targets {sh.target_20:,.2f} (-20%) / {sh.target_30:,.2f} (-30%) | "
                     f"{z.tier} {z.size_pct:.1f}% ≈ {z.shares} sh, risk {z.risk_pct_of_capital:.2f}%")
        L.append(f"- Risks: {'; '.join(s.notes)}; short squeezes in bear-market rallies are violent - cover on a follow-through day.")
        L.append("")

    if r.get("positions"):
        L += ["", "## Open positions (sell rules)", "| Symbol | Entry | Close | P&L | Action |", "|---|---|---|---|---|"]
        L += [f"| {p['symbol']} | {p['entry']:,.2f} | {p['close']:,.2f} | {p['gain_pct']:+.1f}% | {p['action']} |" for p in r["positions"]]

    bt = r.get("backtest")
    if bt and bt.get("summary"):
        sm, pr = bt["summary"], bt["params"]
        L += ["", f"### Rule backtest ({pr['from']} → {pr['to']}, {pr['stocks']} liquid stocks; -7% stop / +20% target / 60-day max)",
              "", "| Slice | Trades | Win % | Avg trade | Hit +20% | Stopped | Profit factor | Avg days | O'Neil exits: avg / PF |",
              "|---|---|---|---|---|---|---|---|---|"]
        rows = [("All volume breakouts", sm["all"]), ("**+ M & L rules (uptrend, RS≥80)**", sm["rules (uptrend & RS>=80)"])]
        s22 = bt.get("summary_2022_on") or {}
        if s22 and pr.get("from", "9999") < "2022-01-01":
            rows += [("2022 on: all breakouts", s22.get("all", {})), ("2022 on: + M & L rules", s22.get("rules (uptrend & RS>=80)", {}))]
        rows += [(f"base: {k}", v) for k, v in sm.get("base", {}).items()]
        for name, v in rows:
            if v.get("n"):
                L.append(f"| {name} | {v['n']} | {v['win_rate']}% | {v['avg_ret']:+.2f}% | {v['hit_target']}% | {v['stopped']}% | "
                         f"{v['profit_factor']} | {v.get('avg_days', '-')} | {v.get('oneil_avg_ret', 0):+.2f}% / {v.get('oneil_profit_factor', '-')} |")
        L.append(f"<sub>Caveats: {'; '.join(bt.get('caveats', []))}.</sub>")
    md = r.get("model")
    if md and md.get("validation"):
        v = md["validation"]
        L += ["", f"### Probability model check (fit on {v['train_n']} older trades, tested on {v['test_n']} newer ones: "
              f"{v['test_from']} → {v['test_to']})", "",
              f"AUC **{v['auc']}** (0.5 = coin flip) · base rate {v['test_base_rate_pct']}% of breakouts hit +20% before -7%.", "",
              "| Quintile | Trades | Model said | Actually hit +20% first | Made money | Avg result | Avg with O'Neil exits |",
              "|---|---|---|---|---|---|---|"]
        for q in v["quintiles"]:
            L.append(f"| {q['quintile']} | {q['n']} | {q['pred_hit_pct']}% | {q['actual_hit_pct']}% | {q['win_rate_pct']}% | "
                     f"{q['avg_ret_pct']:+.2f}% | {q['oneil_avg_ret_pct']:+.2f}% |")
        L.append("Strongest drivers: " + ", ".join(f"{d['feature']} ({d['weight']:+.2f})" for d in md.get("drivers", [])[:6]) + ".")
    ls = r.get("ledger_stats") or []
    if ls:
        L += ["", "### Ledger record (every idea issued, graded on completed sessions)", "",
              "| Scope | Issued | Triggered (1.4x vol) | Not triggered | Open | Hit +20% | Stopped -7% | Hit rate | Avg gain | Avg loss |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for x in ls:
            L.append(f"| {x['scope']} | {x['issued']} | {x['triggered']} | {x['not_triggered']} | {x['open']} | {x['hit_target']} | "
                     f"{x['stopped']} | {_f(x['hit_rate_pct'], 1) + '%' if x['hit_rate_pct'] is not None else 'n/a'} | {_f(x['avg_gain_pct'], 2, True)} | {_f(x['avg_loss_pct'], 2, True)} |")
        new = [x for x in (r.get("ledger") or []) if x["issued"] == str(r["asof"])]
        if new:
            L.append("Issued today: " + ", ".join(f"{x['ticker']} ({x['class']}, pivot {x['pivot']:,.2f})" for x in new) + ".")
    ag = r.get("ibd_agreement") or []
    if ag:
        L += ["", "### Engine vs IBD agreement", ""]
        for x in ag:
            L.append(f"- {x['scope']}: {x['agree']}/{x['compared']} agree"
                     + (f" ({x['rate_pct']:.1f}%)" if x["rate_pct"] is not None else " (nothing compared yet)")
                     + (f"; disagreement reasons: {x['top_reasons']}" if x.get("top_reasons") else ""))
        today = next((d for d in (r.get("ibd_log") or []) if d["date"] == str(r["asof"])), None)
        if today and today.get("ibd_status") is None:
            L.append("- Today's IBD side not yet recorded (agent: `python -m canslim ibd-log`).")
    L += ["", f"## 4. Overall Portfolio Stance: **{r['stance']}**", "",
          "---",
          "<sub>Method: O'Neil CAN SLIM rules encoded deterministically. **Proxies, not IBD ratings:** RS = percentile of "
          "IBD-style weighted 12-mo return within the scanned universe; Up/Down-vol grade stands in for Acc/Dist; Group = SEC SIC "
          "industry ranked by median member RS. EPS is adjusted (non-GAAP) from each company's own SEC-filed earnings release where it can be parsed, otherwise GAAP from XBRL; the basis is shown per stock. 'I' (institutional "
          "sponsorship) is not machine-verified. Index volume from Yahoo (Nasdaq Composite / S&P 500). Not investment advice.</sub>"]
    return "\n".join(L) + "\n"
