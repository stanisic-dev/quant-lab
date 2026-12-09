"""Mechanical checks a backtest must pass before anyone reads its numbers."""

from __future__ import annotations

import numpy as np

from .panel import Panel
from .strategies.base import Strategy


def lookahead_check(strategy: Strategy, panel: Panel, points: int = 6, seed: int = 3) -> list[int]:
    """Re-run the strategy on truncated data and compare the decision of the last visible bar.

    A causal strategy decides the same at bar ``k`` whether or not bars after ``k`` exist. Returns
    the bar indices where it did not (empty list = pass).
    """
    full = strategy.decide(panel).weights
    n = len(panel)
    rng = np.random.default_rng(seed)
    cuts = sorted(set(rng.integers(max(2, n // 10), n, points).tolist()) | {n - 1})
    bad: list[int] = []
    for k in cuts:
        part = strategy.decide(panel.slice(0, k + 1)).weights
        a, b = full[k], part[k]
        if not np.array_equal(np.isnan(a), np.isnan(b)) or not np.allclose(a[~np.isnan(a)], b[~np.isnan(b)]):
            bad.append(int(k))
    return bad
