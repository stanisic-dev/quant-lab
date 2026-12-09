"""Pure-Python reference engine.

A line-by-line mirror of ``crates/quantlab-core/src/engine.rs`` and ``portfolio.rs``. It exists for
two reasons: the golden tests require both implementations to produce bit-identical fills on the
same inputs, and the benchmark needs an honest baseline for "how much does the Rust core buy us".

Every arithmetic expression keeps the same operand order as the Rust code, so IEEE-754 doubles round
the same way in both. Do not "simplify" an expression here without changing it in Rust too.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MARKET, LIMIT, STOP, TAKE_PROFIT = 0, 1, 2, 3
BAR, TICK, FUNDING = 0, 1, 2


@dataclass
class _Pending:
    ts: int
    qty: float
    limit: float | None
    stop: float | None
    tp: float | None


@dataclass
class _Open:
    side: int
    entry_ts: int
    entry_price: float
    qty: float
    stop_init: float
    fees: float
    funding: float
    mfe: float
    mae: float


class _Pos:
    __slots__ = ("last", "open", "pending", "qty", "stop", "tp")

    def __init__(self) -> None:
        self.qty = 0.0
        self.last = math.nan
        self.stop: float | None = None
        self.tp: float | None = None
        self.open: _Open | None = None
        self.pending: _Pending | None = None


def _sign(x: float) -> float:
    return 1.0 if x > 0.0 else (-1.0 if x < 0.0 else 0.0)


class ReferenceEngine:
    def __init__(
        self,
        n_symbols: int,
        initial_cash: float = 100_000.0,
        taker_bps: float = 5.0,
        maker_bps: float = 2.0,
        slippage_bps: float = 2.0,
        impact_bps: float = 0.0,
        min_notional: float = 1e-9,
    ) -> None:
        self.cash = initial_cash
        self.pos = [_Pos() for _ in range(n_symbols)]
        self.taker, self.maker, self.slip, self.impact = taker_bps, maker_bps, slippage_bps, impact_bps
        self.min_notional = min_notional
        self.fills: list[tuple[int, int, float, float, float, int]] = []
        self.trades: list[tuple] = []
        self.equity: list[tuple[int, float, float]] = []
        self.fees_paid = 0.0
        self.funding_paid = 0.0
        self.events = 0
        self.cur_ts: int | None = None

    # ---- accounting -------------------------------------------------------------------------
    def _equity(self) -> float:
        eq = self.cash
        for p in self.pos:
            if p.qty != 0.0:
                eq += p.qty * p.last
        return eq

    def _gross(self) -> float:
        g = 0.0
        for p in self.pos:
            if p.qty != 0.0:
                g += abs(p.qty * p.last)
        return g

    def _touch(self, sym: int, high: float, low: float) -> None:
        t = self.pos[sym].open
        if t is None:
            return
        if t.side > 0:
            fav, adv = (high - t.entry_price) / t.entry_price, (t.entry_price - low) / t.entry_price
        else:
            fav, adv = (t.entry_price - low) / t.entry_price, (high - t.entry_price) / t.entry_price
        if fav > t.mfe:
            t.mfe = fav
        if adv > t.mae:
            t.mae = adv

    def _apply(
        self, ts: int, sym: int, qty: float, price: float, fee: float, reason: int, stop: float | None, tp: float | None
    ) -> None:
        self.cash = self.cash - qty * price - fee
        p = self.pos[sym]
        remaining = qty
        fee_left = fee
        fresh = False
        if p.qty != 0.0 and _sign(qty) != _sign(p.qty):
            full = abs(qty) >= abs(p.qty)
            close_qty = abs(p.qty) if full else abs(qty)
            close_fee = fee * (close_qty / abs(qty))
            t = p.open
            assert t is not None
            portion = close_qty / t.qty
            entry_fees = t.fees * portion
            funding = t.funding * portion
            side = float(t.side)
            gross = (price - t.entry_price) * close_qty * side
            fees = entry_fees + close_fee
            net = gross - fees - funding
            r = net / (abs(t.entry_price - t.stop_init) * close_qty) if math.isfinite(t.stop_init) else math.nan
            self.trades.append(
                (
                    sym,
                    t.side,
                    t.entry_ts,
                    ts,
                    t.entry_price,
                    price,
                    close_qty,
                    gross,
                    fees,
                    funding,
                    net,
                    r,
                    t.mfe,
                    t.mae,
                    reason,
                )
            )
            if full:
                remaining = qty + p.qty
                fee_left = fee - close_fee
                p.qty = 0.0
                p.open = None
                p.stop = None
                p.tp = None
            else:
                t.qty -= close_qty
                t.fees -= entry_fees
                t.funding -= funding
                p.qty += qty
                remaining = 0.0
        if remaining != 0.0:
            if p.qty == 0.0:
                p.open = _Open(
                    1 if remaining > 0.0 else -1,
                    ts,
                    price,
                    abs(remaining),
                    stop if stop is not None else math.nan,
                    fee_left,
                    0.0,
                    0.0,
                    0.0,
                )
                p.qty = remaining
                fresh = True
            else:
                t = p.open
                assert t is not None
                add = abs(remaining)
                new_qty = t.qty + add
                t.entry_price = (t.entry_price * t.qty + price * add) / new_qty
                t.qty = new_qty
                t.fees += fee_left
                p.qty += remaining
        if fresh:
            p.stop, p.tp = stop, tp
        elif p.qty != 0.0:
            if stop is not None:
                p.stop = stop
            if tp is not None:
                p.tp = tp

    def _fill(
        self, ts: int, sym: int, qty: float, px: float, bps: float, reason: int, stop: float | None, tp: float | None
    ) -> None:
        fee = abs(qty) * px * bps / 1e4
        self.fills.append((ts, sym, qty, px, fee, reason))
        self.fees_paid += fee
        self._apply(ts, sym, qty, px, fee, reason, stop, tp)

    def _bar_slip(self, qty: float, volume: float) -> float:
        if self.impact > 0.0 and volume > 0.0:
            return self.slip + self.impact * math.sqrt(abs(qty) / volume)
        return self.slip

    def _record(self, ts: int) -> None:
        eq = self._equity()
        g = self._gross()
        self.equity.append((ts, eq, g / eq if eq != 0.0 else 0.0))

    # ---- event handlers ---------------------------------------------------------------------
    def on_target(
        self, ts: int, sym: int, target: float, limit: float | None, stop: float | None, tp: float | None
    ) -> None:
        last = self.pos[sym].last
        if not math.isfinite(last) or last <= 0.0:
            return
        equity = self._equity()
        desired = target * equity / last
        p = self.pos[sym]
        delta = desired - p.qty
        if abs(delta) * last < self.min_notional:
            p.pending = None
            if p.qty != 0.0:
                if stop is not None:
                    p.stop = stop
                if tp is not None:
                    p.tp = tp
            return
        p.pending = _Pending(ts, delta, limit, stop, tp)

    def _take(self, sym: int, ts: int) -> _Pending | None:
        o = self.pos[sym].pending
        if o is not None and o.ts < ts:
            self.pos[sym].pending = None
            return o
        return None

    def on_event(self, kind: int, ts: int, sym: int, a: float, b: float, c: float, d: float, e: float) -> None:
        if self.cur_ts is not None and self.cur_ts != ts:
            self._record(self.cur_ts)
        self.cur_ts = ts
        self.events += 1
        if kind == BAR:
            self._on_bar(ts, sym, a, b, c, d, e)
        elif kind == TICK:
            self._on_tick(ts, sym, a)
        else:
            p = self.pos[sym]
            if p.qty != 0.0 and math.isfinite(p.last):
                pay = p.qty * p.last * a
                self.cash -= pay
                if p.open is not None:
                    p.open.funding += pay
                self.funding_paid += pay

    def _on_bar(self, ts: int, sym: int, o: float, h: float, lo: float, c: float, v: float) -> None:
        order = self._take(sym, ts)
        if order is not None:
            s = 1.0 if order.qty > 0.0 else -1.0
            if order.limit is None:
                px = o * (1.0 + s * self._bar_slip(order.qty, v) / 1e4)
                self._fill(ts, sym, order.qty, px, self.taker, MARKET, order.stop, order.tp)
            else:
                lim = order.limit
                crossed = o <= lim if s > 0.0 else o >= lim
                through = lo < lim if s > 0.0 else h > lim
                if crossed:
                    self._fill(ts, sym, order.qty, o, self.taker, LIMIT, order.stop, order.tp)
                elif through:
                    self._fill(ts, sym, order.qty, lim, self.maker, LIMIT, order.stop, order.tp)
                else:
                    self.pos[sym].pending = order
        self._touch(sym, h, lo)
        p = self.pos[sym]
        if p.qty != 0.0:
            q = -p.qty
            slip = self._bar_slip(q, v) / 1e4
            st, tp = p.stop, p.tp
            ex: tuple[float, int] | None = None
            if p.qty > 0.0:
                if st is not None and o <= st:
                    ex = (o * (1.0 - slip), STOP)
                elif tp is not None and o >= tp:
                    ex = (o, TAKE_PROFIT)
                elif st is not None and lo <= st:
                    ex = (st * (1.0 - slip), STOP)
                elif tp is not None and h > tp:
                    ex = (tp, TAKE_PROFIT)
            else:
                if st is not None and o >= st:
                    ex = (o * (1.0 + slip), STOP)
                elif tp is not None and o <= tp:
                    ex = (o, TAKE_PROFIT)
                elif st is not None and h >= st:
                    ex = (st * (1.0 + slip), STOP)
                elif tp is not None and lo < tp:
                    ex = (tp, TAKE_PROFIT)
            if ex is not None:
                p.pending = None
                self._fill(ts, sym, q, ex[0], self.taker if ex[1] == STOP else self.maker, ex[1], None, None)
        self.pos[sym].last = c

    def _on_tick(self, ts: int, sym: int, price: float) -> None:
        order = self._take(sym, ts)
        if order is not None:
            s = 1.0 if order.qty > 0.0 else -1.0
            if order.limit is None:
                px = price * (1.0 + s * self.slip / 1e4)
                self._fill(ts, sym, order.qty, px, self.taker, MARKET, order.stop, order.tp)
            else:
                lim = order.limit
                if (price < lim) if s > 0.0 else (price > lim):
                    self._fill(ts, sym, order.qty, lim, self.maker, LIMIT, order.stop, order.tp)
                else:
                    self.pos[sym].pending = order
        self._touch(sym, price, price)
        p = self.pos[sym]
        if p.qty != 0.0:
            q = -p.qty
            slip = self.slip / 1e4
            st, tp = p.stop, p.tp
            ex: tuple[float, int] | None = None
            if p.qty > 0.0:
                if st is not None and price <= st:
                    ex = (price * (1.0 - slip), STOP)
                elif tp is not None and price > tp:
                    ex = (tp, TAKE_PROFIT)
            else:
                if st is not None and price >= st:
                    ex = (price * (1.0 + slip), STOP)
                elif tp is not None and price < tp:
                    ex = (tp, TAKE_PROFIT)
            if ex is not None:
                p.pending = None
                self._fill(ts, sym, q, ex[0], self.taker if ex[1] == STOP else self.maker, ex[1], None, None)
        self.pos[sym].last = price

    def finish(self) -> None:
        if self.cur_ts is not None:
            self._record(self.cur_ts)


def run_reference(ev: dict, tg: dict, **cfg: float) -> ReferenceEngine:
    """Run the reference engine on the same columnar inputs as ``quantlab._core.run_backtest``.

    Inputs must already be sorted by timestamp (``quantlab.engine`` does this for both backends).
    """
    n_ev, n_tg = len(ev["ts"]), len(tg["ts"])
    syms = [int(s) for s in ev["sym"]] + [int(s) for s in tg["sym"]]
    eng = ReferenceEngine(max(syms) + 1 if syms else 0, **cfg)
    k, ts, sym = ev["kind"].tolist(), ev["ts"].tolist(), ev["sym"].tolist()
    a, b, c, d, e = (ev[x].tolist() for x in "abcde")
    tts, tsym, ttg = tg["ts"].tolist(), tg["sym"].tolist(), tg["target"].tolist()
    tkind, tlim, tst, ttp = tg["kind"].tolist(), tg["limit"].tolist(), tg["stop"].tolist(), tg["tp"].tolist()
    i = j = 0
    while i < n_ev or j < n_tg:
        if j >= n_tg or (i < n_ev and ts[i] <= tts[j]):
            eng.on_event(k[i], ts[i], sym[i], a[i], b[i], c[i], d[i], e[i])
            i += 1
        else:
            eng.on_target(
                tts[j],
                tsym[j],
                ttg[j],
                tlim[j] if tkind[j] == 1 else None,
                None if math.isnan(tst[j]) else tst[j],
                None if math.isnan(ttp[j]) else ttp[j],
            )
            j += 1
    eng.finish()
    return eng
