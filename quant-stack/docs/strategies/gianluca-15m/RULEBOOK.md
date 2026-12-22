# Gian Luca 15-Minute Strategy — Source Rulebook (Phase 1) and Data/Implementation Plan

**Status:** DRAFT FOR APPROVAL. No strategy code has been written and no data has been purchased.
**Prepared:** 2026-12-22. Internal research only, not client material.
**Primary source:** `transcript.txt` in this folder (874 lines, 0:00:00–1:43:02). It is the auto-caption
transcript of https://www.youtube.com/watch?v=nlLGlVJGrtw. The speaker's name is captioned as "John Luca",
"Jan Luca", "Gian Luca" and "G Luca"; all refer to the same person.
**Prompt:** `PROMPT_COMBINED.md` (original Phases 1–4 plus `prompt_continuation.md`, Phases 4–13).

## How to read this document

Each rule has an ID, a category, a confidence level and transcript timestamps (`h:mm:ss`).

- **A: Explicit.** The presenter states it, or confirms it when the interviewer restates it.
- **B: Inferred.** A reasonable interpretation of what he says or draws, which the transcript does not
  settle. Each B rule has named alternatives that will be tested side by side.
- **C: Research hypothesis.** Not in the source. It will only ever run as a labeled extension.

**Confidence** is my judgment of how likely the stated mechanics match what he actually does:
High (above 80%), Medium (50–80%), Low (below 50%).

**Source caveat (judgment).** These are auto-captions of speech by a non-native English speaker who is
drawing on a whiteboard and a chart we cannot see. Words like "this", "here" and "this level" point at
drawings. Several rules can only be pinned down from the video frames. Section 3 lists the frames that
would settle them. The video also contains two paid prop-firm promotions (59:49, 1:42:57). His
performance claims (Section 9) are his own and have not been verified.

---

## 0. Where the transcript disagrees with, or adds to, the prompt spec

These come first because they change the build.

| # | Prompt said | Transcript says | Effect |
|---|---|---|---|
| 0.1 | Market-structure (MS) low = "the low of the first valid bearish candle" | At 1:21:26–1:22:00, after finding the valid red candle, he says: "we will take **the lowest point** … **We don't need to check if this candle is valid.** We need to take this candle and take the lowest level … Lowest level that we can actually have." The level may be the lowest low of the retracement around the valid candle, not that candle's own low. | Two interpretations, tested separately (R-MS-4a/4b). Your Phase 3 wording is one of the two, not a confirmed rule. |
| 0.2 | "Test whether distance is measured from the prior candle's extreme, from VAH, or from both" | The NQ walkthrough measures **both, separately, against the same 6**. "Engulfing … is 24 … above six" (1:24:43–1:24:57). Then "the engulfing is six is three. three is not six … But we have the break of the level. We can just measure. It's five. So, not yet" (1:26:08–1:26:32). | Both conditions apply independently (A, Medium confidence). The units (points or ticks) are still unresolved. |
| 0.3 | "EMA(8), EMA(20), SMA(20) on volume" | The only period he ever says is **20**: "a simply MA you can put the MA in 20" (51:33). Everywhere else he says "EMA" without a period. **The number 8 never appears for volume.** | Period 20 = B. Type (SMA or EMA) = unresolved B. EMA(8) = **C**. |
| 0.4 | Four candidate "falling volume" definitions | The interviewer restates "falling volume from the current candle to the previous" and he answers "Yeah. That's the entry" (1:19:12). | Definition 1 (current < previous bar) is the source baseline (A, Medium). Definitions 2–4 become C sensitivities. |
| 0.5 | Long setup steps 1–4 | It also has a **trend precondition**: the current session's developing value area must be shifted above the previous session's (1:00:25–1:01:21, 1:19:39–1:20:09). | Added as R-TR-1. It is required before any long setup can arm. |
| 0.6 | — | A break of the previous-session VAL **does not** invalidate the setup. The interviewer asks: "as long as the value area low of the previous session is not violated … this is active … If this is broken … the whole thing is done." The answer: "Absolutely not. We need to understand which is the level of the market structure that takes actually the long" (1:04:11–1:04:36). "Even if it breaks this level, it does not matter … we have still this level low" (1:05:07–1:05:17). | Confirms you should not merge VAL with the MS low (A, High). |
| 0.7 | — | He drew his profile with TradingView's **"Session Volume Profile HD"** (1:01:08). That tool builds its histogram from **lower-timeframe bars**, not from trades (judgment). So his VAH/VAL were themselves approximations. | An exact profile from trade data is more *accurate* but may be less *faithful* to the levels he saw. I propose computing both (Section 6). |
| 0.8 | — | His cost model includes "**swap**" (1:29:55) and mentions MetaTrader and broker statements (1:36:20). Swaps are a CFD/forex concept, not a futures one. His backtest may have run on CFD data with **tick volume**, not CME volume. | Unknown. Futures volume can behave differently from tick volume, so a mismatch with his stats is possible even if the rules are right. |
| 0.9 | — | He says he skips some trades after losses (38:03–39:45). He also says he takes every trade, even at score 1/5 (59:25–59:44). | Contradictory. The baseline takes every mechanical trade. The skip rule is a C extension (R-AC-5). |
| 0.10 | — | His expectancy example (23:44–24:05) is garbled: "expectancy 0.2 … per dollar … $120 … risk $1,000 … $1,200." The correct reading of +0.2R is **+$200 average net profit per $1,000 risked** ($1.20 back per $1.00 risked). | Phase 10 defines expectancy as mean net R. |

---

## 1. Rulebook

### 1.1 Timeframe and instrument

**R-TF-1 — Analysis and execution both on 15-minute bars.** Category A, High confidence. [1:10:17–1:10:34, 1:13:59, 1:17:21]
- Quotes: "you all do this into the 50inut [15-minute] time frame … You don't switch time frame … You analyze and you entry in the same time frame … if you change time frame, this will be different."
- Data: 15-minute OHLCV bars built from trades, aligned to the session open (Section 6).

**R-TF-2 — Instrument used in the chart demonstration: NQ (Nasdaq-100 futures).** Category A, High confidence. [1:19:30]
- Quote: "Let's analyze this setup of NQ."
- He never says whether he used the E-mini (NQ) or the Micro (MNQ), or which continuous series. Prices are identical, so this only affects position sizing.

### 1.2 Volume profile and trend identification

**R-VP-1 — The profile is session-based.** Category A, High confidence. [1:00:31–1:01:21]
- He names TradingView "Session based HD", i.e. Session Volume Profile HD. He also says other platforms work.
- Unresolved: what a "session" is (S-2), the value-area percentage (S-1), and the profile row size (S-3).

**R-VP-2 — Only the previous session's value area (VAH to VAL) is used. The POC is not.** Category A, High confidence. [1:04:56, 1:23:00]
- Quotes: "we just need this. We don't need the poke [POC]." "We will just take this zone and we will take out this. We don't need it."
- The "point of control" at 1:20:09 and 1:22:39 appears to be a slip for the structure level (judgment). In both places he goes straight on to selecting the valid candle.

**R-TR-1 — Trend precondition: the developing value area has shifted away from the previous one.** Category A for the concept, B for the exact test. Medium confidence. [1:00:25–1:01:21, 1:19:39–1:20:09]
- Quotes: "first we have to recognize a trending situation … How we objectify it through volume profile … in this developing volume profile, the value area is higher." On the chart: "the previous session and this actual session we have a shift of the value area. So we classify this as a trending long market … as you can see in the developing … they are all above."
- The exact test is unresolved (S-4). Candidates:
  - (a) developing VAL > previous VAH, i.e. no overlap ("all above");
  - (b) developing VAH > previous VAH and developing VAL > previous VAL;
  - (c) developing POC > previous VAH.
- Also unresolved: when it is evaluated (at setup arming, or at every bar up to the trigger) and whether it must still hold at the trigger.
- Short side: the mirror image (developing VA shifted below). Category B.

**R-VP-3 — Pullback into the previous session's value area. A wick touch is enough.** Category A, High confidence. [1:01:28–1:01:40, 1:02:29, 1:23:34–1:23:41, 1:24:09–1:24:17]
- Quotes: "wait once the price reach the value area of the previous session." Interviewer: "it's okay for price to not have closed in the value area. We can just touch it?" Answer: "Yeah."
- Mechanical (long): some 15-minute bar after the trend precondition holds has `low <= prev_VAH`. Short: `high >= prev_VAL`. The short is a mirror, Category B.

### 1.3 Valid candle and market structure

**R-MS-1 — Valid candle: real body strictly larger than the longest wick.** Category A, High confidence. [1:12:40–1:13:22, 1:20:29–1:21:21]
- He measures it in ticks with the TradingView ruler ("number of ticks"). His examples: body 4 vs wick 3 is valid; body 3 vs wick 6 is invalid; NQ body 16 vs wick 56 is invalid; NQ body 54 vs wick 24 is valid.
- Formula: `body = |C − O|`, `wick_up = H − max(O,C)`, `wick_dn = min(O,C) − L`, `valid = body > max(wick_up, wick_dn)`.
- A tie (body = longest wick) counts as **invalid**, because he says "higher". Category B, High confidence.
- Bars with zero range or a zero body (doji) are invalid.

**R-MS-2 — For a long, the structure level comes from a valid bearish (red) candle in the retracement before the breakout. Search backward and take the closest valid one.** Category A, High confidence. [1:13:33–1:15:55, 1:20:18–1:21:26]
- Quotes: "take the valid short candle before the breakout … search in the 15-minute time frame each short candle before the movement … one single valid candle short, the closest to the break of structure." "If here we don't have a candle valid … we go here." "Also this candle is valid … but we have to take the closest one to the breakout."
- Chart example: "Green, green, green. This is the first candle, red … not valid … This candle is not valid too … This is the first candle that is valid."
- "Bearish" means `C < O`. Green candles are skipped. Invalid red candles are skipped. The search stops at the first valid red candle.

**R-MS-3 — Where the backward search starts (the "breakout").** Category B, Medium confidence. [1:13:53–1:14:19, 1:20:18]
- On the chart he starts from the most recent green impulse ("all green candle here") and walks back into the retracement before it.
- Unresolved (S-5). Candidates:
  - (a) start from the bar that broke above the prior MS high, i.e. the most recent break of structure;
  - (b) start from the current bar and take the most recent completed down-leg.
- A new retracement creates a new level (1:22:23–1:22:38: "this is other retracement. I have to search for a valid candle here"). So the level **trails** with each new impulse.

**R-MS-4 — Which price becomes the MS low.** Category B, **Low** confidence. [1:21:26–1:22:00]
- (a) The **low of the selected valid red candle**. This is your Phase 3 wording.
- (b) The **lowest low of the retracement** that contains the selected valid candle: from the start of that down-leg to the start of the impulse. The candle that prints this low does not itself need to be valid ("We don't need to check if this candle is valid … take the lowest level").
- The transcript leans toward (b) but cannot settle it without the frame. Both will be built and reported. Neither is called original until the frame is checked (Section 3).

**R-MS-5 — The level must survive the pullback. A break invalidates the whole setup.** Category A, High confidence. [1:01:40–1:02:05, 1:11:25–1:11:51]
- Quotes: "if this is our level that take the long this should not be broken. It must be valid." "if on the way down you took out this market structure low? It's totally invalidated. Just forget the whole thing … that trigger has a negative expectancy. You tested it. Yeah."
- What counts as a "break" is unresolved (S-6). Candidates: (a) any 15-minute wick below the level; (b) a completed 15-minute close below it. Both will be reported.

**R-MS-6 — The previous-session VAL is not an invalidation level.** Category A, High confidence. [1:04:11–1:05:17]
- See 0.6 above.

**R-MS-7 — MS high is the target and the ceiling for new trades.** Category A for the role, B for the definition. Medium confidence. [1:02:05, 1:03:40–1:04:11, 1:15:55, 1:27:25]
- Quotes: "we just need to understand the lowest and the highest point." "how far the price can go … the market structure high." "You do the same thing for highs."
- Definition (S-7): mirror R-MS-2/4 on the impulse before the retracement. Find the closest valid **green** candle before the down-move, then take (a) its high or (b) the highest high of that up-leg.
- It must be identifiable at entry time. A level that only forms after entry is never used.

**R-MS-8 — Short-side structure.** Category B, Medium confidence. [1:15:55]
- "You do the same thing for highs" covers the structure procedure only. No short trade is demonstrated anywhere in the video. All short rules are provisional mirrors.

### 1.4 Trigger ("engulfing" breakout)

**R-TG-1 — The trigger takes out the previous candle's high and closes above it.** Category A, High confidence. [1:07:21–1:07:55, 54:56–55:08, 1:19:02]
- Quotes: "you just mean it … takes out the high of the previous … Not like a bullish engulfing." "No … We need to take the highest of week [wick]." "We have an engulfing because the body close above that." "the candle size does not matter."
- Formula: `H_t > H_{t−1}` and `C_t > H_{t−1}`.
- If the bar does not exceed the prior candle ("this candle is lower than the previous one"), wait for the next bar [1:07:08–1:07:21].
- Short (B): `L_t < L_{t−1}` and `C_t < L_{t−1}`.

**R-TG-2 — The initial trigger must break above the previous-session VAH. Triggers inside the value area do not count.** Category A, High confidence. [1:05:17–1:05:37, 1:25:25–1:25:32]
- Quotes: "we cannot see every engulfing here. We need to wait for the engulfing that breaks this level above the value area high … always taken at a break above the value area high. Absolutely. Yes." In the chart example: "we still don't have the break of the level. So it's premature."
- Formula: `C_t − prev_VAH ≥ D_VA`. The distance is measured to the **close** (see R-TG-3).
- Short (B): `prev_VAL − C_t ≥ D_VA`.

**R-TG-3 — Minimum distance beyond the VAH.** Category A for existence, **units unresolved**. [1:17:36–1:18:57, 1:24:49–1:24:57, 1:26:24–1:26:32]
- Quotes: "the movement of ticks from the value area to the closest [closure] of the candle … should be 0.6. If it's 0.4, it's not broken." "how much it closes over the value area high 0.6. Yeah." "0.6 is for forex. Six is for in this case NASDAQ."
- NQ value: 6. Whether that means **6 points (24 ticks)** or **6 ticks (1.5 points)** is unresolved (S-8).
- If a bar misses by a little, a later bar can still qualify ("if it comes back down and then 0.6 is up, it's okay"). Whether price must drop back to or below the VAH before re-qualifying is B.

**R-TG-4 — Minimum distance beyond the previous candle's high.** Category A, Medium confidence. [1:24:35–1:24:57, 1:26:08–1:26:24, 1:28:24]
- Quotes: "We have to search if this engulfing is valid … we measure this … is 24 … above six." "if the engulfing is six is three. three is not six. So, we can't take the trade yet."
- Formula: `C_t − H_{t−1} ≥ D_ENG`. On the chart he uses the same number as R-TG-3 (6).
- Rejected-candidate log (both of his examples): one bar failed R-TG-4 (3 < 6) **and** failed R-TG-3 (5 < 6). The next bar passed both.
- The whiteboard summary at 1:19:02 lists only the VAH distance. The chart applies both. Baseline: both (A), with each condition logged separately.

### 1.5 Price efficiency (volume)

**R-PE-0 — Volume, not candle size, is the "effort".** Category A, High confidence. [1:07:59–1:08:07, 51:02–51:21]
- Quote: "effort is just falling volume that matters. The size of the volume matters, not the size of the candle."

**R-PE-1 — Condition A: falling volume. Trigger volume < the previous candle's volume.** Category A, Medium confidence. [52:02–52:33, 54:05–54:20, 1:19:12, 1:09:06–1:09:24]
- Quotes: "higher price lower volume." Interviewer: "And have falling volume from the current candle to the previous." Answer: "Yeah. That's the entry."
- Condition A qualifies **even when volume is above its average**. In the continuation example he says "still above the EMA but they are decreasing and the price is going up … we can take another trade."
- Formula: `V_t < V_{t−1}`. The longer lookbacks (2 bars, strict 3-bar decline) are Category C sensitivities.

**R-PE-2 — Condition B: below-average volume. Trigger volume < MA(volume), even if volume rose.** Category A for the rule, B for the MA. [51:33–51:55, 54:28–54:41, 1:26:42–1:27:24, 1:28:32]
- Quotes: "The volume are going up but they are below the EMA … So one condition is met … we just take the trade here." Interviewer: "if it's not falling if it's below the EMA is the other price efficiency." Answer: "Okay."
- MA (S-9): the only period stated is **20**. "a simply MA you can put the MA in 20" reads as simple MA 20. Every later mention says "EMA" with no period.
- Baseline candidates: SMA(20) and EMA(20), both B. EMA(8) is C.
- The MA is computed on the 15-minute volume series. Whether it includes the trigger bar is B. The TradingView convention is that it includes the current bar; I propose the baseline do the same, with an exclude-current variant.

**R-PE-3 — Either condition qualifies. Both together is the best case.** Category A, High confidence. [1:06:02–1:06:21, 1:26:42–1:27:24, 1:23:48–1:24:05]
- Rejected-candidate log: rising volume **and** above the EMA means no trade ("not confirmed by volume … volume are going up … not lower than the EMA").
- Both conditions together is "the combination", described as low effort, high result.

**R-PE-4 — Which volume state earns the meta-score point.** Category B, Low confidence. [52:58–53:34, 57:16–57:25]
- Quotes: "this is actually the best setup … we will call it reducing volume versus low effort … is this my best setup based of volume. If is in this case we add a point." "which price efficiency is in a reducing volume or in a low effort. Is in a reducing volume. Yes, we add a point."
- Candidates: the point goes to (a) Condition A, falling volume ("reducing volume"); (b) A and B together; or (c) whichever condition tests better in-sample. That is his stated method, but it has to be learned on the training window only.

### 1.6 Entry, stop, target, management

**R-EX-1 — Enter at the close of the trigger bar.** Category A, High confidence. [55:01, 1:27:32]
- Quotes: "the entry will be on the closure of the candle." "we have an market entry."
- Backtest convention (B): fill at the **next trade print** after the bar closes. The baseline models that print plus configurable slippage. The gap between signal close and fill is logged.

**R-EX-2 — Stop at the low of the trigger candle.** Category A, High confidence. [55:01–55:10, 52:33, 1:28:32]
- Quotes: "stop below that candle. Stop goes at the low of that engulfment. All of that engulfing not of this … Right on that low."
- "Right on that low" means exactly at the low. Whether to add a tick offset is B. Baseline: at the low.
- Short (B): the high of the trigger candle.
- This trade stop is stored separately from the MS low (R-MS-5).

**R-EX-3 — Target at 2R, which he says beat 1R and 3R–5R in his own tests.** Category A, High confidence. [55:10–55:30, 1:27:39–1:27:45]
- R = entry − stop, measured from the actual fill.

**R-EX-4 — Cap at the MS high.** Category A, High confidence. [1:10:36–1:11:25, 1:29:04–1:29:13]
- Quotes: "If you do have a position open, it's all closed right here. Even if the target here is not one to two, we take less." "we can open a trade also with a less risk-reward, but we cannot go above this high." "we cannot take trade anymore because … it already reached the high."
- Mechanics:
  - effective target = min(2R target, MS high);
  - no new entry if entry ≥ MS high;
  - all trades are closed and the setup ends when price touches the MS high.
- Whether a "touch" is a wick or a close is B. Baseline: a wick touch exits at the level.

**R-EX-5 — Same-bar stop and target.** Category B, High confidence.
- With trade data, the intrabar order of stop and target is known exactly from the prints, so no assumption is needed.
- If only bar data is used, assume the stop fills first.

**R-CT-1 — Continuation entries are allowed only after a qualifying initial VAH-break trade in the same setup.** Category A, High confidence. [1:08:07–1:09:50]
- Quote: "it needs to start with the first trade … If we don't have the first trade that is with the break of the value area high … we won't take continuation trade."

**R-CT-2 — Each continuation repeats the trigger, distance and efficiency checks, with a 2R target and a stop at the trigger low.** Category A, High confidence. [1:08:46–1:09:28, 1:28:21–1:28:50]
- The chart example shows "for sure above is 25 … volume are below the EMA one condition is met … another one to two".
- The VAH-distance condition is automatically satisfied once price is above the VAH, and is still logged.

**R-CT-3 — Sequencing.** Category B, Medium confidence. [1:08:16–1:08:42, 1:27:54–1:28:13]
- In both of his examples, the continuation comes **after the previous trade hit its target**.
- Unresolved (S-12): (a) a continuation requires the previous trade to be closed at target; (b) overlapping positions are allowed.
- Also unresolved: what happens after an initial trade is **stopped out** while the MS low still holds. Can a fresh VAH-break trade re-arm, or is the setup finished? The source does not say. Baseline (B): a re-arm is allowed, because "when the price comes down, don't break the lowest and go up the trade is always valid" (1:16:39–1:16:52). Variant: one initial attempt per setup.

**R-CT-4 — After the MS high is reached, wait for a later session that pulls back into its own previous-session value area.** Category A, Medium confidence. [1:10:44–1:10:57]

**R-NW-1 — Skip triggers during major scheduled news (NFP, CPI); news-heavy days test worse.** Category A for the rule, B for the window. [1:16:52–1:17:21]
- Quote: "some kind of news NFP, CPI, some kind of news during the trigger. In this case, I prefer not to trade."
- The window is unresolved (S-13). The no-filter baseline is always reported alongside.

### 1.7 Regimes, freshness, session

**R-RG-1 — Volatility regime from the ATR percentile: ATR length 14, percentile lookback 200.** Category A, High confidence. [27:37–29:12]
- Bands: 0–25 Low, 26–50 Medium, 51–75 High, 76–100 Extreme.
- The timeframe is B (S-10). He reads it off the chart he trades from, so the baseline is the 15-minute chart, giving a 200-bar lookback of about 2.1 trading days. The alternative is daily bars.
- The formula is B. It is a TradingView community indicator. Baseline: the percent rank of the current ATR among the last 200 ATR values, computed causally.

**R-RG-2 — The strategy's best regime is High volatility.** This is his claim; tested as a hypothesis, not a filter. [26:33–26:44, 29:35–29:44, 56:31–56:39]

**R-RG-3 — Regime freshness ("regime age", 0–100) from a BOCD-type indicator: 0–30 Fresh, 31–60 Mature, 61–100 Old.** Category B for the scale, **C for the implementation**. [46:14–49:12, 1:23:14]
- BOCD is Bayesian Online Change-point Detection, a method that flags points where a series' statistical behavior changes. He says it is applied to the ATR percentile.
- He reads "regime age … is **60 bar**. So it should be mature or old". That suggests the scale is in bars since the last change point, perhaps capped at 100.
- The hazard rate, likelihood model and priors are not given. Any implementation is a labeled proxy (S-11).

**R-RG-4 — The strategy is best when the regime is Fresh.** This is his claim, tested as a hypothesis. [49:47, 57:03–57:16]
- He says to recheck it every 100 trades [49:41].

**R-SS-1 — New York beats London. The session is a meta-score factor.** Category A for the claim, B for boundaries. [57:40–58:08]
- The boundaries are unresolved (S-14).

### 1.8 Autocorrelation, meta-score, sizing (statistical layer, kept separate from the mechanical layer)

**R-AC-1 — The strategy's trade outcomes cluster (positive autocorrelation).** This is his claim, tested. [30:48–31:56, 33:10–33:43, 1:35:28–1:35:49]
- He measures it by comparing the conditional win rate (after a loss, after a win) with the unconditional win rate [42:39–44:45].
- His worked example: unconditional win rate 40%; trades after a loss win 2 of 6.

**R-AC-2 — A 0–10 strength scale: 0–2 none, 3–5 basic, 6–8 strong, 9–10 probably overfit.** Category A for the scale, **C for the mapping**. [32:02–32:37]
- The formula that maps win rates onto 0–10 is not given. His software reported "memory strength 7.9 … 100% sure" with P(win | previous win) = 52.5% [1:35:28–1:35:49].
- Implementation: report the actual statistics (conditional win rates and conditional expectancy with confidence intervals, lagged autocorrelation of R and of win/loss, and a runs test). Any 0–10 score is a labeled proxy.

**R-AC-3 — The best trade is the one after a loss streak flips to a win (pattern L…L, W, then this trade).** Category A for the claim, tested. [33:52–35:25, 41:03, 56:40–56:57]

**R-AC-4 — Revalidate roughly every 100 trades. A 50% drop from the in-sample value means the property is gone.** Category A for the method. [45:01–45:50]
- Implemented as rolling, causal re-estimation using completed prior trades only.

**R-AC-5 — Skip certain trades after a loss.** Category **C**; contradicts R-MS-9 below. [38:03–39:45]

**R-MS-9 — Take every mechanical trade; the score only scales size.** Category A, High confidence. [59:25–59:44]
- Quote: "Even if you have two out of five true, you'll still take the trade. Absolutely … Also, if I have one to five, I will take the trade, but I will risk so less."

**R-ML-1 — Meta-score: one point for each "yes".** Category A, High confidence. [56:07–58:23]
- (1) best volatility regime (High);
- (2) best autocorrelation state (after L…L,W);
- (3) Fresh regime;
- (4) best price-efficiency state (R-PE-4);
- (5) New York session.
- Which state counts as "best" for each factor must be learned on training data only.
- For continuation trades, the factors are re-checked [1:09:56–1:10:12].

**R-KL-1 — Risk = a fraction of Kelly by score: 5 → ½, 4 → ¼, 3 → ⅕, 2 → ⅙, 1 → unspecified.** Category A for 5 and 4; B for 3 and 2 because the caption is garbled ("When I have three, I use N and two. This is a fifth … I use a one six cali"); 1 is unresolved. [58:23–59:44]
- Kelly (the bet fraction that maximizes long-run log growth) is not formulated in the video.
- Baseline (B): estimate it from the training window's empirical R distribution, f* = argmax over f of E[log(1 + f·R)], not from the binary win/loss shortcut.
- Full Kelly is "absurd" in his words; only the fractions above are used.

**R-VL-1 — Validation protocol.** Category A for his method. [13:59–22:44, 18:40–18:52, 1:37:43–1:38:18]
- In-sample, then untouched out-of-sample.
- Degradation thresholds: 20–25% is normal, 30% is a warning, ≥50% means the edge is not solid.
- Sharpe: ≥1.5 good, 1.4 still good, below 1 not good.
- Count the number of variants tested. PBO means probability of backtest overfitting.
- Split the backtest into 10 chunks; 10,000 Monte Carlo shuffles.
- These are his reference thresholds, not statistical laws.

---

## 2. The long setup as one mechanical sequence (baseline candidate, for review)

For each Globex session *s* with the completed profile of session *s−1*:

1. **Trend.** At each 15-minute bar close, test R-TR-1 using the developing profile of *s* up to that bar against the completed profile of *s−1*.
2. **Structure.** Keep the trailing MS low (R-MS-2/3/4) and MS high (R-MS-7). Both are recomputed only from completed bars.
3. **Arm.** The setup arms when the trend holds and a bar touches the previous value area (`low ≤ prev_VAH`) while the MS low is intact.
4. **Invalidate.** If the MS low breaks (wick or close variant), the setup is dead until a new structure forms.
5. **Initial trigger.** All of the following on one bar:
   - R-TG-1: takes out the previous high and closes above it;
   - R-TG-4: close − previous high ≥ D_ENG;
   - R-TG-2/3: close − prev_VAH ≥ D_VA;
   - R-PE-3: falling volume or below-MA volume;
   - entry < MS high;
   - news filter, in the filtered variant only.
6. **Trade.** Enter at the close (R-EX-1). Stop at the trigger low. Target = min(2R, MS high).
7. **Continuation.** After the qualifying initial trade, repeat step 5 without the VAH requirement (it is trivially met) until the MS high is touched, then stop (R-CT-1..4).

Every candidate bar where step 5 is evaluated gets an audit row. The row records each condition's pass or fail, the raw distances and volumes, the profile snapshot ID and the structure-candle IDs.

The short setup is the provisional mirror, reported separately.

---

## 3. Unresolved settings

"Baseline (B)" is what I propose to run first, labeled B. "Variants" run as separate, pre-declared configurations; all are reported, and none is chosen on results.

| ID | Setting | Source evidence | Baseline (B) | Variants | What would resolve it |
|---|---|---|---|---|---|
| S-1 | **Value-area %** | Never stated. 70% is TradingView's SVP-HD default (judgment; to confirm in TV docs). | 70% | 68%, 80% (sensitivity only) | A frame showing his indicator settings |
| S-2 | **Session definition** | "session based" (1:01:08); NY vs London comparison (57:40). TradingView's default session for CME futures is the full Globex day (judgment; to confirm). | Globex day 18:00–17:00 ET (CME), DST-aware | RTH (regular trading hours) 09:30–16:00 ET | A frame of the profile boundaries on his NQ chart |
| S-3 | Profile row size and VA algorithm | TradingView's binning and VA expansion method are not documented in the transcript | 1 tick (0.25), expand one row at a time from the POC, larger neighbor first | 2-row (CBOT method), TradingView-like coarse rows | Match VAH/VAL to his chart frame |
| S-4 | **Trend test** | "value area is higher", "they are all above" | (a) dev VAL > prev VAH at arming | (b) higher VAH and VAL, (c) dev POC > prev VAH | Frame at 1:19:39–1:20:09 |
| S-5 | Start of the structure search | Draws from the latest impulse | (a) the latest break of structure | (b) the current down-leg | Whiteboard frames 1:13:33–1:15:55 |
| S-6 | MS invalidation break | Not stated | wick | close | Not in the source; both reported |
| S-7 | MS high definition | "same thing for highs" | mirror of S-5/R-MS-4 | (a) or (b) per R-MS-4 | Frame at 1:27:25 |
| S-8 | **NQ distance "6": points or ticks** | "6 … NASDAQ"; his chart readings 24, 3, 5, 25, and candle measures 16/56, 54/24 | **Unresolved. Run both as primary candidates.** | 6.00 pt (24 ticks); 1.50 pt (6 ticks) | Ruler frames at 1:24:43, 1:26:08 (TradingView shows both price and ticks) |
| S-9 | **Volume MA type and period** | "simply MA … 20"; later "EMA" | SMA(20) and EMA(20), two parallel B baselines | EMA(8) = C | Frame of his volume pane |
| S-10 | ATR timeframe and percentile formula | "ATR 14, percentile 200" | 15-min ATR(14), percent rank over 200 | daily ATR | Indicator name or frame |
| S-11 | BOCD freshness | No hazard, likelihood or prior given | Proxy: Adams–MacKay BOCD on the ATR-percentile series, Gaussian likelihood, constant hazard 1/100; age = bars since the most likely change point, capped at 100 | hazard 1/50, 1/200 | Indicator name |
| S-12 | Continuation overlap; re-arm after a stopped initial trade | Examples only show after-target cases | sequential (no overlap); re-arm allowed | overlap allowed; one initial attempt per setup | — |
| S-13 | News window | "during the trigger" | No filter (baseline) | ±15m, ±30m, whole day; NFP, CPI, FOMC | — |
| S-14 | NY and London session bounds | Not stated | NY 09:30–16:00 ET; London 03:00–09:30 ET (pre-NY), DST-aware | NY 08:00–17:00 ET; London 08:00–16:30 UK | — |
| S-15 | Score-1 Kelly fraction | "so less" | ⅛ (sensitivity only) | 1/10, 1/12 | — |
| S-16 | Volume used for the MA and "falling" checks | TradingView NQ1! shows front-contract volume (judgment) | Volume of the active contract | Total NQ outright volume | — |

**The single most valuable next step is calibrating against the NQ example in the video (1:19:30–1:29:13).** I can't reach YouTube from here (HTTP 429). If you can grab 4–6 frames from that stretch, ideally showing the date and time axis, the price scale, the ruler readouts and the indicator settings, I can find that exact session in the data. That would settle S-1 through S-5, S-7, S-8 and S-9 against his real levels and turn several B rules into A.

---

## 4. Data: what exists, what Databento offers, what it costs

**In the repo today:** no market data. I checked every branch on GitHub. The repo holds ingestion clients for Yahoo, OpenInsider, Zacks, X and Schwab, and nothing for futures.

**Databento facts.** All are from databento.com, read 2026-12-22.

| Item | Fact | Source |
|---|---|---|
| Dataset | GLBX.MDP3, "Available from 2010-06-06". Data before May 2017 comes from the legacy MDP 2 feed. | catalog/cme/GLBX.MDP3; docs/datasets/glbx-mdp3 |
| Trades schema | Every trade print. Includes the aggressor side (`side` = Bid for a buy aggressor, Ask for a sell aggressor). Actual exchange volume, not tick volume. | docs/schemas-and-data-formats/trades |
| Record size | TradeMsg = **48 bytes**; OHLCVMsg = 56 bytes | `databento` Python 0.93.0, `TradeMsg.size_hint` (checked here) |
| Billing | "$/GB … by the data's uncompressed size in binary encoding". Compression and file format do not change the cost. | pricing page FAQ |
| $/GB for GLBX.MDP3 trades | **Not published** on any page I could read. Only `metadata.list_unit_prices` returns it, and that needs an API key. | — |
| Plans | Usage-based (pay as you go). Standard $199/mo. Plus and Unlimited are annual contracts. | pricing page |
| Plan coverage | **Trades is an "L1" schema; Standard includes only the last 12 months of L1.** OHLCV-1m is "L0" and Standard includes 16+ years of it. | pricing page feature table |
| Free credit | $125 for new accounts, expires after 6 months | pricing page |
| Continuous symbols | `NQ.v.0` (ranked by previous day's volume), `.c.` (calendar), `.n.` (open interest). Prices are **unadjusted**. | docs/conventions/symbology |

**Cost: I cannot give you the dollar figure yet.**
- The formula is `cost = record_count × 48 bytes ÷ 1e9 × ($/GB for trades)`.
- Both inputs need an authenticated metadata call. You declined to share the key with this session, which is fine.
- I won't substitute a guess for either number.
- Example of the size side only: each 1 million trades per day over 252 days × 5 years comes to 1.26 billion records × 48 B = 60.5 GB.

Three ways to get the exact figure:

1. **Run `quant-stack/scripts/databento_cost_check.py` on your own machine.** The key stays there.
   - It calls only `list_unit_prices`, `get_dataset_range`, `get_record_count`, `get_billable_size` and `get_cost`, and downloads no data.
   - It quotes trades and OHLCV-1m for 3 and 5 years, year by year, for two symbol sets:
     - `front2` (`NQ.v.0` + `NQ.v.1`) is the planned request;
     - `parent` (`NQ.FUT`, every outright and spread) is the upper bound.
   - Usage:
     ```bash
     pip install databento
     ```
     ```bash
     DATABENTO_API_KEY=db-... python quant-stack/scripts/databento_cost_check.py --years 5 --json nq_cost.json
     ```
2. Databento's web portal batch-download screen shows the exact price before you confirm a purchase.
3. Re-offer the key through the secure form. It would be stored on your cloud environment, not in chat or the repo.

**Plan choice to confirm once quoted (judgment).**
- If 5 years of usage-based trades costs more than about $199, one month of Standard covers the **most recent 12 months** of trades plus 16+ years of OHLCV-1m. Pay-as-you-go would then only be needed for trades older than 12 months.
- Databento does not say whether downloads within a plan's coverage are free of per-GB charges. Confirm with Databento before relying on this.
- OHLCV-1m is worth having in any case. It is a cheap cross-check and an "approximate profile" variant (Phase 12 data-resolution ablation).

**Data quality checks before any backtest.** These form the coverage report, deliverable 2.
- Gaps by session.
- Trades during the daily 17:00–18:00 ET halt (there should be none).
- Duplicate sequence numbers.
- 15-minute bars rebuilt from trades compared against Databento OHLCV-1m. Volume and high/low should match exactly per contract.
- Holiday and early-close sessions.
- Whether spread-leg prints appear on outright instruments, and how they are flagged. To check in the data; I am not assuming either way.

---

## 5. Contract-roll methodology

**Principle:** every level the strategy uses comes from the **actual contract being traded**, at its real, unadjusted prices. That includes the value area, MS high/low, trigger distances and stops. Prices are never back-adjusted. This follows the Phase 13 rule.

1. **Universe.** Request `NQ.v.0` and `NQ.v.1` trades. These are real contract prints with each instrument's own `instrument_id`. Map the IDs to symbol and expiry with the `definition` schema, so every record keeps its contract identity.
2. **Roll rule (causal, volume-based).**
   - Contract *k+1* becomes active from the start of session *s* if its volume in session *s−1* exceeded contract *k*'s.
   - That is decided from data that is already complete at the session open, so there is no lookahead.
   - It is the same rule as Databento's `.v.0`, but I recompute it myself from the two contracts' own trades, so the roll calendar is ours and reproducible.
   - Output: `roll_calendar.csv` with session date, from contract, to contract, and both volumes.
   - NQ trades quarterly (March, June, September, December) and expires on the third Friday of the contract month (CME specification). The volume crossover typically comes in the week before expiry. Our calendar will show the actual dates.
3. **The roll session.** "Previous session VAH/VAL" for the first session on contract *k+1* is computed from **contract k+1's own trades** in session *s−1*. It traded then, at lower volume.
   - Variant (sensitivity): contract *k*'s profile shifted by the observed calendar spread.
   - Its thin-volume flag is logged.
4. **Setups do not survive a roll.** An armed setup is dropped at the roll boundary, because its structure levels belong to the old contract. Trades are 15-minute momentum trades, normally closed long before a roll. Any position still open at the roll is closed at the session boundary and flagged.
5. **Rolling indicators across the roll.**
   - ATR(14) and its 200-bar percentile: price levels jump at the roll, so the true range of the first bar after a roll uses the new contract's own previous close. For the lookback, the new contract's pre-roll bars are used where it has complete bars; otherwise the indicator is marked "warm-up" and the trade is flagged.
   - Volume MA (S-16): active-contract volume, which matches what a TradingView NQ1! chart shows (judgment). The variant is total NQ outright volume.
6. **Costs.** Per contract per side: commission and exchange fees (configurable; the CME fee schedule is cited at build time) plus slippage in ticks. NQ tick = 0.25 index points = $5.00; 1 point = $20. MNQ = $0.50 per tick ($2 per point). CME contract specifications are to be cited in the report.

---

## 6. Exact, lookahead-free volume profiles from trades

**Session clock.** America/New_York. A Globex session runs from 18:00 ET (previous calendar day) to 17:00 ET, and is labeled by its trade date. Sunday's 18:00 open starts Monday's session. Holiday and early-close sessions come from the CME calendar and are flagged.

**Bars.** 15-minute bars built from the same trades: `[18:00, 18:15)`, … `[16:45, 17:00)`. A bar is assigned by `ts_event`, the exchange timestamp. Bars and profiles come from the same prints, so they are always consistent.

**Completed previous-session profile (S-1, S-3).**
- `vol[p] = Σ size` over trades at price p, at 1-tick resolution. Trade data makes this exact; a TradingView row is an aggregate.
- POC = argmax of vol. Tie rule (B): the price nearest the session's volume-weighted mean.
- VA: start at the POC and add the adjacent row (or, in the variant, the two-row block) with the larger volume until Σ ≥ X% of the total.
- These levels are **published only at 17:00 ET**, once the session is complete. The strategy can read them from 18:00 ET. Their availability timestamp is stored with them.

**Developing profile.**
- A histogram is updated incrementally, trade by trade, in `ts_event` order.
- At each 15-minute bar close *t*, it holds exactly the trades with `ts_event < t`. The developing POC, VAH and VAL are recomputed and **snapshotted with the timestamp `t`**.
- The trend test (R-TR-1) at bar *t* reads only that snapshot.

**Fidelity variant (Section 0.7).** A "TradingView-like" profile built from 1-minute bars of the same data, spreading each bar's volume uniformly across its high–low range in coarse rows. The study reports how often the two methods give different VAH/VAL, by how many ticks, and whether that changes signals. This is the Phase 12 data-resolution ablation.

**Diagnostics.** `profile_snapshots.parquet` holds session, bar close time, contract, total volume, POC, VAH, VAL and the method. Each trade and candidate-audit row stores the snapshot key it used, so any trade can be rebuilt from raw prints.

**Lookahead controls. Each one becomes an automated test.**
1. **Truncation invariance.** For random cut times *t*, recomputing everything from data truncated at *t* reproduces the stored snapshots, structure levels and signals up to *t* exactly. This extends the repo's existing property test, `tests/property/test_storage_lookahead.py`.
2. **Future perturbation.** Randomizing all trades after *t* changes nothing at or before *t*.
3. **Decisions only at bar close.** Signals read bar *t* after it closes. Fills use the first print after close (`ts_event ≥ t_close`), never the bar's own close price.
4. **Previous-session levels carry an availability time.** Any read before that time raises an error.
5. **Structure levels come from completed bars only.** MS high and MS low are frozen at entry. A later-forming level can never become a target.
6. **Rolling statistics are causal.** ATR percentile, BOCD, autocorrelation state, meta-score and Kelly use only prior bars or **completed prior trades**. Kelly and the "best state" choices are fitted only on the training window (walk-forward).
7. **Autocorrelation state uses the full mechanical outcome sequence,** including trades that sizing would have shrunk. Sizing never feeds back into which outcomes are observed.

---

## 7. Implementation plan (after approval). Each step ends at a review gate.

| Step | Work | Output you review |
|---|---|---|
| 1 | `ingestion/databento_client.py` (download with a cost guard), `contract_metadata`, `futures_roll_manager`, `session_manager` | Data quality and coverage report; roll calendar |
| 2 | `volume_profile` (exact plus fidelity variant), with lookahead property tests | Snapshot diagnostics; match against his NQ frame if available |
| 3 | `valid_candle_detector`, `market_structure`, `breakout_detector`, `volume_efficiency`, `entry_engine`, `trade_manager`, `continuation_engine` | Candidate audit CSV and chart diagnostics: valid and invalid candles, levels, arming, invalidation |
| 4 | Frozen baseline run at constant 1R risk, long and short separately, every pre-declared variant from Section 3 | Trade CSV, performance report, variant count logged |
| 5 | `expectancy`, `autocorrelation`, `regime_classifier` (ATR percentile and BOCD proxy), sessions | Regime, freshness, session and conditional-expectancy report with confidence intervals |
| 6 | `meta_score`, `position_sizing` (fixed fractional, full, ½ and ¼ Kelly, his schedule) with caps | Sizing comparison; how often each cap binds |
| 7 | `validation` (development / validation / untouched OOS, 10-block walk-forward), `monte_carlo` (shuffle plus block bootstrap, ≥10,000 runs), ablations | Walk-forward, Monte Carlo, sensitivity and ablation reports; final conclusions |

**Code location (proposal).** `quant-stack/strategies/gianluca_15m/` for strategy modules. `quant-stack/ingestion/databento_client.py` for data. Raw data under the repo's existing point-in-time storage (`storage/`), never committed to git.

**Data split.** Chosen only after seeing actual coverage. If 5 years are available, a natural split is the first 3 years for development, year 4 for validation, and year 5 untouched OOS. The split will be fixed in a pre-registration file before step 4 runs.

**Multiple testing (judgment).** Section 3 alone produces 3 (S-4) × 2 (S-6) × 2 (S-8) × 2 (S-9) × 2 (R-MS-4) = 48 baseline-candidate cells per side, before any sensitivity variants. Every cell is reported. Selection bias is handled with a PBO / deflated-Sharpe adjustment, not by picking the best cell.

---

## 8. What I need from you to proceed

1. **Approve or correct the rulebook,** especially R-MS-4 (which low), R-TG-3/4 (both distances), the volume MA candidates, and the baselines in Section 3.
2. **Optional but high value:** frames from 1:19:30–1:29:13, for the Section 3 calibration.
3. **Cost quote:** run the cost script locally and paste the output (it contains no secrets), or use one of the other two routes in Section 4.
4. **Commission and fee assumptions** for NQ/MNQ at your FCM (futures broker), or approval to use CME's published fees plus a stated commission.

---

## 9. Presenter's claimed results (reference only, NOT verified)

| Claim | Timestamp |
|---|---|
| Robbins World Cup: Q2 2026 1st place with +104%, Q4 2025 1st with +58%, Q3 2026 leading with +254% (stated by the host) | 2:40–3:07 |
| About half of his competition profit came from the risk model, not the strategy | 11:14–11:31 |
| Positive expectancy "over the last three years of data" | 1:16:52 |
| 147R in two years; Sharpe 2.2 overall vs 2.05 over the rolling 60 trades (−7%); expectancy 0.20 vs 0.17 over the rolling 60 | 1:29:30–1:30:34 |
| Autocorrelation "memory strength 7.9"; P(win \| previous win) = 52.5% | 1:35:28–1:35:49 |
| Monte Carlo: 41 of 10,000 shuffles lose money; worst −15R | 1:37:43–1:38:18 |

These are stated figures from third-party software he demonstrated, with an undisclosed cost model ("approximation of slippage, cost, swap"). They are targets to compare against, not evidence the edge exists.
