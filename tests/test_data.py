from __future__ import annotations

import hashlib
import io
import zipfile
from datetime import date

import numpy as np
import pytest
from quantlab.data import binance


def _zip(name: str, text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    return buf.getvalue()


@pytest.fixture
def fake_remote(monkeypatch, tmp_path):
    monkeypatch.setenv("QUANTLAB_CACHE", str(tmp_path / "cache"))
    files: dict[str, bytes] = {}

    def get(url: str, tries: int = 3):
        return files.get(url)

    monkeypatch.setattr(binance, "_get", get)
    return files


def kline_row(ts: int, o: float, us: bool = False) -> str:
    t = ts * 1000 if us else ts
    return f"{t},{o},{o + 2},{o - 1},{o + 1},10,{t + 86_399_999},0,0,0,0,0"


def test_klines_monthly_microseconds_and_checksum(fake_remote):
    d0 = binance._date_ms(date(2025, 1, 1))
    text = "\n".join(kline_row(d0 + i * 86_400_000, 100 + i, us=True) for i in range(31))
    blob = _zip("x.csv", text)
    url = f"{binance.BASE}/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2025-01.zip"
    fake_remote[url] = blob
    fake_remote[url + ".CHECKSUM"] = f"{hashlib.sha256(blob).hexdigest()}  BTCUSDT-1d-2025-01.zip".encode()
    k = binance.klines("BTCUSDT", "1d", date(2025, 1, 1), date(2025, 1, 10))
    assert len(k["ts"]) == 10
    assert k["ts"][0] == d0, "microsecond timestamps are normalised to ms"
    assert np.all(k["available_at"] == k["ts"] + 86_400_000 - 1)
    # second call hits the cache, even offline
    fake_remote.clear()
    assert len(binance.klines("BTCUSDT", "1d", date(2025, 1, 1), date(2025, 1, 10), offline=True)["ts"]) == 10


def test_checksum_mismatch_is_refused(fake_remote):
    url = f"{binance.BASE}/spot/monthly/klines/ETHUSDT/1d/ETHUSDT-1d-2024-02.zip"
    fake_remote[url] = _zip("x.csv", kline_row(binance._date_ms(date(2024, 2, 1)), 1.0))
    fake_remote[url + ".CHECKSUM"] = b"0" * 64 + b"  x"
    with pytest.raises(binance.ChecksumError):
        binance.klines("ETHUSDT", "1d", date(2024, 2, 1), date(2024, 2, 5))


def test_futures_header_and_funding(fake_remote):
    d0 = binance._date_ms(date(2024, 3, 1))
    text = "calc_time,funding_interval_hours,last_funding_rate\n" + "\n".join(
        f"{d0 + i * 28_800_000},8,{0.0001 * (i + 1)}" for i in range(6)
    )
    fake_remote[f"{binance.BASE}/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2024-03.zip"] = _zip(
        "f.csv", text
    )
    f = binance.funding_rates("BTCUSDT", date(2024, 3, 1), date(2024, 3, 1))
    assert f.shape == (3, 2)
    assert f[0, 1] == pytest.approx(0.0001)


def test_metrics_apply_the_t_plus_5_rule(fake_remote):
    text = (
        "create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,"
        "sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio\n"
        "2024-03-01 00:00:00,BTCUSDT,1,2,3,4,5,6\n2024-03-01 00:05:00,BTCUSDT,1,2,3,4,5,6\n"
    )
    fake_remote[f"{binance.BASE}/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2024-03-01.zip"] = _zip("m.csv", text)
    m = binance.metrics("BTCUSDT", date(2024, 3, 1))
    assert np.all(m["available_at"] - m["create_time"] == 5 * 60_000)
    assert m["create_time"][0] == binance._date_ms(date(2024, 3, 1))


def test_agg_trades_and_csv_roundtrip(fake_remote, tmp_path):
    d0 = binance._date_ms(date(2024, 5, 1))
    text = "\n".join(
        f"{i},{100 + i},{0.5},{i},{i},{d0 + i * 1000},{'True' if i % 2 else 'False'},True" for i in range(5)
    )
    fake_remote[f"{binance.BASE}/spot/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2024-05.zip"] = _zip("a.csv", text)
    a = binance.agg_trades("BTCUSDT", date(2024, 5, 1), date(2024, 5, 1))
    assert a["buyer_maker"].tolist() == [0, 1, 0, 1, 0]
    path = tmp_path / "t.csv.gz"
    binance.save_csv(path, {"ts": a["ts"], "price": a["price"]})
    back = binance.load_csv(path)
    assert np.array_equal(back["ts"], a["ts"]) and np.allclose(back["price"], a["price"])
