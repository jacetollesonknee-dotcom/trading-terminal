# Pre-registration: momentum scalp ("prop strategy") from the face-off video

**Written:** 2026-12-22, before any run of this strategy.
**Rules source:** `ADDENDUM_FACEOFF_VIDEO.md` (M-1 … M-11), plus one clarification from the user.
**Data:** `nq_fut_hf`. NQ 1-minute bars, 2015-01 → 2025-07, in the same 43 single-contract windows as the main test.
**Split:** in-sample (IS) is sessions before 2022-05-20; out-of-sample (OOS) is from 2022-05-20. This is the same cut as the main test.
**Code:** `strategies/gianluca_15m/momentum.py`.

## Mechanical rules

| Rule | Implementation | Category |
|---|---|---|
| Timeframe | 15-minute bars (primary, his native timeframe); 5-minute bars (variant, as traded on the day) | A |
| Trigger | Two consecutive completed bars in the trade direction (close < open for shorts, close > open for longs). **Each** must have size ≥ 60 ticks (15.0 points) | A (two bars, 60 ticks); C (applying 60 ticks to 15-minute bars, which he never stated) |
| Candle size | Variant "body" = \|close − open\|; variant "range" = high − low | C: he never said which |
| Entry | Open of the first 1-minute bar after the second bar closes, ± 1 tick of slippage | B |
| Stop | The first momentum bar's far extreme: its high for a short, its low for a long | A |
| Target | 1.5R, where R = \|entry − stop\| | A |
| Session end | An open trade is closed at the session's last 1-minute close | B (not stated) |
| Position | One at a time per side. No pyramiding (M-9 is not tested; noted as a limitation) | C |
| Direction filter | Variant "none"; variant "struct" = valid-candle market structure trend (the engine's BOS state machine, 4b) must equal the side. This is a proxy for "actual and peripheral aligned"; the three-valid-candle zone rule is not implemented | C |
| **Session value areas** (user's clarification, 2026-12-22: "he uses value areas of previous session and current session") | Variant "va_a": the current session's developing VA, as of the second bar's close, lies entirely beyond the previous session's VA in the trade direction (long: dev VAL > prev VAH; short: dev VAH < prev VAL). Variant "va_b": both edges shifted (long: dev VAH > prev VAH and dev VAL > prev VAL; mirrored for shorts). These are the same two readings as the main test's trend filter (S-4) | User-supplied; B (readings taken from RULEBOOK S-4) |
| **Candle value area** (user's clarification, 2026-12-22: "he uses the volume profile of the candle itself") | Variant "off"; variant "on" = the 70% value area of the **second** momentum bar must lie entirely beyond the first bar's. Short: VAH₂ < VAL₁. Long: VAL₂ > VAH₁. Each bar's profile is built from its own 1-minute sub-bars (each sub-bar's volume spread uniformly over its range, 1-tick rows) | User-supplied; C for the exact test ("value must be lower", 18:24) |
| Costs | 0.225 pt commission per round trip. 1 tick of slippage on entry, stop and session exit; targets need a 1-tick trade-through | Assumption (same as the main test) |

**Grid:** 2 sides × 2 timeframes × 2 size definitions × 4 filters (none, struct, va_a, va_b) × 2 candle-VA settings = **64 configurations**. All 64 are reported, and none is selected as "the" strategy.

**Benchmark:** the same rules with the threshold removed. That is, any two consecutive same-direction bars, same stop and same target. This isolates whether the 60-tick condition adds anything.

## Decision rule (fixed now)

A configuration counts as **evidence of an edge** only if it meets all six conditions:
1. OOS n ≥ 100.
2. OOS net expectancy > 0, with the 95% bootstrap CI excluding 0.
3. IS net expectancy > 0.
4. OOS expectancy ≥ 50% of IS expectancy.
5. Still positive after removing the top 1% of trades.
6. Still positive at 2 ticks of slippage.

**Multiple testing:** the OOS t-statistic must exceed the Bonferroni critical value for 64 tests (two-sided α = 0.05/64, |t| > 3.36).

**Note on the 60-tick threshold:** he chose it to "suit the backtest" (M-11), so IS results are expected to be optimistic. OOS is the test that counts.

## Revision log

- **2026-12-22, before any result.** A first run was started with 32 configurations and stopped after the data load: no trade or summary file was written. The session-value-area filters (va_a, va_b) were then added at the user's request, bringing the grid to 64 configurations. No rule was changed after seeing results.
