# CAN SLIM daily bot

A rules-based engine for O'Neil's CAN SLIM long rules and his short-selling rules.
It runs **pre-market** and **post-market** every trading day, and an agent layer
(a scheduled Claude session) adds headline commentary and qualitative checks
on top of the deterministic scan.

```bash
uv sync --extra dev
uv run python -m canslim run --session post            # after the close
uv run python -m canslim run --session pre             # before the open
uv run python -m canslim run --session post --portfolio 30000 --universe my_list.txt
```

Each run writes `reports/canslim/<date>-<session>.md` and `.json`, plus
`LATEST.md` and `state.json`. The state file lets the next run report
*changes* as alerts.

## Pipeline

| Step | Module | What it does |
|---|---|---|
| M | `market.py` | State machine over two years of ^IXIC / ^GSPC bars: distribution days (expire after 25 sessions or a 5% rally), rally-attempt day count, follow-through day (day 4+, at least +1.25%, volume above the prior session) with quality notes, failed-FTD detection, Under Pressure (5+ distribution days), Correction, Confirmed Downtrend, Power Trend. An FTD on either index confirms the uptrend. |
| Chart | `technicals.py` | Flat base, cup with handle, cup without handle, double bottom, high tight flag; pivot = high + $0.10; buy zone up to 5% above pivot; breakout volume at least 1.4x the 50-day average; RS line vs the S&P 500; 21/50/200 alignment; RSI; extension above the 50-day; short screen for former leaders (100%+ run, break of the 50-day on volume, RS line making lower lows). |
| C, A | `fundamentals.py` | SEC EDGAR XBRL: quarterly GAAP diluted EPS and sales YoY, acceleration, 3-year annual EPS growth, ROE. Free, cached in `data/canslim/cache`. |
| Score | `scoring.py` | 10-factor alignment (C A N S L I Base BreakoutVol MAs Group). 9-10 → full (10%), 7-8 → medium (6%), 5-6 → starter (3.5%), under 5 → skip. Stop 7% below the buy point (8% max). Each position risks at most 1% of capital. |
| Report | `report.py` | Strict 4-part format: Market, Longs, Shorts, Stance. Adds alerts, a ready list with trigger volumes, a screened-out audit table, and young bases to revisit. |

Longs are listed only in a Confirmed Uptrend. Shorts are listed only in a
Confirmed Downtrend. Otherwise the report recommends cash and lists a
"ready list" and a "short radar" to monitor.

## Alerts emitted

- Regime change
- FTD, failed rally attempt, failed FTD, distribution day, Under Pressure
- Volume-confirmed breakouts
- New setups within 5% of their pivot
- New short setups
- Pre-market gaps through a pivot or stop
- Sell-rule hits on open positions

## Open positions (optional)

Create `reports/canslim/positions.json`:

```json
[{"symbol": "NVDA", "entry": 182.40}]
```

Each run then applies the 7-8% loss rule, the 20-25% profit-taking rule, and the
heavy-volume break of the 50-day.

## Proxies and limits (read these)

IBD's Composite, RS, Acc/Dist and Group ratings are proprietary. This engine
uses transparent proxies instead:

- **RS** = percentile of a weighted 12-month return within the scanned universe.
- **Up/Down-volume grade** stands in for Acc/Dist.
- **Group** = SEC SIC industry, ranked by the median RS of its members.

EPS is GAAP, not IBD's adjusted figure. "I" (institutional sponsorship) is not
machine-verified, and the agent layer checks it. Index and stock data come from
Yahoo's public chart endpoint (unofficial, can fail). Not investment advice.
