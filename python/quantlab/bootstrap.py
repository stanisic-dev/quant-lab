"""Stationary block bootstrap (Politis & Romano 1994) with automatic block length.

Returns of a trading strategy are autocorrelated and heteroskedastic: a calm month and a crash do
not interleave at random. Resampling single observations destroys that structure and produces
intervals that are too narrow. The stationary bootstrap resamples blocks of random (geometric)
length, which keeps the dependence while staying stationary. The mean block length comes from the
Politis & White (2004) rule with the Patton, Politis & White (2009) correction. See ADR 0004.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


def optimal_block_length(x: np.ndarray) -> float:
    """Politis–White automatic mean block length for the stationary bootstrap."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 8:
        return 1.0
    xc = x - x.mean()
    var = np.dot(xc, xc) / n
    if var == 0:
        return 1.0
    kn = max(5, int(np.sqrt(np.log10(n))))
    m_max = int(np.ceil(np.sqrt(n))) + kn
    m_max = min(m_max, n - 1)
    acf = np.array([np.dot(xc[: n - k], xc[k:]) / n / var for k in range(m_max + 1)])
    band = 2 * np.sqrt(np.log10(n) / n)
    m_hat = 1
    for m in range(1, m_max - kn + 1):
        if np.all(np.abs(acf[m:m + kn]) < band):
            m_hat = m
            break
    else:
        m_hat = m_max - kn
    big_m = min(2 * m_hat, m_max)
    k = np.arange(-big_m, big_m + 1)
    lam = np.where(np.abs(k / big_m) <= 0.5, 1.0, 2 * (1 - np.abs(k / big_m)))
    gam = np.array([acf[abs(i)] * var for i in k])
    g = np.sum(lam * np.abs(k) * gam)
    d = 2 * np.sum(lam * gam) ** 2
    if d <= 0:
        return 1.0
    b = (2 * g**2 / d) ** (1 / 3) * n ** (1 / 3)
    return float(np.clip(b, 1.0, n / 3))


def stationary_indices(n: int, block: float, size: int, rng: np.random.Generator) -> np.ndarray:
    """``size`` resamples of ``n`` indices each, as a ``(size, n)`` array."""
    p = 1.0 / max(block, 1.0)
    out = np.empty((size, n), np.int64)
    starts = rng.integers(0, n, (size, n))
    new_block = rng.random((size, n)) < p
    new_block[:, 0] = True
    cur = starts[:, 0].copy()
    out[:, 0] = cur
    for i in range(1, n):
        cur = np.where(new_block[:, i], starts[:, i], (cur + 1) % n)
        out[:, i] = cur
    return out


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float
    level: float
    block: float
    p_value: float
    """Bootstrap p-value of ``estimate <= 0`` (one-sided, null-centred)."""

    def contains_zero(self) -> bool:
        return self.low <= 0.0 <= self.high


def bootstrap_ci(
    x: np.ndarray,
    stat: Callable[[np.ndarray], float] | str = "mean",
    *,
    level: float = 0.95,
    n_boot: int = 2000,
    block: float | None = None,
    seed: int = 7,
) -> Interval:
    """Percentile interval of ``stat`` under the stationary bootstrap. ``block=1`` = iid bootstrap."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 3:
        return Interval(float("nan"), float("nan"), float("nan"), level, float("nan"), float("nan"))
    fn: Callable[[np.ndarray], float]
    if stat == "mean":
        def fn(a: np.ndarray) -> float:
            return float(np.mean(a))
    elif stat == "sharpe":
        def fn(a: np.ndarray) -> float:
            s = np.std(a, ddof=1)
            return float(np.mean(a) / s) if s > 0 else 0.0
    elif callable(stat):
        fn = stat
    else:
        raise ValueError(f"unknown stat {stat!r}")
    b = optimal_block_length(x) if block is None else float(block)
    rng = np.random.default_rng(seed)
    idx = stationary_indices(len(x), b, n_boot, rng)
    est = fn(x)
    if stat == "mean":
        boots = x[idx].mean(axis=1)
    else:
        boots = np.array([fn(x[i]) for i in idx])
    a = (1 - level) / 2
    lo, hi = np.quantile(boots, [a, 1 - a])
    centred = boots - est
    p = float((np.sum(centred >= est) + 1) / (n_boot + 1))
    return Interval(est, float(lo), float(hi), level, b, p)
