"""Golden tests: the Rust core and the pure-Python reference must agree fill for fill, bit for bit."""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from quantlab.engine import Costs, Targets, panel_events, run_arrays

from .conftest import random_panel

KEYS = [
    "fill_ts",
    "fill_sym",
    "fill_qty",
    "fill_price",
    "fill_fee",
    "fill_reason",
    "tr_sym",
    "tr_side",
    "tr_entry_ts",
    "tr_exit_ts",
    "tr_entry_price",
    "tr_exit_price",
    "tr_qty",
    "tr_gross",
    "tr_fees",
    "tr_funding",
    "tr_net",
    "tr_r",
    "tr_mfe",
    "tr_mae",
    "tr_exit_reason",
    "eq_ts",
    "eq_equity",
    "eq_gross",
]


def assert_identical(a: dict, b: dict) -> None:
    for k in KEYS:
        x, y = np.asarray(a[k]), np.asarray(b[k])
        assert x.shape == y.shape, k
        if x.dtype.kind == "f":
            assert np.array_equal(x, y, equal_nan=True), f"{k} differs"
        else:
            assert np.array_equal(x, y), f"{k} differs"
    for k in ("fees_paid", "funding_paid", "events_processed"):
        assert a[k] == b[k], k


def make_targets(
    rng: np.random.Generator, panel, n_targets: int, p_limit: float, p_stop: float, p_tp: float
) -> Targets:
    t_n, n = panel.close.shape
    rows = []
    for _ in range(n_targets):
        t = int(rng.integers(0, t_n - 1))
        j = int(rng.integers(0, n))
        c = panel.close[t, j]
        w = float(rng.choice([-1.0, -0.5, 0.0, 0.3, 1.0, 1.5]))
        side = 1 if w >= 0 else -1
        lim = c * (1 - side * rng.uniform(0, 0.02)) if rng.random() < p_limit else np.nan
        stp = c * (1 - side * rng.uniform(0.005, 0.05)) if rng.random() < p_stop else np.nan
        tp = c * (1 + side * rng.uniform(0.005, 0.08)) if rng.random() < p_tp else np.nan
        rows.append((int(panel.close_ts[t]), j, w, 0 if np.isnan(lim) else 1, lim, stp, tp))
    rows.sort(key=lambda r: r[0])
    if not rows:
        return Targets.empty()
    c = list(zip(*rows, strict=True))
    return Targets(
        np.array(c[0], np.int64),
        np.array(c[1], np.uint32),
        np.array(c[2]),
        np.array(c[3], np.int8),
        np.array(c[4]),
        np.array(c[5]),
        np.array(c[6]),
    )


@settings(max_examples=60, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    n_targets=st.integers(0, 80),
    p_limit=st.floats(0, 1),
    p_stop=st.floats(0, 1),
    p_tp=st.floats(0, 1),
    impact=st.sampled_from([0.0, 25.0]),
    funding=st.booleans(),
)
def test_bars_rust_equals_python(seed, n_targets, p_limit, p_stop, p_tp, impact, funding):
    panel = random_panel(seed, t=120, n=3)
    if funding:
        rng = np.random.default_rng(seed + 1)
        for s in panel.symbols:
            ts = panel.ts[::3] + 8 * 3_600_000
            panel.funding[s] = np.column_stack([ts, rng.normal(0.0001, 0.0003, len(ts))])
    rng = np.random.default_rng(seed)
    tg = make_targets(rng, panel, n_targets, p_limit, p_stop, p_tp).as_dict()
    ev = panel_events(panel)
    costs = Costs(taker_bps=4.0, maker_bps=1.0, slippage_bps=3.0, impact_bps=impact)
    a = run_arrays(ev, tg, 50_000.0, costs, "rust")
    b = run_arrays(ev, tg, 50_000.0, costs, "python")
    assert_identical(a, b)


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), n_targets=st.integers(1, 40))
def test_trade_prints_rust_equals_python(seed, n_targets):
    rng = np.random.default_rng(seed)
    m = 400
    ts = np.cumsum(rng.integers(1, 50, m)).astype(np.int64)
    px = 50 * np.exp(np.cumsum(rng.normal(0, 0.002, m)))
    sym = rng.integers(0, 2, m).astype(np.uint32)
    z = np.zeros(m)
    ev = {
        "kind": np.ones(m, np.int8),
        "ts": ts,
        "sym": sym,
        "a": px,
        "b": rng.uniform(0.1, 3, m),
        "c": z,
        "d": z,
        "e": z,
    }
    rows = []
    for _ in range(n_targets):
        i = int(rng.integers(0, m - 1))
        w = float(rng.choice([-1.0, 0.0, 1.0]))
        lim = px[i] * (1 - np.sign(w or 1) * 0.001) if rng.random() < 0.4 else np.nan
        stp = px[i] * (1 - np.sign(w or 1) * 0.004) if rng.random() < 0.6 else np.nan
        rows.append((int(ts[i]), int(sym[i]), w, 0 if np.isnan(lim) else 1, lim, stp, np.nan))
    rows.sort(key=lambda r: r[0])
    c = list(zip(*rows, strict=True))
    tg = {
        "ts": np.array(c[0], np.int64),
        "sym": np.array(c[1], np.uint32),
        "target": np.array(c[2]),
        "kind": np.array(c[3], np.int8),
        "limit": np.array(c[4]),
        "stop": np.array(c[5]),
        "tp": np.array(c[6]),
    }
    a = run_arrays(ev, tg, 10_000.0, Costs(), "rust")
    b = run_arrays(ev, tg, 10_000.0, Costs(), "python")
    assert_identical(a, b)


def test_golden_fixture_has_real_activity():
    panel = random_panel(7, t=200, n=4)
    tg = make_targets(
        np.random.default_rng(7),
        panel,
        150,
        0.3,
        0.7,
        0.4,
    ).as_dict()
    ev = panel_events(panel)
    a = run_arrays(ev, tg, backend="rust")
    b = run_arrays(ev, tg, backend="python")
    assert_identical(a, b)
    reasons = set(a["fill_reason"].tolist())
    assert {0, 1, 2, 3} <= reasons, f"fixture should exercise every fill type, got {reasons}"
    assert len(a["tr_net"]) > 30
