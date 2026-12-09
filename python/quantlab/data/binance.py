"""Loader for the public dumps at https://data.binance.vision.

Why dumps and not the REST API: they carry no request weight, they cannot get an IP banned, every
file ships with a SHA-256 ``.CHECKSUM``, and they are immutable once published, so a cached file is
the same file next year. See ``docs/adr/0005-point-in-time-data.md`` for the timing rules applied here:

* kline timestamps are normalised to milliseconds (spot files switched to microseconds in 2025);
* every row gets ``available_at`` = the moment it could have been known (bar close, trade time,
  funding settlement, or ``create_time + 5 min`` for the futures ``metrics`` dumps, whose
  ``create_time`` marks the *start* of the 5-minute window they describe).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import os
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from ..panel import Panel

BASE = "https://data.binance.vision/data"
INTERVAL_MS = {
    "1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
    "1h": 3_600_000, "2h": 7_200_000, "4h": 14_400_000, "6h": 21_600_000, "8h": 28_800_000,
    "12h": 43_200_000, "1d": 86_400_000,
}
METRICS_DELAY_MS = 5 * 60_000


class ChecksumError(RuntimeError):
    pass


def cache_dir() -> Path:
    d = Path(os.environ.get("QUANTLAB_CACHE", Path.home() / ".cache" / "quantlab"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _market_path(market: str) -> str:
    return {"spot": "spot", "um": "futures/um", "cm": "futures/cm"}[market]


def _get(url: str, tries: int = 3) -> bytes | None:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "quantlab-data/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return bytes(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == tries - 1:
                raise
        except urllib.error.URLError:
            if attempt == tries - 1:
                raise
        time.sleep(1.5 * (attempt + 1))
    return None


def fetch(path: str, *, offline: bool = False) -> bytes | None:
    """Return the bytes of ``BASE/path`` (a ``.zip``), verified against its ``.CHECKSUM``, cached."""
    local = cache_dir() / path
    if local.exists():
        return local.read_bytes()
    if offline:
        return None
    blob = _get(f"{BASE}/{path}")
    if blob is None:
        return None
    check = _get(f"{BASE}/{path}.CHECKSUM")
    if check is not None:
        want = check.decode().split()[0].lower()
        got = hashlib.sha256(blob).hexdigest()
        if want != got:
            raise ChecksumError(f"{path}: sha256 {got} != published {want}")
    local.parent.mkdir(parents=True, exist_ok=True)
    tmp = local.with_suffix(".part")
    tmp.write_bytes(blob)
    tmp.replace(local)
    return blob


def _rows(blob: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        name = z.namelist()[0]
        text = z.read(name).decode()
    rows = list(csv.reader(io.StringIO(text)))
    if rows and rows[0] and not rows[0][0].lstrip("-").isdigit():
        rows = rows[1:]  # futures files carry a header line
    return rows


def _to_ms(x: str) -> int:
    v = int(x)
    return v // 1000 if v > 10**14 else v  # microsecond files since 2025


def _months(start: date, end: date) -> Iterable[tuple[int, int]]:
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _files(kind: str, market: str, symbol: str, sub: str, start: date, end: date, offline: bool) -> list[bytes]:
    """Monthly files for whole months inside the range, daily files for the current partial month."""
    out: list[bytes] = []
    root = _market_path(market)
    today = date.today()
    for y, m in _months(start, end):
        stem = f"{symbol}-{sub + '-' if sub else ''}{y:04d}-{m:02d}"
        if kind == "fundingRate":
            stem = f"{symbol}-fundingRate-{y:04d}-{m:02d}"
        elif kind == "aggTrades":
            stem = f"{symbol}-aggTrades-{y:04d}-{m:02d}"
        folder = f"{root}/monthly/{kind}/{symbol}/{sub + '/' if sub else ''}"
        blob = fetch(f"{folder}{stem}.zip", offline=offline)
        if blob is not None:
            out.append(blob)
            continue
        if (y, m) != (today.year, today.month) or kind == "fundingRate":
            continue
        d = date(y, m, 1)
        while d <= min(end, today) and d.month == m:
            dstem = stem + f"-{d.day:02d}"
            daily = fetch(f"{root}/daily/{kind}/{symbol}/{sub + '/' if sub else ''}{dstem}.zip", offline=offline)
            if daily is not None:
                out.append(daily)
            d += timedelta(days=1)
    return out


def klines(symbol: str, interval: str, start: date, end: date, market: str = "spot",
           offline: bool = False) -> dict[str, np.ndarray]:
    """OHLCV bars with ``ts`` = open time (ms) and ``available_at`` = close time (ms), deduplicated."""
    rows: list[list[str]] = []
    for blob in _files("klines", market, symbol, interval, start, end, offline):
        rows.extend(_rows(blob))
    lo = int(time.mktime(start.timetuple())) * 1000 - 86_400_000
    hi = int(time.mktime((end + timedelta(days=1)).timetuple())) * 1000 + 86_400_000
    seen: dict[int, list[str]] = {}
    for r in rows:
        ts = _to_ms(r[0])
        if lo <= ts < hi:
            seen[ts] = r
    keys = sorted(seen)
    step = INTERVAL_MS[interval]
    out = {
        "ts": np.array(keys, np.int64),
        "open": np.array([float(seen[k][1]) for k in keys]),
        "high": np.array([float(seen[k][2]) for k in keys]),
        "low": np.array([float(seen[k][3]) for k in keys]),
        "close": np.array([float(seen[k][4]) for k in keys]),
        "volume": np.array([float(seen[k][5]) for k in keys]),
    }
    out["available_at"] = out["ts"] + step - 1
    s_ms = _date_ms(start)
    e_ms = _date_ms(end + timedelta(days=1))
    m = (out["ts"] >= s_ms) & (out["ts"] < e_ms)
    return {k: v[m] for k, v in out.items()}


def _date_ms(d: date) -> int:
    return int((np.datetime64(d.isoformat()) - np.datetime64("1970-01-01")) / np.timedelta64(1, "ms"))


def agg_trades(symbol: str, start: date, end: date, market: str = "spot",
               offline: bool = False) -> dict[str, np.ndarray]:
    """Aggregated trades: ``ts``, ``price``, ``qty``, ``buyer_maker`` (1 = sell aggressor)."""
    ts, px, qty, bm = [], [], [], []
    for blob in _files("aggTrades", market, symbol, "", start, end, offline):
        for r in _rows(blob):
            ts.append(_to_ms(r[5]))
            px.append(float(r[1]))
            qty.append(float(r[2]))
            bm.append(1 if r[6].strip().lower() in ("true", "1") else 0)
    o = np.argsort(np.array(ts, np.int64), kind="stable")
    out = {"ts": np.array(ts, np.int64)[o], "price": np.array(px)[o], "qty": np.array(qty)[o],
           "buyer_maker": np.array(bm, np.int8)[o]}
    m = (out["ts"] >= _date_ms(start)) & (out["ts"] < _date_ms(end + timedelta(days=1)))
    out = {k: v[m] for k, v in out.items()}
    out["available_at"] = out["ts"].copy()
    return out


def funding_rates(symbol: str, start: date, end: date, offline: bool = False) -> np.ndarray:
    """USD-M funding settlements as an ``(n, 2)`` array of ``(ts_ms, rate)``."""
    rows: list[tuple[int, float]] = []
    for blob in _files("fundingRate", "um", symbol, "", start, end, offline):
        rows.extend((_to_ms(r[0]), float(r[2])) for r in _rows(blob))
    rows = sorted(set(rows))
    arr = np.array(rows, dtype=float).reshape(-1, 2)
    m = (arr[:, 0] >= _date_ms(start)) & (arr[:, 0] < _date_ms(end + timedelta(days=1)))
    return arr[m]


def metrics(symbol: str, day: date, offline: bool = False) -> dict[str, np.ndarray]:
    """USD-M ``metrics`` (open interest, long/short ratios) for one day, with the T+5 rule applied.

    ``create_time`` is the start of a 5-minute window; the value is only known at its end, so
    ``available_at = create_time + 5 min``. Using it at ``create_time`` is a 5-minute look-ahead.
    """
    blob = fetch(f"futures/um/daily/metrics/{symbol}/{symbol}-metrics-{day.isoformat()}.zip", offline=offline)
    if blob is None:
        return {"create_time": np.zeros(0, np.int64), "available_at": np.zeros(0, np.int64)}
    rows = _rows(blob)
    ct = np.array([int(np.datetime64(r[0].replace(" ", "T")).astype("datetime64[ms]").astype(np.int64))
                   for r in rows], np.int64)
    out = {"create_time": ct, "available_at": ct + METRICS_DELAY_MS,
           "open_interest": np.array([float(r[2] or "nan") for r in rows]),
           "open_interest_usd": np.array([float(r[3] or "nan") for r in rows]),
           "top_ls_ratio": np.array([float(r[4] or "nan") for r in rows]),
           "global_ls_ratio": np.array([float(r[6] or "nan") for r in rows]),
           "taker_ls_ratio": np.array([float(r[7] or "nan") for r in rows])}
    return out


def save_csv(path: Path | str, cols: dict[str, np.ndarray]) -> None:
    """Write columns to a (gzip) CSV. Used to ship the small demo dataset with the repo."""
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    keys = list(cols)
    with opener(path, "wt", newline="") as f:  # type: ignore[operator]
        w = csv.writer(f)
        w.writerow(keys)
        for row in zip(*(cols[k].tolist() for k in keys), strict=True):
            w.writerow(row)


def load_csv(path: Path | str) -> dict[str, np.ndarray]:
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="") as f:  # type: ignore[operator]
        r = csv.reader(f)
        head = next(r)
        rows = list(r)
    out: dict[str, np.ndarray] = {}
    for i, k in enumerate(head):
        col = [x[i] for x in rows]
        out[k] = np.array(col, np.int64) if k in ("ts", "available_at") else np.array(col, float)
    return out


def panel_from_binance(symbols: list[str], interval: str, start: date, end: date, market: str = "spot",
                       offline: bool = False) -> Panel:
    frames = {s: klines(s, interval, start, end, market, offline) for s in symbols}
    frames = {s: f for s, f in frames.items() if len(f["ts"])}
    return Panel.from_frames(frames, INTERVAL_MS[interval])
