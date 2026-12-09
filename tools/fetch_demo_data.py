"""Download the small demo dataset from data.binance.vision into examples/data (gzip CSV).

Run once; the files are committed so tests and docs build offline. Daily spot bars for a
fixed universe of large, long-listed pairs plus one year of hourly BTCUSDT.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from quantlab.data import binance

OUT = Path(__file__).resolve().parents[1] / "examples" / "data"
UNIVERSE = [
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "SOLUSDT",
    "DOGEUSDT",
    "LTCUSDT",
    "LINKUSDT",
    "TRXUSDT",
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for s in UNIVERSE:
        k = binance.klines(s, "1d", date(2021, 1, 1), date(2025, 12, 31))
        binance.save_csv(OUT / f"{s}-1d.csv.gz", k)
        print(s, len(k["ts"]))
    h = binance.klines("BTCUSDT", "1h", date(2024, 1, 1), date(2025, 12, 31))
    binance.save_csv(OUT / "BTCUSDT-1h.csv.gz", h)
    print("BTCUSDT 1h", len(h["ts"]))


if __name__ == "__main__":
    main()
