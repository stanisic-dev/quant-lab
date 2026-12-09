"""Command line: ``quantlab run | sweep | walkforward | report``.

Every command writes a self-contained HTML report (``-o``) and, with ``--json``, the study dict that
produced it, which ``quantlab report`` can render again later.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

from . import __version__, report, study
from .data.binance import INTERVAL_MS, load_csv, panel_from_binance
from .demo import load_panel
from .engine import Costs
from .panel import Panel


def _value(s: str) -> Any:
    low = s.strip().lower()
    if low in ("true", "false"):
        return low == "true"
    for cast in (int, float):
        try:
            return cast(s)
        except ValueError:
            pass
    return s


def _pairs(items: list[str] | None, many: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"expected key=value, got {it!r}")
        k, v = it.split("=", 1)
        out[k.strip()] = [_value(x) for x in v.split(",")] if many else _value(v)
    return out


def _panel(a: argparse.Namespace) -> Panel:
    symbols = a.symbols.split(",") if a.symbols else None
    if a.data == "demo":
        p = load_panel(symbols, a.interval)
    elif a.data == "binance":
        if not (symbols and a.start and a.end):
            raise SystemExit("--data binance needs --symbols, --start and --end")
        p = panel_from_binance(
            symbols, a.interval, date.fromisoformat(a.start), date.fromisoformat(a.end), market=a.market
        )
    else:
        d = Path(a.data)
        files = sorted(d.glob(f"*-{a.interval}.csv.gz"))
        frames = {f.name.split("-")[0]: load_csv(f) for f in files}
        if symbols:
            frames = {s: frames[s] for s in symbols}
        if not frames:
            raise SystemExit(f"no *-{a.interval}.csv.gz files in {d}")
        p = Panel.from_frames(frames, INTERVAL_MS[a.interval])
    if a.data != "binance" and (a.start or a.end):
        ms = lambda s: int(__import__("numpy").datetime64(s, "ms").astype("int64")) if s else None
        p = p.between(ms(a.start), ms(a.end))
    return p


def _costs(a: argparse.Namespace) -> Costs:
    return Costs(taker_bps=a.taker_bps, maker_bps=a.maker_bps, slippage_bps=a.slippage_bps)


def _apply_config(a: argparse.Namespace) -> None:
    if not getattr(a, "config", None):
        return
    cfg = tomllib.loads(Path(a.config).read_text())
    for k, v in cfg.items():
        key = k.replace("-", "_")
        if key == "params":
            a.param = [f"{pk}={pv}" for pk, pv in v.items()]
        elif key == "grid":
            a.grid = [f"{gk}={','.join(map(str, gv))}" for gk, gv in v.items()]
        else:
            setattr(a, key, v)


def _finish(st: dict[str, Any], a: argparse.Namespace) -> None:
    out = report.write(st, a.output, home=a.home)
    if a.json:
        Path(a.json).write_text(json.dumps(report.build._clean(st), indent=1))
    m = st["headline"][st["main_block"]]
    verdict = st.get("verdict") or {}
    print(
        f"{st['title']}\n  {st['main_label']}: Sharpe {m.get('sharpe', float('nan')):.2f}, "
        f"trades {m.get('trades')}, max DD {m.get('max_drawdown', float('nan')):.1%}"
    )
    if verdict:
        print(f"  verdict: {verdict['title']}")
    for w in st["warnings"]:
        if w["level"] != "ok":
            print(f"  [{w['level']}] {w['title']}")
    print(f"  report: {out}")


def cmd_run(a: argparse.Namespace) -> None:
    _apply_config(a)
    st = study.single(_panel(a), a.strategy, _pairs(a.param, False), costs=_costs(a), cash=a.cash)
    _finish(st, a)


def cmd_sweep(a: argparse.Namespace) -> None:
    _apply_config(a)
    grid = _pairs(a.grid, True)
    if not grid:
        raise SystemExit("give at least one --grid key=v1,v2,...")
    if not a.holdout_start:
        raise SystemExit("--holdout-start is required: a sweep without a holdout only measures luck")
    st = study.selection(
        _panel(a),
        a.strategy,
        grid,
        a.holdout_start,
        costs=_costs(a),
        cash=a.cash,
        metric=a.metric,
        min_trades=a.min_trades,
        prereg_path=Path(a.prereg) if a.prereg else None,
        workers=a.workers,
    )
    _finish(st, a)


def cmd_walkforward(a: argparse.Namespace) -> None:
    _apply_config(a)
    grid = _pairs(a.grid, True)
    st = study.walkforward(
        _panel(a),
        a.strategy,
        grid,
        train=a.train,
        test=a.test,
        embargo=a.embargo,
        expanding=not a.rolling,
        costs=_costs(a),
        cash=a.cash,
        metric=a.metric,
        min_trades=a.min_trades,
        workers=a.workers,
    )
    _finish(st, a)


def cmd_report(a: argparse.Namespace) -> None:
    st = json.loads(Path(a.study).read_text())
    print(report.write(st, a.output, home=a.home))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="quantlab", description="Honest backtests: Rust engine, validation, reports.")
    ap.add_argument("--version", action="version", version=f"quantlab {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", help="TOML file with any of these options (plus [params] / [grid] tables)")
        p.add_argument("--strategy", default="sma_cross", help="sma_cross | donchian | rsi_mr | xs_momentum")
        p.add_argument("--data", default="demo", help="'demo', 'binance' (download) or a directory of *.csv.gz")
        p.add_argument("--market", default="spot", choices=["spot", "um"])
        p.add_argument("--symbols", help="comma separated, e.g. BTCUSDT,ETHUSDT")
        p.add_argument("--interval", default="1d")
        p.add_argument("--start")
        p.add_argument("--end")
        p.add_argument("--cash", type=float, default=100_000.0)
        p.add_argument("--taker-bps", type=float, default=5.0)
        p.add_argument("--maker-bps", type=float, default=2.0)
        p.add_argument("--slippage-bps", type=float, default=3.0)
        p.add_argument("-o", "--output", default="report.html")
        p.add_argument("--json", help="also save the study as JSON")
        p.add_argument("--home", default="index.html", help="link target of the report's back button")

    p = sub.add_parser("run", help="backtest one parameter set")
    common(p)
    p.add_argument("--param", action="append", help="key=value, repeatable")
    p.set_defaults(fn=cmd_run)

    for name, fn, hlp in (
        ("sweep", cmd_sweep, "sweep a grid in sample, score the pick on a holdout"),
        ("walkforward", cmd_walkforward, "repeated selection on walk-forward folds"),
    ):
        p = sub.add_parser(name, help=hlp)
        common(p)
        p.add_argument("--grid", action="append", help="key=v1,v2,...; repeatable")
        p.add_argument("--metric", default="sharpe")
        p.add_argument("--min-trades", type=int, default=20)
        p.add_argument("--workers", type=int)
        if name == "sweep":
            p.add_argument("--holdout-start", help="ISO date where the holdout begins")
            p.add_argument("--prereg", help="locked pre-registration JSON; gates the holdout")
        else:
            p.add_argument("--train", type=int, default=365)
            p.add_argument("--test", type=int, default=90)
            p.add_argument("--embargo", type=int, default=0)
            p.add_argument("--rolling", action="store_true", help="rolling instead of expanding training window")
        p.set_defaults(fn=fn)

    p = sub.add_parser("report", help="render a saved study JSON")
    p.add_argument("study")
    p.add_argument("-o", "--output", default="report.html")
    p.add_argument("--home", default="index.html")
    p.set_defaults(fn=cmd_report)
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
