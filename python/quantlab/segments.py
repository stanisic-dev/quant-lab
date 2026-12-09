"""Segment map: judge trades per side × market regime × volatility, never only in total.

A strategy that loses overall can hold a segment that works (shorts in a falling market), and a
winner can hide a segment that bleeds. Each cell gets its own interval and verdict; the verdicts
are corrected across every cell that was tested, and small cells are labelled, not judged.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import indicators as ind
from .bootstrap import bootstrap_ci
from .engine import Result
from .multiple import benjamini_hochberg
from .panel import Panel


@dataclass
class SegmentRow:
    side: str
    regime: str
    vol: str
    n: int
    mean: float
    low: float
    high: float
    hit_rate: float
    p_value: float
    q_value: float
    verdict: str

    def as_dict(self) -> dict[str, object]:
        return self.__dict__.copy()


def trade_outcomes(res: Result) -> np.ndarray:
    """Per-trade outcome: R multiple where a stop existed, otherwise net return on entry notional."""
    t = res.trades
    notional = t["entry_price"] * t["qty"]
    with np.errstate(divide="ignore", invalid="ignore"):
        ret = t["net"] / notional
    r = t["r"]
    return np.where(np.isfinite(r), r, ret)


def regime_labels(
    panel: Panel, benchmark: str | None = None, sma: int = 200, vol_window: int = 20
) -> tuple[np.ndarray, np.ndarray]:
    """Per bar: market regime of the benchmark (up / down vs its SMA) and the vol tercile of each symbol.

    The tercile cut-offs at bar ``t`` come from vol values *before* ``t`` (expanding quantiles), so a
    label never uses the future.
    """
    j = panel.symbols.index(benchmark) if benchmark in panel.symbols else 0
    c = panel.close[:, j]
    s = ind.sma(c, sma)[:, 0]
    regime = np.where(np.isnan(s), "n/a", np.where(c > s, "up", "down"))
    v = ind.realized_vol(panel.close, vol_window)
    vol = np.full(v.shape, "n/a", dtype=object)
    for jj in range(v.shape[1]):
        hist: list[float] = []
        for t in range(len(v)):
            x = v[t, jj]
            if np.isnan(x):
                continue
            if len(hist) >= 60:
                lo, hi = np.quantile(hist, [1 / 3, 2 / 3])
                vol[t, jj] = "low" if x <= lo else ("high" if x > hi else "mid")
            hist.append(x)
    return regime, vol


def segment_map(
    res: Result, panel: Panel, *, benchmark: str | None = None, min_n: int = 20, alpha: float = 0.1, n_boot: int = 1000
) -> list[SegmentRow]:
    """Segment map over every observed (side, regime, vol) cell plus the per-side totals."""
    t = res.trades
    if len(t["net"]) == 0:
        return []
    out = trade_outcomes(res)
    regime, vol = regime_labels(panel, benchmark)
    row = np.searchsorted(panel.ts, t["entry_ts"], side="right") - 2  # bar whose close decided the entry
    row = np.clip(row, 0, len(panel.ts) - 1)
    side = np.where(t["side"] > 0, "long", "short")
    reg = regime[row]
    vb = np.array([vol[r, int(s)] for r, s in zip(row, t["sym"], strict=True)])
    cells: list[tuple[str, str, str, np.ndarray]] = []
    for sd in sorted(set(side)):
        m = side == sd
        cells.append((sd, "all", "all", m))
        for rg in ("up", "down"):
            for vl in ("low", "mid", "high"):
                mm = m & (reg == rg) & (vb == vl)
                if mm.any():
                    cells.append((sd, rg, vl, mm))
    rows: list[SegmentRow] = []
    for sd, rg, vl, m in cells:
        x = out[m]
        x = x[np.isfinite(x)]
        n = len(x)
        if n < min_n:
            rows.append(
                SegmentRow(
                    sd,
                    rg,
                    vl,
                    n,
                    float(np.mean(x)) if n else float("nan"),
                    float("nan"),
                    float("nan"),
                    float(np.mean(x > 0)) if n else float("nan"),
                    float("nan"),
                    float("nan"),
                    "Collecting data",
                )
            )
            continue
        ci = bootstrap_ci(x, "mean", block=1.0, n_boot=n_boot)
        p_two = min(1.0, 2 * min(ci.p_value, 1 - ci.p_value + 1 / (n_boot + 1)))
        rows.append(
            SegmentRow(sd, rg, vl, n, ci.estimate, ci.low, ci.high, float(np.mean(x > 0)), p_two, float("nan"), "")
        )
    q = benjamini_hochberg([r.p_value for r in rows])
    for r, qq in zip(rows, q, strict=True):
        if r.verdict:
            continue
        r.q_value = float(qq)
        if qq <= alpha:
            r.verdict = "Positive" if r.mean > 0 else "Negative"
        else:
            r.verdict = "Not significant"
    return rows
