from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from quantlab.bootstrap import bootstrap_ci, optimal_block_length, stationary_indices
from quantlab.multiple import benjamini_hochberg, bh_reject
from quantlab.sharpe import deflated_sharpe, expected_max_sharpe, probabilistic_sharpe
from quantlab.splits import holdout_split, purged_kfold, walk_forward


def test_walk_forward_folds_never_overlap_and_respect_embargo():
    folds = walk_forward(1000, 300, 100, embargo=10)
    assert len(folds) == 6
    for f in folds:
        assert f.train[1] + 10 == f.test[0]
        assert f.train[0] == 0
    rolling = walk_forward(1000, 300, 100, expanding=False)
    assert rolling[2].train == (200, 500)


@given(
    n=st.integers(20, 500),
    train=st.integers(5, 200),
    test=st.integers(1, 100),
    emb=st.integers(0, 20),
    expanding=st.booleans(),
)
def test_walk_forward_properties(n, train, test, emb, expanding):
    for f in walk_forward(n, train, test, embargo=emb, expanding=expanding):
        assert 0 <= f.train[0] < f.train[1] <= f.test[0] < f.test[1] <= n
        assert f.test[0] - f.train[1] == emb


def test_purged_kfold_removes_horizon_around_test():
    for train, test in purged_kfold(100, 5, horizon=3, embargo=2):
        a, b = test[0], test[-1] + 1
        assert not np.any((train >= a - 3) & (train < b + 5))
    assert holdout_split(100, 0.25) == ((0, 75), (75, 100))
    with pytest.raises(ValueError):
        list(purged_kfold(10, 1))


def test_stationary_indices_shape_and_range():
    idx = stationary_indices(50, 5.0, 20, np.random.default_rng(0))
    assert idx.shape == (20, 50)
    assert idx.min() >= 0 and idx.max() < 50


def test_block_length_grows_with_autocorrelation():
    rng = np.random.default_rng(1)
    iid = rng.normal(size=2000)
    ar = np.zeros(2000)
    for t in range(1, 2000):
        ar[t] = 0.8 * ar[t - 1] + rng.normal()
    assert optimal_block_length(ar) > 3 * optimal_block_length(iid)


def test_bootstrap_covers_true_mean_most_of_the_time():
    hits = 0
    for s in range(60):
        x = np.random.default_rng(s).normal(0.1, 1.0, 300)
        ci = bootstrap_ci(x, n_boot=400, seed=s)
        hits += ci.low <= 0.1 <= ci.high
    assert hits >= 50


def test_bootstrap_p_value_detects_strong_and_ignores_null():
    x = np.random.default_rng(2).normal(0.5, 1.0, 400)
    assert bootstrap_ci(x).p_value < 0.01
    z = np.random.default_rng(3).normal(0.0, 1.0, 400)
    assert bootstrap_ci(z).p_value > 0.01
    assert np.isnan(bootstrap_ci([1.0, 2.0]).estimate)


def test_bh_matches_hand_computation():
    p = [0.01, 0.04, 0.03, 0.2, np.nan]
    q = benjamini_hochberg(p)
    assert np.allclose(q[:4], [0.04, 0.16 / 3, 0.16 / 3, 0.2])
    assert np.isnan(q[4])
    assert bh_reject(p, 0.06).tolist() == [True, True, True, False, False]


@settings(max_examples=50)
@given(st.lists(st.floats(0, 1), min_size=1, max_size=40))
def test_bh_q_is_monotone_and_bounded(p):
    q = benjamini_hochberg(p)
    order = np.argsort(p, kind="stable")
    assert np.all(np.diff(q[order]) >= -1e-12)
    assert np.all((q >= np.array(p) - 1e-12) & (q <= 1))


def test_deflated_sharpe_shrinks_with_more_trials():
    r = np.random.default_rng(4).normal(0.002, 0.02, 750)
    one = deflated_sharpe(r, 1, sr_variance=0.002)
    many = deflated_sharpe(r, 500, sr_variance=0.002)
    assert many["dsr"] < one["dsr"]
    assert one["dsr"] == pytest.approx(one["psr"])
    assert expected_max_sharpe(1, 1.0) == 0.0
    assert 0.0 <= probabilistic_sharpe(r) <= 1.0


def test_selection_from_noise_is_flagged_by_dsr():
    rng = np.random.default_rng(5)
    trials = rng.normal(0, 0.01, (200, 500))
    sr = trials.mean(axis=1) / trials.std(axis=1, ddof=1)
    best = trials[np.argmax(sr)]
    d = deflated_sharpe(best, 200, sr)
    assert d["psr"] > 0.9  # looks great alone
    assert d["dsr"] < 0.6  # but not after accounting for 200 tries
