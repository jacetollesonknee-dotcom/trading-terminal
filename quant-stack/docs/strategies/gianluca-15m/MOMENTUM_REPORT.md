# Trend-following momentum strategy ("prop strategy", formerly labelled "momentum scalp"): results without pyramiding

**Internal research only.** Run on 2026-12-22.

**Inputs:**
- Rules and decision rule: `PREREGISTRATION_MOMENTUM.md`, committed (1d92311) before this run.
- Data: `nq_fut_hf`, NQ 1-minute bars from 2015-01 to 2025-07, split into 43 single-contract windows.
- In-sample (IS): sessions before 2022-05-20. Out-of-sample (OOS): from 2022-05-20.
- Raw outputs: `results/momentum_nq_fut_hf/` (`summary.csv`, `trades.csv.gz`).

## Conclusion

**Long side: a small positive edge is suggested but not established. Short side: no edge.** Confidence: moderate.

- **No configuration passes the full pre-registered rule.**
- **Closest cell: 15-minute bars, body size, no filter, long side.**
  - It passes 6 of 7 checks.
  - OOS: n = 1,114 trades, +0.080R per trade net, 95% CI +0.017 to +0.144.
  - It fails the multiple-testing bar: t = 2.49, versus 3.36 required for 64 tests.
- **The long side is consistently positive:**
  - 25 of the 32 long configurations are positive OOS.
  - Expectancy for the 15-minute body cells is +0.06 to +0.11R over the full period.
- **This is the same order of magnitude as his own on-screen claim of 0.12R** (44:35). On the long side, this test roughly supports what he showed.
- **Short side:** only 3 of 32 configurations are positive OOS, and none significantly.

## Main cells

Net R per trade, after 0.225 pt commission and 1 tick of slippage.

| Config (long) | n all | Exp all | Exp IS | Exp OOS | OOS 95% CI | OOS t |
|---|---|---|---|---|---|---|
| 15m, body, no filter | 2,086 | +0.056 | +0.030 | **+0.080** | +0.017…+0.144 | 2.49 |
| 15m, body, + candle VA | 1,614 | +0.060 | +0.045 | +0.073 | −0.000…+0.144 | 2.03 |
| 15m, body, + structure | 1,241 | +0.071 | +0.071 | +0.071 | −0.011…+0.151 | 1.73 |
| 15m, body, + session VA (b) | 827 | +0.104 | +0.120 | +0.092 | −0.006…+0.187 | 1.88 |
| 15m, body, + session VA (a) | 367 | +0.101 | +0.257 | −0.025 | −0.168…+0.119 | −0.35 |
| 15m, range, no filter | 6,218 | +0.033 | +0.028 | +0.039 | −0.002…+0.078 | 1.90 |
| 5m, body, no filter | 2,240 | +0.030 | +0.033 | +0.027 | −0.035…+0.090 | 0.84 |
| *Benchmark: 15m, any two up bars, no 60-tick minimum* | 16,515 | −0.033 | −0.044 | −0.008 | −0.039…+0.023 | — |

| Config (short) | n all | Exp all | Exp OOS | OOS 95% CI |
|---|---|---|---|---|
| 15m, body, no filter | 2,101 | −0.022 | −0.057 | −0.120…+0.007 |
| 15m, body, + session VA (a) + candle VA | 353 | +0.022 | +0.112 | −0.059…+0.284 |
| 5m, range, + session VA (b) | 3,628 | −0.045 | −0.077 | −0.132…−0.025 |

## Reading the results

**1. The 60-tick condition adds value on the long side.**
- With the 60-tick minimum, the 15-minute long cell earns about +0.06R per trade.
- Without it (any two consecutive up bars), the same setup earns −0.03R.
- That gap of roughly +0.09R per trade is the measurable contribution of "big candles."

**2. The 15-minute timeframe beats 5-minute.** The 15-minute long cells average about +0.06R; the 5-minute ones about +0.03R. This matches his statement that 15 minutes is his native timeframe.

**3. The extra filters change little.**
- Neither the candle value-area check nor the session value-area check moved OOS expectancy meaningfully.
- Session VA (a) was the best IS cell (+0.26R) and the worst OOS cell (−0.03R). That is classic overfit decay.

**4. Long-only asymmetry: a caution (judgment).**
- NQ rose about 4× over this period. Within the single-contract windows, the compound annual growth rate was 16.6%.
- A momentum-long rule in a rising market collects some of that drift.
- The direct drift contribution is small: about 0.5 pt per 2-hour hold, against about 67 pt of risk, or ~0.01R.
- Still, the result could fail in a sustained bear market. In 2022, the one down year, this cell was −0.03R (n = 477).

**5. The threshold depends on the price level.**
- 60 ticks is a fixed 15 points. That is 0.37% of price at NQ 4,000 (2015) but 0.07% at 21,000 (2025).
- So the rule barely fired before 2018: 6 trades in 2015 and 0 in 2017.
- In effect, it is a different rule in each regime.

**Trade profile** (15m, body, no filter, long):

| Measure | Value |
|---|---|
| Win rate | 47.6% |
| Exits at stop | 43% |
| Exits at 1.5R target | 28% |
| Exits at session end | 30% |
| Median hold | 2.2 h |
| Median risk | 67 pt ≈ $1,340 per NQ contract |

## Pre-registered decision checks (closest cell: long, 15m, body, no filter)

| Check | Result |
|---|---|
| 1. OOS n ≥ 100 | 1,114 ✓ |
| 2. OOS CI excludes 0 | +0.017…+0.144 ✓ |
| 3. IS > 0 | +0.030 ✓ |
| 4. OOS ≥ 50% of IS | ✓ |
| 5. Positive without the top 1% of trades | ✓ |
| 6. Positive at 2 ticks of slippage | ✓ |
| 7. Bonferroni, OOS \|t\| > 3.36 | t = 2.49 ✗ |

**What would settle it:** a fresh test on data after 2025-07-25, with this single cell named in advance. NQ 1-minute data for 2025-08 onward is not in the free dataset. The FirstRate 2026 sample covers only 64 sessions, too few at about 1 trade per 2 sessions.

## Not tested

| Item | Status |
|---|---|
| Pyramiding (M-9) | Not tested |
| Three-valid-candle "actual/peripheral" zones | Structure was proxied by the main engine's BOS trend |
| Prop-firm payout economics | Not modelled. Challenge rules, trailing drawdowns and payout caps convert a ~0.05–0.1R edge into P&L very differently from a personal account. He says this himself (43:45) |

## Short side deep dive (2026-12-23, exploratory, post-hoc)

These are slices of results that were already computed. **They are hypotheses, not findings.**

**Configuration:** 15m, body, no filter. Shorts: n = 2,101, −0.022R per trade. Longs: n = 2,086, +0.056R per trade.

**1. The long/short gap comes from trades still open at the session close, not from the trigger itself.**

| | Long | Short |
|---|---|---|
| Hit target / hit stop | 577 / 894 | 578 / 952 |
| Expectancy on trades that hit target or stop only | −0.026R | −0.061R |
| Trades still open at session end | 615, average **+0.252R** | 571, average +0.085R |

- Among trades that resolved at the stop or the 1.5R target, both sides are slightly negative and similar.
- The whole positive long result comes from positions still open at the 17:00 ET close. Those positions drift up, which is consistent with NQ's upward drift.

**2. London-session shorts are the drag.**

| Short trades by session | n | Expectancy | IS | OOS |
|---|---|---|---|---|
| London (03:00–09:30 ET) | 463 | −0.134R (SE 0.055) | −0.114 | −0.150 |
| New York | 1,237 | +0.003R | | |
| Asia | 303 | +0.055R | | |

- London shorts are negative in both periods. Without London, shorts are about +0.01R.

**3. New York-session shorts with the prior close below its 50-day SMA:** n = 531, +0.047R (IS +0.064, OOS +0.030).

- This is positive and has the same sign in both periods.
- It was chosen after looking at the data, so it needs a pre-registered test on new data.

**Not yet implemented, and the most likely missing piece for shorts:**
- his "actual + peripheral" structure, built from consolidation zones of three valid opposite-colour candles (41:13–42:23);
- breakout validation by the candle's own value area.

The structure filter used so far is a proxy.
