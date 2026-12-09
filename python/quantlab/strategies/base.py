from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np

from ..engine import Targets, weights_to_targets
from ..panel import Panel


@dataclass
class Decision:
    weights: np.ndarray
    stops: np.ndarray | None = None
    take_profits: np.ndarray | None = None

    def targets(self, panel: Panel) -> Targets:
        return weights_to_targets(panel, self.weights, self.stops, self.take_profits)


@runtime_checkable
class Strategy(Protocol):
    name: str

    @property
    def params(self) -> dict[str, Any]: ...

    def decide(self, panel: Panel) -> Decision: ...


def hold(signal: np.ndarray) -> np.ndarray:
    """Forward-fill NaN entries of a signal matrix (state machines write only on changes)."""
    out = signal.copy()
    for t in range(1, len(out)):
        m = np.isnan(out[t])
        out[t, m] = out[t - 1, m]
    return out
