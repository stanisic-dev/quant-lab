"""Evaluation, parameter sweeps and walk-forward, built on the engine."""

from __future__ import annotations

import itertools
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .engine import Costs, Result, backtest, weights_to_targets
from .panel import Panel
from .splits import Fold
from .strategies import make


def evaluate(
    strategy_name: str,
    params: dict[str, Any],
    panel: Panel,
    rows: tuple[int, int] | None = None,
    *,
    costs: Costs | None = None,
    initial_cash: float = 100_000.0,
    flatten_at_end: bool = True,
    backend: str = "rust",
) -> Result:
    """Backtest one variant on rows ``[a, b)`` of ``panel``.

    The strategy sees every bar before ``b`` (so indicators are warmed up by real history), but only
    decisions made inside the window are traded. With ``flatten_at_end`` the book is closed on the
    last bar, so every round trip is counted with its costs.
    """
    a, b = rows if rows is not None else (0, len(panel))
    strat = make(strategy_name, **params)
    dec = strat.decide(panel.slice(0, b))
    w = dec.weights[a:b].copy()
    st = None if dec.stops is None else dec.stops[a:b]
    tp = None if dec.take_profits is None else dec.take_profits[a:b]
    if flatten_at_end and len(w) >= 2:
        w[-2] = np.where(np.isnan(panel.close[b - 2]), np.nan, 0.0)
        w[-1] = np.nan
    sub = panel.slice(a, b)
    targets = weights_to_targets(sub, w, st, tp)
    res = backtest(sub, targets, costs=costs, initial_cash=initial_cash, backend=backend)  # type: ignore[arg-type]
    res.meta = {"strategy": strategy_name, "params": dict(params), "rows": [a, b]}
    return res


def grid_product(grid: dict[str, list[Any]]) -> list[dict[str, Any]]:
    keys = list(grid)
    return [dict(zip(keys, v, strict=True)) for v in itertools.product(*(grid[k] for k in keys))]


def per_period_sharpe(r: np.ndarray) -> float:
    r = r[np.isfinite(r)]
    if len(r) < 3:
        return float("nan")
    s = r.std(ddof=1)
    return float(r.mean() / s) if s > 0 else 0.0


@dataclass
class Variant:
    params: dict[str, Any]
    metrics: dict[str, float]
    returns: np.ndarray = field(repr=False)

    @property
    def sharpe_pp(self) -> float:
        return per_period_sharpe(self.returns)


_PANEL: Panel | None = None


def _init(panel: Panel) -> None:
    global _PANEL
    _PANEL = panel


def _one(args: tuple[str, dict[str, Any], tuple[int, int], Costs]) -> Variant:
    name, params, rows, costs = args
    assert _PANEL is not None
    res = evaluate(name, params, _PANEL, rows, costs=costs)
    m = res.summary()
    return Variant(params, m, res.returns)


def sweep(
    strategy_name: str,
    grid: dict[str, list[Any]],
    panel: Panel,
    rows: tuple[int, int] | None = None,
    *,
    costs: Costs | None = None,
    workers: int | None = None,
) -> list[Variant]:
    """Evaluate every combination of ``grid``. ``workers > 1`` fans out over processes."""
    rows = rows or (0, len(panel))
    costs = costs or Costs()
    combos = grid_product(grid)
    jobs = [(strategy_name, p, rows, costs) for p in combos]
    workers = workers if workers is not None else min(len(jobs), os.cpu_count() or 1, 8)
    if workers <= 1 or len(jobs) < 4:
        _init(panel)
        return [_one(j) for j in jobs]
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(panel,)) as ex:
        return list(ex.map(_one, jobs, chunksize=max(1, len(jobs) // (workers * 4))))


def select(variants: list[Variant], metric: str = "sharpe", min_trades: int = 20) -> Variant | None:
    """The best variant by ``metric`` among those with at least ``min_trades`` trades (first wins ties)."""
    ok = [
        v
        for v in variants
        if v.metrics.get("trades", 0) >= min_trades and math.isfinite(v.metrics.get(metric, math.nan))
    ]
    if not ok:
        return None
    return max(ok, key=lambda v: v.metrics[metric])


@dataclass
class FoldResult:
    fold: Fold
    chosen: dict[str, Any] | None
    is_metrics: dict[str, float]
    oos_metrics: dict[str, float]
    oos_returns: np.ndarray = field(repr=False)
    oos_ts: np.ndarray = field(repr=False)
    n_variants: int = 0
    oos_result: Result | None = field(default=None, repr=False)
    variants: list[Variant] = field(default_factory=list, repr=False)


def walk_forward(
    strategy_name: str,
    grid: dict[str, list[Any]],
    panel: Panel,
    folds: list[Fold],
    *,
    metric: str = "sharpe",
    min_trades: int = 20,
    costs: Costs | None = None,
    workers: int | None = None,
) -> list[FoldResult]:
    """For each fold: sweep the grid on the training rows, pick one variant, score it on the test rows."""
    out: list[FoldResult] = []
    for f in folds:
        variants = sweep(strategy_name, grid, panel, f.train, costs=costs, workers=workers)
        best = select(variants, metric, min_trades)
        if best is None:
            out.append(
                FoldResult(f, None, {}, {}, np.zeros(0), np.zeros(0, np.int64), len(variants), variants=variants)
            )
            continue
        res = evaluate(strategy_name, best.params, panel, f.test, costs=costs)
        out.append(
            FoldResult(
                f,
                best.params,
                best.metrics,
                res.summary(),
                res.returns,
                res.equity_ts[1:],
                len(variants),
                res,
                variants,
            )
        )
    return out
