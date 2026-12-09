"""Four textbook strategies used by the demos and tests."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .. import indicators as ind
from ..panel import Panel
from .base import Decision, hold


class _Params:
    @property
    def params(self) -> dict[str, Any]:
        return asdict(self)  # type: ignore[call-overload,no-any-return]


@dataclass
class SmaCross(_Params):
    """Long when the fast SMA is above the slow one; short (or flat) below. Optional ATR stop."""

    fast: int = 20
    slow: int = 100
    allow_short: bool = False
    atr_stop: float = 0.0
    weight: float = 1.0
    name: str = "sma_cross"

    def decide(self, panel: Panel) -> Decision:
        c = panel.close
        f, s = ind.sma(c, int(self.fast)), ind.sma(c, int(self.slow))
        lo = -self.weight if self.allow_short else 0.0
        w = np.where(np.isnan(s), np.nan, np.where(f > s, self.weight, lo)) / max(1, c.shape[1])
        stops = None
        if self.atr_stop > 0:
            a = ind.atr(panel.high, panel.low, c, 14)
            stops = np.where(w > 0, c - self.atr_stop * a, np.where(w < 0, c + self.atr_stop * a, np.nan))
            stops = _stop_on_entry(w, stops)
        return Decision(w, stops)


@dataclass
class DonchianBreakout(_Params):
    """Turtle-style: buy a close above the prior ``entry``-bar high, exit below the prior ``exit``-bar low.

    The protective stop sits ``atr_stop`` ATRs below the entry close, so every trade has an R.
    """

    entry: int = 55
    exit: int = 20
    atr_stop: float = 2.0
    allow_short: bool = False
    weight: float = 1.0
    name: str = "donchian"

    def decide(self, panel: Panel) -> Decision:
        c = panel.close
        hi = ind.shift(ind.rolling_max(panel.high, int(self.entry)))
        lo = ind.shift(ind.rolling_min(panel.low, int(self.exit)))
        lo_e = ind.shift(ind.rolling_min(panel.low, int(self.entry)))
        hi_x = ind.shift(ind.rolling_max(panel.high, int(self.exit)))
        a = ind.atr(panel.high, panel.low, c, 20)
        n = c.shape[1]
        w = np.full_like(c, np.nan)
        stops = np.full_like(c, np.nan)
        state = np.zeros(n)
        for t in range(len(c)):
            for j in range(n):
                if np.isnan(hi[t, j]) or np.isnan(c[t, j]):
                    continue
                if state[j] == 0:
                    if c[t, j] > hi[t, j]:
                        state[j] = 1
                        stops[t, j] = c[t, j] - self.atr_stop * a[t, j]
                    elif self.allow_short and c[t, j] < lo_e[t, j]:
                        state[j] = -1
                        stops[t, j] = c[t, j] + self.atr_stop * a[t, j]
                elif state[j] == 1 and c[t, j] < lo[t, j]:
                    state[j] = 0
                elif state[j] == -1 and c[t, j] > hi_x[t, j]:
                    state[j] = 0
                w[t, j] = state[j] * self.weight / n
        return Decision(w, stops)


@dataclass
class RsiMeanReversion(_Params):
    """Buy when RSI drops below ``lower``; sell when it recovers above ``exit``. Fixed % stop."""

    period: int = 14
    lower: float = 30.0
    exit: float = 55.0
    stop_pct: float = 0.08
    trend_filter: int = 0
    weight: float = 1.0
    name: str = "rsi_mr"

    def decide(self, panel: Panel) -> Decision:
        c = panel.close
        r = ind.rsi(c, int(self.period))
        trend = ind.sma(c, int(self.trend_filter)) if self.trend_filter else None
        n = c.shape[1]
        w = np.full_like(c, np.nan)
        stops = np.full_like(c, np.nan)
        state = np.zeros(n)
        for t in range(len(c)):
            for j in range(n):
                if np.isnan(r[t, j]):
                    continue
                ok = trend is None or (not np.isnan(trend[t, j]) and c[t, j] > trend[t, j])
                if state[j] == 0 and r[t, j] < self.lower and ok:
                    state[j] = 1
                    stops[t, j] = c[t, j] * (1 - self.stop_pct)
                elif state[j] == 1 and r[t, j] > self.exit:
                    state[j] = 0
                w[t, j] = state[j] * self.weight / n
        return Decision(w, stops)


@dataclass
class CrossSectionalMomentum(_Params):
    """Every ``rebalance`` bars, hold the ``top`` symbols by ``lookback``-bar return, skipping the last ``skip``.

    Long-only by default; ``short_bottom`` adds an equal short leg (dollar-neutral).
    """

    lookback: int = 60
    skip: int = 5
    top: int = 3
    rebalance: int = 7
    short_bottom: bool = False
    name: str = "xs_momentum"

    def decide(self, panel: Panel) -> Decision:
        c = panel.close
        past = ind.shift(c, int(self.skip))
        base = ind.shift(c, int(self.skip + self.lookback))
        with np.errstate(divide="ignore", invalid="ignore"):
            mom = past / base - 1
        w = np.full_like(c, np.nan)
        k = int(self.top)
        for t in range(len(c)):
            if t % int(self.rebalance) != 0:
                continue
            row = mom[t]
            valid = np.where(~np.isnan(row) & ~np.isnan(c[t]))[0]
            if len(valid) < 2 * k if self.short_bottom else len(valid) < k:
                continue
            order = valid[np.argsort(row[valid], kind="stable")]
            target = np.zeros(c.shape[1])
            legs = 2 if self.short_bottom else 1
            target[order[-k:]] = 1.0 / (k * legs)
            if self.short_bottom:
                target[order[:k]] = -1.0 / (k * legs)
            w[t] = target
        return Decision(hold(w))


def _stop_on_entry(w: np.ndarray, stops: np.ndarray) -> np.ndarray:
    """Keep a stop only on bars where the weight changes (the entry); later stops would trail."""
    out = np.full_like(stops, np.nan)
    prev = np.zeros(w.shape[1])
    for t in range(len(w)):
        for j in range(w.shape[1]):
            x = w[t, j]
            if np.isnan(x):
                continue
            if x != prev[j] and x != 0:
                out[t, j] = stops[t, j]
            prev[j] = x
    return out
