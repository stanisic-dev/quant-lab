"""quant-lab: honest backtests. A Rust event engine plus the statistics that keep results truthful."""

from .engine import Costs, Result, Targets, backtest, weights_to_targets
from .panel import Panel

try:
    from ._core import __version__
except ImportError:  # pragma: no cover - source checkout without the compiled core
    __version__ = "0.0.0"

__all__ = ["Costs", "Panel", "Result", "Targets", "__version__", "backtest", "weights_to_targets"]
