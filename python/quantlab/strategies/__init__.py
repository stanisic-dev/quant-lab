"""Textbook demo strategies. They exist to exercise the platform, not to make money.

A strategy is any object with ``name``, ``params`` and ``decide(panel) -> Decision``. ``Decision``
holds ``(T, N)`` matrices of target weights (fraction of equity, NaN = no decision) and optional
protective stops/take-profits. Every value in row ``t`` must depend on bars ``<= t`` only;
:func:`quantlab.checks.lookahead_check` verifies that by re-running on truncated data.
"""

from __future__ import annotations

from .base import Decision, Strategy
from .classic import CrossSectionalMomentum, DonchianBreakout, RsiMeanReversion, SmaCross

REGISTRY: dict[str, type] = {
    "sma_cross": SmaCross,
    "donchian": DonchianBreakout,
    "rsi_mr": RsiMeanReversion,
    "xs_momentum": CrossSectionalMomentum,
}


def make(name: str, **params: float) -> Strategy:
    if name not in REGISTRY:
        raise KeyError(f"unknown strategy {name!r}; known: {', '.join(sorted(REGISTRY))}")
    return REGISTRY[name](**params)  # type: ignore[no-any-return]


__all__ = ["REGISTRY", "CrossSectionalMomentum", "Decision", "DonchianBreakout", "RsiMeanReversion",
           "SmaCross", "Strategy", "make"]
