<!-- quant-lab · README styled per stanisic-dev README-STYLE.md -->
<p align="center">
  <a href="https://stanisic-dev.github.io/quant-lab/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/media/banner-dark.png">
      <source media="(prefers-color-scheme: light)" srcset="docs/media/banner-light.png">
      <img alt="quant-lab — Backtesting that refuses to lie" src="docs/media/banner-dark.png" width="100%">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://github.com/stanisic-dev/quant-lab/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/stanisic-dev/quant-lab/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2ea44f?style=flat-square"></a>
  <a href="https://github.com/stanisic-dev/quant-lab/releases"><img alt="Release" src="https://img.shields.io/github/v/release/stanisic-dev/quant-lab?style=flat-square&color=ff8a3d"></a>
  <a href="https://github.com/stanisic-dev/quant-lab"><img alt="Rust" src="https://img.shields.io/badge/language-Rust-b7410e?style=flat-square&logo=rust&logoColor=white"></a>
  <a href="https://stanisic-dev.github.io/quant-lab/"><img alt="Live demo" src="https://img.shields.io/badge/demo-live-ff5a1f?style=flat-square&logo=googlechrome&logoColor=white"></a>
  <a href="https://github.com/stanisic-dev/quant-lab"><img alt="Python" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue?style=flat-square"></a>
</p>

# quant-lab

**Backtesting that refuses to lie**

A backtesting lab built to show when a result is **not** real. It has an event-driven engine in Rust and a Python layer for research. The Python side covers walk-forward selection, a SHA-256 pre-registration lock, a stationary bootstrap, Benjamini–Hochberg, the deflated Sharpe ratio and a segment map. Output is a self-contained HTML report.

<p align="center">
  <a href="https://stanisic-dev.github.io/quant-lab/"><img alt="Open the live demo" src="https://img.shields.io/badge/%E2%96%B6%20%20Live%20demo-stanisic--dev.github.io%2Fquant--lab-ff5a1f?style=for-the-badge"></a>
</p>

![A 432-variant sweep that wins in sample and fails on the holdout](docs/media/hero.gif)

<sub>[MP4 version](docs/media/hero.mp4) · live demo reports: [docs/index.html](docs/index.html)</sub>

## Why I built it

I do trading research at Formion. Most strategy ideas I test die out of sample. The dangerous ones are those that look excellent first. A few habits kept me from fooling myself:

- Choose only on past data.
- Lock the plan before opening the holdout.
- Count every variant tried.
- Report results per segment, not just the pooled total.

quant-lab packages those habits as a small open tool with generic example strategies. It contains none of the research itself: no strategies, parameters or data from that work.

The rule is simple: every report shows the headline number and every reason not to trust it, side by side.

## Quick start

```bash
git clone https://github.com/stanisic-dev/quant-lab && cd quant-lab
python3 -m venv .venv && . .venv/bin/activate && make dev   # builds the Rust core (needs rustup)
quantlab sweep --strategy sma_cross --data demo --grid fast=10,20,40 --grid slow=50,100,200 --holdout-start 2024-01-01 -o sweep.html
```

Open `sweep.html` in any browser; it has no external dependencies. The `demo` data is committed (`examples/data`, about 1 MB of public Binance klines), so this works offline. `--data binance` downloads other symbols from data.binance.vision.

## The three demo reports

| Report | What it shows | Verdict |
|---|---|---|
| [How a backtest lies](docs/reports/sma-overfit.html) | 432 SMA crossovers on hourly BTC. Picked on 2024 with Sharpe **2.82**, it scores **−0.34** on 2025. Deflated Sharpe is 46%. | Fails on the holdout |
| [Donchian, pre-registered](docs/reports/donchian-prereg.html) | Grid and success criteria hashed before the 2024–2025 holdout was opened once. Holdout Sharpe 0.91, but the bootstrap interval includes zero. | Positive, not beyond luck |
| [Momentum, walk-forward](docs/reports/momentum-walkforward.html) | Cross-sectional momentum, re-selected on each training window. Stitched out-of-sample Sharpe 0.95. | Positive, interval covers zero |

None of them is a recommendation. They are examples of what the warnings catch.

| | |
|---|---|
| ![Overfitting warnings](docs/media/warnings-dark.png) | ![Every variant tried](docs/media/variants-dark.png) |
| ![Light theme](docs/media/overfit-light.png) | ![Phone width](docs/media/donchian-mobile.png) |

## Features

**Engine (Rust, `quantlab-core`)**
- Processes bars and trade ticks as one event stream. A decision made at a bar close fills only on a later event, so look-ahead cannot creep in through execution.
- Market and limit orders, stop-loss and take-profit, with gaps through the stop filled at the open.
- Slippage in bps, plus square-root impact; separate taker and maker fees; funding on perpetuals.
- Portfolio accounting with partial closes and flips. Fees and funding are allocated per trade. MFE/MAE come from the bar range, and R is measured against the initial stop.
- A pure-Python reference engine (`quantlab.engine_ref`) produces **bit-identical** fills. Hypothesis checks this on random markets.

**Research (Python, `quantlab`)**
- data.binance.vision loader for klines, aggTrades and metrics. It caches files, verifies checksums and stamps every row with the time it became known. Metrics count from T+5 minutes, not T.
- Strategy API: a strategy returns target weights per bar, and the engine handles execution.
- Splits: walk-forward (anchored or rolling) and purged, embargoed k-fold.
- `prereg`: canonical JSON plus a SHA-256 lock and a data fingerprint. `open_holdout` refuses to run if the plan changed, and records each opening.
- Statistics: stationary block bootstrap (Politis–Romano, with automatic block length), BH q-values, PSR and deflated Sharpe.
- Segment map: side × market regime × volatility tercile, with a minimum n and BH applied across cells.
- Sweeps run across processes. A look-ahead check re-runs decisions with future bars removed.
- CLI: `quantlab run | sweep | walkforward | report`. Options can also come from a TOML `--config`.

## Architecture

```mermaid
flowchart LR
  D[data.binance.vision] -->|cache + checksum| P[Panel]
  P --> S[Strategy: target weights]
  S --> T[Targets]
  P --> E
  T --> E[Rust engine<br/>fills, portfolio, metrics]
  E --> R[Result]
  R --> V[Validation<br/>bootstrap · BH · DSR · segments]
  V --> H[HTML report]
  L[prereg lock] -. gates .-> V
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Decisions: [docs/adr](docs/adr) — Rust core with a Python shell, event-driven execution with vectorised decisions, the cost model, the stationary bootstrap, point-in-time data and pre-registration.

## Benchmarks

Benchmark: 1M bars × 10 symbols, with a decision on every bar, so it exercises the engine rather than an idle loop.

| Path | Throughput | vs Python |
|---|---|---|
| Rust core, criterion (`cargo bench`) | ~10.5 M events/s (95 ms per run) | 35× |
| Rust core through pyo3 (`bench/bench.py`) | ~7.9 M events/s | 26× |
| Pure-Python reference engine | ~0.30 M events/s | 1× |

I measured these on a shared, busy Linux server, so treat them as a lower bound. Reproduce with `make bench`.

## Tests

- Rust: unit tests for the engine and portfolio, plus proptest invariants (equity reconciles to cash plus closed P&L, no fill precedes its decision, fees add up, excursions stay inside the price path).
- Python: pytest + hypothesis. Golden tests require Rust and Python to give identical fills; there are also statistics checks against known values and the CLI end to end. Coverage is about 94%.
- Browser: Playwright opens every report at 360, 390, 768, 1024, 1440 and 1920 px in both themes. It fails on console errors, failed requests, horizontal scroll or clipped text.
- `make verify` runs everything CI runs: fmt, clippy, ruff, mypy, all tests, rebuilding the docs (checked for an identical diff) and the browser suite.

## Project structure

```text
Cargo.lock
Cargo.toml
bench/bench.py
crates/quantlab-core/
crates/quantlab-py/
e2e/package-lock.json
e2e/package.json
e2e/playwright.config.js
e2e/tests/
examples/data/
examples/prereg/
pyproject.toml
python/quantlab/
rust-toolchain.toml
tests/__init__.py
tests/conftest.py
tests/test_cli.py
tests/test_data.py
tests/test_golden.py
tests/test_prereg.py
tests/test_report.py
tests/test_research.py
tests/test_stats.py
tests/test_strategies.py
tools/build_docs.py
tools/fetch_demo_data.py
docs/            the browser demo, served by GitHub Pages
```

## Limits

- The demo universe is ten large spot pairs chosen today. It has survivorship bias, and the reports say so. Use your own point-in-time universe for real work.
- There is no order-book queue model. Limit orders fill when price trades through, which is optimistic for large size.
- Strategies emit target weights. Callback-style strategies that react to their own fills are not supported yet (see [ROADMAP](docs/ROADMAP.md)).
- Funding uses historical settlement rates (Binance `fundingRate` dumps or your own series). It is applied at settlement times, not forecast.
- A clean report is not proof of an edge. It means the checks listed here did not find a problem.

## Project

[CHANGELOG](CHANGELOG.md) · [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md) · [ROADMAP](docs/ROADMAP.md) · [milestones](docs/milestones.md)

MIT © Stanišić (stanisic-dev) — stanisic.dev@gmail.com
## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Issues and pull requests are welcome. Please keep changes small and run the tests before opening a PR; a bug report with a failing input is the most useful thing you can send me.

---

<p align="center">
  <a href="https://github.com/stanisic-dev"><img alt="stanisic-dev" src="docs/media/banner-mark.svg" width="28" height="28"></a><br>
  <sub>Part of the <a href="https://github.com/stanisic-dev"><b>stanisic-dev</b></a> portfolio · built by Stanišić in Belgrade · <a href="mailto:stanisic.dev@gmail.com">stanisic.dev@gmail.com</a></sub>
</p>
