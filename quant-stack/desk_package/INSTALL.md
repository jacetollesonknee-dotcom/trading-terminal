# CAN SLIM for the research desk

The whole CAN SLIM system as one more subagent on the desk, with its own **CAN SLIM Trades** tab on Desk Command.

## Install (paste this to the desk's Claude, in the `research-desk` folder)

> Install the CAN SLIM subagent. Clone branch `claude/can-slim-analysis-35n8ul` of `jacetollesonknee-dotcom/trading-terminal` into a temporary folder outside this project, read `quant-stack/desk_package/INSTALL.md` in it, and follow "Steps for the desk's Claude". Work on a new branch, touch nothing under PROTECTED, and show me the tab before you publish the page.

## Steps for the desk's Claude

1. **Dry run**: `python <clone>/quant-stack/desk_package/install.py --desk . --dry-run`. It lists every file outside `canslim_engine/` and any Desk Command page it finds.
2. **Install**: the same command without `--dry-run`. If it names missing Python packages, install them and run it again. It ends by building the first tab file from the scan that ships with the package.
3. **Match the desk's format**: compare `.claude/agents/canslim-momentum.md` with the other subagents and adjust its header and return format to match. Keep its rules.
4. **Decision step**: read `data/canslim/verdicts.json` wherever the desk gathers its subagents' answers. Stance, conviction, backtest record and "wrong if" are per stock.
5. **Ranker**: add a `canslim` family to `rank_flags.py` using `signed_score`, in **shadow** first (weight 0), like every new family on this desk. Raise the weight only when the desk's own measurement supports it and the operator agrees.
6. **Tab**: `python canslim_engine/patch_page.py "<Desk Command html>"`, and add `data/command/canslim.json` to the files the publish step sends. If the page's source is not in this folder, download the live page, patch that copy, and show the operator before publishing.
7. **Schedule**: in the post-close job, `python scripts/canslim_desk.py post`; then the IBD check from the subagent file; then `python scripts/canslim_desk.py tab`. In the morning job, `python scripts/canslim_desk.py morning`, which reuses last night's scan and is quick. Do this step before the board is published. Optional: a separate job before the open with `morning --full`, which rescans with futures and pre-market gaps and logs the day's paper plans.
8. **Tests**: `python -m pytest canslim_engine/tests -q`, then the desk's own tests.
9. **Prove it**: run `post` once by hand, open the tab, and check that its date matches the last close. The first scan reads thousands of company filings from the SEC at a polite pace and can take 15 minutes or more; later scans reuse them. Give the scheduled job enough time.

If the scan fails, the tab keeps the last good numbers with a red "Engine failed" line, and the script exits with code 1. The desk's other jobs should carry on.

## How the five are ranked

1. **Buy zone now**: passes every rule and is in its buy zone, with new buys allowed by the market call. Shorts sit here too, but only in a confirmed downtrend.
2. **Waiting for breakout**: passes the rules and needs the breakout.
3. **Not a buy**: the closest names that fail a rule, with the rule named. No size, conviction 0.

Inside each group: half how strong the setup is today (signals lined up out of 10), half how past setups like it did (pattern, stock type, market and signals). Small groups count for less.

What the tests say, plainly:

- On 3,020 past breakouts it had not seen, the top fifth of this ranking beat the bottom fifth by about 1.3% a trade. That leans the right way but could still be luck.
- Shorts lost 0.7% a trade on average over 16,802 past setups, before borrowing fees.

## Updating later

Pull the branch and run `install.py` again. Code and backtest results update; the desk's ledger, paper trades and IBD log are kept.

## Rules that travel with it

Research and paper trading only. O'Neil's rules are never loosened, and the engine's market call is final. A rule or signal change runs as a test version beside the live one until the operator approves it.
