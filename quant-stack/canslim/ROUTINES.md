# Scheduled routines: morning and post-close (weekdays, Mountain Time)

Two scheduled tasks run this project. Both keep its purpose and rules: a strict O'Neil CAN SLIM
scanner whose market call is authoritative; rules are never loosened. **Research and paper
trading only: never place, build or suggest a broker order.**

**Scope:** read and write only:
- `quant-stack/canslim/`
- `quant-stack/reports/canslim/`
- `quant-stack/tests/unit/test_canslim*.py` and their data files
- the CAN SLIM Daily Scanner artifact (https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv)

Do not read or write any other project in the repo or account. Work from `quant-stack/` on branch
`claude/can-slim-analysis-35n8ul`.

## Restoring history (both routines, first)
Scheduled runs may lack git push access. The dashboard therefore carries the full ledger and IBD log.
1. `Artifact` `action: "read"` on the artifact url.
2. `ArtifactData` `get`, collection `datasets`, `doc_id: "ledger"`: note its `source.url` `/_blob/<id>`.
3. `Artifact` `action: "read"` with `path: "<id>"` to save that file.
4. `uv run python -m canslim restore-tracking <saved file>`.

The paper log, handoff and test versions live only in git, which is why the repo must be attached to
both routines.

## MORNING (6:37 AM MT, 53 minutes before the open)
1. Read `reports/canslim/HANDOFF.md` (written after the last close) and act on its notes.
2. Restore history (above).
3. Run AGENT.md steps 1–3 exactly, with session = pre:
   - `uv run python -m canslim run --session pre`
   - the IBD show (step 2b)
   - the agent layer (step 3: commentary with sources, N/I/earnings checks)
4. **Overnight session:** index futures, pre-market gaps through pivots or stops (in the pre report),
   macro and Fed events (macro panel), earnings dates for every idea.
5. **Log predictions and paper plans before 7:30 AM MT:** `uv run python -m canslim paper-open`.
   - It refuses to log twice for a day and records whether the entry was made before the open.
   - It writes `reports/canslim/paper_log.json` and `paper_log.md`, and refreshes `dashboard.json`.
   - Commit the paper log right away: `git add reports/canslim && git commit -m "CAN SLIM paper log <date>"`, then push.
6. Update the dashboard exactly as AGENT.md step 3b describes, with `--session pre-market`.
   Never change `files/index.html` or dataset definitions.
7. Commit and push `reports/canslim` (AGENT.md step 4).
8. Final message, at most 8 lines:
   - the regime;
   - today's triggers (pivot plus volume needed);
   - paper plans;
   - key event risk.

   The last line is the dashboard link.

## POST-CLOSE (3:47 PM MT, after final volume and IBD's show)
1. Read this morning's entry in `reports/canslim/paper_log.md`, then restore history (above).
2. **(a) Analyze and grade.**
   - Run AGENT.md steps 1–3 exactly, with session = post, including steps 1b, 2b and 2c (ledger, IBD log).
   - Then `uv run python -m canslim paper-grade`. It grades every morning prediction against the
     completed session, opens paper trades whose trigger was met at the close (market still in a
     confirmed uptrend), and grades open positions.
   - Explain each wrong prediction in one line in the report.
3. **(b) Check your own scan.** `uv run python -m canslim scan-review` prints:
   - the funnel: scanned, liquid, candidates, removed by each gate, ready, buyable;
   - every stock that broke out today on >= 1.4x volume to a new 25-day closing high but was not listed, with the reason.

   For each miss decide: a correct exclusion under the rules, or an engine error (base misread, data
   error, coverage gap: flagged `ENGINE ISSUE`). Write the funnel and misses into the report.
4. **(c) Improve yourself: the one weakest point today.** Pick it from today's wrong predictions, scan
   misses marked `ENGINE ISSUE`, the ledger, or the IBD log.
   - The question is always "did the engine apply the rule correctly?", never "would a looser rule
     have made money?".
   - **Bug fix (goes live):**
     1. Add a failing test reproducing it to `tests/unit/test_canslim_regressions.py` (real prices
        saved as a JSON fixture beside it; no network in tests).
     2. Confirm it fails.
     3. Fix the code.
     4. `uv run pytest tests/unit/test_canslim*.py -q` and `uv run ruff check canslim tests/unit/test_canslim*.py` must pass.
     5. If signal code changed, run `uv run python -m canslim backtest --no-model --out /tmp/bt_after`
        and compare with `reports/canslim/backtest.json` (full window and `summary_2022_on`).
     6. Commit to the reporting branch: `fix(canslim): ...`.
   - **Rule or signal change (test version, never live):**
     1. Add a proposal to `reports/canslim/shadow.json` (`status: "testing"`, the constant changes,
        a description).
     2. Run the backtest before and after (the after run with the change applied via
        `--shadow`-style constants), reporting 2022 onward separately in `backtest.summary_line`.
     3. Then `uv run python -m canslim run --session post --shadow`: it writes only to
        `reports/canslim/shadow/` (its own report and ledger). It never changes live calls, live
        ideas, the live ledger or paper trades.
     4. The proposal stays `testing` until the user approves; only then is the code changed.
   - Market-timing tests (`kind: "gate"` in shadow.json) need no `--shadow` scan: every `run` writes their daily
     answer to `gate_days.json` and Friday's `backtest` grades them in `gates.json` (`canslim/gates.py`), including
     `fwd_n`/`fwd_avg`, the breakouts since the test began. Report those; never switch the live rule yourself.
   - Existing test versions: rerun `--shadow` every post-close so their ledger keeps grading.
   - Add exactly one line to `reports/canslim/improvements.json`
     (`date, item, rule, fix, pr: "live" | "test version", status, numbers_changed`).
     If nothing qualifies, record nothing and say so.
5. **Handoff:** `uv run python -m canslim handoff` writes `reports/canslim/HANDOFF.md` and
   `handoffs/<date>.md`. Add under "Agent notes":
   - data problems;
   - what the morning run must check;
   - anything left unfinished.
6. `uv run python -m canslim dashboard-rebuild`, then update the dashboard exactly as AGENT.md step 3b
   describes (`--session post-market`). Never change `files/index.html`. Commit and push `reports/canslim`
   and any `canslim/` or test changes.
7. Final message, at most 9 lines:
   - the regime and whether today was a distribution or follow-through day;
   - the prediction score;
   - paper P&L and open positions;
   - the scan misses;
   - today's fix or test version;
   - approvals pending.

   The last line is the dashboard link.
