# Gian Luca 15-Minute Strategy — Original prompt, Phases 1–4 (lightly condensed from the chat message; all rules kept; truncated mid-Phase 4 as sent)

PROJECT: Reconstruct, Implement, and Statistically Validate Gian Luca's 15-Minute Trading Strategy

## Primary Objective
Reconstruct and backtest the complete mechanical trading strategy demonstrated by Gian Luca in
https://www.youtube.com/watch?v=nlLGlVJGrtw. Treat the supplied transcript as the primary source.
Faithfully reproduce the presenter's methodology:

1. Previous-session volume profile and value-area logic.
2. Market regime identification.
3. Valid-candle market structure.
4. Break-of-structure levels.
5. Engulfing/breakout triggers.
6. Low-effort, high-result volume conditions.
7. Initial entries and continuation entries.
8. Stops, targets, and setup invalidation.
9. Conditional expectancy and autocorrelation.
10. Volatility regimes, regime freshness, and session effects.
11. Statistical position sizing and Kelly-based risk allocation.
12. Out-of-sample, Monte Carlo, and robustness testing.

Do not optimize before reconstructing the original rules. Do not invent missing rules. Document
every ambiguity and test alternative interpretations separately.

## PHASE 1 — SOURCE RECONSTRUCTION
Rulebook before strategy. For every rule: description, transcript timestamp, mechanical definition,
required data, explicit vs inferred, confidence, unresolved ambiguity.
Categories: A. Explicitly confirmed rules. B. Reasonable but unconfirmed interpretations.
C. Additional research hypotheses. Never present B or C as a confirmed original rule.
15-minute timeframe for both analysis and execution; no lower-timeframe substitution.

Do not confuse: previous-session VAL/VAH with market-structure high/low; the immediate preceding
candle's wick with the market-structure level; the trigger candle's stop with the setup's structural
invalidation; falling volume with below-average volume; the original mechanical entry rules with the
statistical risk model.

## PHASE 2 — HISTORICAL DATA AND VOLUME PROFILE
Inspect data first: instrument, exchange, vendor, coverage, timezone, session definitions, actual vs
tick volume, intraday completeness, contract-roll adjustment. The video demonstrates NASDAQ futures;
do not assume another instrument has identical thresholds.

Reconstruct session-based volume profiles: previous-session VAH, VAL, POC; developing current-session
value area, VAH, VAL, POC. Do not assume 70% without verifying or labeling as an assumption. The
profile must be causal: at every timestamp the developing profile uses only volume traded up to that
timestamp. Diagnostic output of profile values/timestamps used for every trade.

Long setup: (1) price retraces into the previous session's value area; (2) the selected
market-structure low remains intact; (3) price breaks above previous-session VAH; (4) the breakout
satisfies trigger and price-efficiency requirements. Do not use previous-session VAL as a substitute
for the selected market-structure low.

Short setup (provisional mirror): retrace into previous VA; selected market-structure high intact;
break below previous-session VAL; corresponding trigger and efficiency conditions. Report long and
short separately.

## PHASE 3 — VALID CANDLE AND MARKET STRUCTURE
No pivots, fractals, zigzag, or arbitrary swing definitions.
  body_size = abs(close - open); upper_wick = high - max(open, close);
  lower_wick = min(open, close) - low; longest_wick = max(upper_wick, lower_wick);
  valid_candle = body_size > longest_wick
Long structure: identify the relevant breakout structure; search backward through the retracement;
find the closest valid bearish candle before the breakout; if invalid continue backward; select the
first valid bearish candle; use its low as the market-structure low; if several, the closest to the
breakout. Short: mirrored valid bullish candle (requires validation).
Structural invalidation: a break of the selected level invalidates the setup; configurable break =
intrabar wick or completed 15-minute close; report both. Chart diagnostics: selected valid candle,
rejected invalid candles, structural high/low, breakout level, activation, invalidation.

## PHASE 4 — BREAKOUT AND ENGULFING TRIGGER
Not a conventional engulfing pattern. Long: trigger takes out the preceding candle's highest wick;
closes above it; wick-only breach does not qualify; breakout above previous-session VAH; minimum
distance beyond the level satisfied. Examples: forex 0.6, NASDAQ 6 — not universal; build
instrument-specific configurable thresholds. Shorts: provisional mirrored low-of-previous-candle and
previous VAL breakdown. Record the exact price distance beyond the relevant level for every
candidate signal. Test whether distance

[— message truncated here; continued in prompt_continuation.md —]
# Gian Luca 15-Minute Strategy — Claude Code Prompt Continuation
## Paste this immediately after the existing Phase 4 fragment

Record the exact price distance beyond each relevant level for every candidate signal.

Test whether the required distance is measured from:
- The preceding candle's extreme.
- Previous-session VAH/VAL.
- Both independently.

Do not merge these levels or assume one distance condition satisfies the other. Keep the instrument-specific threshold configurable. The transcript gives examples of 0.6 for forex and 6 for NASDAQ; these are examples, not universal constants. Confirm the exact NQ threshold and units from the source material before treating it as a confirmed baseline rule.

For each candidate, log:
- Distance beyond the preceding candle's wick.
- Distance beyond previous-session VAH/VAL.
- Required threshold.
- Whether each condition passed.
- Whether the trigger was rejected and why.

For shorts, implement the mirrored breakdown logic as provisional unless independently confirmed by source examples.

---

# PHASE 5 — LOW EFFORT, HIGH RESULT / VOLUME

The presenter's price-efficiency condition compares the volume required to produce the price result. Do not substitute generic volume spikes, RVOL, or an arbitrary volume multiplier.

There are two separate qualifying conditions described in the transcript.

## Condition A: Falling volume
For a long:
- Price is advancing.
- Volume is declining across the relevant candles.
- The trigger candle takes out the preceding candle's highest wick and closes above it.

For a short, test the corresponding mirrored direction separately.

The transcript does not fully formalize the exact lookback or number of bars required for “falling.” Therefore implement and report separate candidate definitions:
1. Current volume < immediately preceding candle's volume.
2. Current volume < each of the preceding two candles.
3. Strictly declining volume across a configurable sequence.
4. Declining volume across the exact trigger sequence identified from the source examples.

Do not silently select the most profitable definition and call it original.

## Condition B: Below-average volume
The trigger candle can qualify even if its volume increased versus the immediately preceding candle, provided the trigger candle's volume is below the relevant moving average.

The transcript mentions a 20-period moving average in one explanation and an EMA elsewhere. The user has also raised the possibility of an 8-period EMA on volume. Treat the exact period/type as unresolved until verified.

Test separately:
- EMA(8) on volume.
- EMA(20) on volume.
- SMA(20) on volume.

Do not combine these into one rule. Do not call any one of them confirmed unless source evidence supports it.

## RVOL research — NOT baseline
Calculate separately:
- Intraday RVOL.
- Same-time-of-day RVOL.
- Volume relative to the preceding 20 bars.
- Volume relative to session average.

These are research extensions, not confirmed original rules.

## Logging
For every candidate and every executed trade, record:
- Trigger volume.
- Moving-average volume for each tested version.
- Volume change versus prior candle.
- Volume change across each tested lookback.
- Whether falling-volume condition passed.
- Whether below-average-volume condition passed.
- Whether both passed.
- Price distance beyond relevant levels.
- Exact rejection reason if no trade was taken.

Keep the mechanical baseline isolated from all RVOL extensions.

---

# PHASE 6 — ENTRY, STOP, TARGET, SETUP INVALIDATION AND CONTINUATION

## Initial entry
Enter at the close of the qualifying completed 15-minute trigger candle. No intrabar lookahead and no entry before the candle has closed.

If the next executable price differs from the signal close, model the difference as slippage. State the execution convention.

## Initial stop
For a long, the described initial stop is the low of the engulfing/trigger candle.
For a short, provisionally use the high of the trigger candle.

Do not confuse this individual trade stop with the market-structure invalidation level. Store both independently.

## Initial target
The presenter identifies 2R as his preferred target after discussing tests of multiple reward multiples. Treat 2R as the baseline target and test 1R, 3R, 4R and 5R only as later sensitivity experiments.

Calculate R from the actual entry and initial stop distance, including costs where appropriate.

## Market-structure target
The market-structure high is described as the ultimate target area for long setups. If reached before the 2R target, close at the structural target, even if that produces less than 2R.

For shorts, provisionally mirror this with the market-structure low, but mark it as unconfirmed until checked against source examples.

At entry, calculate remaining room to the structural target. Reject or separately classify trades where the structural target is already behind the entry or does not offer positive room.

Do not use a future structural high/low that was not identifiable at the time of entry.

## Setup invalidation
A break of the selected market-structure low invalidates the long setup. A corresponding structural-high break is the provisional short-side rule.

Implement separate variants:
- Any intrabar wick crossing the level.
- A completed 15-minute close through the level.

Do not silently choose whichever backtests better. Report both and keep the source interpretation clearly labeled.

## Continuation trades
Continuation entries are allowed only after the original qualifying trade at the previous-session value-area breakout has occurred.

If the initial breakout trade never qualified or was not taken under the mechanical rules, later engulfing candles do not qualify as continuation trades.

Each continuation must independently satisfy:
- Same 15-minute trigger logic.
- Same price-efficiency logic.
- Remaining room to the market-structure target.
- Setup still valid.

The presenter describes taking continuation trades after the first target has been achieved, while the broader structural move still has room. Reconstruct the exact sequencing from the transcript and keep any unresolved detail configurable rather than inventing it.

Stop initiating new trades once the market-structure target has been reached.

Track initial entries and continuation entries separately, including trade sequence number and whether the original trade prerequisite was satisfied.

## News
The presenter says he avoids entries when major scheduled news such as NFP or CPI occurs during the trigger, and also evaluates performance on high-news days.

Do not invent a news blackout window. Build a configurable event filter with:
- Event timestamp.
- Event category.
- Configurable pre/post windows.
- Separate results with and without the filter.

The no-news-filter mechanical baseline must remain available.

---

# PHASE 7 — VOLATILITY REGIME AND REGIME FRESHNESS

## Volatility regime
The transcript describes:
- ATR length: 14.
- Percentile lookback: 200.
- 0–25: Low.
- 26–50: Medium.
- 51–75: High.
- 76–100: Extreme.

The presenter says this strategy performs best in high-volatility regimes. Treat that as a hypothesis to validate, not a fact to hard-code as a filter.

Implement a causal rolling percentile. At each timestamp, calculate the percentile using only observations available up to that timestamp. Explicitly define whether ATR is calculated on 15-minute bars or another timeframe; do not guess if the source does not settle it.

Report trade count, win rate, average R, expectancy, profit factor, Sharpe, drawdown and confidence intervals by volatility regime.

## Regime freshness
The presenter describes Bayesian Online Change Point Detection / Bayesian Online Change Detection and a freshness scale:
- 0–30: Fresh.
- 31–60: Mature.
- 61–100: Old.

Fresh regimes reportedly perform best.

Implement a causal BOCD model only if its hazard function, likelihood model, initialization and scaling are documented. If the original formula cannot be recovered, label this as a proxy and do not call it the presenter's exact implementation.

Test whether freshness adds incremental predictive value after controlling for volatility.

No future observations may influence the current freshness score.

## Session effects
Compare New York and London sessions. The transcript says New York outperforms London for this strategy, but exact session boundaries and timezone are not fully specified.

Use explicit timezone-aware session definitions with daylight-saving handling. Test plausible session definitions separately and label them as assumptions until confirmed.

Report results by session and volatility regime.

---

# PHASE 8 — AUTOCORRELATION AND CONDITIONAL EXPECTANCY

The presenter emphasizes that trade outcomes may not be independent and that the outcome sequence can affect the expected value of the next trade.

Calculate at minimum:
- Unconditional win rate.
- Unconditional expectancy in R.
- P(win | previous trade won).
- P(win | previous trade lost).
- P(win | previous two trades won).
- P(win | previous two trades lost).
- P(win | loss streak followed by a win).
- Conditional expectancy for each sequence.
- Conditional average win and average loss.
- Sample size and confidence interval for every conditional estimate.

Also calculate:
1. Autocorrelation of net R returns at multiple lags.
2. Autocorrelation of binary win/loss outcomes.
3. Conditional win probabilities.
4. Conditional expectancy.

Do not treat these as interchangeable.

The transcript highlights the trade after a losing sequence has ended with a win as potentially attractive, and the trade immediately after a loss as weaker. Test these claims on actual chronological trade outcomes.

Do not infer a useful pattern from tiny samples. Apply minimum sample thresholds and confidence intervals. Consider bootstrap intervals or Bayesian shrinkage for noisy conditional probabilities.

The presenter discusses refreshing the statistical analysis approximately every 100 trades. Implement rolling updates using only completed prior trades. Do not use future trades to classify or size the current trade.

Report whether autocorrelation and conditional expectancy are stable across years, sessions and volatility regimes.

---

# PHASE 9 — FIVE-FACTOR META-SCORE AND POSITION SIZING

The transcript describes five factors affecting risk allocation:
1. Favorable volatility regime.
2. Favorable autocorrelation state.
3. Regime freshness.
4. Price efficiency.
5. Session quality.

The score is described as affecting position size, not necessarily whether the mechanical setup is taken.

The presenter's approximate schedule:
- 5/5: half Kelly.
- 4/5: quarter Kelly.
- 3/5: approximately one-fifth Kelly.
- 2/5: approximately one-sixth Kelly.
- 1/5: smaller risk; exact fraction not specified.

Do not invent the exact 1/5 fraction. Keep it explicitly unresolved and test reasonable values only as labeled sensitivity analysis.

Do not turn low scores into automatic trade filters unless separately tested as an extension.

Calculate Kelly from the empirical payoff distribution and estimated probabilities using training data only. Do not use a win-rate-only shortcut if the payoff distribution is non-binary or variable.

Implement and compare:
- Fixed fractional risk.
- Full Kelly.
- Half Kelly.
- Quarter Kelly.
- The presenter's stated score-to-Kelly schedule.

Add hard maximum-risk and drawdown constraints. Report position-size caps and how often they bind.

The mechanical strategy must be evaluated first with constant unit risk. Only then evaluate whether the statistical sizing layer improves compounded returns and drawdown.

---

# PHASE 10 — EXPECTANCY AND PERFORMANCE REPORTING

Define expectancy as average net R per trade. Also show the equivalent return per dollar risked.

Report:
- Number of trades.
- Win rate.
- Average winner in R.
- Average loser in R.
- Expectancy in R.
- Profit factor.
- Sharpe ratio.
- Sortino ratio.
- Maximum drawdown in R and percentage.
- Recovery factor.
- Longest losing streak.
- Longest winning streak.
- Equity curve.
- Rolling 60-trade expectancy.
- Rolling 60-trade Sharpe.
- Results by year.
- Results by session.
- Results by volatility regime.
- Results by regime freshness.
- Results by five-factor score.
- Initial versus continuation trade results.
- Long versus short results.
- Gross and net results after commissions and slippage.

Do not report gross performance as net performance. Document the commission schedule, exchange fees, tick value, slippage assumptions and fill model.

Use confidence intervals and avoid overclaiming when sample sizes are small.

---

# PHASE 11 — OUT-OF-SAMPLE, WALK-FORWARD AND MONTE CARLO VALIDATION

Use chronological splits, not random train/test splits.

Create:
1. Development / in-sample period.
2. Validation period.
3. Untouched out-of-sample period.

Choose dates only after inspecting actual data coverage. Do not hard-code calendar periods without checking available history.

Once out-of-sample testing begins, freeze the rules and parameters. Do not revise them based on out-of-sample results.

Use walk-forward testing and divide the full period into 10 chronological blocks to assess stability.

Report degradation in:
- Expectancy.
- Sharpe.
- Profit factor.
- Drawdown.
- Win rate.
- Trade frequency.

The presenter discusses 20–25% movement as potentially normal, 30% as a warning and 50% as severe deterioration. Treat these as his reference thresholds, not universal statistical laws.

Run at least 10,000 Monte Carlo simulations. Use an appropriate method:
- Shuffle trade outcomes only as one diagnostic.
- Also use block/bootstrap methods that preserve some serial dependence.
- Do not rely solely on random shuffling if the strategy exhibits autocorrelation or regime clustering.

Report:
- Probability of losing money.
- Median terminal outcome.
- Worst 5% and worst 1% outcomes.
- Maximum simulated drawdown distribution.
- Losing-streak distribution.
- Risk of ruin under stated account and risk assumptions.

Track the number of variants tested. Address multiple-testing and selection bias.

Stress test commissions, slippage, missed fills, and small parameter changes.

---

# PHASE 12 — ABLATION AND ROBUSTNESS TESTING

Only after the original baseline has been frozen and evaluated, test one component at a time.

Examples:
- Remove the volume-efficiency condition.
- Remove previous-session value-area interaction.
- Remove valid-candle structure.
- Remove breakout-distance requirement.
- Remove regime classification.
- Remove regime freshness.
- Remove autocorrelation sizing.
- Remove continuation trades.
- Compare trigger-candle stop with clearly labeled alternatives.
- Compare EMA(8), EMA(20), and SMA(20) on volume.
- Compare falling-volume definitions.
- Compare causal profile construction methods and data resolutions.

For every change, report its effect on:
- Expectancy.
- Sharpe.
- Drawdown.
- Trade frequency.
- Out-of-sample performance.
- Confidence intervals.

Do not retain a modification merely because it improves in-sample results.

---

# PHASE 13 — DATA REQUIREMENTS AND IMPLEMENTATION ARCHITECTURE

Before coding, inspect the repository and identify available data. Do not assume a data file exists because a prior conversation mentions it.

For accurate volume-at-price profiles, prefer CME trade-level data with timestamp, price and traded quantity. One-minute OHLCV can support an approximate profile but cannot recover the exact distribution of volume within each minute's high-low range.

If only one-minute OHLCV is available:
- Label the profile approximate.
- Implement and compare multiple explicit volume-allocation methods.
- Do not represent the result as exact exchange volume-at-price.
- Keep the profile method configurable and document its impact.

Use contract-level futures data and preserve contract identifiers. Do not blindly backtest a vendor's continuous front-month series without understanding its roll construction.

Build a reproducible contract-roll process. Document roll dates and whether the strategy uses unadjusted tradable contract prices or an adjusted continuous series. Volume profile and structural price levels should be calculated on the actual contract traded, not a price-adjusted synthetic series unless the method is explicitly justified.

Suggested modules:
- data_loader
- contract_metadata
- futures_roll_manager
- session_manager
- volume_profile
- regime_classifier
- market_structure
- valid_candle_detector
- breakout_detector
- volume_efficiency
- entry_engine
- trade_manager
- continuation_engine
- expectancy
- autocorrelation
- meta_score
- position_sizing
- backtester
- validation
- monte_carlo
- reporting
- chart_visualization

Deliver:
1. Complete written rulebook with timestamp citations.
2. Data quality and coverage report.
3. Baseline implementation.
4. Trade-by-trade CSV.
5. Candidate-signal audit CSV, including rejected signals and reasons.
6. Performance report.
7. Long/short comparison.
8. Equity and drawdown charts.
9. Chart examples of valid and invalid structures.
10. Regime and conditional-expectancy report.
11. Monte Carlo report.
12. Walk-forward report.
13. Parameter sensitivity report.
14. Final research conclusions.

Every trade must be reproducible from underlying data. Every candidate signal must have a machine-readable explanation of which conditions passed or failed.

---

# NON-NEGOTIABLE RULES

1. Do not invent missing rules.
2. Do not use lookahead bias.
3. Do not optimize before reconstructing the baseline.
4. Do not replace the presenter's valid-candle structure with conventional swing indicators.
5. Do not confuse previous-session VAH/VAL with structural invalidation.
6. Do not confuse the trigger-candle stop with setup invalidation.
7. Do not treat RVOL as an original rule unless verified.
8. Do not assume the short-side model is perfectly symmetrical.
9. Do not merge the mechanical entry strategy and statistical sizing model into one opaque system.
10. Do not fabricate results or claim the strategy works before testing.
11. Every uncertain rule must be labeled A (explicit), B (inferred), or C (research hypothesis).
12. Keep a frozen baseline and preserve all experiment results.

# FIRST ACTION

Do not immediately write the full strategy or optimize parameters.

First:
1. Inspect repository files and available market data.
2. Confirm the transcript file is present and readable.
3. Produce the complete timestamped rulebook.
4. Identify unresolved ambiguities, including value-area percentage, session definition, exact NQ breakout distance, and volume EMA period.
5. List required data and distinguish exact trade-level volume-at-price from approximate bar-based profiles.
6. Propose the architecture and explain how lookahead bias will be prevented.
7. Stop and request approval of the rulebook before implementing the strategy.

The objective is faithful reconstruction first, proof of a genuine edge second, and optimization only after that.
