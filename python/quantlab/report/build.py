from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

import numpy as np


def _clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating | float):
        f = float(x)
        return f if math.isfinite(f) else None
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def _thin(study: dict[str, Any], limit: int = 2500) -> dict[str, Any]:
    """Keep long equity curves light: every k-th point plus the last, and the drawdown trough."""
    eq = study.get("equity")
    if not eq or len(eq["ts"]) <= limit:
        return study
    n = len(eq["ts"])
    k = -(-n // limit)
    keep = set(range(0, n, k)) | {n - 1}
    v = np.asarray(eq["value"], float)
    keep.add(int(np.argmin(v / np.maximum.accumulate(v))))
    idx = sorted(keep)
    thin = {key: ([val[i] for i in idx] if isinstance(val, list) and len(val) == n else val) for key, val in eq.items()}
    return {**study, "equity": thin}


def render(study: dict[str, Any], home: str = "index.html") -> str:
    """Render a study dict (see ``quantlab.study``) into one HTML document."""
    from .. import __version__

    study = _thin(study)
    tpl = resources.files("quantlab.report").joinpath("template.html").read_text(encoding="utf-8")
    data = json.dumps(_clean(study), separators=(",", ":"), allow_nan=False)
    data = data.replace("</", "<\\/")
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")  # noqa: E731
    return (tpl.replace("__TITLE__", esc(study.get("title", "Backtest")))
               .replace("__DESC__", esc(study.get("subtitle", "")))
               .replace("__HOME__", esc(home))
               .replace("__VERSION__", esc(__version__))
               .replace("__GENERATED__", esc(study.get("generated_at")
                                             or datetime.now(UTC).strftime("%Y-%m-%d")))
               .replace("__DATA__", data))


def write(study: dict[str, Any], path: Path | str, home: str = "index.html") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(study, home), encoding="utf-8")
    return path
