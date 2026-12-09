from __future__ import annotations

import numpy as np
import pytest

from quantlab import Panel

DAY = 86_400_000


def random_panel(seed: int = 0, t: int = 300, n: int = 3, interval: int = DAY) -> Panel:
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (t, n)), axis=0))
    opn = np.vstack([close[:1], close[:-1]]) * (1 + rng.normal(0, 0.003, (t, n)))
    high = np.maximum(opn, close) * (1 + np.abs(rng.normal(0, 0.01, (t, n))))
    low = np.minimum(opn, close) * (1 - np.abs(rng.normal(0, 0.01, (t, n))))
    vol = rng.uniform(1e3, 1e4, (t, n))
    ts = np.arange(t, dtype=np.int64) * interval + 1_600_000_000_000
    return Panel([f"S{i}" for i in range(n)], ts, interval, opn, high, low, close, vol)


@pytest.fixture
def panel() -> Panel:
    return random_panel()
