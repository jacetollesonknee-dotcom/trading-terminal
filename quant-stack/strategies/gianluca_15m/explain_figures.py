import sys

sys.path.insert(0, "/home/user/trading-terminal/quant-stack")
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from strategies.gianluca_15m import data as D, momentum as MO, batch2 as B
from strategies.gianluca_15m.exits import XM

Q = "/home/user/trading-terminal/quant-stack/"
OUTD = Q + "docs/strategies/gianluca-15m/figures/"
BLUE, ORANGE, AQUA, RED, GREEN = "#257de0", "#f47230", "#00b894", "#ec4647", "#008a17"
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update(
    {
        "font.size": 11,
        "axes.edgecolor": GRID,
        "axes.labelcolor": TXT2,
        "xtick.color": TXT2,
        "ytick.color": TXT2,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)
tr = pd.read_csv(
    Q + "docs/strategies/gianluca-15m/results/sizing_nq_fut_hf/trades_tagged.csv",
    parse_dates=["session"],
)
m1 = D.add_session(D.load_hf_nq(Q + "data/raw/hf_nq"))
segs = D.quarterly_segments(m1.session.unique())

# ---------- Figure 1: one real trade, annotated ----------
cand = tr[(tr.exit_reason == "target") & (tr.session >= "2024-01-01")]
chosen = None
for _, r in cand.iterrows():
    x = (
        XM(MO.MMarket(m1[m1.session.isin(segs[r.segment])], "15min", r.segment))
        if chosen is None or True
        else None
    )
    b = x.mm.b
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    body = np.abs(c - o)
    wick = np.maximum(h - np.maximum(o, c), np.minimum(o, c) - l)
    red = B._zones((body > wick) & (c < o), l, h, 6, "red")
    ends = np.array([z[1] for z in red])
    t = int(r.t)
    zi = np.searchsorted(ends, t) - 1
    f, e, lvl = red[zi]
    exit_bar = np.searchsorted(x.bend, x.ts[min(int(r.i0) + int(r.hold_min) - 1, len(x.ts) - 1)])
    if t - e <= 14 and exit_bar - t <= 14:
        chosen = (r, x, b, f, e, lvl, t, exit_bar, body > wick)
        break
r, x, b, f, e, lvl, t, xb, valid = chosen
lo_i, hi_i = f - 2, min(xb + 2, len(b) - 1)
fig, ax = plt.subplots(figsize=(13, 6.8), dpi=200)
for i in range(lo_i, hi_i + 1):
    oo, hh, ll, cc = b.open.iat[i], b.high.iat[i], b.low.iat[i], b.close.iat[i]
    col = "#2f9e5a" if cc >= oo else "#d9534f"
    ax.vlines(i, ll, hh, color=col, lw=1.2, zorder=2)
    ax.add_patch(
        plt.Rectangle((i - 0.32, min(oo, cc)), 0.64, max(abs(cc - oo), 0.25), color=col, zorder=3)
    )
zone_reds = [i for i in range(f, e + 1) if valid[i] and b.close.iat[i] < b.open.iat[i]][-3:]
ax.axvspan(f - 0.45, e + 0.45, color=ORANGE, alpha=0.10, zorder=1)
for i in zone_reds:
    ax.annotate(
        "valid\nred",
        (i, b.high.iat[i]),
        xytext=(0, 8),
        textcoords="offset points",
        ha="center",
        fontsize=8,
        color=TXT2,
    )
ax.hlines(lvl, f - 0.45, hi_i + 0.5, color=ORANGE, lw=2, ls="--", zorder=4)
ax.text(hi_i + 0.6, lvl, f"zone level\n{lvl:,.2f}", va="center", fontsize=9, color=TXT)
ax.axvspan(t - 1 - 0.45, t + 0.45, color=BLUE, alpha=0.12, zorder=1)
ax.annotate(
    "TRIGGER: 2 green candles\nbody ≥ 15 pts each",
    (t - 0.5, b.high.iat[t]),
    xytext=(t - 6, b.high.iat[t] + (r.risk_pts) * 1.2),
    arrowprops=dict(arrowstyle="->", color=TXT2),
    fontsize=10,
    color=TXT,
)
stop, ent, tgt = r.entry - r.risk_pts, r.entry, r.entry + 3 * r.risk_pts
for y, col, lab in (
    (tgt, GREEN, f"target 3R  {tgt:,.2f}"),
    (ent, BLUE, f"entry  {ent:,.2f}"),
    (stop, RED, f"stop (1st candle low)  {stop:,.2f}"),
):
    ax.hlines(y, t + 0.5, hi_i + 0.5, color=col, lw=2, zorder=4)
    ax.text(hi_i + 0.6, y, lab, va="center", fontsize=9, color=TXT)
ax.plot(xb, tgt, marker="o", ms=10, color=GREEN, mec="white", mew=2, zorder=6)
ax.annotate(
    f"exit at target: +{r.R_net:.2f}R",
    (xb, tgt),
    xytext=(-140, 18),
    textcoords="offset points",
    fontsize=10,
    color=TXT,
)
ax.annotate(
    "price closed ABOVE zone level\n= structure long (trend OK)",
    (e + 2, lvl),
    xytext=(e + 1, lvl - r.risk_pts * 1.1),
    fontsize=9,
    color=TXT2,
    arrowprops=dict(arrowstyle="->", color=TXT2),
)
ax.set_xlim(lo_i - 1, hi_i + 6)
ticks = list(range(lo_i, hi_i + 1, 3))
ax.set_xticks(ticks)
ax.set_xticklabels(
    [b.index[i].tz_convert("America/New_York").strftime("%m-%d\n%H:%M") for i in ticks], fontsize=8
)
ax.set_ylabel("NQ price (points)")
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_title(
    f"Strategy A, real trade from the data: NQ 15-minute, session {r.session.date()} (ET times)",
    loc="left",
    fontsize=13,
    color=TXT,
)
fig.text(
    0.01,
    0.01,
    "Orange band = consolidation zone (3 valid red candles within 6 bars; valid = body bigger than longest wick). "
    "Source: free NQ 1-min data (Hugging Face mdelcristo), backtest engine strategies/gianluca_15m/batch2.py. Internal research.",
    fontsize=7.5,
    color=TXT2,
)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(OUTD + "strategy_A_example_trade.png")
plt.close(fig)

# ---------- Figure 2: equity vs random entry ----------
d = tr.sort_values(["session", "i0"]).reset_index(drop=True)
fig, ax = plt.subplots(figsize=(13, 6), dpi=200)
eq, rnd = d.R_net.cumsum(), d.placebo_R.cumsum()
ax.plot(d.session, eq, color=BLUE, lw=2)
ax.plot(d.session, rnd, color=ORANGE, lw=2)
ax.text(
    d.session.iat[-1],
    eq.iat[-1],
    f"  Strategy A  {eq.iat[-1]:+.0f}R",
    va="center",
    color=TXT,
    fontsize=10,
)
ax.text(
    d.session.iat[-1],
    rnd.iat[-1],
    f"  Random entry, same time & stop  {rnd.iat[-1]:+.0f}R",
    va="center",
    color=TXT,
    fontsize=10,
)
cut = pd.Timestamp("2022-05-20")
ax.axvline(cut, color=TXT2, lw=1, ls=":")
ax.text(cut, eq.max() * 0.95, "  out-of-sample →", color=TXT2, fontsize=9)
ax.axhline(0, color=GRID, lw=1)
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_ylabel("cumulative profit, R (1R = risk per trade)")
ax.set_title(
    f"The edge = gap between the lines: +{d.alpha.mean():.2f}R per trade over {len(d):,} trades (2015–Jul 2025, after costs)",
    loc="left",
    fontsize=13,
    color=TXT,
)
ax.set_xlim(d.session.min(), d.session.max() + pd.Timedelta(days=620))
fig.text(
    0.01,
    0.01,
    "Random entry line = average of 100 random copies of each trade (random day, same clock time, same stop distance and exit). "
    "Its rise is NQ drift; the blue line above it is the trigger. Not significant after multiple-testing correction; not forward-tested.",
    fontsize=7.5,
    color=TXT2,
)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(OUTD + "strategy_A_equity_vs_random.png")
plt.close(fig)
print("example", r.session.date(), "risk", round(r.risk_pts, 2), "R", round(r.R_net, 3))
