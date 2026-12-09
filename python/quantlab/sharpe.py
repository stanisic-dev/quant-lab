"""Probabilistic and deflated Sharpe ratios (Bailey & López de Prado, 2012 and 2014).

The deflated Sharpe ratio asks: given that ``n_trials`` variants were tried and their Sharpe ratios
varied this much, how likely is it that the best one beats zero by skill and not by selection?
It corrects for the number of trials, the sample length and non-normal returns.
"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

_N = NormalDist()
EULER = 0.5772156649015329


def _moments(r: np.ndarray) -> tuple[float, float, float, int]:
    r = np.asarray(r, float)
    r = r[~np.isnan(r)]
    n = len(r)
    if n < 3:
        return float("nan"), 0.0, 3.0, n
    m = r.mean()
    s = r.std(ddof=1)
    if s == 0:
        return 0.0, 0.0, 3.0, n
    z = (r - m) / r.std(ddof=0)
    return float(m / s), float(np.mean(z**3)), float(np.mean(z**4)), n


def probabilistic_sharpe(returns: np.ndarray, benchmark_sr: float = 0.0) -> float:
    """P(true per-period Sharpe > ``benchmark_sr``) given skew, kurtosis and sample length."""
    sr, skew, kurt, n = _moments(returns)
    if math.isnan(sr) or n < 3:
        return float("nan")
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if denom <= 0:
        return float("nan")
    return _N.cdf((sr - benchmark_sr) * math.sqrt(n - 1) / math.sqrt(denom))


def expected_max_sharpe(n_trials: int, sr_variance: float) -> float:
    """Expected maximum per-period Sharpe of ``n_trials`` skill-less trials."""
    if n_trials <= 1 or sr_variance <= 0:
        return 0.0
    a = _N.inv_cdf(1 - 1 / n_trials)
    b = _N.inv_cdf(1 - 1 / (n_trials * math.e))
    return math.sqrt(sr_variance) * ((1 - EULER) * a + EULER * b)


def deflated_sharpe(returns: np.ndarray, n_trials: int, trial_sharpes: np.ndarray | None = None,
                    sr_variance: float | None = None) -> dict[str, float]:
    """Deflated Sharpe ratio of the selected variant.

    ``trial_sharpes`` are the per-period Sharpe ratios of every variant tried (used for their
    variance); alternatively pass ``sr_variance`` directly.
    """
    if sr_variance is None:
        ts = np.asarray(trial_sharpes if trial_sharpes is not None else [], float)
        ts = ts[np.isfinite(ts)]
        sr_variance = float(np.var(ts, ddof=1)) if len(ts) > 1 else 0.0
    sr0 = expected_max_sharpe(n_trials, sr_variance)
    sr, _, _, n = _moments(returns)
    return {
        "sharpe": sr,
        "sr0": sr0,
        "n_trials": float(n_trials),
        "n_obs": float(n),
        "psr": probabilistic_sharpe(returns, 0.0),
        "dsr": probabilistic_sharpe(returns, sr0),
    }
