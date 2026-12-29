# Drift control and exit variants: results

**Internal research only. Not advice.**
**Pre-registration:** `PREREGISTRATION_EXITS_DRIFT.md`, committed (8919fb1) before this run.
**Raw outputs:** `results/exits_drift_nq_fut_hf/summary.csv`.
**Units:** R = profit divided by initial risk, after costs (1 tick slippage, 0.225 pt commission).

## Conclusion

**The long trigger has real but small alpha over random entry, about +0.04 to +0.09R per trade. No exit variant turns it into a confirmed edge.** Confidence: moderate.
- The measured drift is about 0.017R per trade at the 1.5R target, which confirms the earlier estimate of ~0.02R.
- Wider targets (3R) and holding to the close raise the per-trade result to +0.10 to +0.18R.
- But about half of that gain is drift too, because a longer hold collects more of NQ's rise. Most of the rest comes from the in-sample period.
- No cell passes all 7 pre-registered checks: the best pass 6, and none reaches OOS |t| > 3.20.
- The short trigger has **no** alpha over random shorting.

## 1. Drift control: is the trigger better than random entry?

**Control C1:** random day, same clock time, same stop in points, same exit rule; 200 draws.
- **Alpha = real minus C1.**
- p is the share of the 200 random draws that did at least as well as the real trades.

| Long, 15m, body ≥ 60 ticks | n | Real R | Random-entry R (C1) | **Trigger alpha** | p (full) | p (OOS) |
|---|---|---|---|---|---|---|
| No filter, 1.5R (his rule) | 2,086 | +0.056 | +0.017 | **+0.040** | 0.06 | 0.03 |
| Structure trend, 1.5R | 1,241 | +0.071 | +0.018 | **+0.052** | 0.04 | 0.09 |
| Session value-area shift, 1.5R | 827 | +0.104 | +0.018 | **+0.086** | 0.005 | 0.10 |
| Structure trend, 3R | 1,070 | +0.100 | +0.032 | **+0.068** | 0.045 | 0.10 |
| Structure trend, hold to close | 987 | +0.124 | +0.052 | **+0.072** | 0.06 | 0.18 |
| Session value-area shift, hold to close | 664 | +0.175 | +0.054 | **+0.121** | 0.02 | 0.28 |

**Shorts:** alpha over random shorts is between −0.09 and +0.02R in every cell, with p from 0.11 to 0.96. The short trigger is no better than shorting at a random time.

**Control C2 (same day, random time)** has look-ahead and can't be traded: it knows the day produced a trigger.
- For trend-filtered longs it averages +0.27 to +0.42R, against +0.07 to +0.14R for the real trades.
- For shorts it averages +0.12 to +0.39R, against roughly 0 for the real trades.
- **Read:** the trigger picks the right *days*, but by the time two 60-tick candles have printed, much of the day's move is already over. **Entry timing is where the edge leaks.** This is a hypothesis for a future test: an earlier entry, such as after the first 60-tick candle.

## 2. Exit variants (long side)

| Exit | No filter, OOS R | Structure trend, OOS R | Value-area shift, OOS R | Pattern |
|---|---|---|---|---|
| 1.5R target (his) | +0.080 | +0.071 | +0.092 | Baseline |
| 2R | +0.060 | +0.075 | +0.082 | About the same |
| 3R | +0.094 | +0.121 | +0.110 | Best OOS; t = 2.1–2.2 |
| Hold to close | +0.109 | +0.137 | +0.113 | Highest mean, but noisier (CIs include 0) and more drift |
| Trail after each ≥60-tick candle | +0.050 | +0.058 | +0.045 | Worse |
| Trail after every candle | +0.021 | +0.013 | +0.001 | Worst; gets stopped by noise |

**Trailing stops hurt.** Letting the trade run to a wider target or to the close helps a little. Most of that improvement is drift (random-entry R rises from 0.017 at 1.5R to 0.053 at hold-to-close). For the value-area filter, it comes mostly from in-sample: IS +0.253R against OOS +0.113R.

**The best two cells, which pass 6 of 7 checks and fail the multiple-testing bar:**
- No filter, 3R: OOS +0.094R, 95% CI +0.011 to +0.179, t = 2.17.
- Structure trend, 3R: OOS +0.121R, 95% CI +0.009 to +0.237, t = 2.13, alpha +0.068, C1 p = 0.045.

## 3. What the alpha is worth (estimate)

| Cell | Alpha per trade | Trades per year (2020+) | Alpha R per year | At 0.5% risk per trade |
|---|---|---|---|---|
| Value-area shift, 1.5R | 0.086R | 141 | 12.1R | ≈ 6% a year |
| Structure trend, 3R | 0.068R | 177 | 12.0R | ≈ 6% a year |

This is before taxes, and it assumes the alpha holds forward. NQ buy-and-hold earned about 16.6% a year over the same period, so the strategy's *total* return is alpha plus drift. Its advantage over holding NQ is that it is out of the market most of the time.

## 4. Verdict against the pre-registered rule

**No cell qualifies.** No cell passes all 7 checks, and none reaches |t| > 3.20.

The best evidence for a real long-side edge is the session value-area filter at his 1.5R target:
- it beats random entry with p = 0.005 over the full period;
- but only p = 0.10 out of sample.

**Next steps:**
1. Forward-test, with rules frozen: long, 15m, body ≥ 60 ticks, session value-area shift, 1.5R target, and structure trend with a 3R target as the second candidate.
2. Pre-register an earlier-entry test (after the first 60-tick candle), because control C2 shows the edge leaks through late entry.
