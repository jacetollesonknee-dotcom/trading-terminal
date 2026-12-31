# Setup-quality sizing: results

**Internal research only. Not advice.**
**Pre-registration:** `PREREGISTRATION_SIZING.md`, committed (1efd419) before the run.
- One code bug was fixed after the first launch crashed before producing any output: the size weights were a pandas Series, and positional indexing failed. No rule changed.

**Raw outputs:** `results/sizing_nq_fut_hf/`.

**Base trades:** strategy A, n = 1,084. Long only; consolidation zone, window of 6 bars; 3R target.

**Alpha** is each trade's R minus the average of 100 random-entry copies of it: same clock time on a random day, same stop distance and exit.

## Conclusion

**Sizing by setup does not help.** All three rules fail the pre-registered test. **Flat 0.5% risk on every signal stays the rule.**

Each rule was rescaled to the same average risk as flat sizing. On that basis, every rule has a *lower* Sharpe ratio out of sample than flat sizing, and two of them have larger drawdowns.

| Rule (risk more when…) | Tagged-minus-untagged alpha, IS | Same, OOS (95% CI) | OOS Sharpe per trade: sized vs flat | Max drawdown: sized vs flat |
|---|---|---|---|---|
| S1: session value area shifted up (2×) | +0.150R | −0.019R (−0.24 to +0.20) | 0.075 vs 0.078 | 22.8R vs 17.8R |
| S2: both candles ≥ 1.5× ATR (2×) | +0.019R | −0.095R (−0.33 to +0.15) | 0.070 vs 0.078 | 16.7R vs 17.8R |
| S3: 1 / 2 / 3 units by number of tags | +0.123R | −0.122R (−0.34 to +0.09) | 0.070 vs 0.078 | 21.1R vs 17.8R |

## Alpha by setup group

Columns are n trades and mean alpha (R per trade).

| Group | Full period | IS | OOS |
|---|---|---|---|
| Neither tag | 530, +0.109 | 258, +0.082 | 272, **+0.134** |
| Value area only | 371, +0.107 | 151, +0.233 | 220, +0.021 |
| Strong candles only | 94, −0.084 | 45, +0.089 | 49, **−0.243** |
| Both | 89, +0.221 | 38, +0.236 | 51, +0.210 |

## Read

- **Big trigger candles are not better.** Out of sample, "strong only" trades were the worst group. The likely reason: an outsized push often exhausts the move.
- **The value-area tag looked great before 2022 (+0.23R) and faded after it (+0.02R).** That is the pattern of an in-sample fluke, or of an edge that has faded. Sizing up on it would have cost money.
- **"Both" is positive in both periods (+0.24 / +0.21R), but n = 38 and 51 is anecdote-sized.** Standard errors are about 0.16R. Log it as a forward-test observation, not a sizing rule.
- **Overall: the plain signal is the edge.** Treat every valid signal the same. Bigger bets on "better-looking" setups just add noise.
