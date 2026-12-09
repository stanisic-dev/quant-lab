# Architecture

quant-lab has two halves with a hard line between them. The **Rust core** decides what a strategy
*gets*: fills, costs, positions, equity. The **Python package** decides what a result *means*: which
data was allowed, which variants were tried, what was seen before the holdout, and how sure we can be.

```mermaid
flowchart LR
    subgraph data[Data]
      BV[(data.binance.vision<br/>klines · aggTrades · funding · metrics)]
      C[(local cache<br/>sha256-checked zips)]
      BV -- download + checksum --> C
    end
    subgraph py[Python: quantlab]
      L[loaders<br/>point-in-time timestamps]
      P[Panel<br/>T × N bars]
      S[strategies<br/>decide → weights, stops]
      LA[look-ahead check]
      T[targets<br/>ts = bar close]
      R[research<br/>sweep · walk-forward]
      PR[pre-registration<br/>sha256 lock + holdout guard]
      V[validation<br/>bootstrap · BH · DSR · segments · MFE/MAE]
      W[overfitting warnings]
      H[HTML report]
      CLI[CLI]
    end
    subgraph rs[Rust: quantlab-core]
      E[event loop]
      O[order + fill simulation<br/>market · limit · stop · TP · slippage · fees · funding]
      A[portfolio accounting<br/>round trips · excursions]
      M[metrics]
    end
    C --> L --> P --> S --> T
    S -. truncated re-runs .-> LA
    T -- NumPy arrays via pyo3 --> E
    E --> O --> A --> M
    A -- fills · trades · equity --> R
    PR -- gates --> R
    R --> V --> W --> H
    CLI --> R
```

## Data flow of one study

1. **Load.** `quantlab.data.binance` pulls monthly dumps (daily files for the current month), checks each
   against its published SHA-256, caches it, and normalises timestamps. Every row carries
   `available_at`: bar close, trade time, funding settlement, or `create_time + 5 min` for the futures
   `metrics` dumps. See [ADR 0005](adr/0005-point-in-time-data.md).
2. **Decide.** A strategy maps a `Panel` to `(T, N)` matrices of target weights and optional stops.
   Row `t` may use bars `<= t` only. `checks.lookahead_check` re-runs the strategy on truncated
   panels and compares the last visible decision; a difference is a look-ahead bug.
3. **Target.** `weights_to_targets` emits a row only when a weight changes, stamped with the close time
   of the deciding bar. The engine refuses to fill it on any event with the same or an earlier timestamp.
4. **Execute.** The Rust engine merges market events and targets by timestamp (market data first on
   ties), converts each target into an order (`delta = target × equity / last − position`), fills it on
   the next event of that symbol, applies stops and take-profits, charges fees, slippage and funding, and
   books round trips with their MFE/MAE. Output crosses back as NumPy arrays.
5. **Judge.** `research` sweeps grids (multiprocessing) and runs walk-forward selection; `study`
   assembles a result with the deflated Sharpe of the pick, a stationary-bootstrap interval of the
   out-of-sample mean, a BH-corrected segment map and the overfitting warnings.
6. **Report.** One HTML file, data inline, no network requests.

## Package map

| path | role |
| --- | --- |
| `crates/quantlab-core/src/types.rs` | events, targets, orders, fills, round trips, cost model |
| `crates/quantlab-core/src/engine.rs` | event loop, fill rules, protective exits |
| `crates/quantlab-core/src/portfolio.rs` | cash, positions, partial closes, flips, funding, excursions |
| `crates/quantlab-core/src/metrics.rs` | Sharpe, Sortino, drawdown, profit factor, R |
| `crates/quantlab-py` | pyo3 bindings (`quantlab._core`), columnar NumPy in and out |
| `python/quantlab/engine_ref.py` | pure-Python mirror of the core (golden tests, benchmark baseline) |
| `python/quantlab/engine.py` | `Panel` → events, weights → targets, `backtest()` |
| `python/quantlab/data/` | data.binance.vision loader |
| `python/quantlab/strategies/` | strategy protocol and four textbook strategies |
| `python/quantlab/splits.py` | walk-forward, purged/embargoed K-fold, holdout split |
| `python/quantlab/prereg.py` | pre-registration lock and holdout guard |
| `python/quantlab/bootstrap.py` · `multiple.py` · `sharpe.py` | stationary bootstrap, BH, PSR/DSR |
| `python/quantlab/segments.py` · `excursions.py` | segment map, MFE/MAE |
| `python/quantlab/research.py` · `study.py` | sweeps, walk-forward, study assembly |
| `python/quantlab/report/` | HTML template and renderer |
| `python/quantlab/cli.py` | command line |

## The fill rules (shared by both engines)

| situation | fill |
| --- | --- |
| market order | next event: bar open (or trade price) ± slippage (+ √-participation impact on bars), taker fee |
| buy limit `L` | bar opens ≤ `L`: at the open, taker. Else low **<** `L`: at `L`, maker. Touch = no fill |
| long stop `S` | bar opens ≤ `S`: open − slippage. Else low ≤ `S`: `S` − slippage. Taker fee |
| long take-profit `T` | bar opens ≥ `T`: open. Else high **>** `T`: at `T`. Maker fee |
| stop and TP in one bar | stop first |
| funding | position notional × rate; positive rate: longs pay |
| excursions | bar range on every bar the trade is open (entry and exit bars included) |

The golden tests (`tests/test_golden.py`) run hypothesis-generated markets and order flows through
both implementations and require bit-identical fills, round trips and equity.
