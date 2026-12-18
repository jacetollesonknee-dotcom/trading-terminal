"""Phase 5: portfolio simulation.

Short-only book:
  * capital $100,000; risk 0.5% of equity per trade, risk unit R = 2 x ATR14 at signal
  * shares = floor(equity_prev_close * risk / R); position notional cap 20% of equity
  * gross short exposure cap 100% of equity (Reg-T 150% margin fits inside this)
  * same-day entries prioritised by weakest 20d relative strength (known at signal close)
  * a trade that does not fit is skipped (ticker stays flat until that trade's exit)
  * fills: trade-engine prices; slippage per side (2bp ETFs / 5bp stocks)
  * shorts pay dividends on ex-date; borrow 0.30%/yr on short notional;
    free equity (equity - long market value) earns the 13-week T-bill (^IRX)
Sleeve books (Buy&Hold, Long/Cash, Long/Short overlay): 1/8 of capital per ticker,
  shares-based, dividends reinvested at the ex-date close; long/cash sits in T-bills
  while the bearish signal is active; overlay goes 1x short instead.
"""
from __future__ import annotations
import json
from lib import *

CAP = 100_000.0


def _tbill_daily(irx: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    y = irx.reindex(dates).ffill().bfill()
    gap = pd.Series(dates, index=dates).diff().dt.days.fillna(1).values
    return pd.Series(y.values * gap / 360.0, index=dates)


def short_book(U: dict, trades: pd.DataFrame, start: str, end: str, costs: Costs = Costs(),
               risk: float = 0.005, pos_cap: float = 0.20, gross_cap: float = 1.0):
    _, irx = load_aux()
    dates = U["SPY"].loc[start:end].index
    tb = _tbill_daily(irx, dates)
    px = {s: d.reindex(dates) for s, d in U.items()}
    T = trades[(trades.entry_date >= dates[0]) & (trades.entry_date <= dates[-1])].copy()
    rs = {s: U[s].rs20 for s in U}
    T["prio"] = [rs[r.ticker].get(r.signal_date, 0.0) for r in T.itertuples()]
    by_entry = {k: g.sort_values("prio") for k, g in T.groupby("entry_date")}
    exits = {}  # date -> list of (ticker, fraction_of_original, price)
    pos = {}    # ticker -> dict(shares, orig)
    cash, eq_prev = CAP, CAP
    out, taken = [], []
    for i, dt in enumerate(dates):
        gap_days = (dt - dates[i - 1]).days if i else 1
        # dividends (ex-date today, position held at prior close) and borrow on prior-close notional
        for s, p in pos.items():
            dv = px[s]["div"].iloc[i]
            if dv > 0: cash -= p["shares"] * dv
            if i: cash -= costs.borrow_annual * p["shares"] * px[s].close.iloc[i - 1] * gap_days / 360.0
        # interest on free equity (equity at prior close)
        cash += max(eq_prev, 0) * tb.iloc[i] if i else 0.0
        # exits first (opens / intrabar stops happen before new opens are re-used)
        for s, frac, price in exits.pop(dt, []):
            if s not in pos: continue
            sh = min(pos[s]["orig"] * frac, pos[s]["shares"])
            cash -= sh * price * (1 + costs.slip(s))
            pos[s]["shares"] -= sh
            if pos[s]["shares"] <= 1e-9: pos.pop(s)
        # entries
        for r in by_entry.get(dt, pd.DataFrame()).itertuples():
            if r.ticker in pos: continue
            gross = sum(p["shares"] * px[s].open.iloc[i] for s, p in pos.items())
            sh = np.floor(eq_prev * risk / r.R_dollars)
            sh = min(sh, np.floor(pos_cap * eq_prev / r.entry_px))
            room = gross_cap * eq_prev - gross
            sh = min(sh, np.floor(max(room, 0) / r.entry_px))
            if sh * r.entry_px < 0.01 * eq_prev: continue
            cash += sh * r.entry_px          # entry_px already net of slippage
            pos[r.ticker] = {"shares": sh, "orig": sh}
            taken.append({**r._asdict(), "shares": sh, "notional": sh * r.entry_px})
            for f, p, d in json.loads(r.legs):
                exits.setdefault(pd.Timestamp(d), []).append((r.ticker, f, p))
        # same-day exits of positions opened at today's open (entry-day stop / target)
        for s, frac, price in exits.pop(dt, []):
            if s not in pos: continue
            sh = min(pos[s]["orig"] * frac, pos[s]["shares"])
            cash -= sh * price * (1 + costs.slip(s))
            pos[s]["shares"] -= sh
            if pos[s]["shares"] <= 1e-9: pos.pop(s)
        smv = sum(p["shares"] * px[s].close.iloc[i] for s, p in pos.items())
        eq = cash - smv
        out.append({"date": dt, "equity": eq, "short_mv": smv, "gross_exposure": smv / eq if eq > 0 else np.nan,
                    "n_positions": len(pos)})
        eq_prev = eq
    E = pd.DataFrame(out).set_index("date")
    return E, pd.DataFrame(taken)


def state_events(trades: pd.DataFrame, ticker: str):
    ev = {}
    for r in trades[trades.ticker == ticker].itertuples():
        legs = json.loads(r.legs)
        ev[r.entry_date] = ("enter_bear", None)
        ev[pd.Timestamp(legs[-1][2])] = ("exit_bear", legs[-1][1])
    return ev


def sleeve_book(U: dict, trades: pd.DataFrame | None, start: str, end: str, mode: str,
                costs: Costs = Costs(), tickers=TICKERS):
    """mode: 'buyhold' | 'longcash' | 'longshort'."""
    _, irx = load_aux()
    dates = U["SPY"].loc[start:end].index
    tb = _tbill_daily(irx, dates)
    curves, expo = [], []
    for s in tickers:
        d = U[s].reindex(dates)
        if d.open.isna().iloc[0]:
            continue
        slip = costs.slip(s)
        ev = state_events(trades, s) if trades is not None and mode != "buyhold" else {}
        # starting state: if a bear trade is open across `start`, begin in that state
        state = 1
        if trades is not None and mode != "buyhold":
            for r in trades[trades.ticker == s].itertuples():
                last = pd.Timestamp(json.loads(r.legs)[-1][2])
                if r.entry_date < dates[0] <= last: state = 0 if mode == "longcash" else -1
        cap = CAP / len(tickers)
        sh, cash = 0.0, cap
        o0 = d.open.iloc[0]
        if state == 1: sh = cap / (o0 * (1 + slip)); cash = 0.0
        elif state == -1: sh = -cap / (o0 * (1 - slip)); cash = 2 * cap
        vals, ex = [], []
        for i, dt in enumerate(dates):
            o, c, dv = d.open.iloc[i], d.close.iloc[i], d["div"].iloc[i]
            gap_days = (dt - dates[i - 1]).days if i else 1
            if i:
                if dv > 0:
                    if sh > 0: sh += sh * dv / c          # reinvest at ex-date close
                    elif sh < 0: cash += sh * dv           # short pays
                if sh < 0: cash -= costs.borrow_annual * (-sh) * d.close.iloc[i - 1] * gap_days / 360.0
                eq_prev = vals[-1]
                long_mv = max(sh, 0) * d.close.iloc[i - 1]
                cash += max(eq_prev - long_mv, 0) * tb.iloc[i]
            e = ev.get(dt)
            if e is not None:
                kind, price = e
                p = o if price is None else price
                # unwind current
                if sh > 0: cash += sh * p * (1 - slip)
                elif sh < 0: cash += sh * p * (1 + slip)
                sh = 0.0
                eq_now = cash
                if kind == "enter_bear":
                    if mode == "longshort": sh = -eq_now / (p * (1 - slip)); cash = eq_now - sh * p * (1 - slip)
                else:
                    sh = eq_now / (p * (1 + slip)); cash = 0.0
            vals.append(cash + sh * c)
            ex.append(abs(sh * c))
        curves.append(pd.Series(vals, index=dates, name=s))
        expo.append(pd.Series(ex, index=dates, name=s))
    C = pd.concat(curves, axis=1)
    X = pd.concat(expo, axis=1).sum(axis=1) / C.sum(axis=1)
    return pd.DataFrame({"equity": C.sum(axis=1), "gross_exposure": X}), C


def perf(E: pd.DataFrame, irx: pd.Series | None = None) -> dict:
    eq = E.equity
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1
    if irx is None: _, irx = load_aux()
    rf = _tbill_daily(irx, eq.index).iloc[1:]
    ex = r - rf.values
    dd = eq / eq.cummax() - 1
    down = ex[ex < 0]
    expo = E.gross_exposure.mean() if "gross_exposure" in E else np.nan
    return {"start": str(eq.index[0].date()), "end": str(eq.index[-1].date()), "final_equity": eq.iloc[-1],
            "total_return": eq.iloc[-1] / eq.iloc[0] - 1, "CAGR": cagr, "ann_vol": r.std() * np.sqrt(252),
            "Sharpe_excess": ex.mean() / ex.std() * np.sqrt(252) if ex.std() > 0 else np.nan,
            "Sortino_excess": ex.mean() / np.sqrt((down ** 2).mean()) * np.sqrt(252) if len(down) else np.nan,
            "max_drawdown": dd.min(), "Calmar": cagr / -dd.min() if dd.min() < 0 else np.nan,
            "avg_gross_exposure": expo,
            "time_in_market": (E.gross_exposure > 0.01).mean() if "gross_exposure" in E else np.nan,
            # annualised mean EXCESS return per unit of average gross exposure (cash interest excluded)
            "exposure_adj_excess_return": (ex.mean() * 252) / expo if expo and expo > 0 else np.nan}
