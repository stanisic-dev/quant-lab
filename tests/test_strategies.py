from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from quantlab import indicators as ind
from quantlab.checks import lookahead_check
from quantlab.strategies import REGISTRY, make

from .conftest import random_panel

DEFAULTS = {
    "sma_cross": {"fast": 10, "slow": 40, "allow_short": True, "atr_stop": 2.0},
    "donchian": {"entry": 20, "exit": 10, "allow_short": True},
    "rsi_mr": {"period": 10, "lower": 35, "exit": 55, "trend_filter": 50},
    "xs_momentum": {"lookback": 30, "skip": 3, "top": 2, "rebalance": 5, "short_bottom": True},
}


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_every_strategy_is_causal(name):
    panel = random_panel(11, t=260, n=5)
    s = make(name, **DEFAULTS[name])
    assert lookahead_check(s, panel) == []


def test_lookahead_check_catches_a_cheater():
    class Cheat:
        name = "cheat"
        params: dict = {}  # noqa: RUF012

        def decide(self, panel):
            from quantlab.strategies import Decision

            nxt = np.vstack([panel.close[1:], panel.close[-1:]])
            return Decision(np.where(nxt > panel.close, 1.0, 0.0))

    assert lookahead_check(Cheat(), random_panel(1, t=200)) != []


def test_unknown_strategy():
    with pytest.raises(KeyError):
        make("nope")


@settings(max_examples=25, deadline=None)
@given(st.integers(0, 1000), st.integers(2, 30))
def test_indicators_are_causal(seed, n):
    p = random_panel(seed, t=120, n=2)
    for f in (
        lambda c: ind.sma(c, n),
        lambda c: ind.rsi(c, n),
        lambda c: ind.rolling_max(c, n),
        lambda c: ind.realized_vol(c, n),
    ):
        full = f(p.close)
        part = f(p.close[:80])
        assert np.allclose(full[:80], part, equal_nan=True)


def test_sma_and_atr_values():
    x = np.arange(1.0, 11.0)
    assert np.allclose(ind.sma(x, 3)[2:, 0], np.arange(2.0, 10.0))
    assert np.isnan(ind.sma(x, 3)[1, 0])
    r = ind.rsi(np.arange(1.0, 40.0), 14)
    assert r[-1, 0] == 100.0
    a = ind.atr(np.full(20, 11.0), np.full(20, 9.0), np.full(20, 10.0), 5)
    assert np.allclose(a[5:], 2.0)


def test_momentum_holds_top_names_dollar_neutral():
    p = random_panel(3, t=200, n=6)
    d = make("xs_momentum", lookback=20, skip=2, top=2, rebalance=5, short_bottom=True).decide(p)
    row = d.weights[-1]
    assert np.isclose(np.nansum(row), 0.0)
    assert np.isclose(np.nansum(np.abs(row)), 1.0)
