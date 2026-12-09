"""Event throughput: Rust core (through the Python bindings) vs the pure-Python reference engine.

    python bench/bench.py [--bars 200000] [--symbols 5]

Both engines get identical columnar inputs (a random walk with a target every 10 bars, half with
stops) and must return identical fills; the script checks that before it reports a speed-up.
"""

from __future__ import annotations

import argparse
import platform
import time

import numpy as np
from quantlab.engine import run_arrays


def synth(bars: int, n: int, seed: int = 1) -> tuple[dict, dict]:
    rng = np.random.default_rng(seed)
    t = bars // n
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (t, n)), axis=0))
    o = np.vstack([c[:1], c[:-1]])
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.003, (t, n))))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.003, (t, n))))
    ts = np.repeat(np.arange(t, dtype=np.int64) * 60_000, n)
    ev = {
        "kind": np.zeros(t * n, np.int8),
        "ts": ts,
        "sym": np.tile(np.arange(n, dtype=np.uint32), t),
        "a": o.ravel(),
        "b": h.ravel(),
        "c": lo.ravel(),
        "d": c.ravel(),
        "e": np.full(t * n, 1e6),
    }
    rows = np.arange(9, t, 10)
    m = len(rows) * n
    w = rng.choice([-0.2, 0.0, 0.2], m)
    cl = c[rows].ravel()
    stop = np.where(rng.random(m) < 0.5, cl * (1 - np.sign(w) * 0.02), np.nan)
    stop[w == 0] = np.nan
    tg = {
        "ts": np.repeat(rows * 60_000 + 59_999, n).astype(np.int64),
        "sym": np.tile(np.arange(n, dtype=np.uint32), len(rows)),
        "target": w,
        "kind": np.zeros(m, np.int8),
        "limit": np.full(m, np.nan),
        "stop": stop,
        "tp": np.full(m, np.nan),
    }
    return ev, tg


def timed(fn, repeat: int) -> float:
    best = float("inf")
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t)
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", type=int, default=200_000)
    ap.add_argument("--symbols", type=int, default=5)
    ap.add_argument("--rust-scale", type=int, default=10, help="Rust runs on bars × this")
    a = ap.parse_args()
    ev, tg = synth(a.bars, a.symbols)
    r, p = run_arrays(ev, tg, backend="rust"), run_arrays(ev, tg, backend="python")
    assert np.array_equal(r["fill_price"], p["fill_price"]) and np.array_equal(r["eq_equity"], p["eq_equity"])
    py = timed(lambda: run_arrays(ev, tg, backend="python"), 2)
    big_ev, big_tg = synth(a.bars * a.rust_scale, a.symbols)
    rs = timed(lambda: run_arrays(big_ev, big_tg, backend="rust"), 5)
    n_py, n_rs = len(ev["ts"]), len(big_ev["ts"])
    print(f"machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print(f"fills identical on {n_py:,} events ({len(r['fill_ts']):,} fills)")
    print(f"{'engine':<22}{'events':>12}{'seconds':>10}{'events/s':>14}")
    print(f"{'pure Python':<22}{n_py:>12,}{py:>10.3f}{n_py / py:>14,.0f}")
    print(f"{'Rust core (via pyo3)':<22}{n_rs:>12,}{rs:>10.3f}{n_rs / rs:>14,.0f}")
    print(f"speed-up: {(n_rs / rs) / (n_py / py):.0f}x")


if __name__ == "__main__":
    main()
