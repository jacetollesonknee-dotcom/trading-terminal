# Pre-registration: trend-following momentum strategy with pyramiding

**Written:** 2026-12-22, before any pyramiding run.

**Earlier name:** this is the strategy previously called the "momentum scalp" in `PREREGISTRATION_MOMENTUM.md` and `MOMENTUM_REPORT.md`. It is renamed at the user's correction: he trades *with the established trend*, waits for the trigger, then pyramids. "Scalp" was my label, not his.

**Source:** face-off video, rules M-1 to M-10 in `ADDENDUM_FACEOFF_VIDEO.md`. Pyramiding is at 24:00, 47:30–48:29 and 52:15.

**Data, split and costs:** same as `PREREGISTRATION_MOMENTUM.md`. In-sample (IS) is sessions before 2022-05-20; out-of-sample (OOS) is from that date.

**Code:** `strategies/gianluca_15m/momentum.py`, functions `run_pyr` and `main_pyr`.

## Rules

| Rule | Implementation | Category |
|---|---|---|
| Trend | Required in the primary family. Options: `struct` (valid-candle structure trend equals the trade side), `va_a` (current session's developing VA entirely beyond the previous session's VA), `va_b` (both VA edges shifted). `none` is run only as a comparison | User's correction plus A (M-2); the specific test is B/C |
| Initial trigger | As before: two consecutive same-direction completed bars, each ≥ 60 ticks; candle size by body or by range; candle-VA check optional | A / C |
| Initial unit | Entry at the next 1-minute open after the trigger bar closes. Stop at the first trigger bar's far extreme. Size = 1R of risk: quantity = 1 / \|entry − stop\| per point | A |
| **Add (pyramid)** | While the position is open, each further **completed** bar in the trade direction with size ≥ 60 ticks adds one unit at the next 1-minute open, sized to risk 1R to the new stop | A (47:30 "if this candle is 60 tick or above, I will add size") |
| **Stop after an add** | The stop for the **whole position** moves to that add bar's far extreme: its low for longs, its high for shorts. It only ratchets in the trade direction and is never widened | A (47:36 "you'll move the stop for the whole position"); B (the ratchet) |
| **Target, variant "combined"** (primary) | After every add, the target is recomputed so that **total position P&L at the target = 1.5 × total position risk at the current stop**. If the stop already locks in profit (total risk ≤ 0), the previous target is kept | A (48:15–48:29: stop ≈ $2,000, so the target is $3,000; "it's always [1.5]") |
| Target, variant "original" | Keep the first unit's 1.5R target price unchanged | C, sensitivity check |
| Maximum adds | 10, a safety cap. The number actually used is reported | C |
| Exit | The whole position exits at stop, at target, or at the session's last 1-minute close, all units together | A / B |
| Reversal close (M-10) | Not modelled | — |
| Units | Fractional contracts, so that each add is exactly 1R. This understates the rounding effect of integer NQ contracts (MNQ makes rounding small) | C |
| Costs | Per unit: 0.225 pt commission and 1 tick of slippage on entry, divided by that unit's risk. Exit slippage of 1 tick on stop and session exits; none on targets (1-tick trade-through required) | Assumption, as before |

**Result unit:** each trade's P&L is measured in **initial R**, the risk of the first unit only. A trade with three adds that hits its target can make far more than 1.5R. A stop after adds can lose more or less than 1R, depending on where the stop has ratcheted to.

**Exposure risk:** maximum open risk is also reported, as a multiple of initial R, taken at each add.

## Grid

2 sides × 2 timeframes (15m primary, 5m) × 2 candle-size definitions × 4 trend options (struct, va_a, va_b, none) × 2 candle-VA settings × 2 target modes = **128 configurations**.

- **Primary family:** trend-filtered (struct, va_a or va_b), combined target, 15m. That is 2 × 2 × 3 × 2 = **24 cells**.
- Every configuration is reported. None is selected as "his" strategy.
- **Comparison:** the same configuration without pyramiding. These are the earlier results in `results/momentum_nq_fut_hf/`, rerun here for a like-for-like table.

## Decision rule (fixed now)

A configuration counts as evidence of an edge only if it meets all of these, as before:
1. OOS n ≥ 100.
2. OOS 95% CI of net expectancy excludes 0.
3. IS expectancy > 0.
4. OOS expectancy ≥ 50% of IS expectancy.
5. Still positive without the top 1% of trades.
6. Still positive at 2 ticks of slippage.
7. Bonferroni over **128** tests: OOS |t| > 3.55.

**Pyramiding concentrates P&L in a few long trends, so criterion 5 matters more here than before.**

**Honest limit:** this is the same 2015–2025 data on which the non-pyramided version was already examined. It is therefore not an independent confirmation, even of the earlier long-side result.
