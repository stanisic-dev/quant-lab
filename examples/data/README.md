# Demo data

Small, committed so that tests, examples and the docs build run offline.

| file | content |
| --- | --- |
| `<SYMBOL>-1d.csv.gz` | daily spot klines, 2021-01-01 → 2025-12-31, ten large long-listed pairs |
| `BTCUSDT-1h.csv.gz` | hourly spot klines, 2024-01-01 → 2025-12-31 |

Source: the public dumps at <https://data.binance.vision>, verified against the published SHA-256
checksums and normalised by `quantlab.data.binance` (timestamps in ms, `available_at` = bar close).
Re-create with `python tools/fetch_demo_data.py`.

The universe is fixed and chosen for being liquid over the whole window. That is survivorship bias by
construction: it is fine for exercising the platform and not fine for drawing conclusions about crypto.
