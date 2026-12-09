# 0003 · Cost model

**Status:** accepted · 0.2.0

## Context
Most backtests that look good die on costs. Fees are known; slippage and impact are not, and
assuming zero is the most common lie in published results.

## Decision
Every fill pays explicit costs, in basis points of traded notional:

- **taker fee** for market orders, stops and limits that cross at the open;
- **maker fee** for limits filled at their price and for take-profits;
- **fixed slippage**, always adverse, on market and stop fills;
- optional **square-root impact** on bars: `impact_bps × sqrt(qty / bar volume)`;
- **perpetual funding** as separate events, charged on the position actually held at settlement.

Limits fill only when price trades *through* them, never on a touch: a resting order at the touch is
at the back of a queue we cannot see.

The demos use 5 bps taker, 2 bps maker and 3 bps slippage, roughly a retail account on a large
exchange. The report shows the cost model and the total paid next to the results, and the warnings
panel flags a gross profit that costs turn into a loss.

## Consequences
- Conservative by construction; real fills on liquid pairs are often better than this.
- Queue position, partial fills and latency are not modelled. Strategies that live on them (market
  making, sub-second scalping) need a different simulator.
