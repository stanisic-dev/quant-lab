# 0005 · Point-in-time data rules

**Status:** accepted · 0.3.0

## Context
A backtest is only as honest as the timestamp on each number. The common failures are using a bar's
close at its open time, aligning a series by when it *describes* rather than when it was *published*,
and silently mixing timestamp units.

## Decision
- History comes from data.binance.vision dumps: immutable, checksummed, no rate limits. REST is not
  used for history.
- Kline `ts` is the bar **open** time; a bar is known at `ts + interval − 1 ms` (`available_at`). A
  decision based on bar `t` carries that timestamp; the engine fills only on later events.
- Spot dumps switched to microseconds in 2025; values above 10¹⁴ are divided by 1 000.
- Futures `metrics` (open interest, long/short ratios) have `create_time` = **start** of a 5-minute
  window; the value is known at its end. `available_at = create_time + 5 min` (the "T+5" rule).
- Funding is an event at its settlement time; it cannot be known earlier.
- Indicators are causal by construction and tested: computing them on a prefix gives the same prefix.

## Consequences
- Look-ahead through timestamps is eliminated by data shape, not by discipline.
- The demo universe is a fixed list of pairs that survived the whole window — survivorship bias,
  stated in `examples/data/README.md`. Real studies should build universes point-in-time.
