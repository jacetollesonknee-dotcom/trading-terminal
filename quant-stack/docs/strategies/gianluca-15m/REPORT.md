# Gian Luca 15-minute NQ strategy: zero-cost edge test

**Internal research only. Not advice.**
**Data cut-off:** 2025-07-25 (primary) and 2026-12-10 (holdout). **Run date:** 2026-12-22.
**Rules:** `RULEBOOK.md`. **Pre-registration:** `PREREGISTRATION.md`, including Amendment 1. **Data:** `DATA_QUALITY.md`.
**Code:** `quant-stack/strategies/gianluca_15m/`. **Outputs:** `results/<dataset>/`.

## Conclusion

**No evidence of an edge.** Confidence: high that there is no large edge; moderate that there is no small one.

- None of the 16 pre-declared reference cells has positive out-of-sample (OOS) expectancy. All 16 fail the pre-registered decision rule at criterion 2.
- Across all 768 interpretations:
  - none has a full-period 95% confidence interval above zero;
  - 163 have one entirely below zero;
  - 64 are significantly negative even after a Bonferroni correction.
- In-sample (IS) rank predicts OOS rank *negatively* (rank correlation −0.25). Whatever looked best in 2015–2022 did not persist.

**What this does not rule out:**
- a small long-side edge, around 0.05R per trade or less, which 40–136 trades cannot detect;
- an edge that depends on exact tick-level volume profiles;
- an edge that depends on the presenter's discretionary filtering, which no rulebook captures.

## 1. Data used, with prominent limitations

| | Primary: `nq_fut_hf` | Holdout: `nq_fut_firstrate` |
|---|---|---|
| Instrument | NQ futures, front month, genuine CME volume | NQZ26 single contract, CME volume |
| Bars | 1-minute | 1-minute |
| Period | 2015-01-02 → 2025-07-25 | 2026-09-14 → 2026-12-10 |
| Sessions | 2,308, in 43 single-contract windows | 64 |
| IS / OOS | IS before 2022-05-20 (70%); OOS 2022-05-20 → 2025-07-25 | All OOS (later in time, no overlap) |

**Limitations:**
1. **Profiles are bar-based, not tick-based.** Each 1-minute bar's volume is spread evenly across its range.
2. The primary file is an anonymous Hugging Face upload. It does match Yahoo NQ=F: identical hourly closes in 75% of hours and a median volume ratio of 1.000.
3. Expiry windows are excluded (15% of sessions). This avoids roll contamination.
4. The news filter was not tested (no free calendar).
5. Fills use 1-minute bars:
   - stop checked before target inside a bar;
   - 1 tick of slippage on market fills;
   - $4.50 round-trip commission (0.225 pt).
6. The engine passes truncation-invariance tests (no lookahead) on synthetic and real NQ data: `tests/unit/test_gianluca_engine.py`, 9 tests.

## 2. Reference cells on the primary dataset (net of costs)

**How to read this table:**
- **R** is profit divided by initial risk, where risk = entry − stop. +2R is a full target and −1R is a full stop.
- **Expectancy** is the average R per trade. It must exceed 0 after costs to be worth trading.
- **PF** (profit factor) is gross wins ÷ gross losses. A PF below 1 loses money.
- **CI** is the 95% bootstrap confidence interval for expectancy. If it straddles 0, the sign is not established.

| Side | MS low | Vol MA | D (pt) | n all | Exp all | 95% CI | PF | Max DD (R) | n IS | Exp IS | n OOS | Exp OOS | Exp without top 5 trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| long | 4a | SMA20 | 6 | 40 | +0.019 | −0.37…+0.41 | 1.03 | 5.0 | 21 | +0.128 | 19 | −0.102 | −0.263 |
| long | 4a | EMA20 | 6 | 44 | −0.011 | −0.38…+0.38 | 0.98 | 5.8 | 22 | +0.076 | 22 | −0.098 | −0.268 |
| long | 4a | SMA20 | 1.5 | 118 | −0.012 | −0.25…+0.22 | 0.98 | 11.0 | 72 | +0.065 | 46 | −0.133 | −0.101 |
| long | 4a | EMA20 | 1.5 | 131 | +0.020 | −0.21…+0.26 | 1.03 | 8.5 | 78 | +0.060 | 53 | −0.039 | −0.058 |
| long | 4b | SMA20 | 6 | 40 | +0.046 | −0.36…+0.43 | 1.08 | 4.9 | 24 | +0.110 | 16 | −0.051 | −0.232 |
| long | 4b | EMA20 | 6 | 44 | +0.013 | −0.36…+0.40 | 1.02 | 5.9 | 25 | +0.064 | 19 | −0.054 | −0.241 |
| long | 4b | SMA20 | 1.5 | 122 | −0.008 | −0.23…+0.22 | 0.99 | 14.8 | 78 | +0.103 | 44 | −0.205 | −0.094 |
| long | 4b | EMA20 | 1.5 | 136 | +0.014 | −0.21…+0.24 | 1.02 | 9.9 | 85 | +0.081 | 51 | −0.098 | −0.062 |
| short | 4a | SMA20 | 6 | 40 | −0.170 | −0.55…+0.24 | 0.75 | 9.3 | 28 | −0.097 | 12 | −0.340 | −0.478 |
| short | 4a | EMA20 | 6 | 42 | −0.050 | −0.44…+0.37 | 0.92 | 5.6 | 29 | −0.028 | 13 | −0.098 | −0.325 |
| short | 4a | SMA20 | 1.5 | 105 | −0.147 | −0.39…+0.10 | 0.78 | 21.6 | 77 | −0.150 | 28 | −0.139 | −0.254 |
| short | 4a | EMA20 | 1.5 | 107 | −0.155 | −0.39…+0.09 | 0.77 | 21.4 | 81 | −0.159 | 26 | −0.143 | −0.260 |
| short | 4b | SMA20 | 6 | 41 | −0.221 | −0.58…+0.18 | 0.69 | 11.3 | 29 | −0.172 | 12 | −0.339 | −0.528 |
| short | 4b | EMA20 | 6 | 43 | −0.101 | −0.48…+0.32 | 0.85 | 7.7 | 30 | −0.103 | 13 | −0.097 | −0.377 |
| short | 4b | SMA20 | 1.5 | 109 | −0.183 | −0.42…+0.06 | 0.74 | 23.8 | 81 | −0.199 | 28 | −0.138 | −0.288 |
| short | 4b | EMA20 | 1.5 | 111 | −0.190 | −0.42…+0.06 | 0.73 | 23.7 | 85 | −0.205 | 26 | −0.142 | −0.293 |

Settings common to all reference cells: wick invalidation, both distance rules, trend test (a), 1-minute-source profile, continuation on, 1 tick of slippage.

**Win rates.** Longs win 42–43% of trades and shorts 29–35%.
- Average winner: about +1.4 to +1.8R. It is below the +2R target because the MS-high target is often closer than 2R.
- Average loser: about −1.03 to −1.08R. Slippage and commission push it past −1R.

**Takeaway.**
- Long cells cluster around zero: −0.01 to +0.05R on the full sample. Every one has a small positive IS result that turns negative OOS. That is the signature of noise, not of an edge decaying.
- Short cells are negative in both periods.
- Removing the five best trades turns every cell negative. Whatever positive total exists comes from a handful of outliers.

**Trade frequency.** The reference cells trade 3.8 to 13 times a year.
- The 6-point cells fail decision criterion 1 (OOS n ≥ 30) on sample size alone.
- Even at 1.5 points, the out-of-sample period holds 26–53 trades. A t-test on 50 trades with a standard deviation of about 1.3R can only detect an edge of about ±0.37R (2 × 1.3/√50).

## 3. Pre-registered decision rule

| Criterion | Long cells (8) | Short cells (8) |
|---|---|---|
| 1. OOS n ≥ 30 | 4 pass (the 1.5-point cells) | 0 pass |
| 2. OOS expectancy > 0 with CI excluding 0 | **0 pass** (all OOS expectancies negative) | **0 pass** |
| 3. IS expectancy > 0 | 8 pass | 0 pass |
| 4. OOS ≥ 50% of IS | 0 pass | — |
| 5. Holds without top 5 trades | 0 pass | 0 pass |
| 6. Positive at 2 ticks of slippage | 2 pass (long 4b SMA20 6 pt: +0.033R; long 4a SMA20 6 pt: +0.006R) | 0 pass |
| Bonferroni: OOS \|t\| > 2.96 | 0 | 0 |

**Verdict: no reference cell qualifies.**

## 4. Full grid (768 interpretations per dataset; none selected)

Full-period, net-of-cost results on `nq_fut_hf`:

| Measure | Long (384) | Short (384) |
|---|---|---|
| Median expectancy | −0.057R | −0.132R |
| Best | +0.084R | +0.006R |
| Worst | −0.207R | −0.273R |
| Share with expectancy > 0 | 22.4% | 0.5% |
| Share with 95% CI entirely above 0 | 0 of 768 | |
| Share with 95% CI entirely below 0 | 163 of 768 | |

**Median effect of each interpretation choice** (full period; long / short):

| Choice | Option A | Option B | Option C |
|---|---|---|---|
| MS low | 4a: −0.058 / −0.115 | 4b: −0.053 / −0.149 | |
| Invalidation | wick: −0.042 / −0.141 | close: −0.066 / −0.125 | |
| Distance rule | both: −0.014 / −0.122 | VA only: −0.130 / −0.148 | engulfing only: −0.022 / −0.127 |
| Distance | 6 pt: −0.070 / −0.095 | 1.5 pt: −0.031 / −0.169 | |
| Volume MA | SMA20: −0.032 / −0.134 | EMA20: −0.066 / −0.128 | |
| Trend test | (a): −0.025 / −0.125 | (b): −0.071 / −0.141 | |
| Profile | 1-minute: −0.065 / −0.162 | 15-minute: −0.032 / −0.107 | |
| Continuation | on: −0.057 / −0.132 | off: −0.056 / −0.132 | |

No interpretation choice flips the sign. The rulebook's strictest reading (both distances, trend test a) is the least bad on the long side, but it is still not positive.

**The three OOS "winners"** (OOS 95% CI above 0) are all short, close-invalidation, EMA20, 1.5-point, 15-minute-profile cells.
- Their IS results were **negative**: about −0.23R, with t ≈ −1.8 to −2.1.
- Finding 3 of 768 by chance would be expected; roughly 19 would be expected at a 2.5% one-sided level.
- These are noise, not candidates.

**Significantly negative after Bonferroni:** 64 cells. All are trend-test (b), 1.5-point cells with about 540 trades each. The looser reading trades more often and loses reliably after costs.

## 5. Costs, benchmarks and context

**Costs.**
- Average risk per trade is about 14 pt (1.5-point cells) or about 25 pt (6-point cells).
- Round-trip costs of about 0.7 pt therefore consume 0.03–0.09R per trade.
- Gross expectancy (before costs):
  - long: +0.02 to +0.10R;
  - short: −0.02 to −0.19R.
- With zero slippage, the best long reference cell reaches +0.178R (n = 40, CI roughly ±0.4R). That is still not distinguishable from zero.

**Benchmarks** (same fills and costs; stop at the signal bar's extreme, 2R target):

| Benchmark | Side | D | n | Expectancy | 95% CI |
|---|---|---|---|---|---|
| Any 15-minute bar closing D beyond the prior high/low | long | 6 | 9,465 | −0.009 | −0.035…+0.018 |
| Any 15-minute bar closing D beyond the prior high/low | short | 6 | 9,344 | −0.042 | −0.068…−0.015 |
| Close crossing the previous-session VAH/VAL by D | long | 6 | 1,285 | −0.026 | −0.096…+0.043 |
| Close crossing the previous-session VAH/VAL by D | short | 6 | 1,190 | −0.011 | −0.082…+0.064 |
| Any 15-minute bar closing D beyond the prior high/low | long | 1.5 | 16,976 | −0.053 | −0.073…−0.033 |
| Close crossing the previous-session VAH/VAL by D | long | 1.5 | 2,502 | −0.064 | −0.116…−0.011 |

- The strategy's filters do not move the long side meaningfully above a naive breakout. The 6-point bar-breakout benchmark sits at −0.009R.
- On shorts, the strategy is *worse* than the naive benchmark.

**Buy and hold.** Front-contract price return chained within the same single-contract windows, no costs:
- full period: +407% (CAGR 16.6%, max drawdown −31.7%);
- OOS: +79.7% (CAGR 20.3%).

The strategy's reference cells earned between −22R and +2R over the same decade.

## 6. Breakdowns (descriptive only; post-hoc subsets are hypotheses, not findings)

Example cell: long 4b, EMA20, 1.5 pt, n = 136. Full tables are in `results/nq_fut_hf/breakdowns_reference.csv`.

| Split | Result | Read |
|---|---|---|
| Year | Only 2016 is strongly positive (+0.68R, n = 10); 2025 is −0.69R (n = 6); every year's CI spans 0 | No stable year effect |
| Initial vs continuation | Initial: +0.108R (n = 121, CI −0.13…+0.35). Continuation: −0.744R (n = 15, CI −1.05…−0.39) | Continuation entries (R-CT) were clearly harmful here, on a small n |
| Session | New York: +0.51R (n = 22, CI −0.01…+1.00). Asia: −0.09R (n = 83). London: −0.07R (n = 31) | NY looks better, but it is one of many post-hoc slices. It would need a fresh pre-registered test |
| Volatility regime (ATR percentile) | Extreme: +0.47R (n = 15); high: −0.13R; low: −0.03R; medium: +0.07R | Small samples; no monotonic pattern |
| Market regime (prior close vs 20-session SMA) | Downtrend: +0.17R (n = 49); uptrend: −0.07R (n = 87) | Contrary to the strategy's trend logic; noise-sized |

For the short side (4b, EMA20, 1.5 pt), every split is negative except London (+0.07R, n = 31) and the high-volatility regime (+0.05R, n = 34).

**Monte Carlo** (10,000 runs each, reference cells with n ≥ 30; `monte_carlo.csv`). This was run only to size path risk, since the trade sequences show no edge.
- Under a stationary block bootstrap (block length 5), the probability that the total return is ≤ 0 is:
  - long cells: 0.37–0.56;
  - short cells: 0.64–0.96.
- The 95th-percentile maximum drawdown is 11–27R for long cells and 15–43R for short cells.

## 7. Holdout: NQZ26, 2026 (`nq_fut_firstrate`)

- The reference cells produced 1–6 trades each, which is anecdote (n < 30).
  - Long 4b cells: +0.18 to +0.42R.
  - Long 4a cells: −0.08 to −0.27R.
  - Every short cell: −1.0R (1–2 trades).
- No configuration's CI excludes zero.
- Across the whole grid, the median configuration had 7.5 trades.
- This sample cannot confirm or refute anything. It is reported only because it lies outside the primary sample in time.

## 8. What would change this conclusion

| Evidence that would overturn "no edge" | Why it might matter |
|---|---|
| Tick-level (trade) volume profiles producing materially different VAH/VAL than the bar-based ones | Testing it needs paid Databento L1 data. The cost script is in `scripts/databento_cost_check.py`; nothing was bought. With 1-minute bar ranges of a few points, I'd expect small differences (judgment) |
| A clarified, *different* rule from the presenter. Examples: the units of the 6 (S-8); the precise trend test (S-4); whether continuations need a full distance | Each tested reading already spans the plausible options, and none is positive |
| A pre-registered test of the New York-session long subset on new data (2025-08 onward) | The only subset with a CI nearly excluding zero. It is post-hoc (one of about 20 slices), so it is a hypothesis at best |

## 9. Reproduce

```bash
cd quant-stack
python -m pytest -q tests/unit/test_gianluca_engine.py
python -m strategies.gianluca_15m.run_backtest --dataset nq_fut_hf          # about 6 min on 4 cores
python -m strategies.gianluca_15m.run_backtest --dataset nq_fut_firstrate
```

The raw data must be placed under `quant-stack/data/raw/` first (`hf_nq/*.parquet` and `firstrate/NQ_Z26_1min_sample.csv`). `DATA_QUALITY.md` lists the sources.

`trades_all.csv.gz` (16 MB, every trade of every configuration) is regenerated by the run and is not committed.
