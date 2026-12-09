"""Access to the small committed demo dataset."""

from __future__ import annotations

from pathlib import Path

from .data.binance import INTERVAL_MS, load_csv
from .panel import Panel

UNIVERSE = [
    "ADAUSDT",
    "BNBUSDT",
    "BTCUSDT",
    "DOGEUSDT",
    "ETHUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "SOLUSDT",
    "TRXUSDT",
    "XRPUSDT",
]


def data_dir() -> Path:
    here = Path(__file__).resolve()
    for p in [here.parents[2] / "examples" / "data", Path.cwd() / "examples" / "data"]:
        if p.exists():
            return p
    raise FileNotFoundError("examples/data not found; run from a repository checkout")


def load_panel(symbols: list[str] | None = None, interval: str = "1d", directory: Path | None = None) -> Panel:
    d = directory or data_dir()
    symbols = symbols or (UNIVERSE if interval == "1d" else ["BTCUSDT"])
    frames = {s: load_csv(d / f"{s}-{interval}.csv.gz") for s in symbols}
    return Panel.from_frames(frames, INTERVAL_MS[interval])
