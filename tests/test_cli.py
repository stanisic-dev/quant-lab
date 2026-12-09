from __future__ import annotations

import json

from quantlab.cli import _pairs, main


def test_pairs_parsing():
    assert _pairs(["fast=10", "short=true", "x=1.5", "n=abc"], False) == {
        "fast": 10,
        "short": True,
        "x": 1.5,
        "n": "abc",
    }
    assert _pairs(["fast=5,10"], True) == {"fast": [5, 10]}


def test_run_sweep_walkforward_and_report(tmp_path, capsys):
    out = tmp_path / "r.html"
    js = tmp_path / "s.json"
    main(
        [
            "run",
            "--strategy",
            "sma_cross",
            "--param",
            "fast=10",
            "--param",
            "slow=50",
            "--symbols",
            "BTCUSDT,ETHUSDT",
            "--start",
            "2023-01-01",
            "-o",
            str(out),
            "--json",
            str(js),
        ]
    )
    assert out.read_text().startswith("<!doctype html>")
    assert json.loads(js.read_text())["strategy"]["name"] == "sma_cross"
    main(
        [
            "sweep",
            "--strategy",
            "sma_cross",
            "--grid",
            "fast=10,20",
            "--grid",
            "slow=50,100",
            "--symbols",
            "BTCUSDT,ETHUSDT",
            "--holdout-start",
            "2025-01-01",
            "--min-trades",
            "1",
            "--workers",
            "1",
            "-o",
            str(tmp_path / "s.html"),
        ]
    )
    cfg = tmp_path / "wf.toml"
    cfg.write_text(
        'strategy = "xs_momentum"\ntrain = 365\ntest = 180\nmin_trades = 1\nworkers = 1\n'
        "[grid]\nlookback = [30, 60]\ntop = [3]\n"
    )
    main(["walkforward", "--config", str(cfg), "-o", str(tmp_path / "w.html")])
    main(["report", str(js), "-o", str(tmp_path / "again.html")])
    text = capsys.readouterr().out
    assert "verdict" in text and (tmp_path / "again.html").exists()
