# Roadmap

## Done (1.0)
- Rust event engine: market/limit orders, stops, take-profits, slippage and impact, fees, funding
- Portfolio accounting with partial closes, flips, round trips, MFE/MAE, R multiples
- Pure-Python reference engine and bit-identical golden tests
- data.binance.vision loader: klines, aggTrades, funding, metrics (T+5), checksums, cache
- Walk-forward, purged/embargoed K-fold, holdout split
- Pre-registration with SHA-256 lock and holdout guard
- Stationary bootstrap, Benjamini–Hochberg, probabilistic and deflated Sharpe
- Segment map, overfitting warnings, self-contained HTML report, CLI

## Next
- Callback strategies: an optional `on_fill` hook so a strategy can react to its own fills
- Point-in-time universes from listing/delisting dates instead of a fixed symbol list
- Probability of backtest overfitting (CSCV) next to the deflated Sharpe
- Parquet cache for faster reloads of large aggTrades ranges

## Later
- Order-book replay for queue-aware limit fills
- Multi-currency accounting (coin-margined contracts)
- Report diffing: two studies side by side
