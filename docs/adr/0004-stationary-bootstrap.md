# 0004 · Stationary bootstrap for intervals

**Status:** accepted · 0.4.0

## Context
Daily strategy returns are autocorrelated and volatility clusters. A t-test or an iid bootstrap
treats each day as an independent draw and produces intervals that are too narrow, so noise looks
significant.

## Decision
Intervals on return series use the **stationary bootstrap** (Politis & Romano, 1994): resample blocks
whose length is geometric with mean `b`, wrapping circularly. `b` is chosen automatically by the
Politis–White (2004) rule with the 2009 correction, so the user does not pick it to taste. Per-trade
outcomes in the segment map are treated as independent and use `b = 1`.

p-values are one-sided, null-centred bootstrap p-values. Across variants and segments they are
corrected with Benjamini–Hochberg (false-discovery rate), and the selected variant's Sharpe is
deflated for the number of trials (Bailey & López de Prado, 2014).

## Consequences
- Wider, more honest intervals on trending or clustered returns.
- Seeded and reproducible; 2 000 resamples by default.
- Very short series (< 3 observations) return no interval rather than a misleading one.
