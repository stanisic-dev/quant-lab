"""Self-contained HTML reports: one file, inline data, no network access."""

from .build import render, write

__all__ = ["render", "write"]
