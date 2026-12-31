# Strategy A forward test: status

Updated 2026-12-31 21:29 UTC. Last complete bar: 2026-12-31 16:04 ET.
Data: Yahoo Finance NQ=F 15-minute bars (free, front-month continuous). Internal research; not advice.

## Decision (live trades only): COLLECTING: no finished trades yet.

Rules (FORWARD_TEST_PLAN.md): on live trades (from 2026-12-31), stop if the average is ≤ 0R after 100 trades, or at any 20R drawdown; eligible to scale toward 1% risk if ≥ +0.08R after 200 trades. The backfill is shown for information: its data handling was fixed after its results were seen.

| Sample | Trades | Avg R | 95% CI | Win rate | Total R | Max DD (R) |
|---|---|---|---|---|---|---|
| All unseen data (backfill + live) | 78 | +0.091 | -0.240 to +0.423 | 41% | +7.1 | 9.6 |
| backfill | 78 | +0.091 | -0.240 to +0.423 | 41% | +7.1 | 9.6 |
| live | 0 | | | | | |

Backtest expectation (May 2022–Jul 2025): +0.106R per trade. Forward t vs 0: 0.54; vs backtest: -0.09.

1 MNQ per signal: total $1,755 after $1.50 fees.

## Open signal (not yet in the ledger)

- 2026-12-31 15:15 ET: long at 27479.25, stop 27383.25, target 27767.25 (risk 96.0 pts, $192 on 1 MNQ).

## Last 10 trades

| Entry (ET) | Entry | Stop | Target | Exit | Reason | R | $ 1 MNQ |
|---|---|---|---|---|---|---|---|
| 2026-12-17 10:00 | 27286.75 | 26985.0 | 28192.0 | 27545.0 | session_end | +0.86 | +515 |
| 2026-12-18 09:45 | 27706.25 | 27528.5 | 28239.5 | 28118.0 | session_end | +2.32 | +822 |
| 2026-12-20 22:15 | 28226.25 | 28154.0 | 28443.0 | 28153.75 | stop | -1.01 | -146 |
| 2026-12-21 15:15 | 28150.75 | 28088.75 | 28336.75 | 28088.5 | stop | -1.01 | -126 |
| 2026-12-22 16:00 | 27823.0 | 27749.0 | 28045.0 | 27882.0 | session_end | +0.79 | +116 |
| 2026-12-23 11:30 | 27929.75 | 27883.25 | 28069.25 | 28069.25 | target | +3.00 | +278 |
| 2026-12-23 16:15 | 28170.0 | 28055.25 | 28514.25 | 28198.25 | session_end | +0.24 | +55 |
| 2026-12-24 10:00 | 28338.25 | 28185.25 | 28797.25 | 28272.25 | session_end | -0.43 | -134 |
| 2026-12-28 10:15 | 28118.25 | 27929.0 | 28686.0 | 28200.75 | session_end | +0.43 | +164 |
| 2026-12-29 20:00 | 28052.0 | 27990.5 | 28236.5 | 27990.25 | stop | -1.01 | -125 |
