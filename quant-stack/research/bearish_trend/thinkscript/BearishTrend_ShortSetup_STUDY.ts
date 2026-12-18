# ==========================================================================
# BearishTrend_ShortSetup  (thinkorswim STUDY, daily chart) -- RESEARCH ONLY
# NOT VALIDATED. In the 2007-2026 study on SPY QQQ AAPL MSFT NVDA AMZN META GOOGL,
# every short configuration tested (183 experiment ids) had NEGATIVE expectancy
# in the training period, and the pre-registered spec below lost in the
# untouched 2023-2026 test (-0.33 R/trade, 90% CI -0.53..-0.12, n=39).
# Kept so the setup can be inspected visually; do not trade it as an edge.
#
# Spec (all on the signal-day close; entry would be the next open):
#   bear state      : 21 EMA < 50 SMA
#   breakdown       : close < lowest low of the prior 5 sessions
#   F1              : 50 SMA below its value 5 sessions ago (declining)
#   F2              : close < 200 SMA
#   F3              : volume >= 1.2 x average volume of the PRIOR 20 sessions
#   F4              : bearish candle (close < open) closing in bottom 30% of range
# Exit spec tested (E): 50% covered at 2 ATR profit, rest trailed 2.5 ATR from the
# lowest low, initial stop 2 ATR; ATR(14, Wilder) frozen at the signal bar.
# ==========================================================================
input rvolMin = 1.2;
input clvMax = 0.30;

def ema21 = ExpAverage(close, 21);
def sma50 = Average(close, 50);
def sma200 = Average(close, 200);
def atr14 = MovingAverage(AverageType.WILDERS, TrueRange(high, close, low), 14);
def rvol = volume / Average(volume, 20)[1];
def rng = high - low;
def clv = if rng > 0 then (close - low) / rng else 0.5;

def bearState = ema21 < sma50;
def breakdown = close < Lowest(low[1], 5);
def f1 = sma50 < sma50[5];
def f2 = close < sma200;
def f3 = rvol >= rvolMin;
def f4 = close < open and clv <= clvMax;

def setup = bearState and breakdown and f1 and f2 and f3 and f4;

plot Signal = if setup then high + 0.25 * atr14 else Double.NaN;
Signal.SetPaintingStrategy(PaintingStrategy.ARROW_DOWN);
Signal.SetDefaultColor(Color.MAGENTA);
plot StopLevel = if setup then close + 2 * atr14 else Double.NaN;   # approx: real stop uses next open
StopLevel.SetPaintingStrategy(PaintingStrategy.DASHES);
StopLevel.SetDefaultColor(Color.RED);

AddLabel(yes, "Short setup: RESEARCH ONLY - failed OOS", Color.GRAY);
AddLabel(yes, "RVOL " + Round(rvol, 2), if f3 then Color.YELLOW else Color.GRAY);
AddLabel(yes, if bearState then "21EMA<50SMA" else "21EMA>50SMA", if bearState then Color.RED else Color.GREEN);
