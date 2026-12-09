"""End-to-end studies that produce the dict a report renders.

Three shapes cover what the docs show and what the CLI runs:

* :func:`single` — one variant on one period (``quantlab run``);
* :func:`selection` — sweep a grid in sample, pick the best, score it on a later holdout
  (``quantlab sweep``), optionally under a locked pre-registration;
* :func:`walkforward` — repeated selection on rolling folds, stitched out of sample
  (``quantlab walkforward``).
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from . import _core
from .bootstrap import bootstrap_ci
from .checks import lookahead_check
from .engine import Costs, Result
from .excursions import excursion_summary
from .panel import Panel
from .prereg import Preregistration, holdout_openings, open_holdout, verify
from .research import FoldResult, Variant, evaluate, select, sweep, walk_forward
from .segments import segment_map, trade_outcomes
from .sharpe import deflated_sharpe
from .splits import walk_forward as wf_folds
from .strategies import make
from .warnings import assess


def _ms(iso: str) -> int:
    return int(np.datetime64(iso, "ms").astype(np.int64))


def _row(panel: Panel, iso: str) -> int:
    return int(np.searchsorted(panel.ts, _ms(iso), "left"))


def _fmt_params(p: dict[str, Any] | None, keys: list[str] | None = None) -> str:
    if not p:
        return "—"
    keys = keys or list(p)
    return ", ".join(f"{k}={p[k]}" for k in keys if k in p)


def _benchmark(panel: Panel, ts: np.ndarray, cash: float) -> np.ndarray:
    """Equal-weight buy and hold of the panel, rebalanced never, on the given timestamps."""
    idx = np.clip(np.searchsorted(panel.ts, ts, "left"), 0, len(panel.ts) - 1)
    c = panel.close[idx]
    first = np.array([c[~np.isnan(c[:, j]), j][0] if (~np.isnan(c[:, j])).any() else np.nan for j in range(c.shape[1])])
    rel = c / first
    rel = np.where(np.isnan(rel), 1.0, rel)
    return np.asarray(cash * np.nanmean(rel, axis=1))


def _trades_payload(res: Result) -> dict[str, Any]:
    out = trade_outcomes(res)
    t = res.trades
    has_r = bool(np.isfinite(t["r"]).any())
    vals = out[np.isfinite(out)] if has_r else (t["net"] / (t["entry_price"] * t["qty"])) * 100
    return {
        "r_values": vals.tolist(),
        "r_unit": "R" if has_r else "%",
        "r_note": (
            "Per-trade outcome in R (net P&L over the initial stop risk)."
            if has_r
            else "Per-trade net return in % of entry notional (this variant uses no stop, so R is undefined)."
        ),
        "mfe_mae": [[float(a), float(b), bool(n > 0)] for a, b, n in zip(t["mfe"], t["mae"], t["net"], strict=True)],
        "excursions": excursion_summary(res),
    }


def _base(
    title: str,
    subtitle: str,
    kind: str,
    panel: Panel,
    strategy: str,
    params: dict[str, Any] | None,
    costs: Costs,
    cash: float,
    n_trials: int,
) -> dict[str, Any]:
    return {
        "title": title,
        "subtitle": subtitle,
        "kind": kind,
        "data": {
            "symbols": panel.symbols,
            "interval": _interval_name(panel.interval_ms),
            "start": int(panel.ts[0]),
            "end": int(panel.ts[-1]),
        },
        "strategy": {"name": strategy, "params": params or {}},
        "costs": {"taker_bps": costs.taker_bps, "maker_bps": costs.maker_bps, "slippage_bps": costs.slippage_bps},
        "initial_cash": cash,
        "n_trials": n_trials,
    }


def _interval_name(ms: int) -> str:
    names = {60_000: "1m", 300_000: "5m", 900_000: "15m", 3_600_000: "1h", 14_400_000: "4h", 86_400_000: "1d"}
    return names.get(ms, f"{ms // 1000}s")


def _segments(res: Result, panel: Panel, min_n: int) -> list[dict[str, Any]]:
    bench = "BTCUSDT" if "BTCUSDT" in panel.symbols else panel.symbols[0]
    return [r.as_dict() for r in segment_map(res, panel, benchmark=bench, min_n=min_n)]


def _verdict(
    is_s: float | None, main_s: float, dsr: float | None, label: str, ci_has_zero: bool | None = None
) -> dict[str, str]:
    if main_s <= 0:
        return {
            "level": "bad",
            "title": f"Fails on the {label}",
            "detail": f"Sharpe {main_s:.2f} on data the selection never saw"
            + (f", against {is_s:.2f} in sample." if is_s is not None else "."),
        }
    if dsr is not None and dsr < 0.95:
        return {
            "level": "warn",
            "title": f"Positive on the {label}, but not distinguishable from selection luck",
            "detail": f"Sharpe {main_s:.2f}; deflated Sharpe {dsr:.0%} after accounting for every variant tried.",
        }
    if ci_has_zero:
        return {
            "level": "warn",
            "title": f"Positive on the {label}, but the interval includes zero",
            "detail": f"Sharpe {main_s:.2f}; the 95% bootstrap interval of the mean return still covers zero.",
        }
    return {
        "level": "ok",
        "title": f"Holds on the {label}",
        "detail": f"Sharpe {main_s:.2f} on unseen data" + (f" (in sample {is_s:.2f})." if is_s is not None else "."),
    }


def single(
    panel: Panel,
    strategy: str,
    params: dict[str, Any],
    *,
    costs: Costs | None = None,
    cash: float = 100_000.0,
    title: str | None = None,
    min_seg: int = 20,
) -> dict[str, Any]:
    costs = costs or Costs()
    res = evaluate(strategy, params, panel, costs=costs, initial_cash=cash)
    m = res.summary()
    st = _base(
        title or f"{strategy} · single run",
        f"{_fmt_params(params)} on the full sample, costs included.",
        "Single run",
        panel,
        strategy,
        params,
        costs,
        cash,
        1,
    )
    st["blocks"] = [{"key": "full", "label": "full sample", "short": "Full"}]
    st["main_block"], st["main_label"] = "full", "full sample"
    st["headline"] = {"full": m}
    st["equity"] = {
        "ts": res.equity_ts.tolist(),
        "value": res.equity.tolist(),
        "benchmark": _benchmark(panel, res.equity_ts, cash).tolist(),
        "benchmark_label": "equal-weight buy & hold",
    }
    st["equity_note"] = "Mark-to-market equity after fees, slippage and funding."
    st.update(_trades_payload(res))
    st["segments"] = _segments(res, panel, min_seg)
    look = lookahead_check(make(strategy, **params), panel)
    st["warnings"] = [
        w.as_dict()
        for w in assess(
            is_sharpe=None,
            oos_sharpe=None,
            oos_returns=res.returns,
            periods_per_year=res.periods_per_year,
            dsr=None,
            n_trades=int(m["trades"]),
            trade_net=res.trades["net"],
            trade_gross=res.trades["gross"],
            chosen=None,
            grid=None,
            prereg=None,
            lookahead_bad=look,
            segments=st["segments"],
        )
    ]
    st["verdict"] = None
    return st


def selection(
    panel: Panel,
    strategy: str,
    grid: dict[str, list[Any]],
    holdout_start: str,
    *,
    costs: Costs | None = None,
    cash: float = 100_000.0,
    metric: str = "sharpe",
    min_trades: int = 20,
    prereg_path: Path | None = None,
    title: str | None = None,
    subtitle: str | None = None,
    workers: int | None = None,
    min_seg: int = 20,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Sweep in sample, select, score on the holdout. With ``prereg_path`` the holdout is gated by the lock."""
    costs = costs or Costs()
    cut = _row(panel, holdout_start)
    ins = panel.slice(0, cut)
    prereg_info = None
    if prereg_path is not None:
        reg: Preregistration = verify(prereg_path)
        if reg.grid != grid or reg.strategy != strategy or reg.holdout_start != holdout_start:
            raise ValueError("the study does not match its pre-registration")
        metric, min_trades = reg.selection_metric, reg.min_trades
    variants: list[Variant] = sweep(strategy, grid, panel, (0, cut), costs=costs, workers=workers)
    best = select(variants, metric, min_trades)
    if best is None:
        raise RuntimeError("no variant met the minimum number of trades")
    is_res = evaluate(strategy, best.params, panel, (0, cut), costs=costs, initial_cash=cash)
    if prereg_path is not None:
        log = Path(log_dir or tempfile.mkdtemp()) / "holdout.log"
        open_holdout(panel, prereg_path, in_sample=ins, log_path=log)
        reg = verify(prereg_path)
        digest = Path(str(prereg_path) + ".sha256").read_text().split()[0]
        prereg_info = {
            "digest": digest,
            "locked_at": reg.locked_at,
            "holdout_start": reg.holdout_start,
            "openings": holdout_openings(prereg_path, log),
            "grid": reg.grid,
            "hypothesis": reg.hypothesis,
            "success_criteria": reg.success_criteria,
        }
    ho_res = evaluate(strategy, best.params, panel, (cut, len(panel)), costs=costs, initial_cash=cash)
    trial_sr = np.array([v.sharpe_pp for v in variants])
    dsr = deflated_sharpe(is_res.returns, len(variants), trial_sr)
    is_m, ho_m = is_res.summary(), ho_res.summary()
    keys = list(grid)
    st = _base(
        title or f"{strategy} · in-sample selection, holdout test",
        subtitle
        or f"{len(variants)} variants tried before {holdout_start}; the best by {metric} is "
        f"traded on the holdout after it.",
        "Pre-registered study" if prereg_info else "Selection study",
        panel,
        strategy,
        best.params,
        costs,
        cash,
        len(variants),
    )
    st["blocks"] = [
        {"key": "is", "label": "in sample", "short": "IS"},
        {"key": "holdout", "label": "holdout", "short": "Holdout"},
    ]
    st["main_block"], st["main_label"] = "holdout", "holdout"
    st["headline"] = {"is": is_m, "holdout": ho_m}
    scale = is_res.equity[-1] / cash
    ts = np.concatenate([is_res.equity_ts, ho_res.equity_ts])
    val = np.concatenate([is_res.equity, ho_res.equity * scale])
    st["equity"] = {
        "ts": ts.tolist(),
        "value": val.tolist(),
        "benchmark": _benchmark(panel, ts, cash).tolist(),
        "benchmark_label": "equal-weight buy & hold",
    }
    st["equity_bands"] = [
        {"start": int(is_res.equity_ts[0]), "end": int(is_res.equity_ts[-1]), "label": "in sample", "color": "--v"},
        {"start": int(ho_res.equity_ts[0]), "end": int(ho_res.equity_ts[-1]), "label": "holdout", "color": "--c"},
    ]
    st["equity_note"] = (
        f"The chosen variant ({_fmt_params(best.params, keys)}) across both periods. "
        "The holdout part is chained onto the in-sample end so the curve is continuous."
    )
    st.update(_trades_payload(ho_res))
    st["r_note"] = "Holdout trades only. " + st["r_note"]
    st["dsr"] = dsr
    luck_pp = dsr["sr0"]
    ppy = is_res.periods_per_year
    st["sweep"] = {
        "sharpes": [v.metrics["sharpe"] for v in variants if math.isfinite(v.metrics["sharpe"])],
        "chosen": best.metrics["sharpe"],
        "luck": luck_pp * math.sqrt(ppy),
        "params": keys,
        "table": [{**v.params, "sharpe": v.metrics["sharpe"], "trades": v.metrics["trades"]} for v in variants],
    }
    st["segments"] = _segments(ho_res, panel, min_seg)
    st["segment_note"] = (
        "Holdout trades by side × market regime (BTC vs its 200-day average) × volatility "
        "tercile at entry. BH correction across every tested cell; small cells are not judged."
    )
    st["prereg"] = prereg_info
    look = lookahead_check(make(strategy, **best.params), panel)
    st["warnings"] = [
        w.as_dict()
        for w in assess(
            is_sharpe=is_m["sharpe"],
            oos_sharpe=ho_m["sharpe"],
            oos_returns=ho_res.returns,
            periods_per_year=ppy,
            dsr=dsr,
            n_trades=int(ho_m["trades"]),
            trade_net=ho_res.trades["net"],
            trade_gross=ho_res.trades["gross"],
            chosen=best.params,
            grid=grid,
            prereg=prereg_info,
            lookahead_bad=look,
            segments=st["segments"],
        )
    ]
    ci = bootstrap_ci(ho_res.returns, "mean")
    st["verdict"] = _verdict(is_m["sharpe"], ho_m["sharpe"], dsr["dsr"], "holdout", ci.contains_zero())
    return st


def walkforward(
    panel: Panel,
    strategy: str,
    grid: dict[str, list[Any]],
    *,
    train: int,
    test: int,
    embargo: int = 0,
    expanding: bool = True,
    costs: Costs | None = None,
    cash: float = 100_000.0,
    metric: str = "sharpe",
    min_trades: int = 10,
    title: str | None = None,
    subtitle: str | None = None,
    workers: int | None = None,
    min_seg: int = 20,
) -> dict[str, Any]:
    costs = costs or Costs()
    folds = wf_folds(len(panel), train, test, embargo=embargo, expanding=expanding)
    res: list[FoldResult] = walk_forward(
        strategy, grid, panel, folds, metric=metric, min_trades=min_trades, costs=costs, workers=workers
    )
    rets = np.concatenate([f.oos_returns for f in res]) if res else np.zeros(0)
    ts = np.concatenate([f.oos_ts for f in res]) if res else np.zeros(0, np.int64)
    eq = cash * np.cumprod(1 + rets)
    eq_ts = np.concatenate([[ts[0] - panel.interval_ms], ts]) if len(ts) else ts
    eq = np.concatenate([[cash], eq])
    exp = np.concatenate([[0.0]] + [f.oos_result.exposure[1:] for f in res if f.oos_result is not None])
    trades = [f.oos_result for f in res if f.oos_result is not None]
    net = np.concatenate([t.trades["net"] for t in trades]) if trades else np.zeros(0)
    rr = np.concatenate([t.trades["r"] for t in trades]) if trades else np.zeros(0)
    ppy = 365.25 * 86_400_000 / panel.interval_ms
    oos_m = dict(_core.summary(eq, exp[: len(eq)] if len(exp) >= len(eq) else np.ones(len(eq)), net, rr, ppy))
    oos_m["fees_paid"] = float(sum(t.fees_paid for t in trades))
    is_sharpes = [f.is_metrics.get("sharpe", math.nan) for f in res if f.chosen]
    is_mean = float(np.mean(is_sharpes)) if is_sharpes else math.nan
    n_var = res[0].n_variants if res else 0
    all_trial = np.array([v.sharpe_pp for f in res for v in f.variants])
    psr = deflated_sharpe(rets, 1, all_trial)["psr"] if len(rets) > 10 else math.nan
    st = _base(
        title or f"{strategy} · walk-forward",
        subtitle
        or f"{len(folds)} folds; each picks one of {n_var} variants on its training window and trades the "
        f"next {test} bars blind.",
        "Walk-forward study",
        panel,
        strategy,
        None,
        costs,
        cash,
        n_var,
    )
    st["blocks"] = [
        {"key": "is", "label": "mean of the in-sample picks", "short": "IS"},
        {"key": "oos", "label": "out of sample", "short": "OOS"},
    ]
    st["main_block"], st["main_label"] = "oos", "stitched out of sample"
    st["headline"] = {"is": {"sharpe": is_mean, "cagr": math.nan}, "oos": oos_m}
    st["equity"] = {
        "ts": eq_ts.tolist(),
        "value": eq.tolist(),
        "benchmark": _benchmark(panel, eq_ts, cash).tolist(),
        "benchmark_label": "equal-weight buy & hold",
    }
    st["equity_note"] = (
        "Only out-of-sample windows, stitched. Each window starts flat and is traded with the "
        "variant its own training window chose."
    )
    st["equity_bands"] = [
        {
            "start": int(panel.ts[f.fold.test[0]]),
            "end": int(panel.ts[f.fold.test[1] - 1]),
            "label": f"fold {f.fold.index + 1}",
            "color": "--c" if f.fold.index % 2 == 0 else "--v",
        }
        for f in res
    ][:0]  # one band per fold clutters the chart; folds have their own table
    st["folds"] = [
        {
            "fold": f.fold.index,
            "train_start_ts": int(panel.ts[f.fold.train[0]]),
            "train_end_ts": int(panel.ts[f.fold.train[1] - 1]),
            "test_start_ts": int(panel.ts[f.fold.test[0]]),
            "test_end_ts": int(panel.ts[f.fold.test[1] - 1]),
            "chosen": _fmt_params(f.chosen, list(grid)),
            "is_sharpe": f.is_metrics.get("sharpe"),
            "oos_sharpe": f.oos_metrics.get("sharpe"),
            "oos_return": f.oos_metrics.get("total_return"),
            "oos_trades": f.oos_metrics.get("trades"),
        }
        for f in res
    ]
    merged = trades[0] if trades else None
    if merged is not None:
        for t in trades[1:]:
            merged = _concat(merged, t)
        st.update(_trades_payload(merged))
        st["segments"] = _segments(merged, panel, min_seg)
    st["segment_note"] = (
        "Out-of-sample trades of every fold by side × market regime × volatility tercile at "
        "entry. BH across tested cells."
    )
    st["dsr"] = None
    st["psr"] = psr
    st["prereg"] = None
    oos_s = oos_m["sharpe"]
    ci = bootstrap_ci(rets, "mean") if len(rets) > 10 else None
    st["warnings"] = [
        w.as_dict()
        for w in assess(
            is_sharpe=is_mean,
            oos_sharpe=oos_s,
            oos_returns=rets,
            periods_per_year=ppy,
            dsr=None,
            n_trades=len(net),
            trade_net=net,
            trade_gross=np.concatenate([t.trades["gross"] for t in trades]) if trades else None,
            chosen=None,
            grid=None,
            prereg=None,
            lookahead_bad=None,
            segments=st.get("segments"),
        )
    ]
    st["verdict"] = _verdict(is_mean, oos_s, None, "stitched out-of-sample windows", ci.contains_zero() if ci else None)
    return st


def _concat(a: Result, b: Result) -> Result:
    return Result(
        a.symbols,
        {k: np.concatenate([a.fills[k], b.fills[k]]) for k in a.fills},
        {k: np.concatenate([a.trades[k], b.trades[k]]) for k in a.trades},
        np.concatenate([a.equity_ts, b.equity_ts]),
        np.concatenate([a.equity, b.equity]),
        np.concatenate([a.exposure, b.exposure]),
        a.fees_paid + b.fees_paid,
        a.funding_paid + b.funding_paid,
        a.events + b.events,
        a.periods_per_year,
    )
