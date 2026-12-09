from __future__ import annotations

import numpy as np

from quantlab.engine import Costs
from quantlab.excursions import excursion_summary
from quantlab.research import evaluate, grid_product, select, sweep, walk_forward
from quantlab.segments import segment_map
from quantlab.splits import walk_forward as wf_folds

from .conftest import random_panel

GRID = {"fast": [5, 10], "slow": [30, 60], "allow_short": [True]}


def test_evaluate_flattens_and_respects_window():
    p = random_panel(21, t=300, n=3)
    res = evaluate("sma_cross", {"fast": 5, "slow": 30, "allow_short": True}, p, (100, 300))
    assert res.equity_ts[0] >= p.ts[100]
    assert res.fills["ts"].min() > p.ts[100]
    assert abs(res.equity[-1] - (100_000 + res.trades["net"].sum())) < 1e-6


def test_parallel_sweep_equals_serial():
    p = random_panel(22, t=250, n=3)
    a = sweep("sma_cross", GRID, p, workers=1)
    b = sweep("sma_cross", GRID, p, workers=2)
    assert [v.params for v in a] == [v.params for v in b] == grid_product(GRID)
    for x, y in zip(a, b, strict=True):
        assert x.metrics.keys() == y.metrics.keys()
        assert np.allclose(list(x.metrics.values()), list(y.metrics.values()), equal_nan=True, rtol=0, atol=0)
        assert np.array_equal(x.returns, y.returns)


def test_select_respects_min_trades():
    p = random_panel(23, t=250, n=3)
    vs = sweep("sma_cross", GRID, p, workers=1)
    assert select(vs, min_trades=10**6) is None
    best = select(vs, min_trades=0)
    assert best is not None and best.metrics["sharpe"] == max(v.metrics["sharpe"] for v in vs)


def test_walk_forward_scores_only_unseen_rows():
    p = random_panel(24, t=400, n=3)
    folds = wf_folds(len(p), 200, 60, embargo=5)
    out = walk_forward("sma_cross", GRID, p, folds, min_trades=0, workers=1)
    assert len(out) == len(folds)
    for fr in out:
        if len(fr.oos_ts):
            assert fr.oos_ts.min() >= p.ts[fr.fold.test[0]]


def test_segments_and_excursions():
    p = random_panel(25, t=500, n=4)
    res = evaluate("donchian", {"entry": 20, "exit": 10, "allow_short": True}, p, costs=Costs())
    rows = segment_map(res, p, min_n=5)
    assert rows and {r.side for r in rows} <= {"long", "short"}
    assert sum(r.n for r in rows if r.regime == "all") == len(res.trades["net"])
    verdicts = {r.verdict for r in rows}
    assert verdicts <= {"Collecting data", "Positive", "Negative", "Not significant"}
    ex = excursion_summary(res)
    assert ex["n"] == len(res.trades["net"]) and ex["mean_mfe"] >= 0
