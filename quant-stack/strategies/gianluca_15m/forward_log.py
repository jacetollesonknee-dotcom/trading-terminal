"""Forward-test logger for Strategy A on NQ. Plan: FORWARD_TEST_PLAN.md.

Each run fetches free NQ=F 15-minute bars from Yahoo (about 60 days back), finds every
Strategy A signal, simulates it with the frozen rules, appends finished trades to the
ledger (deduplicated), and rewrites the status report with the kill/scale decision.

    cd quant-stack
    python -m strategies.gianluca_15m.forward_log            # fetch + log + status
    python -m strategies.gianluca_15m.forward_log --validate # compare to 1-min backtest

Fills use 15-minute bars, because Yahoo no longer serves free 1-minute NQ data:
entry at the next bar's open (= the next 1-minute open), stop checked before target,
and a bar that touches both counts as a stop (conservative).
"""

from __future__ import annotations

import argparse
import ssl
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from . import batch2 as B
from . import data as D
from .strategy import TICK

OUT = Path("docs/strategies/gianluca-15m/forward")
LEDGER = OUT / "ledger.csv"
STATUS = OUT / "STATUS.md"
RAW = Path("data/forward")
CA = "/root/.ccr/ca-bundle.crt"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/NQ=F?range=60d&interval=15m"

# Frozen Strategy A parameters (BATCH2_REPORT.md).
MIN_BODY = 60 * TICK
TARGET_R = 3.0
SLIP = 1 * TICK
COMM = 0.225  # NQ points per round trip
ZONE_W = 6
ROLL_GAP = 0.005  # a >0.5% session-open jump in a roll week (5th-16th of Mar/Jun/Sep/Dec) = roll
BACKTEST_END = pd.Timestamp("2025-07-25")
REGISTERED = pd.Timestamp("2026-12-31")
MNQ_USD_PT, MNQ_FEE = 2.0, 1.50
# Decision rules (FORWARD_TEST_PLAN.md)
KILL_N, KILL_MEAN, KILL_DD = 100, 0.0, 20.0
SCALE_N, SCALE_MEAN = 200, 0.08
BACKTEST_OOS_MEAN = 0.106


def fetch() -> pd.DataFrame:
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    ctx = ssl.create_default_context(cafile=CA) if Path(CA).exists() else None
    raw = urllib.request.urlopen(req, context=ctx, timeout=60).read()
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / f"nq_15m_{time.strftime('%Y%m%dT%H%MZ', time.gmtime())}.json"
    p.write_bytes(raw)
    df = D.load_yahoo_chart(p)
    return df


def bars15(df: pd.DataFrame) -> pd.DataFrame:
    """Complete 15m bars with session and segment labels."""
    df = df[df.index < pd.Timestamp.now(tz="UTC").floor("15min")]  # drop the forming bar
    b = D.add_session(df)  # Yahoo bars are already 15-minute bars
    first = b["session"].ne(b["session"].shift())
    gap = (b["open"] / b["close"].shift() - 1).abs()
    sd = pd.to_datetime(b["session"])
    roll_week = sd.dt.month.isin([3, 6, 9, 12]) & sd.dt.day.between(5, 16)
    b["segment"] = (first & (gap > ROLL_GAP) & roll_week).cumsum()
    return b


def simulate(b: pd.DataFrame) -> list[dict]:
    """Strategy A on 15m bars, one contract segment at a time."""
    rows = []
    last_seg = b["segment"].iloc[-1]
    for seg, g in b.groupby("segment"):
        g = g.drop(columns="segment")
        sessions = g["session"].unique()
        if len(sessions) < 2:
            continue
        # the data's first session may start mid-way; after a roll the segment starts clean
        first_full = sessions[1] if seg == b["segment"].iloc[0] else sessions[0]
        n = len(g)
        stub = SimpleNamespace(b=g, va_lo=np.full(n, np.nan), va_hi=np.full(n, np.nan))
        act, _ = B.cz_structure(stub, ZONE_W, False)
        o, h, l, c = (g[k].to_numpy() for k in ("open", "high", "low", "close"))
        sess, ts = g["session"].to_numpy(), g.index
        body, dirn = np.abs(c - o), np.sign(c - o)
        busy = -1
        for t in range(1, n - 1):
            if t <= busy or sess[t] != sess[t - 1] or sess[t] < first_full:
                continue
            if not (dirn[t] == 1 == dirn[t - 1] and body[t] >= MIN_BODY <= body[t - 1]):
                continue
            if act[t] != 1 or sess[t + 1] != sess[t]:
                continue
            entry = o[t + 1] + SLIP
            stop = l[t - 1]
            risk = entry - stop
            if risk < TICK:
                continue
            tgt = entry + TARGET_R * risk
            k, fill, why = t + 1, None, None
            while k < n and sess[k] == sess[t]:
                if l[k] <= stop:
                    fill, why = (min(stop, o[k]) if k > t + 1 else stop) - SLIP, "stop"
                    break
                if h[k] >= tgt + TICK:
                    fill, why = tgt, "target"
                    break
                k += 1
            if why is None:
                k -= 1
                # open only if this is the very last bar we have (session still trading)
                session_over = k + 1 < n or seg != last_seg
                fill, why = c[k] - SLIP, ("session_end" if session_over else "open")
            r = ((fill - entry) - COMM) / risk
            rows.append(
                {
                    "session": pd.Timestamp(sess[t]).date().isoformat(),
                    "signal_bar_et": ts[t].tz_convert(D.ET).strftime("%Y-%m-%d %H:%M"),
                    "entry_time_et": ts[t + 1].tz_convert(D.ET).strftime("%Y-%m-%d %H:%M"),
                    "exit_bar_et": ts[k].tz_convert(D.ET).strftime("%Y-%m-%d %H:%M"),
                    "entry": round(entry, 2),
                    "stop": round(stop, 2),
                    "target": round(tgt, 2),
                    "risk_pts": round(risk, 2),
                    "exit": round(fill, 2),
                    "exit_reason": why,
                    "R_net": round(r, 4),
                    "usd_1mnq": round((fill - entry) * MNQ_USD_PT - MNQ_FEE, 2),
                }
            )
            busy = k
    return rows


def update_ledger(rows: list[dict]) -> pd.DataFrame:
    OUT.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame()
    new = pd.DataFrame([r for r in rows if r["exit_reason"] != "open"])
    if not new.empty:
        new = new[pd.to_datetime(new["session"]) > BACKTEST_END]
        new["phase"] = np.where(pd.to_datetime(new["session"]) < REGISTERED, "backfill", "live")
        new["logged_utc"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime())
        if not old.empty:
            new = new[~new["signal_bar_et"].isin(old["signal_bar_et"])]
    led = pd.concat([old, new], ignore_index=True) if not new.empty else old
    if not led.empty:
        led = led.sort_values("signal_bar_et").reset_index(drop=True)
        led.to_csv(LEDGER, index=False)
    return led


def stats(r: np.ndarray) -> dict:
    n = len(r)
    if n == 0:
        return {"n": 0}
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    sd = float(r.std(ddof=1)) if n > 1 else float("nan")
    se = sd / np.sqrt(n) if n > 1 else float("nan")
    return {
        "n": n,
        "mean": float(r.mean()),
        "lo": float(r.mean() - 1.96 * se),
        "hi": float(r.mean() + 1.96 * se),
        "cum": float(eq[-1]),
        "dd": dd,
        "win": float((r > 0).mean()),
        "t0": float(r.mean() / se) if n > 1 else float("nan"),
    }


def decision(s: dict) -> str:
    if s["n"] == 0:
        return "COLLECTING: no finished trades yet."
    if s["dd"] >= KILL_DD:
        return f"STOP: drawdown {s['dd']:.1f}R reached the {KILL_DD:.0f}R kill level."
    if s["n"] >= KILL_N and s["mean"] <= KILL_MEAN:
        return f"STOP: average {s['mean']:+.3f}R after {s['n']} trades is at or below 0."
    if s["n"] >= SCALE_N and s["mean"] >= SCALE_MEAN:
        return f"SCALE ELIGIBLE: {s['mean']:+.3f}R after {s['n']} trades (≥ +{SCALE_MEAN}R)."
    left = KILL_N - s["n"] if s["n"] < KILL_N else SCALE_N - s["n"]
    return f"COLLECTING: keep trading 1 MNQ per $10k; {max(left, 0)} more trades to the next check."


def write_status(led: pd.DataFrame, open_rows: list[dict], last_bar: str) -> None:
    def fmt(s: dict) -> str:
        if not s["n"]:
            return "| 0 | | | | | |"
        return (f"| {s['n']} | {s['mean']:+.3f} | {s['lo']:+.3f} to {s['hi']:+.3f} | "
                f"{s['win']:.0%} | {s['cum']:+.1f} | {s['dd']:.1f} |")

    r_all = led["R_net"].to_numpy() if not led.empty else np.array([])
    s_all = stats(r_all)
    live = led[led["phase"] == "live"]["R_net"].to_numpy() if not led.empty else np.array([])
    s_live = stats(live)
    lines = [
        "# Strategy A forward test: status",
        "",
        f"Updated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. Last complete bar: {last_bar} ET.",
        "Data: Yahoo Finance NQ=F 15-minute bars (free, front-month continuous). Internal research; not advice.",
        "",
        f"## Decision (live trades only): {decision(s_live)}",
        "",
        "Rules (FORWARD_TEST_PLAN.md): on live trades (from 2026-12-31), stop if the average is ≤ 0R after"
        " 100 trades, or at any 20R drawdown; eligible to scale toward 1% risk if ≥ +0.08R after 200 trades."
        " The backfill is shown for information: its data handling was fixed after its results were seen.",
        "",
        "| Sample | Trades | Avg R | 95% CI | Win rate | Total R | Max DD (R) |",
        "|---|---|---|---|---|---|---|",
        "| All unseen data (backfill + live) " + fmt(s_all),
    ]
    for ph in ("backfill", "live"):
        sub = led[led["phase"] == ph]["R_net"].to_numpy() if not led.empty else np.array([])
        lines.append(f"| {ph} " + fmt(stats(sub)))
    if s_all["n"] > 1:
        se = (s_all["hi"] - s_all["mean"]) / 1.96
        lines += [
            "",
            f"Backtest expectation (May 2022–Jul 2025): {BACKTEST_OOS_MEAN:+.3f}R per trade. "
            f"Forward t vs 0: {s_all['t0']:.2f}; vs backtest: {(s_all['mean'] - BACKTEST_OOS_MEAN) / se:.2f}.",
        ]
    if not led.empty:
        usd = led["usd_1mnq"].sum()
        lines += ["", f"1 MNQ per signal: total ${usd:,.0f} after $1.50 fees."]
    lines += ["", "## Open signal (not yet in the ledger)", ""]
    if open_rows:
        for o in open_rows:
            lines.append(
                f"- {o['entry_time_et']} ET: long at {o['entry']}, stop {o['stop']}, target {o['target']}"
                f" (risk {o['risk_pts']} pts, ${o['risk_pts'] * MNQ_USD_PT:,.0f} on 1 MNQ)."
            )
    else:
        lines.append("- None.")
    lines += [
        "",
        "## Last 10 trades",
        "",
        "| Entry (ET) | Entry | Stop | Target | Exit | Reason | R | $ 1 MNQ |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for _, x in led.tail(10).iterrows() if not led.empty else []:
        lines.append(
            f"| {x.entry_time_et} | {x.entry} | {x.stop} | {x.target} | {x.exit} | {x.exit_reason} "
            f"| {x.R_net:+.2f} | {x.usd_1mnq:+,.0f} |"
        )
    STATUS.write_text("\n".join(lines) + "\n")


def validate() -> None:
    """Run the 15m engine on the historical 1m data and compare to the 1m backtest."""
    m1 = D.add_session(D.load_hf_nq("data/raw/hf_nq"))
    segs = D.quarterly_segments(m1["session"].unique())
    rows = []
    for lab, ss in segs.items():
        g = m1[m1["session"].isin(ss)]
        b = D.resample(g, "15min").drop(columns="n_sub")
        b["segment"] = 0
        rows += [dict(r, seg=lab) for r in simulate(b)]
    v = pd.DataFrame(rows)
    v = v[v["exit_reason"] != "open"]
    bt = pd.read_csv("docs/strategies/gianluca-15m/results/sizing_nq_fut_hf/trades_tagged.csv")
    print(
        f"15m engine: n={len(v)} mean R={v['R_net'].mean():+.3f} | 1m backtest: n={len(bt)} "
        f"mean R={bt['R_net'].mean():+.3f}"
    )
    print(
        v["exit_reason"].value_counts().to_dict(),
        "| 1m:",
        bt["exit_reason"].value_counts().to_dict(),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    a = ap.parse_args()
    if a.validate:
        validate()
        return 0
    b = bars15(fetch())
    rows = simulate(b)
    led = update_ledger(rows)
    open_rows = [r for r in rows if r["exit_reason"] == "open"]
    write_status(led, open_rows, b.index[-1].tz_convert(D.ET).strftime("%Y-%m-%d %H:%M"))
    print(STATUS.read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
