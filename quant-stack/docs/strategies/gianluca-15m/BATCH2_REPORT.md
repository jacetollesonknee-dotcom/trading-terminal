# Batch 2 results: five new tests

**Internal research only. Not advice.**
**Pre-registration:** `PREREGISTRATION_BATCH2.md`, committed (eb7a162) before the run.
**Raw outputs:** `results/batch2_nq_fut_hf/summary.csv` and `time_based_summary.csv`.
**Units:**
- R = profit divided by initial risk, after costs;
- bps = basis points (1 bp = 0.01%) per trade or per day.

## Conclusion

**None of the 86 cells passes the full pre-registered rule.**
- One new result is the strongest so far: **his consolidation-zone structure, long side.** It beats random entry by about +0.10R per trade, and random entries did that well less than 0.5% of the time over the full period.
- It still fails the out-of-sample significance checks, so it is a **watch / forward-test** candidate, not a confirmed edge.
- Earlier entry, intraday momentum and the overnight effect show **no edge** on NQ, 2015–2025.
- Shorts fail in every family.

| Test | Verdict | Best cell, with evidence |
|---|---|---|
| 1. Earlier entry (one 60-tick candle) | **Killed** | Worse than the two-candle trigger: about +0.02R longs, −0.035R shorts. The late-entry idea is not supported |
| 2. ATR-scaled threshold | **Watch** (no better than fixed) | Long, session value-area filter, 0.75× ATR, 3R target: +0.107R full period, alpha +0.080 (random-entry p = 0.02). OOS +0.082R, CI −0.072 to +0.236 |
| 3. Consolidation-zone structure (his rule) | **Watch, strongest yet** | Long, window of 6 bars, actual layer, 3R target: below |
| 4. Intraday momentum into the close | **Killed** | Every cell is negative after costs. Direction of r1: −1.4 bps per trade, t = −2.1 |
| 5. Overnight vs daytime | **Killed** (no tradable split) | Overnight long +3.3 bps a day (t = 1.92), but OOS only +1.8 bps (t = 0.5). Daytime +3.1 bps. Buy-and-hold beats both |
| 6. Dealer-gamma regimes | **Blocked** | No historical options open-interest data at $0. Needs the user's OptionsDX download |

## The strongest cell: consolidation-zone structure, long

**Rules:** long when the close is above the most recent zone of three valid red candles inside 6 bars. Trigger is two 15m candles with a body ≥ 60 ticks; stop at the first candle's low; 3R target; no breakout validation.

| Measure | Value |
|---|---|
| Trades, full period / OOS | 1,084 / 592 |
| R per trade: full / IS / OOS | **+0.132 / +0.164 / +0.106** |
| OOS 95% CI, t-stat | −0.003 to +0.215, t = 1.90 (the bar is 3.16) |
| Random entry, same time, stop and exit (C1) | +0.034R, so **alpha ≈ +0.098R**. p < 0.01 full period; p = 0.12 OOS |
| Win rate | 44.8% |
| Top 10 trades' share of profit | 21%, so it is not driven by a few outliers |
| Maximum drawdown | 17.8R |
| By year | Positive in every year 2019–2025 (2022: +0.039R, n = 216). 2015–2018 have few trades |
| Trades per year since 2020 | 178 |
| Checks passed | 5 of 7. It fails on the OOS CI touching zero and on Bonferroni |

**Estimated alpha:** 0.098R × 178 trades ≈ **17R a year**. At 0.5% risk per trade that is about 9% a year above market exposure, before taxes, if it holds going forward.

**Consistency across the family:** 7 of 16 long consolidation cells beat random entry with p ≤ 0.05 over the full period. The 3R exit beats 1.5R in all 8 matched pairs. Breakout validation and requiring the peripheral layer to agree generally **reduce** results.

**Shorts using his structure:** −0.06 to +0.04R per trade. None beats random shorting reliably.

## Takeaways

1. The long-side edge holds up across different structure definitions:
   - simple structure: alpha ≈ +0.05;
   - session value area: ≈ +0.09;
   - consolidation zones: ≈ +0.10R per trade.
   So it looks like a real but small effect, not a single lucky parameter. It is long-only, which is consistent with buyers chasing momentum in a rising index, but drift is already netted out by the random-entry control.
2. Nothing passes the multiple-testing bar out of sample. More backtesting on the same 10 years can't confirm it. **The forward test is the remaining step.**
3. The candidates to freeze and forward-test:
   - **A.** Consolidation-zone structure, long, window 6, actual layer, 3R target.
   - **B.** Session value-area shift, long, 1.5R target.
