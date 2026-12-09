"""MFE / MAE: how far trades went for and against us before they closed."""

from __future__ import annotations

import numpy as np

from .engine import Result


def excursion_summary(res: Result) -> dict[str, float]:
    t = res.trades
    if len(t["mfe"]) == 0:
        return {"n": 0.0}
    mfe, mae = t["mfe"], t["mae"]
    win = t["net"] > 0
    with np.errstate(invalid="ignore", divide="ignore"):
        capture = np.where(mfe > 0, (t["net"] / (t["entry_price"] * t["qty"])) / mfe, np.nan)
    return {
        "n": float(len(mfe)),
        "mean_mfe": float(np.mean(mfe)),
        "mean_mae": float(np.mean(mae)),
        "edge_ratio": float(np.mean(mfe) / np.mean(mae)) if np.mean(mae) > 0 else float("nan"),
        "winners_mean_mae": float(np.mean(mae[win])) if win.any() else float("nan"),
        "losers_mean_mfe": float(np.mean(mfe[~win])) if (~win).any() else float("nan"),
        "median_capture": float(np.nanmedian(capture)) if np.isfinite(capture).any() else float("nan"),
    }
