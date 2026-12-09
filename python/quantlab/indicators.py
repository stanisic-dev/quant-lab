"""Causal indicators. Row ``t`` of every output uses rows ``<= t`` only."""

from __future__ import annotations

import numpy as np


def _cols(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 2 else x[:, None]


def sma(x: np.ndarray, n: int) -> np.ndarray:
    x = _cols(np.asarray(x, float))
    out = np.full_like(x, np.nan)
    c = np.nancumsum(np.nan_to_num(x), axis=0)
    cnt = np.cumsum(~np.isnan(x), axis=0)
    out[n - 1 :] = (c[n - 1 :] - np.vstack([np.zeros((1, x.shape[1])), c[:-n]])) / n
    full = cnt[n - 1 :] - np.vstack([np.zeros((1, x.shape[1])), cnt[:-n]])
    out[n - 1 :][full < n] = np.nan
    return out


def rolling_max(x: np.ndarray, n: int) -> np.ndarray:
    x = _cols(np.asarray(x, float))
    out = np.full_like(x, np.nan)
    for t in range(n - 1, len(x)):
        w = x[t - n + 1 : t + 1]
        out[t] = np.where(np.isnan(w).any(axis=0), np.nan, np.nanmax(np.where(np.isnan(w), -np.inf, w), axis=0))
    return out


def rolling_min(x: np.ndarray, n: int) -> np.ndarray:
    return -rolling_max(-np.asarray(x, float), n)


def shift(x: np.ndarray, k: int = 1) -> np.ndarray:
    x = _cols(np.asarray(x, float))
    out = np.full_like(x, np.nan)
    if k < len(x):
        out[k:] = x[:-k] if k > 0 else x
    return out


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, n: int = 14) -> np.ndarray:
    h, lo, c = _cols(high), _cols(low), _cols(close)
    pc = shift(c)
    tr = np.fmax(h - lo, np.fmax(np.abs(h - pc), np.abs(lo - pc)))
    tr[0] = (h - lo)[0]
    return sma(tr, n)


def rsi(close: np.ndarray, n: int = 14) -> np.ndarray:
    """Wilder RSI."""
    c = _cols(np.asarray(close, float))
    d = np.diff(c, axis=0, prepend=np.nan)
    up, dn = np.clip(np.nan_to_num(d), 0, None), np.clip(-np.nan_to_num(d), 0, None)
    out = np.full_like(c, np.nan)
    if len(c) <= n:
        return out
    au, ad = up[1 : n + 1].mean(axis=0), dn[1 : n + 1].mean(axis=0)
    for t in range(n, len(c)):
        if t > n:
            au = (au * (n - 1) + up[t]) / n
            ad = (ad * (n - 1) + dn[t]) / n
        with np.errstate(divide="ignore", invalid="ignore"):
            rs = np.where(ad == 0, np.inf, au / ad)
        out[t] = 100 - 100 / (1 + rs)
    out[np.isnan(c)] = np.nan
    return out


def realized_vol(close: np.ndarray, n: int = 20) -> np.ndarray:
    c = _cols(np.asarray(close, float))
    r = np.diff(np.log(c), axis=0, prepend=np.nan)
    out = np.full_like(c, np.nan)
    for t in range(n, len(c)):
        out[t] = np.nanstd(r[t - n + 1 : t + 1], axis=0, ddof=1)
    return out
