# Early Bearish Signal Detection — Research Report (Phase 2)

*Internal research. Not client advice and not a client communication.*

**Data.** Pulled 2026-12-18 (UTC):
- Prices for the 8 study tickers and for the ETFs: Yahoo Finance v8 chart endpoint.
- Volatility indices: VIX and VIX3M from Yahoo, plus CBOE series VXN, VXAPL, VXAZN and VXGOG.
- Credit: BAA10Y (FRED).
- Breadth: 503 current S&P 500 members (Wikipedia list) priced via Yahoo.

**Process.**
- The hypotheses, thresholds and pass criteria were pre-registered and committed *before* any result: commit `2c5bd86`.
- A confirmatory addendum was committed before it was run: commit `2c898e4`. See `PREREGISTRATION.md`.
- This phase has its own log, `outputs/experiment_log_phase2.csv` (1,468 rows).
- The prior study in `research/bearish_trend/` is untouched.

---

## 1. Answer first

**No earlier, more predictive bearish signal exists in this set. Confidence is high.**

**The early signals are earlier.** Several of them flag an upcoming 21 EMA/50 SMA bear cross:
- **How early:** a median 5–14 sessions ahead.
- **How reliably:** 2–3× the base rate. For example, a close below the 20-day low is followed by a cross within 20 sessions 87% of the time, against 30% on a random pre-cross day.

**They are not more predictive of returns.**
- **Stage 1 (train):** none of 356 pre-registered train tests passed the false-discovery threshold. Only 2 had p < 0.05, where ~18 are expected by chance alone.
- **Walk-forward:** forward returns after the signals were indistinguishable from random days.
- **The 21/50 cross is no different:** its own forward returns are indistinguishable from random days too.
- **Confirmatory replication:** the one family that looked consistent (20-day relative weakness) failed on 495 independent S&P 500 stocks. It produced slightly *positive* excess returns there.

**What a practitioner would conclude:**
- These signals tell you a trend is *rolling over*. They don't tell you the stock will *fall further from here*.
- You can use them to anticipate the 21/50 cross about two weeks early. That only matters for the defensive use from Phase 1, which was itself only a drawdown tool.
- Don't short them, and don't buy puts on them.
- Following your own rule, I built no trading strategy, because nothing qualified.

---

## 2. Terms

| Term | Meaning |
|---|---|
| **Forward return, fwd_h** | Price change from the **next session's open** to the close *h* sessions later (h = 1, 5, 10, 20). Negative = bearish. |
| **ATR units** | fwd_h ÷ (ATR14 / price). It expresses the move in "typical daily ranges", so NVDA (high volatility) doesn't swamp SPY (low volatility). For SPY, 1 ATR ≈ 1.1–1.3% of price. |
| **Excess** | Signal-day return minus the same ticker's average return over **all** days in that period (the random-day baseline). Shorting needs the raw return to be negative. Defensive use only needs the excess to be negative. |
| **Onset** | The first day a condition becomes true. This avoids counting the same deterioration 10 days in a row. |
| **PRE_CROSS** | Signals that fire while the 21 EMA is still above the 50 SMA: the "earlier than the cross" universe, and the primary one here. |
| **Month-clustered bootstrap** | Confidence intervals that resample whole calendar months. Market-level signals (VIX, breadth) fire on the same day for all 8 tickers, so treating those as 8 independent events would fake precision. |
| **BH q** | Benjamini–Hochberg false-discovery-rate adjusted p-value. It corrects for running 356 tests at once. |
| **Lift** | P(21/50 cross within 20 sessions \| signal) ÷ P(cross within 20 sessions \| random pre-cross day). This is the "earliness" metric. |
| **IV − RV** | Implied volatility (what options charge) minus the realized volatility that followed. Positive means option buyers overpaid. |

---

## 3. Design (pre-registered)

- **Periods:** presample 2007–14 · train 2015–20 · validation 2021–22 · test 2023-01 → 2026-12. These are by signal date and match the prior study.
- **Signals (45):** 8 MA-deterioration, 8 downside-volume, 14 relative-weakness, 15 breadth/regime, plus the 21/50 cross as reference. All thresholds are the ones you specified. Where you gave none, I fixed one a priori: 50% breadth, VIX +10% over 5 days, 15 bp credit widening, bottom quintile for relative return.
- **Tests:** each signal × 4 horizons × 2 universes × 4 periods = 1,440 tests. All signals were tested *individually*; none were combined.
- **Incremental value:** a regression of forward return on the signal, controlling for the past 5-day and 20-day returns, with ticker fixed effects and month-clustered SEs.
  - *Why:* these signals mechanically follow declines, and declines in large caps tend to bounce (short-term reversal).
- **Pass criteria, all required:**
  - train BH q < 0.10 with excess < 0 and ≥ 20 signal months;
  - incremental coefficient < 0, p < 0.05;
  - validation p < 0.10;
  - walk-forward pooled 90% CI entirely below 0.
- **Breadth data limitation:**
  - The dated S&P 500 changes table is no longer on Wikipedia, and its API wasn't reachable.
  - So breadth uses the 503 current members, each counted only from its "date added". That removes look-ahead from later additions.
  - It **cannot** include members that were later removed, which are mostly losers. Breadth is therefore **survivorship-biased**: it overstates historical breadth.
  - Coverage rises from 215 valid members in 2005 to 503 in 2026.
  - The 9 SPDR sector ETFs provide a point-in-time-clean breadth cross-check (`M_sectors_above50`).
- **Credit:** ICE BofA HY OAS on FRED now has only 3 years of history (786 obs from 2023-12), so it is unusable. I used Moody's Baa−10y spread (BAA10Y, lagged one day for publication) and the HYG/IEF price ratio instead.

---

## 4. Results by experiment family

The tables below cover the PRE_CROSS universe at the 20-day horizon. The full table is `outputs/signal_comparison_table.csv` / `REPORT_TABLES_phase2.md`.

### 4.1 Early MA deterioration

| Signal | Train excess, 20d (ATR) | Test excess, 20d | Lead to cross (median sessions) | Lift |
|---|---|---|---|---|
| 21 EMA down 2 days | +0.12 | +0.04 | 11 | 2.0 |
| 21 EMA down 3 days | −0.03 | +0.03 | 9 | 2.2 |
| 21 EMA down 5 days | +0.29 | −0.44 | 6 | 2.6 |
| 21 EMA < its prior 5-day mean | +0.13 | −0.06 | 11 | 2.0 |
| Close crosses below 21 EMA | +0.26 | −0.04 | 14 | 1.8 |
| Close < prior 3-day low | −0.01 | −0.03 | 14 | 1.7 |
| Close < prior 5-day low | −0.01 | −0.09 | 11 | 1.9 |

**Notes**
- **A mechanical identity.** For an EMA, the slope is negative exactly when the close is below the EMA, because EMA_t = EMA_{t-1} + α·(C_t − EMA_{t-1}). So "21 EMA slope turns negative while above the 50 SMA" is the *same event* as "close crosses below the 21 EMA" in this universe, with identical results. Likewise, "EMA down k days" means "close below EMA k days in a row".
- **Short-term reversal.** At the 5-day horizon these signals show **positive** excess in train (+0.14 to +0.34 ATR; "EMA down 2 days" p = 0.986 for bullish). The first sign of weakness in a mega-cap is more often followed by a bounce than by follow-through.

**Takeaway:** MA deterioration anticipates the cross well, but it doesn't predict the return.

### 4.2 Downside volume

| Signal | Train | Validation | Test | Presample |
|---|---|---|---|---|
| Down day, RVOL ≥ 1.2 | −0.20 | +0.08 | −0.09 | −0.23 |
| Down day, RVOL ≥ 1.5 | −0.33 | +0.39 | −0.20 | −0.43 |
| Down day, RVOL ≥ 2.0 | −0.43 | **+1.03** | −0.20 | −0.74 |
| Down-vol/up-vol 5d > 1.5 | +0.06 | −0.27 | −0.01 | −0.03 |
| 20-day-low break, no volume filter | −0.13 | −0.15 | +0.19 | +0.07 |
| 20-day-low break + RVOL ≥ 1.5 | +0.09 | +0.72 | +0.08 | −0.28 |
| Failed rally + selling volume | −0.49 | +0.70 | −0.09 | −0.35 |

- High-RVOL down days lean bearish in 3 of 4 periods. **None is significant** (best train p = 0.28; BH q = 1.0).
- All of them flip sign in 2021–22. That includes the 2022 bear market, where heavy-volume down days were followed by sharp bear-market rallies.
- **Volume expansion on breakdowns adds nothing over the breakdown itself.**

**Takeaway:** volume confirms that a move happened. It doesn't forecast the next one.

### 4.3 Relative weakness (vs SPY and QQQ)

- The 10- and 20-day relative-weakness signals were negative in all four periods, for example "rel20 vs SPY": −0.13 / −0.45 / −0.26 / −0.70 ATR.
- None was individually significant (best train p = 0.10).
- With 356 overlapping tests, about 22 configurations would be all-negative by chance; 30 were observed.
- I treated this as a *new* hypothesis and pre-registered a confirmatory test on independent data (Addendum A).

**Replication on 495 other S&P 500 members.** Entry at the next close; 20-day horizon; excess in units of 20-day return standard deviation (SD).

| Lookback N | 2015–20 excess (p) | 2021–26 excess (p) | 2007–14 excess | Raw 20-day forward return | Events |
|---|---|---|---|---|---|
| 5 | +0.03 (0.57) | +0.07 (0.65) | −0.03 | +0.9 to +1.2% | ~124k |
| 10 | +0.02 (0.56) | +0.08 (0.65) | +0.00 | +0.9 to +1.2% | ~89k |
| 20 | +0.09 (0.63) | **+0.21 (0.84)** | +0.01 | +1.0 to +1.2% | ~64k |

**Result: FAIL.** In a cross-section 60× larger, relative laggards did *slightly better* than average over the next 20 days. Survivorship bias helps rebounds here, and that is a caveat. But it can't turn a confirmatory hypothesis into a pass.

**Takeaway:** the 8-name consistency was noise. Short-horizon relative weakness among large caps doesn't persist.

### 4.4 Breadth and regime (market-level)

| Signal | Train | Validation | Test | Presample | Distinct dates (all periods) |
|---|---|---|---|---|---|
| % above 20d < 50% | −0.14 | −0.30 | −0.30 | −0.31 | — |
| % above 50d < 50% | −0.20 | +0.21 | +0.46 | +0.11 | — |
| % above 200d < 50% | −1.56 | −0.92 | **+1.69** | −0.34 | — |
| Breadth divergence (SPY near high, breadth < 50%) | −0.30 | +1.05 | −0.80 | +1.18 | — |
| A/D line < its 20d mean | −0.34 | −0.91 | −0.04 | −0.20 | — |
| SPY < 50 SMA | −0.16 | −0.97 | −0.15 | −0.10 | 181 |
| VIX +10% while SPY down (5d) | −0.05 | −0.34 | +0.26 | −0.01 | 376 |
| VIX/VIX3M > 1 (inversion) | −0.42 | +0.15 | −0.16 | +0.19 | 152 |
| Baa spread +15 bp / 20d | −0.92 | −2.15 | **+1.10** | −0.22 | 83 |
| HYG/IEF < 50 SMA | +0.35 | −0.42 | +0.82 | +0.22 | 194 |
| Sector ETFs above 50d < 50% (PIT-clean) | −0.38 | −0.01 | +0.29 | +0.14 | 185 |
| RSP/SPY < 50 SMA | +0.81 | +0.37 | −0.82 | −0.09 | 172 |

**What it means**
- Market-level signals fire on only 80–380 distinct dates in 20 years. That is roughly 5–25 independent episodes per period, too few for significance.
- Their signs flip between periods.
- **VIX term-structure inversion** looked best in train at the 1-day horizon (−0.20 ATR, p = 0.02 on the ALL universe) but has q = 0.998 after multiple-testing correction. It was mixed across regimes.
- **Credit widening** was strongly bearish in 2021–22 but strongly bullish in 2023–26. Widening tends to happen *near* lows as often as before declines.

**Takeaway:** breadth and credit describe stress that is already visible. Over 5–20 days they don't separate "this keeps falling" from "this is the washout".

### 4.5 Versus the original 21/50 cross

The cross itself (ALL universe, 20-day excess, ATR units):

| Period | Excess | 90% CI |
|---|---|---|
| Train | +0.21 | [−0.43, +0.92] |
| Validation | +0.02 | — |
| Test | −0.06 | [−0.83, +0.70] |
| Presample | +0.01 | — |

The cross has no predictive value either. Earlier signals are "better" only in the trivial sense of being earlier: the chart `outputs/earliness_vs_predictiveness.png` shows lift going up with no movement in excess return.

---

## 5. Validation summary

| Check | Result |
|---|---|
| Train tests passing BH q < 0.10 | **0 of 356** (minimum q = 0.998) |
| Bearish p < 0.05 vs ~18 expected by chance | train 2 · validation 10 · test 6 · presample 18 |
| *Bullish* p > 0.95 (reversal) vs ~18 expected | train **42** · validation 16 · test 15 · presample 18 |
| Walk-forward, anchored yearly 2012–26 (select by criterion 1 using only prior years) | Signals selected in 1 of 15 years (2015: five 1- and 10-day tests). OOS: 505 events, excess −0.01 ATR, 90% CI [−0.14, +0.12]. **FAIL** |
| Incremental regression (controls: past 5d/20d return, ticker FE) | 5 of 356 negative at raw p < 0.05 (≈18 expected by chance), none of which also passes BH q < 0.10. 39 are *positive* at p < 0.05 (reversal). |
| Confirmatory replication (495 stocks) | **FAIL**, wrong sign |

**On correlated signals across tickers:** every inference is month-clustered. For context, "SPY < 50 SMA" produces 1,397 ticker-events but only 181 distinct dates.

**The p-value distribution** (`outputs/stage2_pvalue_histograms.png`):
- In train it is skewed toward the *bullish* side. That is the short-term reversal effect.
- In the other periods it is flat, which is what a world with no signal looks like.

---

## 6. Strategy construction — not built (by your rule and the pre-registration)

You asked to build strategies only from signals with independent predictive value. None qualified, so there is no short-stock, long-put, put-spread or cash strategy to compare. I did *not* substitute stock returns for options returns.

**Context only, not a strategy.** What a buyer of a 1-month at-the-money put held to expiry received over 2007–2026. Setup:
- **Premium:** Black-Scholes using the historical 30-day IV index (VIX→SPY, VXN→QQQ, VXAPL/VXAZN/VXGOG→AAPL/AMZN/GOOGL from 2010-06), the T-bill rate and the trailing dividend yield.
- **Payoff:** the actual close at expiry.
- **Costs:** 1% / 3% half-spread on the premium.

| Underlying | Days | Mean return on premium | Share profitable | Average IV | Realized vol, next 21d | IV − RV |
|---|---|---|---|---|---|---|
| SPY | all days | −40% | 21% | 19.1% | 15.7% | +3.4 vol pts |
| SPY | any early signal (pre-cross) | −41% | 20% | 17.6% | 14.0% | +3.6 |
| QQQ | all / signal | −37% / −35% | 22% / 23% | 22.2% | 19.1% | +3.0 / +2.8 |
| AAPL | all / signal | −38% / −39% | 24% / 23% | 29.8% | 25.7% | +4.1 |
| AMZN | all / signal | −42% / −36% | 23% / 25% | 34.6% | 30.5% | +4.0 / +4.2 |
| GOOGL | all / signal | −37% / −34% | 24% / 24% | 28.5% | 25.9% | +2.6 / +2.8 |

**What it means**
- Implied volatility ran 2.6–4.2 vol points above the realized vol that followed, on signal days as much as on any day. This is the variance risk premium: put buyers pay insurance sellers on average.
- A put strategy needs a directional edge big enough to overcome that premium. These signals have no directional edge at all.
- **Caveats:**
  - 30-day vol indices are variance-swap-style and include skew. They run above true ATM IV, so the premiums here are modestly *overstated*. That flatters nothing, but it isn't exact.
  - MSFT, NVDA and META have no free historical IV index, so they were excluded rather than proxied.
  - Debit put spreads would need historical skew, which isn't available free. They would cut the premium paid but not create an edge.

**Takeaway:** buying puts on these signals is buying insurance at a premium with no information advantage.

---

## 7. Strongest case against this conclusion

1. **The universe is small and selected.** 8 mega-cap winners leave little room for bearish follow-through.
   - The replication on 495 more stocks addresses this.
   - That replication universe is survivorship-biased in a way that favors rebounds, so a failure there is *less* conclusive than a pass would have been.
   - A point-in-time universe that includes delisted names is the remaining gap.
2. **Short horizons.** I tested 1–20 sessions as requested. Breadth and credit deterioration may matter at 3–12 months, which this study did not test.
3. **Interactions.** Each signal was tested alone, by design. A pre-registered *two-signal* interaction (e.g., breadth weak AND stock relatively weak) could still be tested. Its prior odds are low, given every component is null.
4. **Breadth quality.** Survivorship-biased breadth is noisier than true point-in-time breadth. The PIT-clean sector-ETF version was also null.
5. **What would change my mind:** a pre-registered signal with a 20-day excess below −0.3 ATR and a 90% CI excluding zero in both the 2015–20 and 2021–26 windows, on a point-in-time universe.

---

## 8. Recommendation

- **Don't trade these as short or put signals.**
- **Optional, defensive only.** If you run the Phase 1 long/cash overlay, you could use "close < prior 20-day low" or "21 EMA down 5 days" as an early *warning* that the 21/50 exit is likely within about 1–2 weeks (87% / 77% hit rate, 5–6 sessions median lead).
  - This is useful for planning, for example pre-placing orders.
  - Acting on the warning itself has no demonstrated return benefit.
- **For downside protection,** size it explicitly and accept that it costs roughly the variance risk premium (about 3–4 vol points on these names). Treat it as insurance, not as a signal trade.

---

## 9. Files and reproduction

Run from `quant-stack/`:

```bash
python research/early_bearish/fetch_phase2.py
```

```bash
python research/early_bearish/fetch_phase2.py --constituents
```

Then run from `research/early_bearish/`, in this order:

```bash
python breadth.py && python stage1.py && python stage2.py && python replicate_A.py && python options_context.py && python make_report2.py
```

| File | Contents |
|---|---|
| `PREREGISTRATION.md` | Hypotheses, thresholds, pass criteria, Addendum A |
| `lib2.py` | Signal definitions (imports the prior study's `lib.py` read-only) |
| `outputs/experiment_log_phase2.csv` | Every test, including failures |
| `outputs/stage1_signal_tests.csv` | 1,440 signal × universe × period × horizon tests |
| `outputs/stage1_lead_vs_21_50_cross.csv` | Lead time, lift, coverage |
| `outputs/stage2_*` | Walk-forward, sign consistency, p-value histograms, regime slices |
| `outputs/replicationA_*` | Confirmatory replication (event-level, gzipped) |
| `outputs/options_context_atm_put.csv` | Put context |
| `outputs/signal_comparison_table.csv`, `REPORT_TABLES_phase2.md` | Summary tables |

---
## Stage 3 (longer horizons, 3–12 months): see `REPORT_stage3.md`
0 of 120 pre-registered tests pass (min BH q 0.48). The walk-forward defensive rule out-of-sample from 2003
has a Sharpe of 0.565 vs SPY 0.572 (p = 0.58). The states forecast volatility and drawdown depth (fwd 20d
vol ≈ 2x), not returns.
