from __future__ import annotations

import json
import re

import numpy as np
from quantlab import report, study
from quantlab.report.build import _clean, _thin

from .conftest import random_panel


def test_single_study_renders_self_contained_html():
    p = random_panel(31, t=400, n=3)
    st = study.single(p, "donchian", {"entry": 20, "exit": 10}, min_seg=5)
    st["title"] = "x </script><b>"
    html = report.render(st)
    assert "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html
    data = re.search(r'<script id="study" type="application/json">(.*?)</script>', html, re.S).group(1)
    back = json.loads(data)
    assert back["title"] == "x </script><b>"
    assert "NaN" not in data and "Infinity" not in data
    assert {w["level"] for w in back["warnings"]} <= {"ok", "warn", "bad"}


def test_selection_study_flags_overfitting_on_noise():
    p = random_panel(32, t=600, n=2)
    grid = {"fast": [3, 5, 8, 13], "slow": [20, 30, 50, 80], "allow_short": [True, False]}
    holdout = str(np.datetime64(int(p.ts[400]), "ms"))[:10]
    st = study.selection(p, "sma_cross", grid, holdout, min_trades=5, workers=1, min_seg=5)
    assert st["n_trials"] == 32
    titles = {w["title"] for w in st["warnings"]}
    assert "Not pre-registered" in titles
    assert st["dsr"]["dsr"] <= st["dsr"]["psr"]


def test_clean_and_thin():
    assert _clean({"a": float("nan"), "b": np.int64(3), "c": np.array([1.0, np.inf])}) == {
        "a": None,
        "b": 3,
        "c": [1.0, None],
    }
    n = 10_000
    st = {"equity": {"ts": list(range(n)), "value": list(np.linspace(1, 2, n)), "benchmark_label": "x"}}
    st["equity"]["value"][5000] = 0.5
    t = _thin(st, 1000)
    assert len(t["equity"]["ts"]) <= 1002 and 5000 in t["equity"]["ts"] and t["equity"]["ts"][-1] == n - 1
