# 0001 · Rust core, Python shell

**Status:** accepted · 0.1.0

## Context
Research needs two things that pull in opposite directions. The execution simulation runs inside every
sweep and every walk-forward fold, millions of events per study, so it must be fast. The analysis
around it (statistics, splits, reports) changes often and benefits from NumPy and a REPL.

A pure-Python engine is easy to read but caps sweeps at a few hundred thousand events per second. A
pure-Rust tool would make every new statistic a compile cycle and lock out the people who would use it.

## Decision
The engine — event loop, order and fill simulation, accounting, base metrics — is a Rust crate with no
dependencies, exposed through pyo3/maturin as `quantlab._core`. Everything that judges results is
Python. The boundary is columnar: NumPy arrays in, NumPy arrays out, one call per backtest, the GIL
released for the run.

A pure-Python reference engine (`engine_ref.py`) mirrors the core expression by expression.

## Consequences
- ~26× more events per second than the reference on the same machine (README, *Benchmarks*).
- Two implementations of the fill rules is a maintenance cost; the golden tests turn it into a
  correctness check: any change must land in both or CI fails.
- Wheels are built per platform (abi3, one wheel covers Python 3.11+).
- Strategies cannot react to individual fills inside the engine; see ADR 0002.
