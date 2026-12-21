// Cross-sectional momentum for an equity desk (used by examples/nse-equity).
// Ranks the 60-bar return across the symbols, skipping the most recent 5
// bars, and keeps only the names above the cross-sectional average.
data:
  prices: load csv from "prices.csv"

params:
  lookback = 60
  skip = 5

signal xs_momentum:
  r = ret(lag(prices, skip), lookback)
  emit max(zscore(r), 0)

portfolio main:
  weights = rank(xs_momentum).long_short(top=0.5, bottom=0.5)
  backtest from 2024-01-01 to 2024-12-31
