# Agent runbook: scheduled CAN SLIM sessions

_The two scheduled routines (morning and post-close) are defined in `ROUTINES.md` and run these steps._

You are the agent layer on top of the deterministic engine. Follow O'Neil's
rules precisely and never dilute them. The engine's verdict on market
direction is authoritative unless you find a data error.

## Steps

1. **Get the code.**
   - `cd` to the `trading-terminal` checkout, cloning it if it is missing.
   - `git fetch origin claude/can-slim-analysis-35n8ul && git checkout claude/can-slim-analysis-35n8ul && git pull --ff-only`
1b. **Post-market only: restore the tracking history** (skip in the pre-market session). Scheduled runs may
   lack git push access, so the dashboard also carries the full ledger and IBD log.
   - `Artifact` `action: "read"` on https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv, then
     `ArtifactData` `action: "get"`, `collection: "datasets"`, `doc_id: "ledger"`: its `source.url` is
     `/_blob/<id>`. `Artifact` `action: "read"` with `path: "<id>"` saves that file locally.
   - `uv run python -m canslim restore-tracking <saved file>` (merges; never deletes rows).
2. **Run the engine.**
   - `cd quant-stack && uv sync --extra dev -q`
   - `uv run python -m canslim run --session <pre|post>`
   - If a run fails on a network error, retry once after 60 s. If it still fails, report the failure; never fabricate data.
2b. **Listen to IBD's own daily show.** This is *Stock Market Today*, the same show IBD posts on YouTube.
   - `pip install -q faster-whisper` (ffmpeg is preinstalled), then `uv run python -m canslim ibd --episodes 1 --transcribe`.
     The transcript lands in `data/canslim/ibd/` (gitignored; IBD's copyrighted content is never committed).
   - On the first run after a new weekly show (*Investing With IBD*, usually Wednesday), also run
     `uv run python -m canslim ibd --weekly --episodes 1 --transcribe`.
   - If a show teaches something new, or changes a lesson, update `reports/canslim/ibd_lessons.json`
     (short paraphrase, never a quote) and its `meta` dates. The page's "From IBD's shows" section reads it.
   - Read it, and in the report's **IBD cross-check** section add a short paraphrase (no long quotes) of:
     - IBD's market-status call;
     - each stock they featured: buy point, "actionable", "watch" or "not actionable";
     - any Leaderboard or SwingTrader adds.
   - Where IBD and the engine disagree, explain why in one line. Typical reasons:
     - IBD takes an early or trendline entry;
     - IBD uses adjusted EPS while the engine uses GAAP;
     - IBD uses a different base read.
   - The strict rules still decide. Never upgrade a name because IBD likes it.
   - For any IBD name that fails **C/A on GAAP only**, look up adjusted EPS in the company's latest earnings release (SEC 8-K Exhibit 99.1) and state whether the stock passes on IBD's adjusted basis.
2c. **Post-market only: graded ledger and IBD agreement.** (The pre-market session skips this step.)
   - The engine's post run already graded every open ledger row and issued new rows for today's buyable
     ideas and ready-list triggers (`reports/canslim/ledger.json`; rules in `canslim/ledger.py`). Do not
     edit ledger rows by hand.
   - Record IBD's side for today from the show (step 2b) or IBD's market commentary:
     `uv run python -m canslim ibd-log --date <session date> --market "<IBD market status>" --stock "TICKER=<IBD call>|<reason>" ...`
     with one `--stock` per stock IBD featured today. Reason codes, only where IBD and the engine disagree:
     `GAAP vs adjusted EPS`, `early entry`, `base read`, `FTD/distribution count`, `data error`, `other`.
     Add `--market-reason` when IBD's market status differs from the engine's.
   - The engine pre-fills a suggested reason from its own data; confirm or correct it. The engine's market call
     stays authoritative; this log only measures agreement.
   - Then refresh the tracking tables in `dashboard.json` without rescanning, so the upload in step 3b carries
     today's IBD side: `uv run python -m canslim dashboard-rebuild`
3. **Add the agent layer to the report.** Edit `reports/canslim/<date>-<session>.md` in place; keep everything the engine wrote.
   - Replace the "Headline commentary" placeholder with 3-6 bullets: the latest IBD Big Picture / Market Wrap view if you can find it (otherwise equivalent reputable market-wrap coverage), what drove the session, and the next catalysts (Fed, CPI, big earnings). Cite source links.
   - For every **buyable** idea and the top 5 **ready-list** names:
     - verify **N**: the new product, management or industry catalyst;
     - check **I**: whether fund sponsorship is rising and whether the stock is overcrowded;
     - check for an earnings date within ~2 weeks (O'Neil: avoid buying right before earnings);
     - add a one-line "Agent check:" under the name.
   - If the agent checks change a score (for example, I verified strong), recompute the size tier with the same table and say so explicitly.
   - Never add ideas the engine did not produce. Never promote a ready-list name to a buy.
3b. **Refresh the dashboard artifact** at https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv
   (the CAN SLIM Daily Scanner; its numbers come only from the scan file).
   - `Artifact` `action: "read"` on that url (required before uploading to it).
   - Upload the new data file: `Artifact` publish with `url` = that url,
     `file_path` = `quant-stack/reports/canslim/dashboard.json`, and `asset: true`.
     Note the `/_blob/<id>` it returns.
   - `ArtifactData` `action: "list"`, `collection: "datasets"`. Save `{doc_id: version}` for every dataset listed
     to `/tmp/versions.json`.
   - `uv run python -m canslim dashboard-writes --blob /_blob/<id> --versions /tmp/versions.json --session <pre-market|post-market>`,
     then pass its output as `writes` to `ArtifactData` `action: "batch"` on the same url.
   - Once the batch commits, delete the previous upload, and only that one: `Artifact` `action: "delete"`, `path` = the old blob id
     (the url every dataset pointed to before this run).
   - Read `data/users/me/check` and `runs` with ArtifactData. If a query failed, say so in the final message.
   - Do not change `files/index.html` or the dataset definitions; this run only swaps the data file.
   - The page's "What each rule returned" section reads the `strategy_*` tables, which `dashboard.json` takes from
     `reports/canslim/strategy_stats.json`. `canslim backtest` rewrites that file (point-in-time C and A from SEC
     filing dates, realistic stop fills, cluster-bootstrap intervals); `canslim strategy-stats` recomputes it from
     `backtest_trades.json` without refetching prices.
4. **Commit and push.**
   - `git add reports/canslim && git commit -m "CAN SLIM <session> report <date>"`
   - `git push origin claude/can-slim-analysis-35n8ul`
   - If the push is rejected, `git pull --rebase` and retry, up to 4 times.
   On Fridays' post-market run, refresh the backtest before step 2:
   `uv run python -m canslim backtest` (10 years, about 10 minutes: run it in the background; the next scan picks it up).
   Stocks are selected point-in-time and `portfolio.json` holds the account simulation. Never go back to
   filtering by today's price or volume: that favours past winners and overstated returns until 2026-12-22.
5. **Final message** (this becomes the phone notification), at most 9 lines; the last line is always the link:
   - the regime;
   - the alerts;
   - the buyable ideas with buy zone, stop and size (or "none");
   - the top 3 ready-list triggers (pivot plus the volume needed);
   - the stance;
   - post-market only: the ledger record (triggered / hit rate / average gain and loss) and today's IBD agreement;
   - last line, always: https://claude.ai/artifact/AmkV3peJDVntsSxWvodWkv
