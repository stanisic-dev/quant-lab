"""Time-ordered splits: walk-forward folds and purged / embargoed K-fold.

All splits work on row indices of a time-ordered sample. Nothing here shuffles.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Fold:
    index: int
    train: tuple[int, int]
    """Half-open ``[start, stop)`` row range used for fitting / selection."""
    test: tuple[int, int]
    """Half-open row range scored out of sample."""

    def as_dict(self) -> dict[str, int]:
        return {
            "fold": self.index,
            "train_start": self.train[0],
            "train_stop": self.train[1],
            "test_start": self.test[0],
            "test_stop": self.test[1],
        }


def walk_forward(
    n: int, train: int, test: int, *, step: int | None = None, expanding: bool = True, embargo: int = 0
) -> list[Fold]:
    """Walk-forward folds over ``n`` rows.

    Each test window starts ``embargo`` rows after its training window ends, so information that
    leaks across the boundary (overlapping holding periods, slow indicators) cannot reach it.
    ``expanding=True`` keeps the start of training at 0; otherwise the window rolls.
    """
    if train <= 0 or test <= 0:
        raise ValueError("train and test must be positive")
    step = step or test
    folds: list[Fold] = []
    start = 0
    k = 0
    while True:
        tr_stop = start + train
        te_start = tr_stop + embargo
        te_stop = te_start + test
        if te_stop > n:
            break
        folds.append(Fold(k, (0 if expanding else start, tr_stop), (te_start, te_stop)))
        start += step
        k += 1
    return folds


def purged_kfold(n: int, k: int, *, horizon: int = 0, embargo: int = 0) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """K contiguous test blocks; training rows within ``horizon`` before a test block and
    ``horizon + embargo`` after it are purged (López de Prado, *Advances in Financial ML*, ch. 7).

    Use this when every sample is a label that spans ``horizon`` rows into the future.
    """
    if k < 2:
        raise ValueError("k must be >= 2")
    bounds = np.linspace(0, n, k + 1).astype(int)
    idx = np.arange(n)
    for i in range(k):
        a, b = bounds[i], bounds[i + 1]
        test = idx[a:b]
        keep = (idx < a - horizon) | (idx >= b + horizon + embargo)
        yield idx[keep], test


def holdout_split(n: int, holdout_frac: float) -> tuple[tuple[int, int], tuple[int, int]]:
    """The last ``holdout_frac`` of the rows, untouched until the pre-registration is locked."""
    cut = round(n * (1 - holdout_frac))
    return (0, cut), (cut, n)
