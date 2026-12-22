# Pre-registration: zero-cost edge test (written before any full-grid result was run)

**Date:** 2026-12-22. **Rules source:** `RULEBOOK.md` (A/B/C labels unchanged).
**Code:** `quant-stack/strategies/gianluca_15m/`.

**What was run before this file was written** (no full grid had been run):
- A smoke test of 4 configurations on NQZ26, used to confirm the engine executes.
- An audit of 6 trades, used to find bugs.

Both are disclosed here. The audit found two problems, and the fixes are listed in section 2.

## 1. Data (all free; no purchase)

| Dataset key | What it is | Volume | Use |
|---|---|---|---|
| `nq_fut_firstrate` | NQZ26 single contract, 1-minute, FirstRate free sample. Front-month window: sessions 2026-09-14 to 2026-12-10 (about 63 sessions) | CME exchange volume | Only genuine-NQ test. Too short to establish an edge on its own. |
| `nq_fut_yahoo` | NQ=F continuous, 5-minute, last ~60 days, unadjusted. Includes the December 2026 roll | CME volume (Yahoo) | Cross-check of the above |
| `ndx_cfd_dukascopy` | USATECHIDXUSD Nasdaq-100 CFD, 1-minute BID, newest-first download. Coverage = whatever the rate-limited free feed delivers | **Dukascopy tick volume, not exchange volume** | Only multi-year sample. A proxy instrument. |

## 2. Interpretations fixed in code, in addition to RULEBOOK.md

**R-VP-3b (B) — the pullback must come from beyond the value area.**
- Source: "The price comes here **back** into the value area of the previous session" (1:02:29).
- Rule: a long setup arms only after some earlier bar **in the same session** closed above the previous-session VAH, and a later bar then touches VAH or lower. Shorts mirror this.
- Why: added after the audit found the session's opening bar being treated as a "pullback".

**Structure state machine (B; implements R-MS-2/3/7).**
- A break of structure up happens when a bar closes above the reference high. The reference high is the running maximum high since the last break up while the trend is up, or the short-side structure high H while the trend is down.
- At a break up, the engine scans backward from the previous bar to the closest valid bearish candle k. Then the long structure low is:
  - "4a": L = low[k];
  - "4b": L = min(low[k..t]).
- A close below L is a break down. Shorts mirror all of this.
- The MS high (long target) is the running maximum high since the last break up, frozen when the setup arms.

**Setup lifecycle (B).**
- At most one setup per side per session, armed at the first qualifying touch.
- The setup ends at any of: structure invalidation (wick or close variant), the MS target being touched, or the session end.
- An open trade at session end exits at the last 1-minute close.
- Trades are sequential, never overlapping. After a stop-out the setup stays armed and the next trade is another "initial" one. After a target hit, the next trade is a "continuation".
- Continuations do not need the VA distance, only a close beyond the VA level.

**Fills and exits (assumptions).**
- Entry: the first 1-minute open after the trigger bar closes, plus 1 tick of slippage.
- Stop: a fill at the stop or at a worse gap-open, plus 1 tick of slippage.
- Target: a limit order that fills only if price trades 1 tick through the target, with no slippage.
- If stop and target fall inside the same 1-minute bar, the stop is assumed to fill first.
- Commission plus fees: 0.225 index points per round turn (about $4.50 per NQ contract, an assumption).
- Cost stress tests: 0 and 2 ticks of slippage.

**Volume moving average.** SMA(20) or EMA(20) of 15-minute volume, including the current bar. "Falling volume" means volume below the immediately preceding bar's volume.

**ATR percentile.** Wilder ATR(14) on 15-minute bars, percent rank over the last 200 bars.

**Value area.** 70%, 1-tick rows, built from bars: each source bar's volume is spread uniformly from its low to its high. **Labelled approximate.**

## 3. Variants. Every one is run and reported; none is selected

The full grid has 768 configurations per dataset:

| Dimension | Values |
|---|---|
| side | long, short |
| MS level (R-MS-4) | 4a, 4b |
| invalidation (S-6) | wick, close |
| distance rule | both, VA only, engulf only |
| distance (S-8) | 6.0 points, 1.5 points |
| volume MA (S-9) | SMA20, EMA20 |
| trend test (S-4) | a, b |
| profile | P1m, P15m |
| continuation | on, off |

**Reference cells** (the rulebook-baseline family, decided now): invalidation = wick, distance rule = both, trend test = a, profile = P1m, continuation = on, crossed with:
- side: long, short;
- MS level: 4a, 4b;
- volume MA: SMA20, EMA20;
- distance: 6.0 points, 1.5 points.

That gives 16 cells. None of them is "the original": the S-8 units and R-MS-4 remain unresolved.

## 4. Chronological split

Within each dataset, the sessions are ordered by date. The first 70% are in-sample (IS) and the last 30% are out-of-sample (OOS). No parameter is fitted on either period, because the rules are fixed reconstructions. The split exists to measure stability and degradation. No random shuffling is used for validation.

## 5. Decision rule, written before seeing results

**A cell counts as "evidence of an edge"** only if all of the following hold:
1. OOS n ≥ 30.
2. OOS net expectancy > 0, with the 95% bootstrap CI excluding 0.
3. IS net expectancy > 0.
4. OOS expectancy is at least 50% of IS expectancy (the presenter's own threshold, 20:56).
5. It still holds after removing the 5 best trades.
6. Net expectancy stays > 0 at 2 ticks of slippage.

**Multiple-testing correction.** Across the 16 reference cells, the OOS t-statistic must exceed the Bonferroni critical value for 16 tests (two-sided α = 0.05/16, |t| ≳ 2.96).

**Conclusions:**
- **Insufficient data**: no reference cell reaches OOS n ≥ 30 on genuine NQ data, and the proxy dataset cannot carry the conclusion alone.
- **No evidence of an edge**: enough data exists and no cell meets the criteria.
- **Evidence of an edge**: at least one reference cell meets all the criteria. Even then, the full-grid distribution is reported, so the result can be seen in context.

## 6. Not tested (no free data)

- Trade-level (exact) volume profiles.
- The news filter (no free event calendar in the repo).
- BOCD freshness, autocorrelation sizing and Kelly sizing. These are deferred: the user's instruction is to establish first whether the mechanical strategy works at all.

---

## Amendment 1 — added 2026-12-22, before any run on `nq_fut_hf`

**What I had seen first.** Before writing this amendment, I had seen the full-grid results on `nq_fut_firstrate`. Those results are 64 sessions with 1–21 trades per configuration, which is anecdotal. Nothing in them changes the rules, grid, reference cells or decision rule. This amendment only adds a dataset and fixes its roll handling.

**New primary dataset: `nq_fut_hf`.**
- Source: Hugging Face `mdelcristo/NQ-F_1min_OHLCV_Parquet` (MIT licence, free).
- Content: continuous front-month NQ, 1-minute bars, CME volume, 2015-01-01 to 2025-07-25, UTC timestamps.
- Validation against Yahoo NQ=F hourly data (5,375 overlapping hours): exact close match in 75% of hours, median |difference| 0, median volume ratio 1.00, log-volume correlation 0.95.
- Duplicates: 224 duplicated minutes (identical prices, doubled volume). The lower-volume copy is kept.

**Roll handling. Single-contract segments, implementing RULEBOOK section 5 "levels from the traded contract".**
- The vendor's roll date is undocumented and inconsistent. Detected roll gaps range from 11 days before expiry to expiry week, and some expiry weeks show collapsing volume.
- So only sessions in [previous expiry Friday + 3 days, next expiry Friday − 12 days] are used.
- Each such window is one contract. It gets its own Market, with its own profiles, structure, ATR and volume averages. No setup, trade or level crosses a window boundary.
- The first session of each window has no previous-session VA, so it cannot trade.
- Coverage: 43 windows, 2,308 of 2,728 sessions.
- Gap check inside the windows: the largest are real news gaps (April 2025 tariffs; February 2022 Russia/Ukraine; March 2020 COVID), not rolls.

**Split.** Sessions are ordered by date. The first 70% are in-sample, and the out-of-sample period starts at the session at the 70% mark (printed in `meta.json`).

**Market-regime label (C, research only).** The prior session's close versus its 20-session SMA.

**Primary status.** `nq_fut_hf` is the primary dataset for the decision rule in section 5. `nq_fut_firstrate` (genuine NQZ26 data from FirstRate, 2026) is reported as a later, independent holdout. It does not overlap in time with `nq_fut_hf`. The Dukascopy CFD download was abandoned, because the free feed throttled to about 1 file per minute and returned 503 errors.
