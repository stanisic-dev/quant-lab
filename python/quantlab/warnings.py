"""The "overfitting warnings" panel: mechanical reasons not to trust a headline number."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .bootstrap import bootstrap_ci


@dataclass
class Warning_:
    level: str  # "bad" | "warn" | "ok"
    title: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"level": self.level, "title": self.title, "detail": self.detail}


def _f(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}" if math.isfinite(x) else "n/a"


def assess(
    *,
    is_sharpe: float | None,
    oos_sharpe: float | None,
    oos_returns: np.ndarray | None,
    periods_per_year: float,
    dsr: dict[str, float] | None,
    n_trades: int,
    trade_net: np.ndarray | None,
    trade_gross: np.ndarray | None,
    chosen: dict[str, Any] | None,
    grid: dict[str, list[Any]] | None,
    prereg: dict[str, Any] | None,
    lookahead_bad: list[int] | None,
    segments: list[dict[str, Any]] | None,
) -> list[Warning_]:
    out: list[Warning_] = []
    if dsr is not None and math.isfinite(dsr.get("dsr", math.nan)):
        d = dsr["dsr"]
        n = int(dsr.get("n_trials", 1))
        if d >= 0.95:
            out.append(
                Warning_(
                    "ok",
                    "Survives the deflated Sharpe test",
                    f"DSR {d:.0%} after {n} trials: the pick is unlikely to be the luckiest of many.",
                )
            )
        else:
            out.append(
                Warning_(
                    "bad" if d < 0.5 else "warn",
                    "Selection bias: deflated Sharpe below 95%",
                    f"With {n} variants tried, a Sharpe this high is expected from luck alone "
                    f"(DSR {d:.0%}, plain PSR {dsr.get('psr', math.nan):.0%}).",
                )
            )
    if is_sharpe is not None and oos_sharpe is not None and math.isfinite(is_sharpe) and math.isfinite(oos_sharpe):
        if is_sharpe > 0.5 and oos_sharpe <= 0:
            out.append(
                Warning_(
                    "bad",
                    "In-sample edge vanished out of sample",
                    f"Sharpe {_f(is_sharpe)} in sample, {_f(oos_sharpe)} on unseen data.",
                )
            )
        elif is_sharpe > 0 and oos_sharpe < 0.5 * is_sharpe:
            out.append(
                Warning_(
                    "warn",
                    "Large in-sample to out-of-sample decay",
                    f"Out-of-sample Sharpe {_f(oos_sharpe)} is less than half of {_f(is_sharpe)}.",
                )
            )
        else:
            out.append(
                Warning_(
                    "ok",
                    "Out-of-sample Sharpe holds up",
                    f"{_f(oos_sharpe)} out of sample vs {_f(is_sharpe)} in sample.",
                )
            )
    if oos_returns is not None and len(oos_returns) > 10:
        ci = bootstrap_ci(oos_returns, "mean")
        ann = periods_per_year
        if ci.contains_zero():
            out.append(
                Warning_(
                    "warn",
                    "Return interval includes zero",
                    f"95% stationary-bootstrap interval of the annualised mean return: "
                    f"{ci.low * ann:+.1%} … {ci.high * ann:+.1%} (block {ci.block:.1f}).",
                )
            )
        else:
            out.append(
                Warning_(
                    "ok" if ci.low > 0 else "bad",
                    "Return interval excludes zero",
                    f"95% interval {ci.low * ann:+.1%} … {ci.high * ann:+.1%} annualised (block {ci.block:.1f}).",
                )
            )
    if n_trades < 30:
        out.append(Warning_("warn", "Few trades", f"{n_trades} closed trades: every statistic here is noisy."))
    if trade_net is not None and len(trade_net) >= 10:
        total = float(np.sum(trade_net))
        top = float(np.sum(np.sort(trade_net)[-5:]))
        if total > 0 and top > 0.5 * total:
            out.append(
                Warning_(
                    "warn",
                    "Profit rests on a handful of trades",
                    f"The five best trades made {top / total:.0%} of the net result.",
                )
            )
    if trade_net is not None and trade_gross is not None and len(trade_net):
        g, net_total = float(np.sum(trade_gross)), float(np.sum(trade_net))
        if g > 0 >= net_total:
            out.append(
                Warning_(
                    "bad",
                    "Costs eat the edge",
                    f"Gross P&L {g:,.0f} turns into {net_total:,.0f} after fees, slippage and funding.",
                )
            )
    if chosen and grid:
        edge = [k for k, v in chosen.items() if k in grid and len(grid[k]) > 2 and v in (grid[k][0], grid[k][-1])]
        if edge:
            out.append(
                Warning_(
                    "warn",
                    "Chosen parameters sit on the edge of the grid",
                    f"{', '.join(edge)} at a boundary value: the optimum may lie outside what was tried.",
                )
            )
    if prereg is None:
        out.append(
            Warning_(
                "warn",
                "Not pre-registered",
                "The plan was not locked before results were seen, so the analysis could have been steered by them.",
            )
        )
    else:
        k = int(prereg.get("openings", 0))
        if k > 1:
            out.append(
                Warning_(
                    "bad",
                    "Holdout opened more than once",
                    f"The holdout was accessed {k} times: it has stopped being a holdout.",
                )
            )
        else:
            out.append(Warning_("ok", "Pre-registered", "Plan locked with SHA-256 before the holdout was opened once."))
    if lookahead_bad is not None:
        if lookahead_bad:
            out.append(
                Warning_(
                    "bad",
                    "Look-ahead detected",
                    f"Decisions changed when future bars were removed (bars {lookahead_bad[:5]}).",
                )
            )
        else:
            out.append(Warning_("ok", "No look-ahead", "Decisions are identical when future bars are removed."))
    if segments:
        tested = [s for s in segments if s["verdict"] != "Collecting data" and s["regime"] != "all"]
        pos = [s for s in tested if s["verdict"] == "Positive"]
        if tested and not pos:
            out.append(
                Warning_(
                    "warn",
                    "No segment passes after the false-discovery correction",
                    f"{len(tested)} segment{'s' if len(tested) != 1 else ''} tested; none is positive at q ≤ 0.10.",
                )
            )
    order = {"bad": 0, "warn": 1, "ok": 2}
    out.sort(key=lambda w: order[w.level])
    return out
