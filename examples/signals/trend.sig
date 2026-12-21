// Trend filter for a long-only desk (used by examples/crypto-momentum).
// Long when the 20-bar return is positive, sized by return per unit of
// volatility and capped at 3 (negative values clip to 0, so no position). shadowdesk ignores the portfolio block and
// maps positive signal values to long-only weights; sigc needs one to compile.
data:
  prices: load csv from "prices.csv"

params:
  lookback = 20
  vol_window = 20

signal trend:
  momentum = ret(prices, lookback)
  vol = rolling_std(ret(prices, 1), vol_window)
  emit clip(momentum / vol, 0, 3)

portfolio main:
  weights = rank(trend).long_short(top=0.5, bottom=0.5)
  backtest from 2024-01-01 to 2024-12-31
