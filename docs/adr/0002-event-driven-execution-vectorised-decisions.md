# 0002 · Event-driven execution, vectorised decisions

**Status:** accepted · 0.1.0

## Context
Vectorised backtests (`signal.shift(1) * returns`) are fast and wrong in the places that matter: they
cannot model a stop hit inside a bar, a limit that never fills, a gap through a stop, partial closes,
or funding on the position actually held. Fully event-driven frameworks get those right but call
strategy code on every event, which is slow and makes look-ahead hard to audit.

## Decision
Split the two. Strategies are **vectorised and causal**: they see a whole `Panel` and return target
weights and stops per bar, where row `t` may use bars `<= t`. Execution is **event-driven**: the Rust
engine walks market events in time order and turns targets into orders, fills, exits and bookings.
A target written at the close of bar `t` can only fill on an event after it.

## Consequences
- Intrabar stops, take-profits, gaps, limits that do not fill and funding are simulated per event.
- Look-ahead is testable mechanically: re-run the strategy on a truncated panel and compare
  (`checks.lookahead_check`); the engine's timestamp rule is covered by a proptest.
- Strategies whose decisions depend on their own fills (e.g. "add after a filled limit") need a
  callback mode. It is on the roadmap, not in 1.0.
