"""Lock the pre-registration of the Donchian demo study. Run once, before the holdout is ever touched."""

from pathlib import Path

from quantlab.demo import load_panel
from quantlab.prereg import Preregistration

HERE = Path(__file__).parent
panel = load_panel()
in_sample = panel.between(None, 1_704_067_200_000)  # rows before 2024-01-01
reg = Preregistration(
    title="Donchian breakout on ten large spot pairs",
    hypothesis=("A long-only 20-to-80-day breakout with an ATR stop, selected on 2021-2023, keeps a positive "
                "risk-adjusted return on 2024-2025 after 5 bps taker fees and 3 bps slippage."),
    strategy="donchian",
    grid={"entry": [20, 40, 55, 80], "exit": [10, 20], "atr_stop": [2.0, 3.0], "allow_short": [False]},
    selection_metric="sharpe",
    min_trades=30,
    holdout_start="2024-01-01",
    costs={"taker_bps": 5.0, "maker_bps": 2.0, "slippage_bps": 3.0},
    splits={"in_sample": "2021-01-01..2023-12-31", "holdout": "2024-01-01..2025-12-31"},
    alpha=0.05,
    success_criteria=("Holdout Sharpe > 0 and the 95% stationary-bootstrap interval of the holdout mean daily "
                      "return excludes zero."),
)
print(reg.lock(HERE / "donchian-breakout.json", in_sample))
