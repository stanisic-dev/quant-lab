"""Multiple-testing control across strategy variants and segments."""

from __future__ import annotations

import numpy as np


def benjamini_hochberg(p: np.ndarray | list[float]) -> np.ndarray:
    """BH-adjusted p-values (q-values). Reject at FDR level ``alpha`` where ``q <= alpha``.

    NaN p-values (untested variants) stay NaN and do not count towards the family size.
    """
    p = np.asarray(p, float)
    q = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    m = int(ok.sum())
    if m == 0:
        return q
    pv = p[ok]
    order = np.argsort(pv, kind="stable")
    ranked = pv[order] * m / np.arange(1, m + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.clip(adj, 0, 1)
    q[ok] = out
    return q


def bh_reject(p: np.ndarray | list[float], alpha: float = 0.1) -> np.ndarray:
    q = benjamini_hochberg(p)
    return np.where(np.isnan(q), False, q <= alpha)
