# Free NQ data: sources checked and quality report (as of 2026-12-22)

Budget: $0. Nothing was purchased, subscribed to or trialled. Raw data lives under `quant-stack/data/raw/`, which is gitignored. Loaders are in `strategies/gianluca_15m/data.py`.

## 1. Sources checked

| Source | Access | Range | Timeframe | Volume | Contract | Roll adjustment | Timezone | Verdict |
|---|---|---|---|---|---|---|---|---|
| This repository | — | — | — | — | — | — | — | No market data stored |
| trading-commodity.com/download/nq | Blocked: Cloudflare JS challenge (HTTP 403 to scripted clients) | — | — | — | — | — | — | Not obtainable without bypassing bot protection, which was not attempted |
| TradingView export | Needs the user's logged-in account; intraday history is capped by plan | — | — | — | — | — | — | Not available from this sandbox |
| **Hugging Face `mdelcristo/NQ-F_1min_OHLCV_Parquet`** (MIT) | Free direct download, 11 parquet files, 50 MB | 2015-01-01 → 2025-07-25 | 1-minute | **CME exchange volume** (verified, §2) | Continuous front month | **Unadjusted** (roll gaps visible) | UTC (verified, §2) | **Primary dataset** |
| FirstRate Data free sample, `NQ_Z26` | Free sample files | 2023-10-25 → 2026-12-17 (front month only 2026-09-14 → 12-10) | 1-minute | CME volume | **Single contract** (NQZ26) | None needed | US/Eastern | Independent 2026 holdout, 64 sessions |
| FirstRate free continuous samples | Free | 2026-12-06 → 12-18 | 1m / 5m / 30m / 1h | CME | Continuous | — | ET | Too short |
| Yahoo Finance `NQ=F` chart API | Free, unofficial | 15m: 2026-10-13 → 12-22; 5m: same; 1m: 8 days; 60m: 2024-08 → 2026-12 | as listed | CME volume | Continuous front month (rolled Z26→H27 around 2026-12-11) | Unadjusted | UTC | Cross-check only; about 20% null rows in 15m |
| Dukascopy `USATECHIDXUSD` | Free, rate-limited | Would be 2019+ | 1-minute BID | **Tick count, not exchange volume** | CFD on the Nasdaq-100 index | n/a | UTC | Abandoned: throttled to about 1 file/min with 503 errors and resets; 2 days fetched. Not futures volume either |
| Alpha Vantage intraday (connected MCP) | Historical intraday months are premium | — | — | — | — | — | — | Not free |
| Kaggle / GitHub / Stooq | Searched; nothing usable for NQ 1-minute; Stooq intraday empty | — | — | — | — | — | — | — |
| Barchart, Portara/CQG, TickData, FirstRate full, Databento | Paid | — | — | — | — | — | — | Out of scope ($0) |

## 2. Quality checks on the primary dataset (`nq_fut_hf`)

| Check | Result | Meaning |
|---|---|---|
| Rows | 3,666,771 raw; 3,666,547 after de-duplication | About 1,365 one-minute bars per Globex session (median), versus 1,380 maximum (23 h). 5th percentile: 1,195. So minutes with no trades are omitted, as in CME data, and holidays are short |
| Duplicate timestamps | 224, with identical prices; one copy has exactly twice the volume of the other | Vendor artefact. The lower-volume copy is kept (conservative) |
| OHLC consistency | 0 rows with high < max(open, close), low > min(open, close), or low > high | Clean |
| Zero or negative volume | 0 | Clean |
| **Timezone** | Session-open bars fall at 18:00 ET and the 17:00–18:00 ET hour is nearly empty, both across DST changes | Timestamps are true UTC. The 2,483 bars in the 17:00 ET hour fall mostly on early-2015 dates, before CME's 2015 halt change, and are dropped by the session builder |
| **Cross-check vs Yahoo `NQ=F` hourly** (5,375 overlapping hours, 2024-08 → 2025-07) | Close identical in 75.0% of hours; median abs difference 0.0 pt; 95th percentile 9.9 pt (mostly around rolls, where the two vendors hold different contracts); **median volume ratio 1.000** (10th–90th percentile 0.988–1.010); log-volume correlation 0.95 | Same instrument and **real exchange volume**, not tick volume |
| **Roll handling** | Unadjusted series. Roll dates are inconsistent: detected roll gaps range from 11 days before expiry to expiry week, and some expiry weeks show collapsing volume (the series stayed on the dying contract) | Fixed by restricting to single-contract windows, [previous expiry + 3 days, next expiry − 12 days]: 43 windows, 2,308 of 2,728 sessions (85%). Each window is backtested on its own, so every level comes from the traded contract |
| Large gaps inside windows | Largest: 2025-04-14 (404 pt), 2025-04-07 (383 pt), 2025-02-03 (371 pt), 2022-02-28 (288 pt), 2020-03-02 (199 pt) | All real news gaps (tariffs, Russia/Ukraine, COVID), not rolls |
| Low-volume sessions | 70 sessions inside windows have volume below 40% of the trailing median | All US holidays or half-days (MLK, Presidents' Day, Good Friday, Memorial Day, July 4, Thanksgiving, Christmas Eve). Real, but they make the next session's "previous VA" thin. The transcript gives no rule for this, so they are kept |
| Provenance | Uploader is anonymous; the original vendor is not stated | **Main limitation.** Price and volume agree with Yahoo, an independent source, but there is no licence chain back to CME |

## 3. Cross-check of the FirstRate NQZ26 sample against Yahoo 15-minute data

Window: 3,699 overlapping 15-minute bars before the December 2026 roll.

| Measure | Result |
|---|---|
| Identical closes | 71.9% of bars |
| 95th percentile of abs close difference | 1.5 pt |
| Median volume ratio | 1.000 |
| Log-volume correlation | 0.996 |

Both are genuine CME NQ data. They differ only on timestamp alignment of some bars.

## 4. What these data can and cannot test

| Can test | Cannot test (and why) |
|---|---|
| Every rule in RULEBOOK.md on genuine NQ futures, 1-minute OHLCV, 2015–2025 and late 2026 | **Exact volume profiles.** Without trade-level (tick) data, each 1-minute bar's volume is spread evenly from its low to its high. This is the same family of approximation TradingView's bar-based profile uses (RULEBOOK §0.7), but it is not a tick profile. A 1-minute bar's range is usually 2–10 pt, so the VAH/VAL error should be small relative to the 6-pt distance rule. That is an estimate, not verified |
| Previous-session VA, developing VA, structure, triggers, volume filters, stops, targets, continuation | **Intrabar order inside a 1-minute bar.** When the stop and the target are both inside one minute, the stop is assumed to fill first, which is conservative |
| Long and short, every interpretation variant | **Bid/ask and queue position.** Slippage is assumed at 1 tick per market fill, with 0 and 2 ticks as stress tests |
| Roll-safe single-contract windows | **Expiry-week sessions** (15% of sessions, excluded by construction) |
| | The **news filter (R-NW-1)**: no free historical economic calendar was available |
| | The presenter's live discretion, such as skipping "ugly" setups |
