# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[SemVer](https://semver.org/).

## [1.0.0] - 2026-12-09
### Added
- Release workflow: abi3 wheels for Linux, macOS and Windows via maturin-action, sdist, GitHub Release.
- GitHub Pages deploy of the docs page and demo reports (separate build and deploy jobs).
- README with benchmarks, media and quick start; ADRs 0001–0006.
### Changed
- Version 1.0.0 for both crates and the Python package.

## [0.9.0] - 2026-12-09
### Added
- Playwright e2e for the reports: six widths, both themes, no console errors, no horizontal scroll.
- Docs landing page linking three demo reports.

## [0.8.0] - 2026-12-09
### Added
- CLI `quantlab run | sweep | walkforward | report`, TOML configs, JSON study export.

## [0.7.0] - 2026-12-09
### Added
- Self-contained HTML report: equity with in-sample/holdout bands, drawdown, R distribution,
  MFE vs MAE, every-variant histogram with the luck threshold, walk-forward folds, segment map,
  pre-registration and cost panels; light and dark themes.
- Overfitting warnings: deflated Sharpe, IS→OOS decay, bootstrap interval, few trades, profit
  concentration, costs eating the edge, grid-edge optimum, pre-registration, look-ahead, segments.

## [0.6.0] - 2026-12-09
### Added
- Studies: single run, in-sample selection with holdout, walk-forward with stitched out-of-sample.
- Parameter sweep over a process pool; selection with a minimum-trades rule.

## [0.5.0] - 2026-12-09
### Added
- Pre-registration: SHA-256 lock, in-sample data fingerprint, guarded and logged holdout access.

## [0.4.0] - 2026-12-09
### Added
- Walk-forward, purged/embargoed K-fold and holdout splits.
- Stationary block bootstrap with Politis–White block length; Benjamini–Hochberg;
  probabilistic and deflated Sharpe; segment map; MFE/MAE summary.
- Four textbook strategies and a look-ahead check.

## [0.3.0] - 2026-12-09
### Added
- data.binance.vision loader: klines, aggTrades, funding, futures metrics with the T+5 rule;
  checksums, cache, microsecond normalisation. Small committed demo dataset.

## [0.2.0] - 2026-12-09
### Added
- pyo3/maturin bindings with columnar NumPy inputs and outputs.
- Pure-Python reference engine and hypothesis golden tests (bit-identical fills).

## [0.1.0] - 2026-12-09
### Added
- Rust event engine: market/limit orders, stops, take-profits, slippage, square-root impact,
  maker/taker fees, perpetual funding; portfolio accounting with round trips, R and excursions;
  summary metrics; proptest identities; criterion benchmark.
