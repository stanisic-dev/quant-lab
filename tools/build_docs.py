"""Build the three demo reports in docs/reports from the committed demo data.

python tools/build_docs.py            # all reports
python tools/build_docs.py --only overfit
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from quantlab import report, study
from quantlab.demo import load_panel
from quantlab.engine import Costs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "reports"
COSTS = Costs(taker_bps=5.0, maker_bps=2.0, slippage_bps=3.0)
GENERATED = "2026-12-09"


def donchian() -> dict:
    lock = ROOT / "examples" / "prereg" / "donchian-breakout.json"
    reg = json.loads(lock.read_text())
    st = study.selection(
        load_panel(),
        "donchian",
        reg["grid"],
        reg["holdout_start"],
        costs=COSTS,
        prereg_path=lock,
        title="Donchian breakout, pre-registered",
        subtitle=(
            "Ten large spot pairs, daily bars. The plan, grid and success criteria were locked with SHA-256 "
            "before the 2024-2025 holdout was opened, once."
        ),
        min_seg=15,
    )
    return st


def overfit() -> dict:
    grid = {
        "fast": [3, 5, 8, 10, 15, 20, 30, 40, 60],
        "slow": [20, 40, 60, 100, 150, 200, 300, 400],
        "allow_short": [False, True],
        "atr_stop": [0.0, 1.5, 3.0],
    }
    return study.selection(
        load_panel(interval="1h"),
        "sma_cross",
        grid,
        "2025-01-01",
        costs=COSTS,
        min_trades=30,
        title="How a backtest lies: 432 moving-average crossovers on hourly BTC",
        subtitle=(
            "Every fast/slow pair, both directions, three stop widths, tried on 2024. The winner looks "
            "excellent in sample. Then it meets 2025."
        ),
        min_seg=15,
    )


def momentum() -> dict:
    grid = {"lookback": [20, 40, 60, 90, 120], "skip": [0, 5], "top": [2, 3], "rebalance": [7]}
    return study.walkforward(
        load_panel(),
        "xs_momentum",
        grid,
        train=365,
        test=120,
        embargo=5,
        costs=COSTS,
        min_trades=10,
        title="Cross-sectional momentum, walk-forward",
        subtitle=(
            "Hold the strongest names of a ten-pair universe, rebalanced weekly. Every 120 days the lookback "
            "is re-chosen on all data before the window and traded blind."
        ),
        min_seg=15,
    )


BUILDS = {"donchian-prereg": donchian, "sma-overfit": overfit, "momentum-walkforward": momentum}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(BUILDS), action="append")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name in args.only or BUILDS:
        t = time.time()
        st = BUILDS[name]()
        st["generated_at"] = GENERATED
        report.write(st, OUT / f"{name}.html", home="../index.html")
        main_m = st["headline"][st["main_block"]]
        summary[name] = {
            "title": st["title"],
            "verdict": st["verdict"],
            "sharpe": main_m.get("sharpe"),
            "is_sharpe": st["headline"].get("is", {}).get("sharpe"),
            "trades": main_m.get("trades"),
            "n_trials": st["n_trials"],
            "dsr": (st.get("dsr") or {}).get("dsr"),
        }
        print(f"{name}: {time.time() - t:.1f}s  {summary[name]['verdict']['title']}")
    path = OUT / "summary.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    old.update(summary)
    path.write_text(json.dumps(report.build._clean(old), indent=2) + "\n")


if __name__ == "__main__":
    main()
