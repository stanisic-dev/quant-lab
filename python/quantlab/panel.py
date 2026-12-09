"""Aligned multi-symbol bars: the shape strategies see."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Panel:
    """Bars of several symbols on one time grid.

    ``ts`` is the bar *open* time in milliseconds, ``interval_ms`` the bar length. A bar becomes
    known at its close, ``ts + interval_ms - 1``; that is the earliest timestamp a decision based on
    it may carry. Matrices are ``(T, N)``; a missing bar is NaN in every field.
    """

    symbols: list[str]
    ts: np.ndarray
    interval_ms: int
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    funding: dict[str, np.ndarray] = field(default_factory=dict)
    """Optional per-symbol funding settlements: ``symbol -> array[(ts, rate)]``."""

    def __post_init__(self) -> None:
        t, n = len(self.ts), len(self.symbols)
        for name in ("open", "high", "low", "close", "volume"):
            m = getattr(self, name)
            if m.shape != (t, n):
                raise ValueError(f"{name} has shape {m.shape}, expected {(t, n)}")
        if t > 1 and not np.all(np.diff(self.ts) > 0):
            raise ValueError("ts must be strictly increasing")

    @property
    def close_ts(self) -> np.ndarray:
        return self.ts + self.interval_ms - 1

    def __len__(self) -> int:
        return len(self.ts)

    def slice(self, start: int, stop: int) -> Panel:
        """Rows ``[start, stop)``; funding is cut to the same time range."""
        lo = int(self.ts[start]) if start < len(self.ts) else 2**62
        hi = int(self.ts[stop - 1]) + self.interval_ms if stop > 0 else -(2**62)
        fund = {s: f[(f[:, 0] >= lo) & (f[:, 0] < hi)] for s, f in self.funding.items()}
        return Panel(
            self.symbols,
            self.ts[start:stop],
            self.interval_ms,
            self.open[start:stop],
            self.high[start:stop],
            self.low[start:stop],
            self.close[start:stop],
            self.volume[start:stop],
            fund,
        )

    def between(self, start_ms: int | None = None, end_ms: int | None = None) -> Panel:
        """Rows whose open time is in ``[start_ms, end_ms)``."""
        lo = 0 if start_ms is None else int(np.searchsorted(self.ts, start_ms, "left"))
        hi = len(self.ts) if end_ms is None else int(np.searchsorted(self.ts, end_ms, "left"))
        return self.slice(lo, hi)

    @classmethod
    def from_frames(cls, frames: dict[str, dict[str, np.ndarray]], interval_ms: int) -> Panel:
        """Align per-symbol columns ``{ts, open, high, low, close, volume}`` on the union grid."""
        symbols = sorted(frames)
        grid = np.unique(np.concatenate([np.asarray(f["ts"], dtype=np.int64) for f in frames.values()]))
        t, n = len(grid), len(symbols)
        mats = {k: np.full((t, n), np.nan) for k in ("open", "high", "low", "close", "volume")}
        for j, s in enumerate(symbols):
            idx = np.searchsorted(grid, np.asarray(frames[s]["ts"], dtype=np.int64))
            for k in mats:
                mats[k][idx, j] = np.asarray(frames[s][k], dtype=float)
        return cls(symbols, grid, interval_ms, mats["open"], mats["high"], mats["low"], mats["close"], mats["volume"])
