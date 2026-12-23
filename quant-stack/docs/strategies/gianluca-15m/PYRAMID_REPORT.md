# Trend-following momentum strategy with pyramiding: test results

**Internal research only. Not advice.**
**Rules and decision rule:** `PREREGISTRATION_PYRAMID.md`, committed (1ec99d9) before this run.
**Data:** NQ 1-minute bars, 2015-01 → 2025-07, in 43 single-contract windows.
- In-sample (IS): sessions before 2022-05-20.
- Out-of-sample (OOS): from 2022-05-20.

**Raw outputs:** `results/pyramid_nq_fut_hf/`.

**Unit of results:** "initial R" is the risk on the first unit only. Each add risks a further 1R to the new stop.

## Conclusion

**Pyramiding as he describes it does not create an edge; it reduces the small one.** Confidence: moderate.

- In his version, the target is recomputed after every add so that the whole position makes 1.5× its total risk (48:15–48:29). With pyramiding on, the median long configuration falls from **+0.039R to −0.045R** per trade.
- The best long cells in the pre-registered primary family are:
  - 15-minute bars, trend filter "struct" (structure trend in the trade direction): +0.002R full period, +0.018R OOS;
  - 15-minute bars, trend filter "va_b" (session value area shifted in the trade direction): +0.034R full period, +0.016R OOS.
- None is distinguishable from zero.

**One variant I added as a sensitivity check looks better, but it fails the pre-set bar.** In this variant the first unit's 1.5R target is kept and the adds ride to it; this is not what he said.
- Configuration: long, 15-minute bars, candle body ≥ 60 ticks, structure filter.
- Full period: +0.169R per trade, n = 1,417, 95% CI +0.034 to +0.317.
- OOS: +0.274R, n = 771, CI +0.065 to +0.494.
- It fails the multiple-testing bar (t = 2.55, versus 3.55 required for 128 tests).
- **Removing the top 1% of trades takes the full-period result from +0.17R to +0.01R.**

**No configuration passes all seven pre-registered checks.** Shorts are negative almost everywhere.

## Pre-registered primary family (15m, trend-filtered, combined target)

| Side | Size | Filter | Candle VA | Exp all (pyramid) | Exp all (no pyramid) | Exp OOS (pyramid) | OOS 95% CI |
|---|---|---|---|---|---|---|---|
| long | body | struct | off | +0.002 | +0.071 | +0.018 | −0.070…+0.112 |
| long | body | struct | on | +0.003 | +0.075 | +0.022 | −0.079…+0.127 |
| long | body | va_a | off | +0.062 | +0.101 | −0.032 | −0.196…+0.138 |
| long | body | va_b | off | +0.034 | +0.104 | +0.016 | −0.093…+0.125 |
| long | body | va_b | on | +0.062 | +0.114 | +0.055 | −0.071…+0.180 |
| long | range | struct | off | −0.064 | +0.031 | −0.070 | −0.125…−0.015 |
| short | body | struct | off | −0.035 | −0.007 | −0.059 | −0.147…+0.025 |
| short | body | va_b | off | −0.123 | −0.026 | −0.164 | −0.272…−0.053 |
| short | range | va_b | off | −0.111 | −0.044 | −0.134 | −0.201…−0.067 |

The full 128-row table is in `results/pyramid_nq_fut_hf/summary.csv`. Across all of it:
- 3 of 128 configurations have an OOS CI above 0;
- 36 have one below 0.

## Why the combined target hurts

After each add, the stop moves up under the new candle, and the target is reset to 1.5× the *remaining* total risk.
- As the stop ratchets, the remaining risk shrinks, so the target moves *closer*.
- The position is therefore taken off early in exactly the strong trends that pyramiding is meant to ride.
- Meanwhile, each add pays its own commission and slippage, and a reversal stops out the whole, larger position.

When the target is left at the first unit's level (the sensitivity variant), the trend gets room to run:
- win rate 28%;
- average winner +3.25R;
- average loser −1.05R.

That is the classic trend-following payoff, and it is where the larger numbers come from.

## Sensitivity variant in detail (long, 15m, body, struct, original target)

**Not his stated rule. Shown because it is the strongest cell, and with every caveat attached.**

| Measure | Value |
|---|---|
| Trades, full period / OOS | 1,417 / 771 |
| Expectancy, full period / IS / OOS | +0.169 / +0.044 / +0.274R |
| OOS t-statistic | 2.55, below the Bonferroni bar of 3.55 |
| Top 10 trades | 174.5R of the 240R total (73%) |
| Expectancy without the top 1% | +0.012R (full period); −0.069R (IS) |
| Largest single trade | +24.7R. Hand-checked against the bars (2024-05-15): entry, stop, all 7 adds, final stop and target all match the rules |
| By year | Negative 2015–2018 (few trades); positive every year 2019–2025, **including 2022, a down year (+0.15R, n = 346)** |
| Maximum drawdown | 52R |
| Position size vs first unit | Median 3.2×; 95th percentile 12.6×; maximum 57.5× contracts |
| Peak open risk | 95th percentile 1.85R |

**What the size row means.** Late adds have tight stops, so "risk 1R per add" can mean many more contracts.
- Prop-firm accounts cap the number of contracts, so in practice this would often be impossible to execute as tested.
- Fractional contracts were allowed in the test.

## What this does and doesn't say about "5,000 trades and millions in prop firms"

**Fact:**
- On public data, the non-pyramided long-side version of his trigger shows about +0.06 to +0.08R per trade, consistent in size with his on-screen 0.12R.
- Pyramiding with his combined target does not improve that.
- The best-looking result relies on a rule he did not state and on a handful of very large trends.

**Judgment:** prop-firm P&L can be large even with a thin edge. The firm's payout structure caps your downside at the challenge fee while leaving the upside open. That rewards high-variance tactics like pyramiding, regardless of whether the edge is real. Payouts are therefore not evidence of edge on their own, and survivorship (we only hear from winners) makes them weaker still.

## Next step that would settle it

Name **one** cell in advance and test it on NQ data after 2025-07-25, which the free dataset does not cover. The candidate is the long, 15-minute, body, structure-filter cell, both with his combined target and with the fixed target.

## 5-minute bars with pyramiding

These results come from the same pre-registered run: the 128-configuration grid already included 5-minute bars as a variant. No new run, and no rule change. Source: `results/pyramid_nq_fut_hf/summary.csv`, rows with `tf=5min`.

**Result: worse than 15-minute bars, with no edge anywhere.**
- Of the 64 five-minute pyramiding configurations, 0 have an OOS CI above 0, and 19 have one below 0.
- None passes more than 5 of the 7 pre-registered checks, and none comes close on multiple testing (best |t| ≈ 1.1, versus 3.55 required).

| Median expectancy, full period (5-minute bars) | Long | Short |
|---|---|---|
| No pyramiding | +0.032R | −0.012R |
| Pyramiding, his combined target | −0.048R | −0.060R |
| Pyramiding, original target (my sensitivity variant) | +0.030R | −0.060R |

**Best-looking 5-minute cell:** long, body, session-VA filter (a), original target.
- Full period: +0.200R, n = 398 trades.
- OOS: +0.165R, 95% CI −0.145 to +0.474.
- Its 10 best trades make up **107% of the total**. Without them it loses money.

**His rule on 5-minute bars, structure filter:** −0.036R over 1,732 trades, with a maximum drawdown of 83R.

**Takeaway.** Dropping to 5-minute bars adds trades but not edge. More small candles clear 60 ticks only in fast markets, so each add has a tighter stop and carries more contracts. 95th-percentile position size is about 6–11× the first unit.
