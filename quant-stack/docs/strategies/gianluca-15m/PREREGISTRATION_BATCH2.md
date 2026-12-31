# Pre-registration: batch 2, five new tests

**Written:** 2026-12-31, before any run. The code (`strategies/gianluca_15m/batch2.py`) and this file are committed together, before results.

**Shared setup** (same as `PREREGISTRATION_EXITS_DRIFT.md`):
- NQ 1-minute data, 43 single-contract windows.
- In-sample (IS) is before 2022-05-20; out-of-sample (OOS) is from that date.
- Costs: 1 tick of slippage per side (none on targets, which need a 1-tick trade-through) and 0.225 pt commission per round trip.

**Decision rule:**
- Strategy families 1–3 use the 7 checks from earlier tests. A cell counts as an edge only if it passes all 7 **and** beats drift control C1 (random day, same clock time, same stop, same exit; 100 draws; seed 20261231) with p < 0.05 over the full period.
- Families 4 and 5 use time-based trades with no stop. Their checks are listed with each family.
- Each family has its own Bonferroni bar. A batch-wide bar for **86 tests (|t| > 3.44)** is reported too.

**Dealer-gamma regimes (requested test 6) are not run:** no historical options open-interest data is available at $0 in this environment. OptionsDX free history needs the user's own account download. This is logged as blocked, not as a null result.

## Family 1: earlier entry (12 cells; Bonferroni |t| > 2.87)

**Why:** in the drift test, random entries on the same days as real signals made +0.27 to +0.42R, against +0.07 to +0.14R for the real trades. That suggests the two-candle trigger enters late.

**Rules:**
- **Trigger:** **one** completed 15m bar in the trade direction with a body ≥ 60 ticks.
- **Entry:** next 1-minute open plus 1 tick.
- **Stop:** that bar's far extreme.
- **Filters:** `none`, `struct`, `va_b` (as before).
- **Exits:** `T1.5`, `T3`.
- **Grid:** 2 sides × 3 filters × 2 exits.

## Family 2: volatility-scaled threshold (36 cells; Bonferroni |t| > 3.20)

**Why:** a fixed 60 ticks (15 points) ranged from 3.9× a typical 15m bar in 2017 to 0.47× in 2025. This was measured on ATR only, before looking at any returns.

**Rules:**
- **Trigger:** the original two-candle trigger, with each body ≥ **k × ATR20**.
- **ATR20:** the mean of the true range over the 20 completed bars ending at t−2, so neither trigger bar is included.
- **Grid:** k ∈ {0.75, 1.0, 1.5} × 3 filters × 2 exits (`T1.5`, `T3`) × 2 sides.

## Family 3: his consolidation-zone structure (32 cells; Bonferroni |t| > 3.16)

**Source:** face-off video 40:29–43:16, and 11:05 / 20:02–20:33.

**Rules** (implementation choices are category B/C):
- **Valid candle:** body > the longest wick (A, 41:29).
- **Zone:** three valid candles of the **opposite** colour within W consecutive completed bars: three green for a short-side zone, three red for a long-side zone (A, 41:21). W ∈ {6, 12} (C).
  - After a zone forms, the next zone of that colour must start after it ends.
- **Zone level:**
  - for a green zone, the lowest low from its first to its third valid candle;
  - for a red zone, the highest high (B).
- **Actual structure:** the most recent completed zone.
  - **Short** when the bar's close is below the most recent green zone's level.
  - **Long** when the close is above the most recent red zone's level.
- **Peripheral structure:** the next zone further back, ending before the actual zone's first bar (A, 42:00–42:15), with the same test.
- **Breakout validation** (A, 40:45–40:54, optional): the first bar that closes beyond the level, or the bar after it, must have its own value area entirely beyond the level.
- **Filter:**
  - `actual`: the actual structure is in the trade direction;
  - `aligned`: both actual and peripheral are (A, 20:26 and 43:00, his preference).
- **Trigger:** the original two ≥ 60-tick candles.
- **Grid:** 2 sides × W {6, 12} × filter {actual, aligned} × validation {off, on} × exit {`T1.5`, `T3`}.

## Family 4: intraday momentum into the close (4 cells; Bonferroni |t| > 2.50)

**Source:** Gao, Han, Li & Zhou, "Market intraday momentum", *Journal of Financial Economics* (2018).

**Times (ET):**
- **r1:** return from the prior session's 16:00 close to 10:00 ET.
- **r12:** return from 15:00 to 15:30.
- **Trade:** enter at the 15:30 open plus 1 tick, exit at the 15:59 close minus 1 tick.

**Cells:**
- `S1`: trade in the direction of r1.
- `S2`: trade only when r1 and r12 have the same sign, in that direction.
- `S3`: long only, when r1 > 0.
- `B`: benchmark, always long the last half hour.

**Results reported in:** points and basis points per trade.

**Checks:** OOS n ≥ 100; OOS mean > 0 with a 95% CI above 0; IS mean > 0; OOS mean at 2 ticks of slippage > 0; |t| above the bar; beats `B`.

## Family 5: overnight vs daytime returns (2 cells; Bonferroni |t| > 2.24)

**Sources:** Lou, Polk & Skouras, "A tug of war: overnight versus intraday expected returns", *Journal of Financial Economics* (2019); Cliff, Cooper & Gulen (2008).

**Cells:**
- `ON`: long from the 16:00 ET close to the next session's 09:30 ET open.
- `DAY`: long from 09:30 to 16:00.
- Both legs must fall inside one contract window.

**Costs:** 1 tick of slippage per side plus commission.

**Reported:** mean per day in basis points, t-stat, annualized return and Sharpe ratio, max drawdown, IS/OOS, and buy-and-hold over the same days.

**Checks:** OOS n ≥ 100; OOS CI above 0; IS > 0; |t| above the bar.

## Disclosure before commit

A smoke test of the engine was run on the last 4 contract windows (late 2024 to mid 2025, inside the OOS period), and it printed small-sample results:
- time-based cells: n = 88–172 days;
- one early-entry cell, one ATR cell and one consolidation cell, with n = 30–381 trades.

**No rule, parameter or grid value was changed after seeing them.** The grid above was fixed before the smoke test.
