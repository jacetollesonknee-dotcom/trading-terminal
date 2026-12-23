# Gian Luca NQ strategies: results summary (paste-ready)

Internal research, not advice. Branch `claude/magical-knuth-3ailkw`; details in `quant-stack/docs/strategies/gianluca-15m/`.

## Setup

**Data:** free NQ futures 1-minute OHLCV, 2015-01 to 2025-07-25 (Hugging Face `mdelcristo/NQ-F_1min_OHLCV_Parquet`, MIT licence).
- Split into 43 single-contract windows, so no back-adjustment across rolls; 2,308 sessions.
- In-sample (IS) is before 2022-05-20; out-of-sample (OOS) is from 2022-05-20.

**Fills and costs:**
- Entry at the next 1-minute open, plus 1 tick of slippage.
- Stop checked before target; a target needs a 1-tick trade-through.
- 0.225 points commission per round trip.
- Exit at the session close if still open.
- Stress-tested at 2 ticks of slippage.

**Testing discipline:**
- Every test was pre-registered (rules, grid, decision rule) and committed before results.
- Bootstrap 95% CIs; Bonferroni multiple-testing bar.
- An independent hand audit of 8 random trades from raw 1-minute data found 0 mismatches.

**Units:** R = profit divided by initial risk (entry to stop).

## 1. Value-area pullback strategy (video 1): KILLED, no edge

768 configurations: long/short, structure variants, trend tests, distance thresholds, volume filters.
- 0 have an OOS CI above 0.
- 163 have a CI below 0.
- 64 are significantly negative after Bonferroni.
- IS-to-OOS rank correlation is −0.25: what worked in-sample did worse out of sample.
- Pre-registered reference cells:
  - long −0.012 to +0.046R, and every long cell is negative OOS;
  - short −0.05 to −0.22R.
- Buy-and-hold NQ over the same period: +407% (16.6% a year).

## 2. Trend-following momentum (video 2, "prop strategy"): WATCH, small long-side edge, unconfirmed

**Rules:** two consecutive same-direction candles, each ≥ 60 ticks; stop at the first candle's extreme; 1.5R target; no pyramiding. 64 configurations: 15m/5m, body/range size, trend filters, candle-VA filter.

**Best cell (long, 15m, body ≥ 60 ticks, no filter):**
- OOS: n = 1,114, +0.080R per trade, 95% CI +0.017 to +0.144, t = 2.49.
- Full period: n = 2,086, +0.056R.
- Passes 6 of 7 pre-registered checks, but fails Bonferroni (needs t > 3.36).

**Long cells with a trend filter (full period, after costs):**

| Filter | n | R per trade |
|---|---|---|
| Structure trend | 1,241 | +0.071 |
| Session value area shifted up (current vs previous) | 827 | +0.104 |

The value-area cell is +0.117R before costs from 2020 onward, which matches his claimed 0.12R.

**Other results:**
- 25 of 32 long configurations are positive OOS; 3 of 32 short configurations.
- The 60-tick threshold matters: the same trigger without it is −0.033R.
- 15m beats 5m.
- The va_a filter (developing VAL above previous VAH) overfits: +0.257R IS, −0.025R OOS.

**Trade profile:** win rate 47.6%, median hold 2.2 hours, median risk 67 points.

**Caveats:**
- **The long profit comes from trades still open at the session close** (+0.25R average). Trades that hit the stop or target net −0.026R.
- So a large part of the edge is NQ's upward drift (estimated ~0.02R per trade from drift alone).
- The fixed 60-tick threshold depends on price level: 0 trades in 2017.

**Shorts:** −0.01 to −0.03R in most cells. A post-hoc breakdown (not confirmed) found:
- London-session shorts: −0.134R (n = 463), negative both IS and OOS.
- New York-session shorts with the prior close below its 50-day SMA: +0.047R (n = 531; IS +0.064, OOS +0.030).

## 3. Momentum with pyramiding: KILLED as he describes it

**Rules:** add a unit on each further ≥ 60-tick same-direction candle, each add risking 1R. The whole position's stop ratchets to the add candle's extreme. 128 configurations; 15m and 5m.

**His rule (target recomputed after each add, so the whole position aims for 1.5× total risk):**
- Median long configuration falls from +0.039R to −0.045R per trade.
- Best primary-family cell: 15m, structure filter, +0.002R full period, +0.018R OOS.
- Why it fails: the ratcheting stop shrinks the remaining risk, so the target moves closer and strong trends get closed early.

**Sensitivity variant (keep the first unit's target; not his stated rule):** long, 15m, body, structure filter.
- n = 1,417, +0.169R full period; +0.274R OOS (CI +0.065 to +0.494, t = 2.55, needs 3.55).
- Removing the top 1% of trades drops it to +0.012R; the top 10 trades are 73% of total profit.
- Position size reaches a median 3.2×, 95th percentile 12.6× and maximum 57× the first unit.
- Max drawdown 52R.

**5-minute bars with pyramiding:**
- 0 of 64 configurations have an OOS CI above 0; 19 have one below 0.
- Median long −0.048R with his rule.

Across all 128: 0 pass all 7 checks; 3 have an OOS CI above 0; 36 have one below 0.

## Verdict and next steps

**Verdict:**
- The only candidate edge is **long-side 15m momentum without pyramiding**: about +0.06 to +0.10R per trade, consistent with his on-screen backtest. It is not statistically confirmed, and it is partly market drift.
- Shorts, pyramiding and the value-area pullback strategy are not supported by the data.

**Not yet tested:**
- His consolidation-zone structure rule (three same-colour candles), the likely missing piece for shorts.
- Anything after 2025-07-25.

**Next steps:**
1. Freeze one pre-named cell and forward-test it on live 15m NQ data. Candidates: long, 15m, body ≥ 60 ticks, structure or session-VA filter, no pyramiding.
2. Run a drift control: random entries with the same holding time, to measure how much the trigger adds beyond being long.
3. Implement consolidation-zone structure and re-test shorts, pre-registered.
