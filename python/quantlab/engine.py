"""Backtest entry point: turns a panel and strategy weights into engine inputs and results."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from . import engine_ref
from .panel import Panel

REASONS = ("market", "limit", "stop", "take_profit")


@dataclass(frozen=True)
class Costs:
    """Cost model in basis points of traded notional (see ADR 0003)."""

    taker_bps: float = 5.0
    maker_bps: float = 2.0
    slippage_bps: float = 2.0
    impact_bps: float = 0.0

    def as_kwargs(self) -> dict[str, float]:
        return {
            "taker_bps": self.taker_bps,
            "maker_bps": self.maker_bps,
            "slippage_bps": self.slippage_bps,
            "impact_bps": self.impact_bps,
        }


@dataclass
class Targets:
    """Columnar strategy decisions. ``kind`` 0 = market, 1 = limit; NaN stop/tp = none."""

    ts: np.ndarray
    sym: np.ndarray
    target: np.ndarray
    kind: np.ndarray
    limit: np.ndarray
    stop: np.ndarray
    tp: np.ndarray

    @classmethod
    def empty(cls) -> Targets:
        z = np.zeros(0)
        return cls(np.zeros(0, np.int64), np.zeros(0, np.uint32), z, np.zeros(0, np.int8), z, z, z)

    def __len__(self) -> int:
        return len(self.ts)

    def as_dict(self) -> dict[str, np.ndarray]:
        return {k: getattr(self, k) for k in ("ts", "sym", "target", "kind", "limit", "stop", "tp")}


def weights_to_targets(
    panel: Panel,
    weights: np.ndarray,
    stops: np.ndarray | None = None,
    take_profits: np.ndarray | None = None,
    limits: np.ndarray | None = None,
) -> Targets:
    """Emit a target whenever a symbol's weight changes (or a new stop is set).

    ``weights[t, j]`` is decided at the close of bar ``t`` and carries ``panel.close_ts[t]``;
    NaN means "no decision". The first order can therefore fill at the open of bar ``t + 1``.
    """
    t_n, n = weights.shape
    rows: list[tuple[int, int, float, int, float, float, float]] = []
    close_ts = panel.close_ts
    for j in range(n):
        prev = 0.0
        for t in range(t_n):
            w = weights[t, j]
            if math.isnan(w):
                continue
            st = math.nan if stops is None else float(stops[t, j])
            tp = math.nan if take_profits is None else float(take_profits[t, j])
            lim = math.nan if limits is None else float(limits[t, j])
            if w != prev or (w != 0.0 and (not math.isnan(st) or not math.isnan(tp))):
                rows.append((int(close_ts[t]), j, float(w), 0 if math.isnan(lim) else 1, lim, st, tp))
                prev = w
    rows.sort(key=lambda r: r[0])
    if not rows:
        return Targets.empty()
    cols = list(zip(*rows, strict=True))
    return Targets(
        np.asarray(cols[0], np.int64),
        np.asarray(cols[1], np.uint32),
        np.asarray(cols[2], float),
        np.asarray(cols[3], np.int8),
        np.asarray(cols[4], float),
        np.asarray(cols[5], float),
        np.asarray(cols[6], float),
    )


def panel_events(panel: Panel) -> dict[str, np.ndarray]:
    """Flatten a panel (and its funding) into the sorted columnar event stream."""
    mask = ~np.isnan(panel.close)
    ti, sj = np.nonzero(mask)
    ev = {
        "kind": np.zeros(len(ti), np.int8),
        "ts": panel.ts[ti].astype(np.int64),
        "sym": sj.astype(np.uint32),
        "a": panel.open[ti, sj],
        "b": panel.high[ti, sj],
        "c": panel.low[ti, sj],
        "d": panel.close[ti, sj],
        "e": np.nan_to_num(panel.volume[ti, sj]),
    }
    if panel.funding:
        parts = [ev]
        for s, f in panel.funding.items():
            if len(f) == 0 or s not in panel.symbols:
                continue
            m = len(f)
            z = np.zeros(m)
            parts.append(
                {
                    "kind": np.full(m, 2, np.int8),
                    "ts": f[:, 0].astype(np.int64),
                    "sym": np.full(m, panel.symbols.index(s), np.uint32),
                    "a": f[:, 1].astype(float),
                    "b": z,
                    "c": z,
                    "d": z,
                    "e": z,
                }
            )
        ev = {k: np.concatenate([p[k] for p in parts]) for k in ev}
    order = np.argsort(ev["ts"], kind="stable")
    return {k: np.ascontiguousarray(v[order]) for k, v in ev.items()}


@dataclass
class Result:
    symbols: list[str]
    fills: dict[str, np.ndarray]
    trades: dict[str, np.ndarray]
    equity_ts: np.ndarray
    equity: np.ndarray
    exposure: np.ndarray
    fees_paid: float
    funding_paid: float
    events: int
    periods_per_year: float
    meta: dict = field(default_factory=dict)

    def summary(self) -> dict[str, float]:
        from . import _core

        s = _core.summary(
            np.ascontiguousarray(self.equity, float),
            np.ascontiguousarray(self.exposure, float),
            np.ascontiguousarray(self.trades["net"], float),
            np.ascontiguousarray(self.trades["r"], float),
            self.periods_per_year,
        )
        s["fees_paid"] = self.fees_paid
        s["funding_paid"] = self.funding_paid
        return dict(s)

    @property
    def returns(self) -> np.ndarray:
        e = self.equity
        return e[1:] / e[:-1] - 1.0 if len(e) > 1 else np.zeros(0)


_TRADE_KEYS = (
    "sym",
    "side",
    "entry_ts",
    "exit_ts",
    "entry_price",
    "exit_price",
    "qty",
    "gross",
    "fees",
    "funding",
    "net",
    "r",
    "mfe",
    "mae",
    "exit_reason",
)


def run_arrays(
    ev: dict,
    tg: dict,
    initial_cash: float = 100_000.0,
    costs: Costs | None = None,
    backend: Literal["rust", "python"] = "rust",
) -> dict:
    """Run either engine on columnar inputs and return a dict in the ``_core`` layout."""
    costs = costs or Costs()
    cfg = {"initial_cash": initial_cash, **costs.as_kwargs()}
    if backend == "rust":
        from . import _core

        return dict(
            _core.run_backtest(
                ev["kind"],
                ev["ts"],
                ev["sym"],
                ev["a"],
                ev["b"],
                ev["c"],
                ev["d"],
                ev["e"],
                tg["ts"],
                tg["sym"],
                tg["target"],
                tg["kind"],
                tg["limit"],
                tg["stop"],
                tg["tp"],
                **cfg,
            )
        )
    eng = engine_ref.run_reference(ev, tg, **cfg)
    out: dict = {}
    fl: list = list(zip(*eng.fills, strict=True)) if eng.fills else [[]] * 6
    for k, col, dt in zip(
        ("fill_ts", "fill_sym", "fill_qty", "fill_price", "fill_fee", "fill_reason"),
        fl,
        (np.int64, np.uint32, float, float, float, np.int8),
        strict=True,
    ):
        out[k] = np.asarray(col, dtype=dt)
    tr: list = list(zip(*eng.trades, strict=True)) if eng.trades else [[]] * 15
    dts = (np.uint32, np.int8, np.int64, np.int64) + (float,) * 10 + (np.int8,)
    for k, col, dt in zip(_TRADE_KEYS, tr, dts, strict=True):
        key = {"gross": "tr_gross", "net": "tr_net", "r": "tr_r"}.get(k, "tr_" + k)
        out[key] = np.asarray(col, dtype=dt)
    eq: list = list(zip(*eng.equity, strict=True)) if eng.equity else [[]] * 3
    out["eq_ts"], out["eq_equity"], out["eq_gross"] = (
        np.asarray(eq[0], np.int64),
        np.asarray(eq[1], float),
        np.asarray(eq[2], float),
    )
    out["fees_paid"], out["funding_paid"], out["events_processed"] = eng.fees_paid, eng.funding_paid, eng.events
    return out


def backtest(
    panel: Panel,
    targets: Targets,
    *,
    initial_cash: float = 100_000.0,
    costs: Costs | None = None,
    backend: Literal["rust", "python"] = "rust",
    periods_per_year: float | None = None,
) -> Result:
    """Run a backtest of ``targets`` on ``panel`` and return fills, round trips and the equity curve."""
    ev = panel_events(panel)
    raw = run_arrays(ev, targets.as_dict(), initial_cash, costs, backend)
    ppy = periods_per_year or 365.25 * 86_400_000 / panel.interval_ms
    trades = {k: raw["tr_" + k] for k in _TRADE_KEYS}
    fills = {k: raw["fill_" + k] for k in ("ts", "sym", "qty", "price", "fee", "reason")}
    return Result(
        panel.symbols,
        fills,
        trades,
        raw["eq_ts"],
        raw["eq_equity"],
        raw["eq_gross"],
        float(raw["fees_paid"]),
        float(raw["funding_paid"]),
        int(raw["events_processed"]),
        ppy,
    )
