"""Pre-registration: write the plan down, hash it, and only then look at the holdout.

A backtest that is tuned after looking at the test data is a story, not evidence. The lock file
fixes everything that could be bent after the fact — hypothesis, parameter grid, selection rule,
splits, costs, the in-sample data fingerprint and the holdout boundary — and stores its SHA-256.
:func:`open_holdout` refuses to hand out holdout data unless a valid lock exists, and appends every
opening to a log, so "we peeked twice" is visible in the report. See ADR 0006.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from .panel import Panel


class PreregistrationError(RuntimeError):
    pass


def fingerprint(panel: Panel) -> str:
    """SHA-256 over the panel's symbols, timestamps and OHLCV bytes."""
    h = hashlib.sha256()
    h.update(",".join(panel.symbols).encode())
    h.update(np.ascontiguousarray(panel.ts, np.int64).tobytes())
    for m in (panel.open, panel.high, panel.low, panel.close, panel.volume):
        h.update(np.ascontiguousarray(np.nan_to_num(m, nan=-1.0), float).tobytes())
    return h.hexdigest()


def _canonical(d: dict[str, Any]) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@dataclass
class Preregistration:
    title: str
    hypothesis: str
    strategy: str
    grid: dict[str, list[Any]]
    selection_metric: str = "sharpe"
    min_trades: int = 20
    holdout_start: str = ""
    """ISO date; rows with open time ``>=`` this are the holdout."""
    costs: dict[str, float] = field(default_factory=dict)
    splits: dict[str, Any] = field(default_factory=dict)
    alpha: float = 0.05
    success_criteria: str = ""
    data_fingerprint: str = ""
    locked_at: str = ""

    @property
    def n_trials(self) -> int:
        n = 1
        for v in self.grid.values():
            n *= max(1, len(v))
        return n

    def lock(self, path: Path | str, in_sample: Panel | None = None) -> str:
        """Write the plan and its hash. Returns the hex digest."""
        path = Path(path)
        if path.exists():
            raise PreregistrationError(f"{path} already exists; a lock is written once")
        if in_sample is not None:
            self.data_fingerprint = fingerprint(in_sample)
        self.locked_at = datetime.now(UTC).isoformat(timespec="seconds")
        body = _canonical(asdict(self))
        digest = hashlib.sha256(body).hexdigest()
        path.write_bytes(body + b"\n")
        Path(str(path) + ".sha256").write_text(f"{digest}  {path.name}\n")
        return digest


def verify(path: Path | str) -> Preregistration:
    """Load a lock and check it against its ``.sha256``. Raises on any mismatch."""
    path = Path(path)
    side = Path(str(path) + ".sha256")
    if not path.exists() or not side.exists():
        raise PreregistrationError(f"no pre-registration lock at {path}")
    body = path.read_bytes().rstrip(b"\n")
    want = side.read_text().split()[0]
    got = hashlib.sha256(body).hexdigest()
    if got != want:
        raise PreregistrationError(f"pre-registration was edited after locking ({got[:12]} != {want[:12]})")
    data = json.loads(body)
    return Preregistration(**data)


def _log(path: Path) -> Path:
    return Path(str(path) + ".holdout.log")


def open_holdout(panel: Panel, lock_path: Path | str, *, in_sample: Panel | None = None,
                 log_path: Path | str | None = None) -> Panel:
    """Return the holdout part of ``panel`` if — and only if — the lock verifies.

    When ``in_sample`` is given, its fingerprint must match the one recorded at lock time, so the
    plan cannot be re-pointed at different data. Every successful call is appended to a log.
    """
    reg = verify(lock_path)
    if not reg.holdout_start:
        raise PreregistrationError("the pre-registration does not define holdout_start")
    if in_sample is not None and reg.data_fingerprint and fingerprint(in_sample) != reg.data_fingerprint:
        raise PreregistrationError("in-sample data differs from the data fingerprinted at lock time")
    start = int(np.datetime64(reg.holdout_start, "ms").astype(np.int64))
    log = Path(log_path) if log_path is not None else _log(Path(lock_path))
    with log.open("a") as f:
        f.write(datetime.now(UTC).isoformat(timespec="seconds") + "\n")
    return panel.between(start, None)


def holdout_openings(lock_path: Path | str, log_path: Path | str | None = None) -> int:
    log = Path(log_path) if log_path is not None else _log(Path(lock_path))
    return len(log.read_text().splitlines()) if log.exists() else 0
