# Pre-registration: setup-quality sizing test

**Written:** 2026-12-31, before any run. The code (`strategies/gianluca_15m/sizing.py`) and this file are committed together, before results.

**Question:** do stronger setups earn more per trade, enough that risking more on them beats flat sizing?

## Base trades

Strategy A from `BATCH2_REPORT.md`:
- long only;
- consolidation-zone structure, window of 6 bars, actual layer, no breakout validation;
- two 15m candles, each with a body ≥ 60 ticks;
- stop at the first candle's low;
- 3R target.

Same data, costs and IS/OOS split as before (IS before 2022-05-20).

## Setup tags, all known at the signal bar's close

| Tag | Definition |
|---|---|
| `VA` | Session value areas shifted up: the developing VAH and VAL are both above the previous session's (the `va_b` rule) |
| `STRONG` | Both trigger candle bodies ≥ 1.5 × ATR20, the mean true range of the 20 bars ending at t−2 |

**Groups:**
- `none`: neither tag;
- `VA` only;
- `STRONG` only;
- `both`.

## Per-trade alpha

Each trade's alpha is its R minus the mean R of **100 random-entry copies**: random day, same clock time, same stop distance and exit; seed 20261231. This removes drift for each group separately.

## Sizing rules tested (3)

| Rule | Risk per trade |
|---|---|
| `flat` (baseline) | 1 unit on every trade |
| `S1` | 2 units if `VA`, otherwise 1 |
| `S2` | 2 units if `STRONG`, otherwise 1 |
| `S3` | 3 units if `both`, 2 if exactly one tag, 1 if neither |

**Fair comparison:** each rule is rescaled so that its **average risk per trade equals flat's**. Bigger total size can't win just by being bigger.

**Measures:**
- return per trade, at equal average risk;
- Sharpe ratio per trade (mean / standard deviation);
- maximum drawdown in R.

## Decision rule

A sizing rule **adds value** only if all four of these hold:

1. **Tag effect:** the tagged-minus-untagged difference in mean alpha (for `S1`: `VA` vs not `VA`; for `S2`: `STRONG` vs not; for `S3`: any tag vs none) has a bootstrap 95% CI above 0 **out of sample**, and the difference is above 0 in-sample.
2. **Sharpe:** the rule's per-trade Sharpe at equal average risk exceeds flat's, both IS and OOS.
3. **Robustness:** this survives removing the top 1% of trades.
4. **Multiple testing:** the OOS tag-difference t-stat is above the Bonferroni bar for 3 tests, **|t| > 2.39**.

Otherwise the result is "no evidence that sizing by setup helps". Flat sizing stays.
