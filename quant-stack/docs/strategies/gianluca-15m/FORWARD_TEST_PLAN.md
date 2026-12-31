# Strategy A forward test: plan (frozen 2026-12-31)

**Internal research only. Not advice.**
**Purpose:** decide, on data nobody has looked at, whether Strategy A's backtest edge is real.

## What is logged

- **Rules:** Strategy A exactly as in `BATCH2_REPORT.md`:
  - long only, 15-minute NQ;
  - structure long, meaning the close is above the highest high of the most recent zone of 3 valid red candles within 6 bars, and not below a newer green zone;
  - trigger: two green candles, each with a body of at least 60 ticks;
  - entry at the next bar's open plus 1 tick;
  - stop at the first trigger candle's low; 3R target; exit at the session close;
  - one trade at a time.
- **Code:** `strategies/gianluca_15m/forward_log.py`. Each run writes to:
  - `docs/strategies/gianluca-15m/forward/ledger.csv` (finished trades, appended, deduplicated);
  - `forward/STATUS.md`.
- **Data:** Yahoo Finance `NQ=F` 15-minute bars. They are free and go back about 60 days. Yahoo no longer serves free 1-minute NQ data.
- **Fills on 15-minute bars:**
  - Entry is the next bar's open, the same as the next 1-minute open.
  - Within a bar, the stop is checked before the target, and a bar that touches both counts as a stop.
  - A gap through the stop fills at the open.
  - Slippage is 1 tick on entries, stops and session exits. Commission is 0.225 pt per round trip.
- **Contract rolls:** a jump of more than 0.5% across the 17:00 ET break starts a new segment, so zones never span a roll.
- **Validation:** run on the 2015–2025 1-minute history, this engine gives **+0.134R over 1,039 trades**. The 1-minute backtest gives **+0.132R over 1,084**. Most of the count difference is from skipping the first session of each contract window.

## Samples

- **Backfill:** sessions from 2025-07-26 up to 2026-12-30 that Yahoo still serves at the first run. These are unseen, because the rules were frozen on data ending 2025-07-25.
- **Live:** sessions from 2026-12-31 on.
- Both count toward the decision and are reported separately.

## Decision rules (fixed now, not to be changed after seeing results)

| Condition | Action |
|---|---|
| Drawdown reaches 20R at any time | **Stop** |
| After 100 trades, average ≤ 0R | **Stop** |
| After 200 trades, average ≥ +0.08R | **Eligible to scale** from 1 MNQ per $10k toward 1% risk |
| Otherwise | Keep collecting at 1 MNQ per $10k |

At about 178 trades a year, 100 trades takes about 7 months and 200 about 14 months.

**Power warning:** the per-trade standard deviation is about 1.34R. So after 100 trades the 95% CI on the average is about ±0.26R, and even at 200 trades it is about ±0.19R. The 100-trade check catches a clearly broken strategy; it cannot confirm a +0.10R edge. Confirming one at 95% needs roughly 690 trades.

## Run cadence

- Run at least every 4–6 weeks, because Yahoo keeps about 60 days.
- Weekly is recommended.
- Each run must commit the ledger, since the container is temporary.

## Amendment 1 (2026-12-31, after the first run): disclosed in full

The first run on the backfill showed two data-handling bugs. Both were fixed, and **no strategy rule changed**.

1. **A trade whose session ended at a segment break stayed "open" forever.** It now closes at the session end.
2. **Ordinary weekend gaps over 0.5% were treated as contract rolls.** That reset the zones and skipped the whole next session, five sessions in all. A roll now needs the gap to fall in a roll week (the 5th to 16th of March, June, September or December). Only the first session of the downloaded data is skipped.

The historical check is unchanged: +0.134R over 1,039 trades.

**Backfill results by version**, all shown because the result moved:

| Version | Trades | Avg R | Total R |
|---|---|---|---|
| As first committed | 73 | −0.031 | −2.3 |
| Fix 1 only | 74 | −0.010 | −0.8 |
| Fixes 1 + 2 (current) | 78 | **+0.091** | +7.1 |

**Consequence:** the backfill was seen while the code was being fixed, so it is no longer clean evidence. **The decision rules now apply to live trades only** (sessions from 2026-12-31). The backfill is reported for information.
