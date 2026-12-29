# CAN SLIM daily bot

A rules-based engine for O'Neil's CAN SLIM long rules and his short-selling rules.
It runs **pre-market** and **post-market** every trading day, and an agent layer
(a scheduled Claude session) adds headline commentary and qualitative checks
on top of the deterministic scan.

```bash
uv sync --extra dev
uv run python -m canslim run --session post            # after the close (whole market, ~2-3 min)
uv run python -m canslim run --session pre             # before the open
uv run python -m canslim run --session post --portfolio 30000 --universe my_list.txt
uv run python -m canslim backtest                      # 4-year walk-forward test (weekly)
uv run python -m canslim ibd --episodes 1 --transcribe # IBD's daily show (needs faster-whisper)
```

**Dashboard:** https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv (private until shared). Each
scheduled run uploads `reports/canslim/dashboard.json` to it (see `AGENT.md` step 3b).

**Full-market scan:** every NYSE/Nasdaq common stock in SEC's list (~6,400) is fetched;
~5,100 with usable prices form the RS ranking (a true market-wide percentile, as IBD does),
and ~2,300 pass liquidity (price >= $10, 50-day dollar volume >= $10M) as candidates. The
SEC industry map is cached in `canslim/meta/sic_map.json` so cloud runs stay fast.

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
| Weekly | `weekly.py` | Weekly bars, base stage (stage 4+ fails the base factor), tight weekly closes, 10-week line; weekly bases as a second read. |
| Macro | `macro.py` | FRED yields, curve, HY spread, VIX; next FOMC date; Treasury auctions; event-risk flags. |
| Earnings date | `fundamentals.py` | Next report estimated from the 8-K Item 2.02 cadence; no buys within 10 days of it. |
| Backtest | `backtest.py` | Point-in-time regime and RS; -7% stop / +20% target / 60 days; results by rule, base type and RS. |
| Report | `report.py` | Strict 4-part format: Market, Longs, Shorts, Stance. Adds alerts, a ready list with trigger volumes, a screened-out audit table, and young bases to revisit. |

Longs are listed only in a Confirmed Uptrend. Shorts are listed only in a
Confirmed Downtrend. Otherwise the report recommends cash and lists a
"ready list" and a "short radar" to monitor.

## Setup ranking, odds, trade plans and sizing

- **Ranking:** every liquid setup with a base (RS 70+) is scored. Strict CAN SLIM passes come first, then the
  signal-alignment tier (9-10 / 7-8 / 5-6 / <5), then backtested odds. Each row carries its trade plan:
  - entry zone: pivot to +5%;
  - trigger: price at or above the pivot on volume at least 1.4x average, with an intraday pace hint;
  - stop: 7% below entry, never more than 8%;
  - targets: +20% and +25%;
  - exit rules, including the 8-week hold rule.
- **Odds** (`model.py`, `features.py`): a logistic model fitted on the backtest's breakouts predicts the chance
  of reaching +20% before -7%. It is checked walk-forward (fit on the older 70%, tested on the newest 30%) and
  Platt-calibrated on that unseen 30%, so the probabilities shown per stock are the out-of-sample hit rates,
  capped to the range that was validated. Setups not yet at their pivot are scored as if they broke out there
  on the minimum 1.4x volume. Fundamentals are not in the model (no point-in-time EPS history); they stay hard
  gates.
- **Sizing:** two layers.
  1. Signals aligned set the tier: FULL 8-12%, MEDIUM 5-7%, STARTER 3-4%.
  2. Signal strength (the setup's odds quintile) sets the spot inside that band.

  Every position is then capped at 1% of capital at risk.
- `python -m canslim backtest` reruns the 4-year test and refits the model (`reports/canslim/model.json`).

## Track record, IBD agreement and nightly fixes

- **Ledger** (`ledger.py`, `reports/canslim/ledger.json`): the post-market run issues a row for every buyable
  idea and ready-list trigger (date, ticker, pivot, buy zone, stop, size tier, market status) and grades every
  open row on completed sessions:
  - triggered on a close in the buy zone on 1.4x volume, or not triggered;
  - stopped at -7% (gap below -8% records the open), +20% target (+25% noted), 60-session time exit, or open.

  Ranked setups that fail a rule are graded as research and never count in the record.
- **IBD log** (`ibd_log.py`, `reports/canslim/ibd_log.json`): the engine's market status and its verdict on
  each IBD-featured stock, beside IBD's call (recorded with `python -m canslim ibd-log`), with a reason for
  every disagreement: GAAP vs adjusted EPS, early entry, base read, FTD/distribution count, or data error.
  The engine's call stays authoritative.
- `dashboard.json` carries the record (triggers, hit rate, average gain and loss), the agreement rates, the
  improvement log and full copies of the ledger and log (`restore-tracking` rebuilds them in a run without
  git history).
- **Nightly improvement run** (`NIGHTLY.md`, 19:00 MT): one item per night, a failing test first, then the
  fix, as a pull request from a `canslim-fix/...` branch. Never pushed to the reporting branch. Thresholds
  change only through a merged PR with a before/after backtest (`backtest --period 10y --no-model`) that
  reports 2022 onward separately.

## Rules checked against the sources

**From *How to Make Money in Stocks* (O'Neil):**

| Rule | Book | Engine |
|---|---|---|
| C | Current-quarter EPS ≥ 25% (prefer 40%+, accelerating) and sales growth | ≥ 25%, plus sales ≥ 20% or accelerating; **hard gate** |
| A | 3 years of ≥ 25% annual EPS growth, ROE ≥ 17% | All 3 years ≥ 25%; **hard gate**; ROE flagged |
| L | RS ≥ 80, leader in a leading group | RS proxy ≥ 80 and a rising RS line; **hard gate** |
| Cup with handle | 7–65 weeks, 12–33% deep (up to ~50% in bear markets); handle ≥ 1–2 weeks, in the upper half, drifting down, volume drying up | 7+ weeks, ≤ 35% deep; handle 1–8 weeks, ≤ 15% deep, upper half (by closes) |
| Flat base | ≥ 5 weeks, ≤ 10–15% | ≥ 5 weeks, ≤ 15% |
| Double bottom | Second low undercuts the first; pivot = middle peak | Same |
| High tight flag | 100–120% in 4–8 weeks, then 10–25% pullback over 3–5 weeks | ≥ 90% in ≤ 8 weeks, flag ≤ 25% over 2–5 weeks |
| Buy | Within 5% of pivot, on volume ≥ 40–50% above average | Same (1.4x) |
| Sell | 7–8% stop; take 20–25% profits unless +20% within 3 weeks (then hold 8 weeks) | Same (positions file) |

**From IBD's market rules:**

| Rule | IBD | Engine |
|---|---|---|
| Distribution day | Down ≥ 0.2% on higher volume; expires after 25 sessions or a 5% rally | Same; 5+ = Under Pressure |
| Follow-through day | Day 4+, ≥ ~1.25% on higher volume; "in spirit" on a holiday half-session | Same; the half-day case needs ≥ 1.5% (matches IBD's 11/27/2026 call) |

**From *How to Make Money Selling Stocks Short*:** short former leaders (100%+ runs) after the top, once the 50-day breaks on heavy volume; enter on failed rallies or the right shoulder; stop ~8% above; cover 20–30% lower; only in a bear market. The engine does the same.

The rules are also cross-checked daily against IBD's own *Stock Market Today* show. The engine reads the "In Focus" names from the podcast feed and scores each one; the agent layer transcribes the episode.

## Adjusted EPS (no key needed)

IBD rates earnings on adjusted EPS. The engine reads it from each company's own earnings release: the
Exhibit 99.1 press release filed with the SEC on Form 8-K (Item 2.02), or on a 6-K for foreign issuers
(`adjusted_eps.py`). For each release it extracts the current-quarter adjusted / non-GAAP diluted EPS
and its YoY change, using in order:
1. the % stated in the release;
2. the year-ago column, confirmed against the release from a year earlier (split-adjusted when needed);
3. the year-ago release.

A (annual growth) is the mean of each fiscal year's four quarterly YoY rates over 12 quarters, which keeps
stock splits from distorting it. Parsed releases are cached in `canslim/meta/adj_eps.json`.

GAAP figures from XBRL are used instead in three cases:
- the company reports only GAAP (for example Netflix, Costco, Alphabet, Meta);
- the newest release couldn't be parsed, so an older quarter is never used as current;
- there are fewer than 12 quarters.

The report labels the source of every EPS figure. `ALPHAVANTAGE_API_KEY` remains an optional fallback.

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

## In the research desk

`desk_package/` installs this whole engine into another project as one subagent with its own tab
(see `desk_package/INSTALL.md`). The commands behind it:

| Command | What it does |
|---|---|
| `python -m canslim desk` | writes `desk.json`: at most five trades, ranked half on today's setup and half on how past setups like it did |
| `python -m canslim verdict TICKER` | what the last scan says about one stock, as JSON |
| `python -m canslim ibd-gaps` | IBD shows not reviewed yet |
| `python -m canslim ibd-add ...` | adds stocks seen on IBD's website or in a video, so the next scan checks them |
| `python -m canslim short-test` | replays the short screen on past years (`shorts.json`) |

The order never changes a rule, a verdict or a size: a stock that fails a rule is listed as "Not a buy" with conviction 0.

## Proxies and limits (read these)

IBD's Composite, RS, Acc/Dist and Group ratings are proprietary. This engine
uses transparent proxies instead:

- **RS** = percentile of a weighted 12-month return within the scanned universe.
- **Up/Down-volume grade** stands in for Acc/Dist.
- **Group** = SEC SIC industry, ranked by the median RS of its members.

EPS is GAAP, not IBD's adjusted figure. "I" (institutional sponsorship) is not
machine-verified, and the agent layer checks it. Index and stock data come from
Yahoo's public chart endpoint (unofficial, can fail). Not investment advice.
