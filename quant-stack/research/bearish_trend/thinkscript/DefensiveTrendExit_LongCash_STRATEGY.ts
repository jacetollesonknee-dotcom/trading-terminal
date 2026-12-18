# ==========================================================================
# DefensiveTrendExit_LongCash  (thinkorswim STRATEGY, daily chart)
# Research ref: research/bearish_trend/REPORT.md  (config "A_cross | exit B")
#
# WHAT THIS IS: a long-exit / risk-reduction overlay. It is the only rule set in
# the study that held up out of sample, and only as a DRAWDOWN reducer:
#   walk-forward OOS 2012-2026, 8-ticker equal weight:
#     overlay   CAGR 20.6%  vol 16.8%  Sharpe 1.10  maxDD -28%
#     buy&hold  CAGR 27.6%  vol 23.3%  Sharpe 1.09  maxDD -44%
#     static vol-matched B&H+T-bills: CAGR 19.6%, Sharpe 1.07, maxDD -32%
#   Sharpe improvement vs B&H is NOT statistically significant (90% CI -0.16..+0.18).
# WHAT THIS IS NOT: a short-selling signal. Shorting on these rules lost money
# in every test period (see REPORT.md). Do not flip this to short.
#
# Rules (all evaluated on the daily CLOSE, orders fill at the NEXT bar's OPEN):
#   Go to cash : 21 EMA crosses below 50 SMA
#   Re-enter   : first close above the 50 SMA after the cross
# ==========================================================================
input fastLength = 21;
input slowLength = 50;

def ema21 = ExpAverage(close, fastLength);
def sma50 = Average(close, slowLength);
def crossDn = ema21 crosses below sma50;

# bear = 1 from the cross bar until the first LATER close above the 50 SMA
def bear = CompoundValue(1,
             if crossDn then 1
             else if bear[1] == 1 and close > sma50 then 0
             else bear[1], 0);

def goCash = bear == 1 and bear[1] == 0;
def goLong = bear == 0 and (bear[1] == 1 or BarNumber() == slowLength + 1);

# open[-1] = next session's open (thinkScript strategies fill there by default)
AddOrder(OrderType.SELL_TO_CLOSE, goCash, open[-1], tickcolor = Color.RED, arrowcolor = Color.RED, name = "TrendExit");
AddOrder(OrderType.BUY_TO_OPEN, goLong, open[-1], tickcolor = Color.GREEN, arrowcolor = Color.GREEN, name = "TrendReEntry");

plot FastMA = ema21;  FastMA.SetDefaultColor(Color.CYAN);
plot SlowMA = sma50;  SlowMA.SetDefaultColor(Color.ORANGE);
AssignPriceColor(if bear == 1 then Color.DARK_RED else Color.CURRENT);
AddLabel(yes, if bear == 1 then "RISK-OFF (cash)" else "RISK-ON (long)", if bear == 1 then Color.RED else Color.GREEN);
