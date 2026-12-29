# Pre-registration: drift control and exit variants for the trend-following momentum strategy

**Written:** 2026-12-29, before any run of this test. The code and this file are committed together, before results.

**Base strategy:** `PREREGISTRATION_MOMENTUM.md`.
- Two consecutive same-direction 15m bars, each with a body ≥ 60 ticks.
- Entry at the next 1-minute open plus 1 tick.
- Stop at the first bar's far extreme.
- No pyramiding.

**Data, split and costs:** same as before. In-sample (IS) is before 2022-05-20; out-of-sample (OOS) is from that date.

**Code:** `strategies/gianluca_15m/exits.py`.

**Why this test:** the user asked whether the edge is bigger than the earlier estimate. Two open questions:
1. How much of the long-side result is just NQ drifting up? So far drift has only been estimated (~0.02R per trade); this test measures it.
2. Is the fixed 1.5R target cutting trends short? Trades still open at the session close averaged +0.25R.

## Exit variants

All variants keep the same initial stop. A stop or session exit pays 1 tick of slippage; a target fills at its price after a 1-tick trade-through.

| Code | Rule | Category |
|---|---|---|
| `T1.5` | Fixed 1.5R target (his rule; baseline) | A |
| `T2` | Fixed 2R target | C |
| `T3` | Fixed 3R target | C |
| `HC` | No target; exit at stop or at the session's last 1-minute close | C |
| `TR60` | No target. After each completed 15m bar in the trade direction with a body ≥ 60 ticks, move the stop to that bar's far extreme (the same ratchet as the pyramid rule, without adding) | B (from his "move the stop" rule) |
| `TRbar` | No target. After every completed 15m bar, move the stop to that bar's far extreme if it tightens the stop | C |

Stops only ever tighten. A gap through the stop fills at the next minute's open.

## Grid

- 2 sides × 3 trend filters (`none`, `struct`, `va_b`; candle-VA off) × 6 exits = **36 cells**.
- **Primary family:** long side, 18 cells.
- `va_a` is left out because it already showed overfitting in the momentum test.

## Drift control (placebo trades)

Each real trade is copied with a random entry and with the same stop distance in points and the same exit rule. Two controls, each run with **200 draws** (random seed 20261229):

- **C1, random day, same clock time:** a session drawn at random from the same contract window, entered at the same offset from session open as the real trade.
  - It keeps drift, time of day and risk geometry, and removes the trigger.
  - **Trigger alpha = real mean R − C1 mean R.**
- **C2, same day, random time:** a random completed 15m bar close in the same session.
  - It keeps day selection (trend days), and removes intraday timing.

**Reported per cell and control:**
- the control mean R;
- the 5th–95th percentile range of the 200 draw means;
- the one-sided p-value: the share of draws whose mean is at or above the real mean.

## Decision rule

The same 7 checks as before:
1. OOS n ≥ 100;
2. OOS 95% CI above 0;
3. IS expectancy above 0;
4. OOS expectancy at least half of IS;
5. OOS expectancy still above 0 with the top 1% of trades removed;
6. OOS expectancy above 0 at 2 ticks of slippage;
7. OOS |t| above the Bonferroni bar for **36 tests: 3.20** (18 primary tests: 2.99).

**A cell counts as an edge only if it passes all 7 checks AND beats control C1, with the full-period real mean above the 95th percentile of C1 draws (p < 0.05).** Otherwise the result is reported as no confirmed edge.

Every cell is reported, and none is presented as "his" strategy except `T1.5`.
