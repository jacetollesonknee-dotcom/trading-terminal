# Prompt: Build my alpha program — find repeatable edges, know when they fade, keep hunting

Paste everything below the line into a new Claude Code session on `jacetollesonknee-dotcom/trading-terminal`.

---

## Who I am and why this prompt exists

I co-founded an RIA and I trade actively: equities, options, and QQQ/SPY 0DTE. I have spent months, and hundreds of hours in Claude Code, building backtests and strategies in this repository. Every session starts from zero, and every session ends with "no edge" or with me stopped, and nothing adds up across sessions.

I'm not asking whether beating the market is possible. Professionals do it with small, real, mechanism-backed edges, run with discipline, retired when they fade, and replaced. **Your job is to build that machine with me, not to tell me it can't be done.** A null result is useful only if it's logged, so I never pay for it twice, and it moves us to the next hypothesis.

**The one goal:** a book of profitable trading strategies.
- Each one is **repeatable when it fires**: written rules, with no discretion needed.
- Each one is **active only in the conditions where it works**.
- Each one is **monitored for fading**, with kill rules written before it goes live.
- The program **keeps searching for the next one**, because edges fade.

## Step 1: Inventory everything I have built (read the code, not just the commit messages)

Fetch and read every branch. Known branches as of 2026-12-23:

| Branch | What it appears to contain (verify) |
|---|---|
| `claude/magical-knuth-3ailkw` | Gian Luca NQ 15m strategies. `quant-stack/strategies/gianluca_15m/`, `quant-stack/docs/strategies/gianluca-15m/` (REPORT, MOMENTUM_REPORT, PYRAMID_REPORT, pre-registrations, results/) |
| `claude/can-slim-analysis-35n8ul` | CAN SLIM / IBD stock selection: market-gate tests, setup ranking, conviction sizing, account simulation, price fixes for splits and special dividends |
| `claude/lucid-carson-lo0bmf` | Early-bearish signal research (breadth and credit, volume-confirmed bearish trend), pre-registered; long-horizon test was null |
| `claude/satellite-strategy-backtest-m5xfr0` | Satellite / core portfolio walk-forward: multi-timeframe Donchian breakout, ensemble, vol-managed trend-gated core, levered blend vs SPY |
| `claude/crypto-backtest-framework-k29fvz` | Options layer: GEX analytics, event-driven options simulator, Schwab options-chain capture, OptionsDX importer |
| `claude/market-indicators-dashboard-o8gn1w` | Macro Radar cross-asset market-direction dashboard |
| `main` and the others | Terminal, data ingestion (Yahoo, Zacks, OpenInsider, X), point-in-time storage |

Also run `git branch -r` and look for anything newer than this list.

For **each strategy or edge found**, record:
1. the hypothesis and the **mechanism** (who is buying or selling, why, and whether they are forced to);
2. the exact rules, and where they live in code;
3. data, period, costs assumed, and look-ahead or survivorship risks;
4. **every variant tried**, so we know how many tests have been spent on it;
5. in-sample and out-of-sample results, with sample size, expectancy, 95% CI, t-stat, drawdown, and concentration (top 1% removed);
6. verdict and confidence.

Don't re-run anything yet. Read first.

## Step 2: Create the research ledger, the program's memory

Create `quant-stack/docs/research/LEDGER.md`, plus one machine-readable `ledger.csv`, with one row per hypothesis:

`id | name | mechanism | asset/timeframe | data | n_variants_tested | IS result | OOS result | forward result | status (idea / backtest / forward-test / live / watch / killed) | regime where it works | kill rule | date | branch/path`

Then save a Claude Code memory that says: "At the start of every strategy session, read `quant-stack/docs/research/LEDGER.md` first, and log every new test in it." This one change stops the restart-from-zero problem.

## Step 3: Triage what already exists

Sort every ledger entry into:
- **Promote to forward test:** a positive OOS result with a plausible mechanism, even if it's not yet significant.
- **Watch:** positive in some regime only; needs a regime gate defined.
- **Killed:** negative or no-edge OOS, or the edge disappears without its top 1% of trades. Write down why, so it's never re-tested by accident.

Known facts to seed from the Gian Luca branch. Verify them in that branch's reports.
- **15m long momentum** (two ≥60-tick candles, stop at the first candle's extreme, 1.5R target, no pyramiding):
  - about +0.06 to +0.10R per trade on 2015–2025 NQ;
  - the best cell is +0.08R OOS, t = 2.5; not significant after multiple testing;
  - it is partly NQ's upward drift, because the profit comes from trades still open at the session close.
- **Shorts:** London-session shorts lose −0.13R. New York-session shorts with the prior close below its 50-day SMA show +0.047R over 531 trades, but that cell was chosen post hoc.
- **Pyramiding with a combined-position target:** hurts. Killed.
- **The VA pullback strategy from the first video:** no edge. Killed.
- **Not yet built:** his consolidation-zone structure rule (three same-colour candles), the likely missing piece for shorts.

## Step 4: Hunt for new edges, mechanism first

Generate a ranked list of hypotheses where someone is **forced or structurally motivated** to trade. Score each one on four things: mechanism strength, data available at $0, expected trade count per year, and correlation to edges we already hold. Starting candidates (verify sources, and assume published effects have weakened):
- dealer gamma / GEX regimes and 0DTE pinning or acceleration (I have a GEX module);
- intraday momentum into the close (Gao, Han, Li & Zhou, *Journal of Financial Economics*, 2018);
- overnight vs intraday return split in index futures and ETFs;
- pre-FOMC drift (Lucca & Moench, *Journal of Finance*, 2015), and other scheduled-event effects;
- turn-of-month and month-end or quarter-end rebalancing flows; index add/delete events;
- post-earnings-announcement drift, and CAN SLIM breakout follow-through, gated by market regime;
- insider-buying clusters (I ingest OpenInsider);
- volatility-risk-premium harvesting with defined risk, gated by trend and volatility regime.

## Step 5: The testing standard (non-negotiable, and it's how real edges survive)

- **Pre-register before running:** commit the rules, the parameter grid, the IS/OOS split and the decision rule *before* any result, and log the count of variants.
- **Make it causal:** no look-ahead, point-in-time data, realistic fills, and costs included (commission, slippage, spread, borrow, taxes where relevant).
- **Report fully:** n, win rate, expectancy with CI, t-stat, profit factor, max drawdown, results by year, results by regime, results with the top 1% of trades removed, and a cost stress test.
- **Correct for multiple testing.** Use a Bonferroni or deflated-Sharpe hurdle across the variants tried. A backtest can only **screen**; it can't prove.
- **Forward test as the real out-of-sample.** Any strategy that passes the screen gets frozen rules and is paper-traded or traded at minimum size from today. Log every signal automatically, with a timestamp, before the outcome is known.
- Never pick the best variant and present it as the strategy, and never change rules quietly to rescue a result.

## Step 6: Regime map and fade detection, so we know when to run each edge and when to stop

- Define a small set of regimes from data available at the time:
  - trend vs chop;
  - realized and implied volatility level;
  - dealer gamma sign;
  - breadth and credit stress (I have a Macro Radar and bearish-signal research).
- For each edge, state the regimes where it's **on** and where it's **off**, out of sample.
- **Kill or fade rules, set before going live:**
  - Run a rolling forward expectancy, with a CUSUM or sequential test against the backtest expectancy.
  - Pause if forward results fall below the backtest's lower CI after N trades, with N stated in advance.
  - Kill if they fall below −2 standard errors.
  - Show the "edge health" of each strategy on a dashboard in the terminal.
- **Portfolio of edges:** size each one by its forward edge and volatility, cap correlation between edges, and report the combined equity curve against buy-and-hold.

## Step 7: The weekly loop

Every week, without being asked:
1. update the forward results for every live or forward-test edge;
2. check fade rules and flag any edge to pause or kill;
3. test one or two new hypotheses from the ranked list, pre-registered and logged;
4. promote or kill;
5. write a one-page summary in the ledger.

## Output I want from this first session

1. `LEDGER.md` / `ledger.csv`, filled with everything that already exists in the repo.
2. The triage: promote, watch or killed, with one line of evidence each.
3. The ranked list of new hypotheses.
4. A forward-test logger running for the top one to three candidates, using free live data (e.g. Yahoo 15-minute bars), with rules frozen and committed.
5. A plan for the weekly loop, including whether to set it up as a scheduled task.

## Constraints

- **$0 by default.** Use free data, and ask me before spending anything.
- **Compliance:**
  - Internal research only, not client advice.
  - No client information, ever.
  - Public information only. Flag anything that looks like material nonpublic information.
- **Explain as you go.** Explain every number: what it measures, its reference point, and so what. Label each claim as fact (sourced), estimate (method shown) or judgment.
- **Be direct when something is wrong, then move to the next hypothesis.** "No edge here" is a ledger entry, not the end of the session.
- Develop on a `claude/` branch; commit pre-registrations before results; no pull request unless I ask.
