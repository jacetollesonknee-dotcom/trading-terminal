> **Superseded (2026-12-08):** the improvement step now runs inside the post-close routine (`ROUTINES.md` step 4). Bug fixes go live there; rule or signal changes run as test versions until approved. This file is kept for reference.

# Nightly improvement run (19:00 MT, weekdays): research only

One question decides everything here: **did the engine apply the rule correctly?**
Never ask "would a looser rule have made money". O'Neil's rules are never loosened, and the
engine's market call stays authoritative. This run never places or suggests trades.

## Hard limits
- Work on a **new branch** off `claude/can-slim-analysis-35n8ul`, named
  `canslim-fix/<YYYY-MM-DD>-<short-slug>`. Open it as a pull request into
  `claude/can-slim-analysis-35n8ul`. **Never push to `claude/can-slim-analysis-35n8ul`.**
- **One item per night.** If nothing qualifies, open no PR and say so.
- **Thresholds** (any numeric rule: FTD gain/day, distribution-day size/expiry, pivot tick, buy zone,
  breakout volume, base depth/length limits, stop %, RS minimum, sizing bands, C/A minimums) change only
  in a PR that carries a backtest before and after, with **2022 onward reported separately**. The user
  merges; this run never merges.
- Never change `files/index.html` on the dashboard, never change dataset definitions.
- Upload to the dashboard only when a **merged** fix changed a number (step 1).

## Steps
1. **Merged fixes since last night.**
   - `cd` to the `trading-terminal` checkout (clone if missing), `git fetch origin`, check out
     `claude/can-slim-analysis-35n8ul`, `git pull --ff-only`.
   - Restore the tracking history first (scheduled runs may not have pushed it): read the dashboard
     (`Artifact` `action: "read"`), get dataset `ledger` with `ArtifactData`, read its `/_blob/<id>` with
     `Artifact` `path`, then `uv run python -m canslim restore-tracking <saved file>` from `quant-stack`.
   - `gh api "repos/jacetollesonknee-dotcom/trading-terminal/pulls?state=closed&base=claude/can-slim-analysis-35n8ul&per_page=30"`:
     find PRs whose title starts with `[canslim-fix]`, `merged_at` set, merged since the previous nightly run.
   - If there is one: `cd quant-stack && uv sync --extra dev -q`, copy `reports/canslim/dashboard.json` to
     `/tmp/dash_before.json`, run `uv run python -m canslim run --session post --out /tmp/nightly` (latest
     completed session), and compare `/tmp/nightly/dashboard.json` with `/tmp/dash_before.json`
     (`uv run python -m canslim dashboard-diff /tmp/dash_before.json /tmp/nightly/dashboard.json`).
   - Only if a number changed: upload `/tmp/nightly/dashboard.json` exactly as AGENT.md step 3b describes
     (read, upload asset, list datasets, `dashboard-writes --session nightly`, batch, delete the previous blob,
     read `check`/`runs`). The merged PR already added its one line to `reports/canslim/improvements.json`,
     so the upload carries it. Do not commit anything to the reporting branch.
2. **Pick one item** from, in order:
   - `reports/canslim/ibd_log.json`: a day where the engine's market status differs from IBD's with reason
     `FTD/distribution count` or `data error`, or a featured stock with reason `base read` or `data error`;
   - `reports/canslim/ledger.json`: a row whose base, pivot, trigger or grade looks wrong against the rules
     (for example a pivot that isn't the handle high + $0.10, a trigger counted on < 1.4x volume);
   - a **missed breakout**: a stock that broke out on >= 1.4x volume from a proper base in a Confirmed
     Uptrend while passing C, A and L, but never appeared as buyable or ready (check IBD-featured names first);
   - a **data error** (bad bar, wrong EPS parse in `canslim/meta/adj_eps.json`, wrong SIC group, split).
   Skip anything already covered by an open `[canslim-fix]` PR. Skip disagreements that are only
   `GAAP vs adjusted EPS` handled correctly or `early entry`: those are IBD discretion, not engine errors.
3. **Reproduce first.** Add a failing test to `tests/unit/test_canslim_regressions.py` that reproduces the miss
   with the real dates and prices (synthetic bars copied from the real ones are fine; no network in tests).
   Run it, confirm it fails, and commit the test alone: `test: reproduce <item>`.
4. **Fix** the smallest thing that makes the engine apply the existing rule correctly. Run
   `uv run pytest tests/unit/test_canslim*.py -q` and `uv run ruff check canslim tests`. Commit: `fix: <item>`.
   If the only way to "fix" it is to change a threshold, stop at a PR that proposes the change with the
   before/after backtest (step 5) and label it clearly as a threshold proposal.
5. **Backtest before and after** whenever engine code that feeds signals changed:
   `uv run python -m canslim backtest --no-model --out /tmp/bt_after` on the branch and the same with
   `--out /tmp/bt_before` on the base commit (`git stash`/`git worktree`). For a threshold change use
   `--period 10y --window 2300`. Report both the full window and the `2022_on` block.
6. **Improvement log line.** Append exactly one entry to `reports/canslim/improvements.json`:
   `{"date": "<today>", "item": "<what was wrong>", "rule": "<rule applied>", "fix": "<one line>",
   "pr": "<branch>", "status": "proposed", "numbers_changed": <true|false>}`. Commit it on the branch.
7. **Open the PR** (push the branch only): `git push -u origin <branch>`, then
   `gh api repos/jacetollesonknee-dotcom/trading-terminal/pulls -f title="[canslim-fix] <item>" -f head=<branch> -f base=claude/can-slim-analysis-35n8ul -f body=@/tmp/pr.md`.
   Body sections: Item (with evidence), Rule (book/IBD reference), Reproducing test, Fix, Backtest before/after
   (full and 2022 on), Thresholds changed (yes/no), Risks. End the body with the Claude Code footer.
8. **Final message** (phone notification), at most 6 lines: merged fixes uploaded (or "none"),
   tonight's item and PR link (or "nothing qualified"), and on the last line
   https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv
