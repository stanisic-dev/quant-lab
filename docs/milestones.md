# Milestones

Each milestone maps to a tag. Issues are written so they can be created on GitHub as-is
(`tools/gh-bootstrap.json` holds the same list in machine-readable form).

## M1 · Engine core — v0.1.0
- #1 Event, order, fill and round-trip types (`area:core`, `type:feature`)
- #2 Event loop with market and limit fills, stops and take-profits (`area:core`)
- #3 Portfolio accounting: partial closes, flips, funding, excursions (`area:core`)
- #4 Proptest accounting identities (`area:core`, `type:test`)
- #5 Criterion throughput benchmark (`area:core`, `type:perf`)

## M2 · Python bindings and reference engine — v0.2.0
- #6 pyo3/maturin bindings with NumPy columns (`area:bindings`)
- #7 Pure-Python reference engine (`area:python`)
- #8 Golden tests: identical fills across engines (`type:test`)
- #9 Cost model ADR and slippage/impact (`type:docs`)

## M3 · Data — v0.3.0
- #10 data.binance.vision loader with checksums and cache (`area:data`)
- #11 Point-in-time timestamps incl. microsecond files and metrics T+5 (`area:data`)
- #12 Committed demo dataset (`area:data`)

## M4 · Validation — v0.4.0
- #13 Walk-forward and purged/embargoed splits (`area:validation`)
- #14 Stationary bootstrap with automatic block length (`area:validation`)
- #15 Benjamini–Hochberg and deflated Sharpe (`area:validation`)
- #16 Segment map and MFE/MAE (`area:validation`)
- #17 Parameter sweep with multiprocessing (`area:research`)

## M5 · Pre-registration and studies — v0.5.0
- #18 SHA-256 locked pre-registration and holdout guard (`area:validation`)
- #19 Study assembly: single, selection, walk-forward (`area:research`)
- #20 Look-ahead check for strategies (`area:validation`)

## M6 · Reports and CLI — v0.6.0 … v0.9.0
- #21 Self-contained HTML report, light and dark (`area:report`)
- #22 Overfitting warnings panel (`area:report`)
- #23 CLI: run, sweep, walkforward, report (`area:cli`)
- #24 Demo reports and docs page (`type:docs`)
- #25 Playwright e2e of the reports at six widths (`type:test`)

## M7 · Release — v1.0.0
- #26 CI matrix (Rust stable, Python 3.11–3.13) (`type:chore`)
- #27 Wheels for Linux, macOS, Windows via maturin-action (`type:chore`)
- #28 GitHub Pages deploy of the docs (`type:chore`)
- #29 README, benchmarks, media (`type:docs`)
