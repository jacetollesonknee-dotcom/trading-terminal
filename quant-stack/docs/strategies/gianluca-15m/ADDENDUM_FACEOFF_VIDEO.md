# Addendum: second source — live "face-off" session (Gian Luca vs. an ex-hedge-fund manager)

**Source:** the transcript was pasted by the user on 2026-12-22 (title and URL not given). It is a promotional video for a prop firm: it has a sponsor read at 24:29, and the presenter states the strategy is "made for prop firm" (43:45).

**Scope:** this addendum is evidence only. It changes no rule in `RULEBOOK.md` and no result in `REPORT.md`.

The rule categories follow `RULEBOOK.md`:
- **A**: stated explicitly.
- **B**: strongly implied.
- **C**: inferred, or a placeholder.

Timestamps are mm:ss in that video.

## 1. This video shows a *different* strategy (trend-following momentum with pyramiding; I first mislabelled it a "scalp")

He says so repeatedly:
- "It's another strategy I need to trade" (3:40);
- "I repeat it, this is not my main strategy" (46:00);
- "This is a kind of a strategy that I use for prop" (22:35).

The main strategy (the VA-pullback, engulfing-trigger strategy in `RULEBOOK.md`) was deliberately *not* traded, because a few hours gives too few setups (0:55).

### Trend-following momentum ("prop strategy"): rules as stated

| ID | Rule | Category | Source |
|---|---|---|---|
| M-1 | Native timeframe is 15 minutes. He dropped to 5 minutes on the day only to get more trades | A | 10:22–10:34, 21:03 |
| M-2 | Precondition: an "extremely directional" session, with "actual" and "peripheral" structure aligned. He prefers waiting until they align, but traded with them misaligned at 43:00 | A (precondition); B (whether misalignment is allowed) | 10:50, 20:26, 43:00 |
| M-3 | Trigger: at least two consecutive candles in the trade direction ("10 minutes of momentum" on 5-minute bars), each at least 60 ticks (15.0 NQ points) | A (count, 60 ticks on 5-minute bars); C (the 15-minute threshold, never stated) | 12:05, 20:42–20:50, 33:36 |
| M-4 | "Value of the candle" means "how many ticks/points the candle drop". Body or high-to-low range is not specified | B (size in ticks); C (body vs range) | 12:21 |
| M-5 | Entry at the close of the second momentum candle | B | 19:00–19:10 |
| M-6 | Stop at the far extreme of the first momentum candle (its high for a short), not a structural level | A | 21:56–22:35, 38:51 |
| M-7 | Target fixed at 1.5R ("one to one to five") | A | 21:41, 22:52 |
| M-8 | Sizing: fixed dollar risk per trade ($1,000 on the day) | A | 23:18 |
| M-9 | Pyramiding: each further valid momentum candle adds size, and the stop for the whole position moves under the new candle | A | 24:00, 47:30–48:15, 52:15 |
| M-10 | A long taken "to the value-area high / level" is closed and reversed if a short trigger forms at that level | A | 49:26–50:07 |
| M-11 | The 60-tick threshold was chosen to "suit your backtest", without taking the best value | A (stated) | 12:39–12:56 |

**M-11 is a disclosed in-sample parameter choice.** The tick threshold was fitted to his own backtest, so any edge it shows is optimistic until tested out of sample.

### His own backtest of the momentum scalp (shown on screen, not verifiable)

| Claim | Value | Check (estimate, my arithmetic) |
|---|---|---|
| Expectancy | 0.12R per trade (44:35) | Implies a win rate of p = 1.12/2.5 = **44.8%**, from 1.5p − (1 − p) = 0.12 |
| Chance of being at a loss after 100 trades | 16% (45:50) | Per-trade SD = 2.5·√(0.448·0.552) = 1.243R. After 100 trades: mean 12R, SD 12.4R, so P(loss) = Φ(−0.97) = **16.6%**. **Consistent with his claim** |
| "Best luck made 40R, we made 50R, so the edge is proven" | (45:00) | The simulation he compares against is not identified. If it is a random-entry null, beating its *maximum* is a valid one-sided test. If it is a reshuffle of his own trades, it is not a test of edge at all. **Unclear** |
| "Losing 46 trades: 2.3%" | (46:00) | Garbled in the transcript; not interpretable |
| Net return 59.8% at 1% risk per trade | (45:08) | He himself calls these figures "unrealistic because we don't have so many samples" |
| Beats the benchmark? | "On a risk-adjusted basis I don't think this strategy will beat the benchmark" (46:33–46:43) | **His own admission.** Its claimed value is the prop-firm payout structure, not edge over buy-and-hold |

Commissions and slippage were not mentioned for this backtest.

**Cost sensitivity (estimate).** NQ round-trip costs of about 0.7 points (as in `REPORT.md`), against a stop of at least 15 points, cost at most ≈0.05R per trade. That would cut 0.12R to roughly 0.07R or less net, before any out-of-sample decay.

### His variance rule: "uncertainty = 1/√N"

He uses ±1/√N as the swing in win rate after N trades: ±31.6% at N = 10 and ±3.2% at N = 1,000 (25:40–27:44).

- **Fact:** the 95% margin of error for a proportion is 1.96·√(p(1−p)/N). At p = 0.5 that is ≈ 0.98/√N, so **1/√N is a valid conservative 95% rule of thumb.** His 57–63% band at N = 1,000 is right.
- **What it leaves out** (judgment, and also the other trader's point at 27:56):
  - It assumes trades are independent and the edge is stationary.
  - It ignores costs.
  - It ignores that the *backtest* win rate is itself an estimate carrying the same error, plus selection bias from choosing the threshold (M-11).
- **Worked example.** At his own example, a 60% win rate at 1:1, the band at N = 100 is ±10%, i.e. a 50–70% win rate. The lower bound is breakeven before costs. So 100 trades do *not* establish that edge with 95% confidence, contrary to "the minimum level … is 100 trades" (31:53).

## 2. What it adds to the *main* strategy (RULEBOOK.md)

| Point | Evidence | Effect on RULEBOOK.md |
|---|---|---|
| **Valid candle**: body larger than the longest wick | "a candle has a body larger than the longest wick" (41:29–41:51) | Confirms R-MS valid-candle definition. **A**, unchanged |
| **Structure has two layers, "actual" and "peripheral"**. A zone is a consolidation containing **three valid candles of the opposite colour** (three green for a short). Its break defines structure. The "peripheral" zone is the next such zone further back | 11:05, 41:13–42:23 | **New.** The main transcript's structure (R-MS-2/3) uses the closest valid opposite candle, not a three-candle zone. Unknown whether the main strategy also uses the three-candle zone and two layers. **B/C, unresolved (new S-17)**. Not tested |
| **Breakout validation**: "see if the value of the candle drop below" the level; the second candle did | 40:40–40:54 | Ambiguous ("value" may mean the close, or the candle's own value area). **C** |
| **Units: he measures candles in ticks** ("39 ticks", "26 tick", "60 tick") | 20:42, 33:36, 46:51 | Weak evidence for the **6 ticks = 1.5 points** reading of S-8. Both readings were tested and **neither shows an edge**, so the conclusion is unchanged |
| **15 minutes is his native timeframe** | 10:22 | Confirms R-TF. **A** |
| Volume profile used "to make a clear execution of the bias"; value area "creating inside" the broken level is treated as confirmation | 2:47, 9:45 | Consistent with R-VP. No new testable rule |
| Discretion on the day: "if I don't get enough sample, I will … use my discretion" | 4:03, 10:34 | His live trading is not purely mechanical. That limits how far any mechanical backtest can represent his results |

## 3. Does this change the conclusion in REPORT.md?

**No.** The conclusion is unchanged: no evidence of an edge in the main strategy, as reconstructed and net of costs, on 2015–2025 NQ data.

1. The video describes a different strategy, not the one tested.
2. Its only clarification relevant to an unresolved setting (ticks vs points, S-8) points to a reading that was already tested and failed.
3. The presenter's own numbers for his *prop* strategy are modest:
   - 0.12R gross, about 45% win rate, a 16% chance of being down after 100 trades;
   - by his own statement, it does not beat the benchmark risk-adjusted.

   That is consistent with, not contrary to, our finding of a near-zero edge.

**Not done yet:** the momentum scalp (M-1 to M-11) can be tested on the same free data at $0. It would need its own pre-registration. The open choices are:
- body vs high-to-low range (M-4);
- the 15-minute threshold (M-3; 60 ticks only was given for 5-minute bars);
- whether actual/peripheral alignment is required (M-2);
- pyramiding on or off (M-9).
