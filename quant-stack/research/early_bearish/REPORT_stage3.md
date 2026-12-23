# Stage 3: breadth and credit at 3, 6 and 12 month horizons (Addendum B)

Internal research, not client advice. The pre-registration (PREREGISTRATION.md, Addendum B) was committed
in 9fac227 before any result was computed. Data: Yahoo daily OHLC (SPY 1993+, QQQ 1999+, sector SPDRs
1998+, RSP 2003+, HYG 2007+, IEF 2002+); FRED BAA10Y, VIXCLS and DTB3; constituent breadth from Phase 2
(2005+, survivorship-biased). Last bar: 2026-12-21. Scripts: `fetch_stage3.py`, `stage3.py`.

## Verdict
**No breadth, credit or trend state predicts lower 3 to 12 month SPY or QQQ returns.** 0 of 120 tests
pass (min BH q = 0.48). Confidence is high that there is no large effect. Effects smaller than about 16 pp a
year cannot be ruled out, because the test lacks the power to see them (see Power).
**What these states do predict is risk.** Forward 20-day realized volatility runs at roughly twice its
OFF-state level, and forward drawdowns are deeper. This is volatility clustering, not a return signal. It
was not a pre-registered pass criterion, so treat it as exploratory.

## Pre-registered tests
| Check | Result |
|---|---|
| Tests (15 states x 2 targets x h = 20/63/126/252) | 120 |
| Raw one-sided p < 0.05 (bearish) | 5 (null expects 6.0) |
| p > 0.95 (state ON → *higher* returns) | 9 |
| BH q < 0.10 (criterion 1) | **0** (min q 0.48) |
| Same sign in both halves (criterion 2) | 11, but none also pass criterion 1 |
| Raw conditional mean < 0 (needed for a short or put trade) | 2 of 120 (B4 at h = 20 only) |
| Episode-level tests, p < 0.05 | 0 |
| Walk-forward, OOS 2003–2026 (criterion 3) | Rule Sharpe 0.565 vs SPY 0.572, p(rule better) = 0.58 → **FAIL** |

In the walk-forward, the yearly re-selection picked something only for 2009: C2, C3 and R1, chosen on data
that included the GFC. In every other year nothing survived BH on prior data, so the rule sat in SPY 98% of
the time.

## SPY 12-month (h = 252) state tests
| State | Since | % days ON | SPY 12m fwd, ON | OFF | ON − OFF | 90% CI | Episodes |
|---|---|---|---|---|---|---|---|
| B1 % of members >200d < 50 | 2005 | 23% | +11.2% | +10.1% | +1.1 pp | [−9.3, +12.5] | 11 |
| B3 A/D line < 200d SMA | 2005 | 14% | +7.6% | +10.7% | −3.1 pp | [−17.6, +11.5] | 10 |
| B5 sectors >200d < 50% | 1999 | 26% | +9.4% | +7.2% | +2.2 pp | [−4.6, +9.4] | 15 |
| B7 RSP/SPY < 200d SMA | 2004 | 50% | +11.1% | +9.1% | +2.0 pp | [−3.9, +6.9] | 10 |
| C1 BAA10Y +50 bp in 63d | 1993 | 6% | +7.8% | +10.3% | −2.5 pp | [−16.1, +11.0] | 12 |
| C2 BAA10Y > 252d SMA | 1994 | 45% | +8.1% | +12.3% | −4.2 pp | [−10.8, +2.0] | 15 |
| C4 HYG/IEF < 200d SMA | 2008 | 48% | +11.0% | +12.6% | −1.7 pp | [−8.4, +4.6] | 9 |
| R1 SPY < 200d SMA | 1993 | 25% | +6.8% | +11.5% | −4.8 pp | [−12.8, +4.2] | 17 |
| ref: 21 EMA < 50 SMA | 1993 | 33% | +9.2% | +10.6% | −1.5 pp | [−5.6, +2.6] | 25 |

How to read this: "ON − OFF" is how much lower (negative) or higher the following 12 months were when the state
was on. The CI is a circular block bootstrap with 252-day blocks, so overlapping windows are not counted as
independent. Every interval spans zero, most of them by a wide margin. The **mean 12-month return when the
state is ON is still positive for every state**, between +6.8% and +11.2%. Shorting or buying puts on these
states would have been betting against a positive drift (fact, from the table).
"Episodes" counts non-overlapping onsets. All are below 30, so treat them as anecdote. Full table:
`outputs/stage3_state_tests.csv`.

## What the states do forecast: risk (exploratory, not pre-registered)
| State | Fwd 20d realized vol, ON | OFF | SPY fwd 12m max DD, ON − OFF |
|---|---|---|---|
| B1 breadth <50% above 200d | 26.4% | 12.8% | −6.8 pp |
| B3 A/D < 200d | 26.9% | 14.1% | −9.6 pp |
| C1 credit +50 bp | 30.4% | 14.9% | −9.3 pp |
| R1 SPY < 200d | 23.9% | 13.4% | −7.8 pp |
| R2 VIX/VIX3M ≥ 1 | 30.7% | 14.3% | −5.8 pp |
| B4 divergence | 11.7% | 15.8% | +1.1 pp |

Mechanism (judgment): bad breadth, wide spreads and price below its 200-day are all *descriptions of a
stressed market*, and stress persists (volatility clustering). The higher volatility cuts both ways. Bear
legs and the sharpest rebounds both happen inside these states, so the mean washes out while the dispersion
doubles. That explains why defensive rules cut drawdown without improving the return per unit of risk. It
also matches Phase 2's options finding: when these states are on, implied vol is already elevated, so the
"warning" is priced into puts.

## Each state as a stand-alone defensive rule (IN-SAMPLE, descriptive)
The rule holds SPY total return, moves to T-bills while the state is ON, trades one day late, and pays 5 bp
per switch.

| State | % time out | Switches/yr | CAGR rule vs B&H | Sharpe rule vs B&H | Max DD rule vs B&H | p(Sharpe better) |
|---|---|---|---|---|---|---|
| R1 SPY < 200d (1993+) | 25% | 6.8 | 8.6% vs 10.6% | 0.54 vs 0.50 | −22% vs −55% | 0.39 |
| B7 RSP/SPY < 200d (2004+) | 50% | 6.9 | 7.4% vs 10.4% | 0.53 vs 0.53 | −22% vs −55% | 0.52 |
| C2 BAA10Y > 252d (1994+) | 45% | 5.5 | 6.9% vs 10.6% | 0.45 vs 0.50 | −23% vs −55% | 0.63 |
| B1 breadth (2005+) | 22% | 8.8 | 6.5% vs 11.0% | 0.45 vs 0.55 | −25% vs −55% | 0.73 |
| ref 21 EMA < 50 SMA (1993+) | 33% | 5.5 | 5.8% vs 10.6% | 0.33 vs 0.50 | −37% vs −55% | 0.91 |

Every rule cuts max drawdown, and every rule gives up 2 to 5 pp of CAGR. Only R1 has a higher Sharpe, and
it is not significant (p = 0.39). These numbers are in-sample, chosen with hindsight about which 15 states to
test, so they are an upper bound.
(The Phase-1 defensive rule, out-of-sample from 2012, was a different exit rule on a different sample and
does not conflict.)

## Power (stated in advance)
SPY's 12-month return SD is 16.4%, over 32 non-overlapping years (the pre-registration assumed 17% and 33).
A state that is ON 30% of the time therefore has SE(ON − OFF) ≈ 6.3 pp. That gives a minimum detectable
effect of about 16 pp a year at 80% power. For the 2005+ breadth series it is about 20 pp.
**A true 3 to 5 pp annual drag would be invisible in this data.** The null here rules out a large crash
predictor; it does not prove the effect is exactly zero. No public daily history can fix this: the binding
limit is the number of independent bear markets (about 4 since 1993).

## Caveats
- Constituent breadth (B1–B4) uses current S&P members back-filled from their add date, so it is
  survivorship-biased (Phase 2). The sector-ETF and RSP breadth (B5–B7) are point-in-time clean, and they
  show the same null.
- Yahoo prices were not cross-checked against a second vendor: Bigdata.com was out of credits, Alpha
  Vantage full history is premium-only, and Stooq was unreachable.
- The B4 divergence state (SPY near its high while fewer than half of members are above their 50d) has
  raw p = 0.005 for QQQ at 63 days. Its episode-level test has p = 0.35, though, with 12 of 15 episodes
  positive. The state-level significance comes from a few clustered days, not repeated episodes. It is also
  one of 120 tests (q = 0.48).

## Conclusion and what would change it
Per the rules, no strategy is built. The defensible use of these indicators is **risk sizing**, not
direction. Examples are volatility targeting, cutting gross exposure, and avoiding short-premium trades when
they are ON. That use would need its own pre-registered test against simple realized-vol targeting, because
trailing realized vol may already capture all of it.
This conclusion would be wrong if a future bear market produced a state with ON − OFF below −10 pp at 12
months that also held in the 1993–2004 subsample. Then the 2005+ breadth null would be a power failure,
not a true zero.
