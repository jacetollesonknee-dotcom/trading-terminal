# Pre-registration: strategy A on ES (S&P 500 futures), an independent market test

**Written:** 2026-12-31, before any ES strategy result. The code (`strategies/gianluca_15m/es_test.py`) and this file are committed together, before the run.

**Why:** every rule was developed and tuned on NQ. If the edge is real, it should show up on a market it was never fitted to.

## Data

- **Source:** Hugging Face `msj-21/es-futures-1m`, file `es_continuous_1m.parquet`, downloaded 2026-12-31 to `data/raw/hf_es_msj21/`. **No licence is stated, so it is for internal research only.**
- **Coverage:** 2020-11-17 to 2024-07-19; 646,948 one-minute bars; 15 contracts identified by `instrument_id`.
- **Gaps:** there are calendar gaps, the longest being 2023-05-05 to 2023-10-18. 502 Globex sessions in total.
- **Contract windows:** each `instrument_id` is its own window, using raw (unadjusted) prices, so no back-adjustment is applied.
- **Audit done before the test:** no NaNs, no high < low, and no zero-volume bars. The 17:00 ET maintenance hour is empty, as expected.

## Rules: strategy A, frozen from NQ

- **Valid candle:** body > longest wick.
- **Structure:** long when the close is above the most recent zone of 3 valid red candles within 6 bars (actual layer, no breakout validation).
- **Trigger:** two consecutive green 15m candles, each with a body ≥ threshold.
- **Entry:** next 1-minute open plus 1 tick.
- **Stop:** the first trigger candle's low.
- **Target:** 3R.
- **Exit:** before the session close if neither the stop nor the target is hit.
- **One trade at a time;** long only.

## Threshold scaling (fixed before any return was seen)

ES's median 15m true range over the overlap period (3.75 pt) is **0.2174 ×** NQ's (17.25 pt).

So the threshold is 15 pt × 0.2174 = 3.26 pt, which rounds to **13 ticks (3.25 pt)**. This was computed from bar ranges only.

## Costs

- Slippage: 1 tick (0.25 pt) per side; none on targets, which need a 1-tick trade-through.
- Commission: **0.09 pt** per round trip ($4.50 at ES's $50 per point).
- Stress test: 2 ticks of slippage.

## Drift control

Control C1, with **200 draws** (seed 20261231): each trade is copied on a random session in the same contract window, at the same clock time, with the same stop distance and the same exit.

## Decision rule: primary cell only

The whole ES sample is out-of-sample.
- **Confirms:** mean R > 0 at 2 ticks of slippage, **and** alpha over C1 > 0 with p < 0.05.
- **Supports:** alpha > 0, but p ≥ 0.05.
- **Contradicts:** alpha ≤ 0.

## Secondary cells

These are reported but are not part of the decision:
- strategy B (session value-area shift, 1.5R);
- the base two-candle trigger with no filter, at 1.5R;
- strategy A with the unscaled 60-tick threshold;
- strategy A short side (consolidation zones of 3 valid green candles);
- results by year.
