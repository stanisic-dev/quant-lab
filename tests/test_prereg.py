from __future__ import annotations

import pytest
from quantlab.prereg import Preregistration, PreregistrationError, holdout_openings, open_holdout, verify


def make() -> Preregistration:
    return Preregistration(
        title="t",
        hypothesis="h",
        strategy="sma_cross",
        grid={"fast": [10, 20], "slow": [50]},
        holdout_start="2020-12-01",
    )


def test_lock_verify_and_open(tmp_path, panel):
    p = tmp_path / "prereg.json"
    ins = panel.between(None, 1_606_780_800_000)
    digest = make().lock(p, ins)
    assert len(digest) == 64
    reg = verify(p)
    assert reg.n_trials == 2 and reg.data_fingerprint
    hold = open_holdout(panel, p, in_sample=ins)
    assert len(hold) > 0 and hold.ts[0] >= 1_606_780_800_000
    open_holdout(panel, p)
    assert holdout_openings(p) == 2


def test_edit_after_lock_is_detected(tmp_path, panel):
    p = tmp_path / "prereg.json"
    make().lock(p)
    p.write_text(p.read_text().replace('"fast":[10,20]', '"fast":[10,20,30]'))
    with pytest.raises(PreregistrationError, match="edited"):
        open_holdout(panel, p)


def test_no_lock_no_holdout_and_lock_only_once(tmp_path, panel):
    with pytest.raises(PreregistrationError):
        open_holdout(panel, tmp_path / "missing.json")
    p = tmp_path / "x.json"
    make().lock(p)
    with pytest.raises(PreregistrationError, match="already exists"):
        make().lock(p)


def test_data_swap_is_detected(tmp_path, panel):
    p = tmp_path / "prereg.json"
    make().lock(p, panel.slice(0, 100))
    with pytest.raises(PreregistrationError, match="fingerprint"):
        open_holdout(panel, p, in_sample=panel.slice(0, 101))
