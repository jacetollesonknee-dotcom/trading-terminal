# Strategy A on ES (S&P 500 futures): results

**Internal research only. Not advice.**
**Pre-registration:** `PREREGISTRATION_ES.md`, committed (4b823e7) before the run.
**Raw outputs:** `results/es_test/`.
**Data:** Hugging Face `msj-21/es-futures-1m`. No licence is stated. 2020-11-17 to 2024-07-19, 502 sessions, with calendar gaps.

## Verdict: **contradicts**, the pre-registered outcome

**Strategy A shows no edge on ES.** Its rules were frozen from NQ, and the threshold was scaled to 13 ticks by bar size alone.

| Cell | Trades | R per trade | 95% CI | Random entry | **Alpha** | p (random ≥ real) | At 2 ticks slippage |
|---|---|---|---|---|---|---|---|
| **A, primary** (consolidation zone, 3R) | 347 | −0.013 | −0.143 to +0.124 | −0.011 | **−0.002** | 0.51 | −0.039 |
| B (session value-area shift, 1.5R) | 280 | −0.018 | −0.145 to +0.105 | −0.020 | +0.002 | 0.48 | −0.066 |
| Base trigger, no filter, 1.5R | 712 | +0.018 | −0.060 to +0.097 | −0.032 | +0.050 | 0.095 | −0.018 |
| A with unscaled 60 ticks | 13 | −0.182 | n < 30, anecdote | | | | |
| A, short side | 411 | −0.029 | −0.158 to +0.102 | −0.039 | +0.010 | 0.43 | −0.058 |

**By year, strategy A on ES:** 2021 −0.11R · 2022 −0.06 · 2023 +0.02 · 2024 +0.08.

## The key comparison: NQ on the same days

Over the same window and the **same 278 sessions that the ES data covers**, NQ strategy A made:
- **+0.238R per trade;**
- **alpha +0.185R** over random entry (standard error 0.083).

ES made about 0 on those same days.

**What this means:**
- The NQ edge is **not a general index-futures momentum effect.** If it were, ES, which trades the same stocks' direction at about 0.9 correlation, should show at least part of it.
- Two explanations are left:
  1. **It is specific to NQ.** NQ is a more momentum-driven, tech-heavy, retail-chased contract, and that could make the effect real but narrow.
  2. **It is luck in NQ.** That is consistent with the earlier finding that no NQ cell cleared the multiple-testing bar.
- This test can't tell them apart. **It does lower my confidence in the NQ edge from moderate to low–moderate.**

## What changes

- **Don't add ES.** There is no edge to diversify into.
- **The NQ forward test matters more now.** Fresh NQ data is the only thing that separates "real but NQ-specific" from "luck".
- **Keep size at the minimum** (1 MNQ per signal) until about 100–200 forward trades are in.
- **Tighter kill rule:** stop if the average after 100 live trades is at or below 0.
