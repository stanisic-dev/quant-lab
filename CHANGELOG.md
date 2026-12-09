# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[SemVer](https://semver.org/).

## [1.0.0] - 2026-12-09
### Added
- README with quick start, benchmarks, limits, hero clip and screenshots in `docs/media`.
### Changed
- Version 1.0.0 for both crates and the Python package.
### Fixed
- Equity chart axis now includes the benchmark curve, which was clipped at the top.

## [0.9.0] - 2026-12-09
### Added
- Docs landing page and three demo reports: pre-registered Donchian, a 432-variant SMA sweep that
  fails on its holdout, and walk-forward cross-sectional momentum.
- Playwright e2e for the reports: six widths, both themes, no console errors, no horizontal scroll.
- GitHub Pages deploy (separate build and deploy jobs).
- Release workflow: abi3 wheels for Linux, macOS and Windows via maturin-action, sdist, GitHub Release.

## [0.8.0] - 2026-12-09
### Added
- Architecture overview and ADRs 0001–0006, roadmap, milestones, contributing guide, security policy.
- Issue and PR templates, CODEOWNERS, dependabot.
- Makefile (`dev`, `test`, `lint`, `docs`, `e2e`, `bench`, `verify`) and CI: Rust stable,
  Python 3.11–3.13 with coverage.

## [0.7.0] - 2026-12-09
### Added
- CLI `quantlab run | sweep | walkforward | report`, TOML configs, JSON study export.
- Rust vs pure-Python throughput benchmark with an identical-fills check.
### Changed
- ruff format, strict mypy and clippy clean-ups.

## [0.6.0] - 2026-12-09
### Added
- Self-contained HTML report: equity with in-sample/holdout bands, drawdown, R distribution,
  MFE vs MAE, every-variant histogram with the luck threshold, walk-forward folds, segment map,
  pre-registration and cost panels; light and dark themes.
- Overfitting warnings: deflated Sharpe, IS→OOS decay, bootstrap interval, few trades, profit
  concentration, grid-edge optimum, pre-registration, look-ahead, segments.
- Studies: single run, in-sample selection with holdout, walk-forward with stitched out-of-sample.

## [0.5.0] - 2026-12-09
### Added
- Parameter sweep over a process pool; selection with a minimum-trades rule; walk-forward selection.
- data.binance.vision loader: klines, aggTrades, funding, futures metrics with the T+5 rule;
  checksums, cache, microsecond normalisation. Small committed demo dataset.
- Donchian demo pre-registration, locked before the holdout was touched.

## [0.4.0] - 2026-12-09
### Added
- Pre-registration: SHA-256 lock, in-sample data fingerprint, guarded and logged holdout access.
- Segment map (side × regime × volatility) and MFE/MAE summary.

## [0.3.0] - 2026-12-09
### Added
- Four textbook strategies (SMA cross, Donchian, RSI mean reversion, cross-sectional momentum),
  causal indicators and a look-ahead check.
- Walk-forward, purged/embargoed K-fold and holdout splits.
- Stationary block bootstrap with Politis–White block length; Benjamini–Hochberg;
  probabilistic and deflated Sharpe.

## [0.2.0] - 2026-12-09
### Added
- pyo3/maturin bindings with columnar NumPy inputs and outputs.
- Pure-Python reference engine and hypothesis golden tests (bit-identical fills).

## [0.1.0] - 2026-12-09
### Added
- Rust event engine: market/limit orders, stops, take-profits, slippage, square-root impact,
  maker/taker fees, perpetual funding; portfolio accounting with round trips, R and excursions;
  summary metrics; proptest identities; criterion benchmark.
