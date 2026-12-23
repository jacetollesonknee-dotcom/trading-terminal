# Pre-registration: Early Bearish Signal Detection (Phase 2)

Written 2026-12-18, before any forward return of any signal below was computed.
The prior study (`research/bearish_trend/`) is preserved unchanged. This phase has its own log:
`outputs/experiment_log_phase2.csv`.

## Research question
Do early deterioration signals (price, downside volume, relative weakness, breadth/regime) predict
NEGATIVE forward returns over 1/5/10/20 sessions, incrementally, and EARLIER than the 21 EMA / 50 SMA
bear cross?

## Unit, timing, outcome
* Unit: (ticker, signal date t). Universe: SPY QQQ AAPL MSFT NVDA AMZN META GOOGL.
* Signal known at the close of t. Entry reference = OPEN of t+1.
* fwd_h = C[t+h] / O[t+1] - 1, h in {1, 5, 10, 20}. (h=1 is the t+1 open-to-close.)
* Normalised outcome: fwd_h / (ATR14_t / C_t) — "ATR units", so NVDA does not dominate the pool.
* MFE/MAE (short perspective), 20 sessions, ATR units.
* Event = ONSET (condition true at t, false at t-1) unless the signal is itself a discrete break.
* Two event universes: ALL days, and PRE-CROSS (21 EMA >= 50 SMA at t), the latter being the
  research question ("before the cross"). PRE-CROSS is the primary universe.

## Baselines
* Random days: every valid day of the same ticker in the same period (unconditional mean). Excess =
  event outcome minus that ticker-period mean. Also a stratified random-day placebo (same count per
  ticker-year, 1000 draws) reported descriptively.
* Original 21/50 cross: same statistics for the cross events; plus lead time (sessions from signal to
  the next bear cross, within 60) and coverage (share of crosses preceded by the signal within 20).

## Statistics
* Primary test: mean excess, month-clustered bootstrap (4000 draws), one-sided p = P(mean >= 0).
  Signals on the same dates across tickers are correlated; month clustering handles that.
* Incremental value: OLS on ALL ticker-days in the period:
  y_h(norm) = b*signal_onset + c1*ret5(norm) + c2*ret20(norm) + ticker FE, SE clustered by month.
  Controls capture short-term reversal / momentum that these signals mechanically load on.
* Multiple testing: Benjamini–Hochberg FDR over ALL train tests (signals x horizons x universes).

## Periods (same as prior study, by signal date)
presample 2007–2014 · train 2015–2020 · valid 2021–2022 · test 2023-01 → 2026-12 (untouched for these signals).
Caveat: the researcher has seen 2023–26 market behaviour via the prior study's (different) rules.

## Pass criteria (all required, decided now)
1. TRAIN: excess < 0, BH q < 0.10, >= 20 distinct signal months.
2. TRAIN incremental: regression coefficient < 0 with clustered one-sided p < 0.05.
3. VALID: excess < 0 with one-sided p < 0.10.
4. WALK-FORWARD (anchored yearly 2012–2026, selection by criteria 1 on data before each year):
   pooled OOS excess < 0 with 90% CI upper bound < 0.
Test period is then reported once. "Tradeable short" additionally needs the RAW mean forward return
below -(round-trip cost + borrow); "defensive" only needs negative excess.
Strategy construction (short stock, long puts, put spreads, cash) is done ONLY for signals that pass 1–4.
Options would be model-priced (Black–Scholes) from historical implied-volatility indices (VIX/VIX3M for
SPY, VXN for QQQ, VXAPL/VXAZN/VXGOG for AAPL/AMZN/GOOGL from 2010-06); MSFT/NVDA/META have no free
historical IV and would be excluded rather than proxied.

## Signals (thresholds fixed a priori; none tuned)
1 MA deterioration: 21 EMA down 2/3/5 consecutive sessions; 21 EMA crosses below its prior-5-day mean;
  21 EMA slope turns negative while 21 EMA > 50 SMA; close crosses below 21 EMA; close < prior 3-day
  low; close < prior 5-day low.
2 Downside volume: down day with RVOL >= 1.2/1.5/2.0 (RVOL vs prior 20 sessions); down-volume/up-volume
  ratio over 5 and 10 sessions crosses above 1.5; 20-day-low breakdown with RVOL >= 1.5 (and without,
  as reference); failed rally = within the prior 5 sessions a rally of >= 1.5 ATR off a 5-day low, then
  today a down day with RVOL >= 1.2 closing below the rally midpoint.
3 Relative weakness (vs SPY and vs QQQ; not applied to a ticker against itself): N-day relative return
  (N = 3/5/10/20) enters the bottom quintile of its own trailing-252-day distribution; RS ratio crosses
  below its 20-day SMA; 3 and 5 consecutive sessions of daily underperformance vs SPY.
4 Breadth/regime (market-level; applied to every ticker): % of point-in-time S&P 500 members above
  20/50/200-day SMA crosses below 50%; breadth divergence (SPY within 2% of its 252-day high while
  % above 50-day < 50%); constituent A/D line crosses below its 20-day SMA; A/D line at a 20-day low
  while SPY > 50 SMA; SPY / QQQ close crosses below 20 and 50 SMA; VIX up >= 10% over 5 sessions while
  SPY 5-day return < 0; VIX/VIX3M crosses above 1.0; Baa-Treasury spread (BAA10Y, lagged 1 day) up
  >= 15 bp over 20 sessions; HYG/IEF ratio crosses below its 50-day SMA; % of 9 SPDR sector ETFs
  above 50-day SMA crosses below 50%; RSP/SPY ratio crosses below its 50-day SMA.

---
## Addendum A — confirmatory replication (written after Stage 1–2, BEFORE running it)
Stage 1–2 result: no signal passed the pre-registered criteria. One family was sign-consistent across all 4
periods at h = 20 without individual significance: N-day relative weakness vs SPY (bottom quintile of
trailing-252-day distribution). Because this observation was made after looking at the data, it is
treated as a NEW hypothesis and tested once on data not used to generate it:
* Universe: the 495 current S&P 500 members other than the 8 study tickers (survivorship-biased;
  the bias favours rebounds of past losers, i.e. works AGAINST this hypothesis).
* Signals: onset of rel_N (N = 5, 10, 20) <= trailing-252-day 20th percentile (shifted 1 day), vs SPY.
* Outcome: constituents have close/volume only, so entry = CLOSE of t+1 (conservative vs t+1 open);
  fwd_h = C[t+1+h]/C[t+1] - 1, h = 5, 10, 20; normalised by 20-day stdev of daily returns at t.
  Excess vs the stock's own mean over the same period. Only days on/after the Wikipedia 'Date added'.
* Test: month-clustered bootstrap, one-sided. PASS = excess < 0 with p < 0.05 at h = 20 for N = 20 in
  BOTH 2015–2020 and 2021–2026, plus same sign in 2007–2014. Holm correction over the 3 N values.
* Also reported: raw mean forward return (a short needs it negative after costs, not just excess).

---
## Addendum B — longer horizons for breadth and credit (written 2026-12-23, BEFORE running)
Question: do breadth and credit deterioration predict lower SPY / QQQ returns over 3, 6 and 12 months?
Stage 1–2 (1–20 sessions) found nothing; this tests the slower horizon those indicators are usually
cited for. Single stocks are not used (market-level signals carry no cross-sectional information, and
the 8 names are hindsight-selected).

Targets: SPY (primary, Yahoo daily from 1993-01-29), QQQ (secondary, from 1999-03-10).
Horizons: h = 63, 126, 252 sessions (20 kept for continuity). fwd_h = C[t+h]/O[t+1] - 1.
Also: forward max drawdown over the h sessions (from the t+1 open).

Signals (states; each evaluated over its own available history):
  Breadth, constituent-based (2005+, survivorship-biased): B1 % above 200d < 50; B2 % above 50d < 50;
    B3 A/D line < its 200-day SMA; B4 divergence = SPY within 2% of its 252-day high AND % above 50d < 50.
  Breadth, point-in-time clean: B5 % of 9 sector ETFs above 200d < 50%; B6 same for 50d (1999+);
    B7 RSP/SPY ratio < its 200-day SMA (2003+).
  Credit: C1 BAA10Y 63-session change >= +0.50 pp; C2 BAA10Y > its 252-day SMA; C3 BAA10Y 20-session
    change >= +0.15 pp (Phase-2 definition); C4 HYG/IEF < its 200-day SMA; C5 HYG/IEF < its 50-day SMA
    (HYG from 2007). BAA10Y lagged 1 day for publication.
  Reference: R1 SPY < 200-day SMA; R2 VIX/VIX3M >= 1; R3 SPY < 50-day SMA.

Methods
  Primary (STATE): mean fwd_h on state-ON days minus state-OFF days, over each signal's history.
    Inference: circular block bootstrap of the daily (fwd_h, state) series with block length h
    (2000 draws), one-sided p = P(diff >= 0). Overlapping windows make naive t-stats invalid.
  Secondary (ONSET): first ON day after >= 20 OFF sessions; events whose windows overlap (< h apart) are
    one EPISODE; bootstrap over episodes. n_episodes reported (n < 30 = anecdote).
Pass criteria (all required)
  1. STATE diff < 0 with BH q < 0.10 across all signal x horizon x target tests.
  2. Same sign in both halves of the signal's own history (split at its midpoint date).
  3. Walk-forward (expanding window, first OOS year after >= 10 years of signal history, yearly
     re-selection by criterion 1 on prior data only): defensive rule "T-bills while any selected state
     is ON, else SPY" beats SPY buy & hold on OOS Sharpe with block-bootstrap one-sided p < 0.10.
  A short or put strategy additionally needs the RAW conditional mean fwd_h < 0.
Power, stated in advance: SPY 12-month return SD ≈ 17%; with ~33 non-overlapping years and a state ON
~30% of the time, SE(diff) ≈ 17% x sqrt(1/(0.3x33) + 1/(0.7x33)) ≈ 6.5 pp, so the minimum effect
detectable with 80% power at one-sided 5% is ≈ 2.5 x 6.5 ≈ 16 pp of annual return. For 2005+ signals
(~21 years) it is ≈ 20 pp. Smaller true effects will likely read as null.
