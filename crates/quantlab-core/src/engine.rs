//! The event loop: merges market events with strategy targets and simulates execution.

use crate::portfolio::{PendingOrder, Portfolio};
use crate::types::*;

/// A configured engine. Use [`run`] for the one-shot form.
pub struct Engine {
    cfg: Config,
    pf: Portfolio,
    out: RunResult,
    cur_ts: Option<i64>,
}

fn side_of(q: f64) -> f64 {
    if q > 0.0 {
        1.0
    } else {
        -1.0
    }
}

impl Engine {
    pub fn new(cfg: Config, n_symbols: usize) -> Self {
        Engine {
            cfg,
            pf: Portfolio::new(cfg.initial_cash, n_symbols),
            out: RunResult::default(),
            cur_ts: None,
        }
    }

    pub fn portfolio(&self) -> &Portfolio {
        &self.pf
    }

    fn fee(&self, qty: f64, px: f64, bps: f64) -> f64 {
        qty.abs() * px * bps / 1e4
    }

    fn bar_slip(&self, qty: f64, volume: f64) -> f64 {
        let c = self.cfg.costs;
        if c.impact_bps > 0.0 && volume > 0.0 {
            c.slippage_bps + c.impact_bps * (qty.abs() / volume).sqrt()
        } else {
            c.slippage_bps
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn fill(
        &mut self,
        ts: i64,
        sym: usize,
        qty: f64,
        px: f64,
        fee_bps: f64,
        reason: FillReason,
        protection: (Option<f64>, Option<f64>),
    ) {
        let fee = self.fee(qty, px, fee_bps);
        self.out.fills.push(Fill {
            ts,
            sym: sym as u32,
            qty,
            price: px,
            fee,
            reason,
        });
        self.out.fees_paid += fee;
        self.pf.apply_fill(
            ts,
            sym,
            qty,
            px,
            fee,
            reason,
            protection,
            &mut self.out.trades,
        );
    }

    fn record(&mut self, ts: i64) {
        let eq = self.pf.equity();
        let gross = self.pf.gross();
        self.out.equity.push(EquityPoint {
            ts,
            equity: eq,
            gross_exposure: if eq != 0.0 { gross / eq } else { 0.0 },
        });
    }

    /// Process a strategy target. Called after every market event with `ts <= target.ts`.
    pub fn on_target(&mut self, t: &Target) {
        let sym = t.sym as usize;
        let last = self.pf.positions[sym].last;
        if !last.is_finite() || last <= 0.0 {
            return;
        }
        let equity = self.pf.equity();
        let desired = t.target * equity / last;
        let p = &mut self.pf.positions[sym];
        let delta = desired - p.qty;
        if delta.abs() * last < self.cfg.min_notional {
            p.pending = None;
            if p.qty != 0.0 {
                if t.stop.is_some() {
                    p.stop = t.stop;
                }
                if t.take_profit.is_some() {
                    p.take_profit = t.take_profit;
                }
            }
            return;
        }
        p.pending = Some(PendingOrder {
            ts: t.ts,
            qty: delta,
            kind: t.kind,
            stop: t.stop,
            take_profit: t.take_profit,
        });
    }

    /// Process one market event.
    pub fn on_event(&mut self, ev: &Event) {
        let ts = ev.ts();
        if let Some(c) = self.cur_ts {
            if c != ts {
                self.record(c);
            }
        }
        self.cur_ts = Some(ts);
        self.out.events_processed += 1;
        let sym = ev.sym() as usize;
        match *ev {
            Event::Bar(b) => self.on_bar(sym, &b),
            Event::Tick(t) => self.on_tick(sym, &t),
            Event::Funding(f) => {
                let pay = self.pf.fund(sym, f.rate);
                self.out.funding_paid += pay;
            }
        }
    }

    fn take_pending(&mut self, sym: usize, ts: i64) -> Option<PendingOrder> {
        match self.pf.positions[sym].pending {
            Some(o) if o.ts < ts => {
                self.pf.positions[sym].pending = None;
                Some(o)
            }
            _ => None,
        }
    }

    fn on_bar(&mut self, sym: usize, b: &Bar) {
        let c = self.cfg.costs;
        if let Some(o) = self.take_pending(sym, b.ts) {
            let s = side_of(o.qty);
            let prot = (o.stop, o.take_profit);
            match o.kind {
                OrderKind::Market => {
                    let px = b.open * (1.0 + s * self.bar_slip(o.qty, b.volume) / 1e4);
                    self.fill(b.ts, sym, o.qty, px, c.taker_bps, FillReason::Market, prot);
                }
                OrderKind::Limit(l) => {
                    let crossed_open = if s > 0.0 { b.open <= l } else { b.open >= l };
                    let through = if s > 0.0 { b.low < l } else { b.high > l };
                    if crossed_open {
                        self.fill(
                            b.ts,
                            sym,
                            o.qty,
                            b.open,
                            c.taker_bps,
                            FillReason::Limit,
                            prot,
                        );
                    } else if through {
                        self.fill(b.ts, sym, o.qty, l, c.maker_bps, FillReason::Limit, prot);
                    } else {
                        self.pf.positions[sym].pending = Some(o);
                    }
                }
            }
        }
        self.pf.touch(sym, b.high, b.low);
        self.protect_bar(sym, b);
        self.pf.positions[sym].last = b.close;
    }

    fn protect_bar(&mut self, sym: usize, b: &Bar) {
        let p = self.pf.positions[sym];
        if p.qty == 0.0 {
            return;
        }
        let c = self.cfg.costs;
        let q = -p.qty;
        let slip = self.bar_slip(q, b.volume) / 1e4;
        let exit = if p.qty > 0.0 {
            match (p.stop, p.take_profit) {
                (Some(s), _) if b.open <= s => Some((b.open * (1.0 - slip), FillReason::Stop)),
                (_, Some(t)) if b.open >= t => Some((b.open, FillReason::TakeProfit)),
                (Some(s), _) if b.low <= s => Some((s * (1.0 - slip), FillReason::Stop)),
                (_, Some(t)) if b.high > t => Some((t, FillReason::TakeProfit)),
                _ => None,
            }
        } else {
            match (p.stop, p.take_profit) {
                (Some(s), _) if b.open >= s => Some((b.open * (1.0 + slip), FillReason::Stop)),
                (_, Some(t)) if b.open <= t => Some((b.open, FillReason::TakeProfit)),
                (Some(s), _) if b.high >= s => Some((s * (1.0 + slip), FillReason::Stop)),
                (_, Some(t)) if b.low < t => Some((t, FillReason::TakeProfit)),
                _ => None,
            }
        };
        if let Some((px, reason)) = exit {
            let bps = if reason == FillReason::Stop {
                c.taker_bps
            } else {
                c.maker_bps
            };
            self.pf.positions[sym].pending = None;
            self.fill(b.ts, sym, q, px, bps, reason, (None, None));
        }
    }

    fn on_tick(&mut self, sym: usize, t: &Tick) {
        let c = self.cfg.costs;
        if let Some(o) = self.take_pending(sym, t.ts) {
            let s = side_of(o.qty);
            let prot = (o.stop, o.take_profit);
            match o.kind {
                OrderKind::Market => {
                    let px = t.price * (1.0 + s * c.slippage_bps / 1e4);
                    self.fill(t.ts, sym, o.qty, px, c.taker_bps, FillReason::Market, prot);
                }
                OrderKind::Limit(l) => {
                    let through = if s > 0.0 { t.price < l } else { t.price > l };
                    if through {
                        self.fill(t.ts, sym, o.qty, l, c.maker_bps, FillReason::Limit, prot);
                    } else {
                        self.pf.positions[sym].pending = Some(o);
                    }
                }
            }
        }
        self.pf.touch(sym, t.price, t.price);
        let p = self.pf.positions[sym];
        if p.qty != 0.0 {
            let q = -p.qty;
            let slip = c.slippage_bps / 1e4;
            let exit = if p.qty > 0.0 {
                match (p.stop, p.take_profit) {
                    (Some(s), _) if t.price <= s => {
                        Some((t.price * (1.0 - slip), FillReason::Stop))
                    }
                    (_, Some(tp)) if t.price > tp => Some((tp, FillReason::TakeProfit)),
                    _ => None,
                }
            } else {
                match (p.stop, p.take_profit) {
                    (Some(s), _) if t.price >= s => {
                        Some((t.price * (1.0 + slip), FillReason::Stop))
                    }
                    (_, Some(tp)) if t.price < tp => Some((tp, FillReason::TakeProfit)),
                    _ => None,
                }
            };
            if let Some((px, reason)) = exit {
                let bps = if reason == FillReason::Stop {
                    c.taker_bps
                } else {
                    c.maker_bps
                };
                self.pf.positions[sym].pending = None;
                self.fill(t.ts, sym, q, px, bps, reason, (None, None));
            }
        }
        self.pf.positions[sym].last = t.price;
    }

    /// Flush the last equity point and return the result.
    pub fn finish(mut self) -> RunResult {
        if let Some(c) = self.cur_ts {
            self.record(c);
        }
        self.out
    }
}

/// Run a full backtest. Events and targets are stably sorted by timestamp; on equal
/// timestamps market events are processed before targets, so a target always sees the
/// data of its own timestamp and can only trade on later events.
pub fn run(cfg: Config, events: &[Event], targets: &[Target]) -> RunResult {
    let mut ev: Vec<Event> = events.to_vec();
    ev.sort_by_key(|e| e.ts());
    let mut tg: Vec<Target> = targets.to_vec();
    tg.sort_by_key(|t| t.ts);
    let n = ev
        .iter()
        .map(|e| e.sym())
        .chain(tg.iter().map(|t| t.sym))
        .max()
        .map(|m| m as usize + 1)
        .unwrap_or(0);
    let mut eng = Engine::new(cfg, n);
    let (mut i, mut j) = (0usize, 0usize);
    while i < ev.len() || j < tg.len() {
        if j >= tg.len() || (i < ev.len() && ev[i].ts() <= tg[j].ts) {
            eng.on_event(&ev[i]);
            i += 1;
        } else {
            eng.on_target(&tg[j]);
            j += 1;
        }
    }
    eng.finish()
}
