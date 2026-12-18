# Volume-Confirmed Bearish Trend Strategy — Research Report

*Internal research. Not client advice and not a client communication.*
Data pulled 2026-12-18 19:36 UTC from the Yahoo Finance v8 chart endpoint, through the repo's own `YahooClient` transport. Coverage is daily bars from 2005-01-03 to 2026-12-18 (META from 2012-05-18).
Every number below comes from a file in `outputs/`. Full tables are in `outputs/REPORT_TABLES.md`.

---

## 1. Answer first

**There is no genuine, repeatable short-selling edge in this rule family on this universe. Confidence is high.**

- **Experiments run:** 183 distinct configurations (773 config × period rows in `outputs/experiment_log.csv`).
- **Training period (2015–2020):** none has positive expectancy with n ≥ 30.
- **Untouched forward test (2023-01 → 2026-12):** none of the 149 configs with enough trades to rank has positive expectancy.
- **Walk-forward:** re-selecting the best config every year on past data only and trading it the next year lost money out of sample. Result: −0.20 R per trade, 95% CI [−0.27, −0.13], n = 1,089 trades.

**One defensive (long-exit) rule held up, but only as a drawdown reducer, not as alpha. Confidence is moderate.** The rule:
- go to cash when the 21 EMA crosses below the 50 SMA;
- buy back on the first close above the 50 SMA.

Its walk-forward out-of-sample results, 2012–2026:
- **vs buy & hold:** same Sharpe (1.10 vs 1.09; the difference is not significant). Max drawdown −28% vs −44%. CAGR 20.6% vs 27.6%.
- **vs holding about 70% stock and 30% T-bills** (a static mix matched to the overlay's volatility): only marginally better (Sharpe 1.10 vs 1.07, max drawdown −28% vs −32%).

**What a practitioner would conclude:**
- Don't short these mega-caps on 21/50 moving-average breakdowns, with or without volume confirmation.
- The same signal is a reasonable "de-risk" switch for long exposure, priced as giving up about 7 points of CAGR for about 16 points less drawdown.
- That trade-off is roughly what simply holding less stock gives you.

---

## 2. Definitions used throughout

| Term | Meaning |
|---|---|
| **SMA / EMA** | Simple / exponential moving average of the close. EMA(21) uses α = 2/(21+1) ≈ 0.091, the same recursion as thinkScript `ExpAverage`. |
| **ATR(14)** | Average True Range: Wilder-smoothed average of the daily true range, i.e. typical daily movement in dollars. |
| **R** | Risk unit = 2 × ATR(14) at the signal bar, frozen. Example: SPY with ATR $6 gives R = $12/share. A trade making $6/share is +0.5 R. |
| **Expectancy** | Average net P&L per trade, in R. **Higher is better; zero means no edge.** |
| **Profit factor (PF)** | Gross wins ÷ gross losses. Below 1.0 means a losing system. |
| **MFE / MAE** | Maximum favorable / adverse excursion: the best and worst open profit during the trade, in R. |
| **RVOL** | Today's volume ÷ the average of the prior 20 sessions (today excluded so it can't inflate its own baseline). |
| **CLV** | Close location value = (close − low)/(high − low). 0 means the bar closed on its low. |
| **ADX(14)** | Wilder's trend-strength index. Above 20–25 is conventionally "trending". |
| **Cluster-bootstrap CI** | Confidence interval from resampling whole calendar months of trades. Signals across 8 correlated mega-caps fire in the same selloffs, so treating trades as independent would overstate certainty. |
| **Sharpe (excess)** | Annualized mean daily return minus the T-bill rate, ÷ volatility. Sortino uses only downside volatility. |

---

## 3. Design (fixed before any result was seen)

**Universe:** SPY, QQQ, AAPL, MSFT, NVDA, AMZN, META, GOOGL.

**Prices**
- Yahoo OHLC is split-adjusted but not dividend-adjusted.
- Dividends are modeled as explicit cash flows: shorts pay every dividend whose ex-date falls inside the holding period, and longs receive them.
- Volume is Yahoo's split-adjusted volume.

**Timing**
- All signals are computed on the close of day t.
- Every entry and every signal exit fills at the open of day t+1.
- Stops and targets fill intrabar at the level, or at the open if the price gaps through.
- When a bar touches both the stop and the target, the stop is assumed to have hit first (conservative).
- ATR is frozen at entry for all stops, targets and trails.

**Costs**
- Slippage including half-spread: 2 bp per side for the ETFs, 5 bp per side for stocks. $0 commission.
- Borrow fee of 0.30%/yr. This is an *assumption*: historical borrow data wasn't available, and these are general-collateral names.
- Stress tests at 2× and 3× slippage and at 1% and 3% borrow.

**Chronological splits (by signal date)**

| Split | Dates | Role |
|---|---|---|
| Presample | 2007–2014 | Second untouched holdout, includes 2008 |
| Train | 2015–2020 | Selection |
| Validation | 2021–2022 | Confirmation |
| Test | 2023-01 → 2026-12-18 | Untouched forward holdout |

**Pre-registered selection rule:** highest lower bound of the 90% cluster-bootstrap CI of train expectancy, with n ≥ 30. This penalizes small samples. Cumulative return is not used.

**Regimes**
- Trend, from SPY's 126-day return: strong bull above +10%, bear below −5%, sideways otherwise.
- Volatility, from VIX: high ≥ 25, low < 15.
- Named windows: GFC 2007-10 → 2009-03; COVID crash 2020-02-19 → 03-23; 2022 bear 2022-01-03 → 10-12; 2025 tariff drawdown 2025-02-19 → 04-08.

**Mechanical rule definitions**

| Rule | Definition |
|---|---|
| A — cross | 21 EMA crosses below 50 SMA (baseline pair, unchanged; see §4) |
| B — breakdown (in bear) | 21 EMA < 50 SMA and close < lowest low of the prior 5 sessions |
| B — unconditional | Close < prior 5-day low, no trend condition (recorded variant) |
| C — pullback, strict | Bear state for 10+ sessions and 50 SMA falling; high ≥ 21 EMA − 0.25 ATR (tested the EMA); close < 21 EMA; close < open; CLV ≤ 0.30; RVOL ≥ 1.2 |
| C — pullback, relaxed | As strict, but CLV ≤ 0.50 and RVOL ≥ 1.0 |
| Exit A | 21 EMA crosses back above 50 SMA |
| Exit B | Close > 50 SMA |
| Exit C | 2 ATR stop / 4 ATR target |
| Exit D | 2 ATR initial stop, 2.5 ATR trail from the lowest low |
| Exit E | 50% covered at 2 ATR, remainder on the D trail |
| F1 | 50 SMA below its level 5 sessions ago |
| F2 | Close < 200 SMA |
| F3 | RVOL ≥ x |
| F4 | Close < open and CLV ≤ 0.30 |
| F5 | n-day return minus SPY's n-day return < 0 (no-op on SPY itself) |
| F6 | ADX > x |
| F7 | (21 EMA − close)/ATR ≤ x |

---

## 4. Phase 1 — moving-average pairs

The table covers the **test period, 2023–26**. The other periods are in `REPORT_TABLES.md`.

| Pair | Events | Crosses per ticker-yr | Reversed within 10 days | Median entry vs 60-day high | Fwd-20 short return | Excess vs random-day short | Trade expectancy (R), 90% CI |
|---|---|---|---|---|---|---|---|
| SMA21/SMA50 | 83 | 2.6 | 14.5% | −10.8% | −2.6% | −0.0 pp | −0.98 [−1.27, −0.65] |
| EMA21/SMA50 | 88 | 2.8 | 21.6% | −10.1% | −3.0% | −0.5 pp | −0.93 [−1.25, −0.59] |
| EMA21/EMA50 | 72 | 2.3 | 19.4% | −12.0% | −1.1% | +1.5 pp | −1.04 [−1.38, −0.62] |

**What it means**
- The crosses fire after the stock is already about 10% off its 60-day high, so the move is largely done by the time you enter.
- In the 20 days after a cross, a short does no better than a short opened on a random day. On this universe a random-day short loses about 2.4–2.6% per 20 days in train and test, because of the upward drift.
- Exiting on the cross back turns that into −0.8 to −1.0 R per trade.
- The pairs differ by less than their CIs.

**Decision:** keep the original EMA21/SMA50 baseline. Phase 1 gives no train-period evidence for switching.

**Takeaway:** a slow MA cross is a *lagging description* of a decline, not a forecast of further decline.

---

## 5. Phase 2 — individual filters

Each filter was measured alone on the baseline cross with exit A. "Information" is expectancy when the filter passes minus expectancy when it fails, in R.

| Filter | Train | Valid (2021–22) | Test | Presample | Periods where it helped |
|---|---|---|---|---|---|
| F2 close < 200 SMA | −0.02 | **+1.57** | −0.61 | +0.76 | 2 of 4 |
| F1 50 SMA declining | −0.65 | +0.83 | +0.56 | −0.18 | 2 of 4 |
| F3 RVOL ≥ 1.2 | +0.15 | −0.86 | −0.06 | +0.13 | 2 of 4 |
| F3 RVOL ≥ 1.5 | −0.04 | −0.91 | +0.31 | +0.60 | 2 of 4 |
| F4 bearish candle, bottom 30% | +0.11 | −0.12 | +0.09 | −0.66 | 2 of 4 |
| F6 ADX > 25 | −0.31 | −1.63 | +0.05 | −0.18 | 1 of 4 |
| F7 extension ≤ 1.5 ATR | +0.21 | −0.41 | −0.10 | +0.37 | 2 of 4 |
| F5 RS20 < 0 | −0.30 | −0.69 | +0.03 | −0.00 | 1 of 4 |

**Is the filtered subset itself profitable?** Only for F2 in the validation period (+0.48 R, n = 27) and the presample (+0.00 R). Both are real multi-month bear markets. In train it is −0.83 R and in test −1.40 R.

**What it means**
- No filter carries information with a consistent sign. Every filter that helps in one period hurts in another.
- **Volume confirmation (F3) specifically does not help:** at RVOL ≥ 1.2 it was neutral in train and harmful in 2021–22.
- The one apparent effect, "only short below the 200 SMA", is a bear-market detector *in hindsight*.

**Supplemental 2b: market-regime filters.** I added these because the Objective names "market regime" but the Phase 2 list didn't: SPY < 200 SMA, SPY's own 21/50 bear state, SPY < 200 SMA with the 200 SMA falling, and VIX ≥ 20. On the baseline, SPY < 200 SMA made 2022 positive (+0.45 R) but test −1.26 R. None produced positive expectancy with a CI excluding zero in any period.

**Takeaway:** these filters remove trades, mostly at random. They don't select better ones.

---

## 6. Phases 3–4 — entries × exits

**Train, 2015–20** (net R per trade; n ≈ 20 for C, otherwise 86–580)

| Entry \ Exit | A (cross back) | B (close > 50 SMA) | C (2/4 ATR) | D (trail) | E (partial + trail) |
|---|---|---|---|---|---|
| A cross | −0.81 | −0.54 | −0.49 | −0.37 | −0.30 |
| B breakdown in bear | −0.92 | −0.58 | −0.49 | −0.34 | −0.26 |
| B breakdown, unconditional | −2.97 | −0.26 | −0.44 | −0.37 | −0.31 |
| C pullback, strict | −0.61 | −0.42 | −0.76 | −0.35 | −0.31 |
| C pullback, relaxed | −0.80 | −0.46 | −0.58 | −0.37 | −0.29 |

**Test, 2023–26:** all 25 cells are negative, ranging from −0.20 to −2.20 R. All 25 have a 90% CI entirely below zero.

**What it means**
- **Exits matter more than entries, but only for how much you lose.** Exits with stops (C/D/E) cap the loss near −0.3 to −0.5 R. Exit A holds through rallies and loses −0.8 to −1.2 R.
- **E has the highest win rate** (29–40%) because the 2 ATR partial gets hit often. But its average win (0.84 R) is slightly smaller than its average loss (0.86 R), and the win rate is under 50%.
- **The pullback-rejection entry (C) was the least bad in the presample:** strict version with exit E gave +0.10 R (n = 34; CI −0.20 to +0.38). It was negative in all three later periods, and it is rare: about 1 signal per ticker-year.

**Takeaway:** no entry timing turns a negative-drift short into a positive one on these names.

---

## 7. Phase 4b — filter combinations (after the individual tests)

- **Setup:** the 3 best train configs plus the baseline, crossed with all 32 subsets of {F1, F2, F3 RVOL ≥ 1.2, F4, F7 ≤ 1.5 ATR}. That is 128 configs.
- **Train result:** 0 of 77 configs with train n ≥ 30 had positive expectancy.
- **Pre-registered winner:** breakdown (unconditional) + exit B + RVOL ≥ 1.2 + extension ≤ 1.5 ATR, train ci90_lo −0.28. Out of sample: −0.20 R in validation and −0.22 R in test (90% CI −0.32 to −0.11). It fails.
- **Your full spec:** breakdown in bear + F1 + F2 + F3 + F4 with exit E. Results: train −0.13, validation −0.17, **test −0.33 R (90% CI −0.53 to −0.12, n = 39)**, presample −0.08.

**Takeaway:** stacking confirmations makes losses smaller, because there are fewer and better-located trades. It never makes them positive.

---

## 8. Phase 5 — portfolio simulation, 2015-01 → 2026-12

**Portfolio rules**
- $100k starting capital.
- Short-only books risk 0.5% of equity per trade, with R = 2 ATR.
- Position cap 20% of equity; gross short cap 100%.
- Positions overlap across tickers, one per ticker.
- Same-day entries are ranked by weakest 20-day relative strength.
- Sleeve books give each ticker 1/8 of capital, with dividends reinvested.
- Idle equity earns the 13-week T-bill.

| Strategy | CAGR | Vol | Sharpe (excess) | Max DD | Avg gross exposure |
|---|---|---|---|---|---|
| Buy & Hold, EW (not rebalanced) | 37.6% | 35.9% | 1.01 | −54.1% | 100% |
| Buy & Hold, SPY | 13.0% | 17.7% | 0.66 | −33.7% | 100% |
| Short-only, baseline cross / exit A | −5.9% | 10.9% | −0.70 | −54.6% | 27% |
| Short-only, pre-registered selection | −1.4% | 5.5% | −0.62 | −19.3% | 11% |
| Short-only, your spec | +1.0%* | 2.9% | −0.39 | −6.5% | 2.5% |
| Long/cash, cross out / close > 50 SMA in | 33.5% | 28.4% | **1.08** | **−45.4%** | 81% |
| Long/short overlay, same rule | 24.2% | 28.7% | 0.83 | −56.3% | 98% |

\*The positive CAGR is T-bill interest on idle equity (13-week T-bill averaged 2.1%/yr over 2015–2026), not trading. The excess-return Sharpe is negative.

**What it means**
- Every short-only book has a negative excess Sharpe.
- **Flipping long to short (overlay) is strictly worse than going to cash:** Sharpe 0.83 vs 1.08. The short leg loses money.
- The non-rebalanced buy & hold EW drawdown at the end of 2026 is mostly NVDA concentration. NVDA grows to most of that portfolio, and the unverified November 2026 move is part of it (see §12).
- The equity and drawdown charts are `outputs/equity_dd_*.png`.

**Presample, 2007–14** (7 tickers; META not yet listed)

| Strategy | Sharpe (excess) | Max DD | CAGR |
|---|---|---|---|
| Buy & hold EW | 0.73 | −61.0% | 18.4% |
| Long/cash | 0.95 | −32.9% | 18.8% |

---

## 9. Phase 6 — where the short signal works and where it doesn't

Baseline cross with exit A:

| Group | n | Expectancy (R) | 90% CI |
|---|---|---|---|
| Named window: GFC 2007–09 | 25 | **+1.55** | [+0.09, +2.62] |
| Named window: bear 2022 | 24 | **+0.89** | [+0.52, +1.35] |
| Named window: COVID crash 2020 | 8 | −0.89 | (too fast: crossed after the low) |
| Trend regime: bear | 60 | +0.01 | [−0.67, +0.58] |
| Trend regime: sideways | 250 | −0.72 | [−0.96, −0.48] |
| Trend regime: strong bull | 117 | −0.90 | [−1.10, −0.68] |
| Volatility: high / normal / low | 91 / 260 / 76 | −0.72 / −0.61 / −0.79 | all CIs below 0 |

**By ticker:** all 8 are negative. GOOGL (−0.36) and NVDA (−0.40) are the least bad. QQQ (−0.93) and AMZN (−0.93) are the worst.

**What it means**
- The strategy is a pure **slow bear-market bet.** It pays only in multi-month declines (2008, 2022), which happen about 2 years in 20.
- It bleeds the rest of the time, including in sideways markets.
- Classifying the regime with mechanical filters in real time did not work (Phase 2b).

**Takeaway:** if you want 2008/2022 protection, buy it explicitly (puts or put spreads, or the long/cash switch). Don't run a short book that costs about 0.7 R per trade in the other 90% of years.

---

## 10. Phase 7 — validation

- **Walk-forward, short side:** anchored and yearly, 2012–2026. Each year, the best of the 25 entry × exit cells (by train CI lower bound) is picked using only trades that closed before that year, then traded that year.
  - Pooled out-of-sample: **n = 1,089, expectancy −0.20 R, 95% CI [−0.27, −0.13], profit factor 0.43.**
  - Only 2022 was positive (+0.30 R).
- **Walk-forward, defensive:** same procedure on the long/cash version of all 25 cells, selected by trailing Sharpe. It picked "cross / exit B" in 14 of 15 years.
  - Out-of-sample Sharpe 1.10 vs 1.09 for buy & hold (daily-rebalanced EW).
  - The difference is **+0.01**, 90% block-bootstrap CI **[−0.16, +0.18]**, P(≤ 0) = 0.45. **Not significant.**
  - Drawdown: −28% vs −44%. Worst calendar year: −22% vs −39% (2022).
  - Against a vol-matched static mix (about 70% buy & hold plus T-bills; weight 0.66–0.71, set each year from trailing data only): Sharpe 1.10 vs 1.07, max drawdown −28% vs −32%. **Small improvement.**
- **Multiple testing**
  - 183 configurations; 120 train cells with n ≥ 30.
  - Zero have positive train expectancy, so the Holm-adjusted p for "expectancy > 0" is 1.0 everywhere.
  - Deflated Sharpe ratio of the best train config is about 0 (its per-trade Sharpe is −0.02, against about 0.57 expected from luck alone over 120 trials).
  - Selection bias can't manufacture an edge here because there was no positive result to select.
- **Cost stress:** expectancy moves by only 0.03–0.11 R between zero cost and 3× slippage or 3% borrow. **Costs are not why it fails.** It is negative gross of all costs.
- **Data anomaly:** the NVDA November 2026 bars are unverified (§12). Excluding signals in that window moves the spec's test expectancy from −0.33 to −0.30 R. No conclusion changes.

---

## 11. Strongest case against these conclusions

1. **Universe selection bias (the biggest caveat).** The 8 names are today's mega-cap winners, chosen in hindsight. Shorting stocks you already know went up 10–100× is structurally biased toward failure.
   - A point-in-time universe including failed large-caps (2000s telecom, 2008 financials) could show a different result.
   - No historical constituent data was available, so this bias is **not removed**.
   - SPY and QQQ have no single-stock selection bias, and their baseline expectancies are still −0.83 and −0.93 R.
2. **Regime dependence.** The edge exists in prolonged bears (GFC +1.55 R, 2022 +0.89 R). A trader with an independent macro reason to expect a 2022-style year could rationally run it then. That is a macro call, not a system edge.
3. **Daily bars and conservative fills.** Assuming the stop hit first understates stop/target exits slightly. But the zero-cost run is still negative, and the signal-exit configs (A, B) don't involve stop ordering.
4. **What would change my mind:**
   - out-of-sample expectancy above 0 with a 90% CI lower bound above 0 on a point-in-time large-cap universe of at least 300 names; or
   - this ruleset staying positive through a full non-bear year.

---

## 12. Data notes and limitations

- **Source:** Yahoo Finance (unofficial endpoint), not primary exchange data.
  - Bigdata.com, the default source, returned "out of credits".
  - Alpha Vantage's full-history daily endpoints require a premium plan.
  - Stooq connections failed.
- **Unverified prints:** NVDA 2026-11-20 close 125.3 → 2026-11-23 close 164.8 (+31%), then back down the next days. I could not verify this against a second source.
- **Quality checks:** no nulls, no OHLC inconsistencies, no duplicate dates. Splits are consistent: the NVDA 10:1 split on 2024-06-10 shows no discontinuity.
- **Borrow:** a flat assumption of 0.30%/yr. No short rebate is earned on short proceeds, which is conservative for retail.
- **No survivorship-free constituent data** (see §11.1).
- **Partial exits in sleeve books:** in the long/cash and long/short sleeves, exit E's partial cover is collapsed to the final exit. This doesn't affect the recommended rule, which uses exit B.

---

## 13. Recommendation

1. **Short side: do not deploy.** No configuration showed a statistically supported edge in any of the three out-of-sample tests (forward test, presample, walk-forward). This includes the volume-confirmed spec.
2. **Defensive use, optional:** "21 EMA crosses below 50 SMA → cash; first close above 50 SMA → back in", on long single-stock and index exposure.
   - Expect about a third less drawdown and about 7 points/yr less CAGR on these names.
   - The Sharpe is not significantly better than buy & hold.
   - It is roughly equivalent to holding about 70% exposure, slightly better in tail years.
   - Use it because you value drawdown control (sizing, behavioral, or margin reasons), not as alpha.
   - ThinkScript: `thinkscript/DefensiveTrendExit_LongCash_STRATEGY.ts`.
3. `thinkscript/BearishTrend_ShortSetup_STUDY.ts` plots your spec setup for visual inspection only. It is labeled as failing out of sample.

**Judgment:** the cheaper and cleaner way to monetize "it's a bear market" is explicit, sized downside exposure when you have a macro reason, not a mechanical MA short book.

---

## 14. Reproduce

Run from `quant-stack/`:

```bash
python research/bearish_trend/fetch_data.py
```

Then run from `quant-stack/research/bearish_trend/`, in this order:

```bash
python phase1.py && python phase2.py && python phase34.py && python phase4b.py && python phase2b_market_regime.py && python phase5.py && python phase67.py && python phase7_volmatch.py && python make_tables.py
```

**Files**

| File | Contents |
|---|---|
| `lib.py` | Indicators, signals, trade engine, statistics |
| `portfolio.py` | Portfolio books |
| `outputs/experiment_log.csv` | Every experiment, including failures |
| `outputs/trades_*.csv` | Trade-level CSVs |
| `outputs/portfolio_*.csv` | Equity, drawdown and exposure |
| `outputs/ranked_strategies.csv` | Ranked configurations |
