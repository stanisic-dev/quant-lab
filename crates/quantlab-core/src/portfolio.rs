//! Portfolio accounting: cash, positions, open round trips and their excursions.

use crate::types::{ClosedTrade, FillReason, OrderKind};

/// An order waiting for the next event of its symbol.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PendingOrder {
    pub ts: i64,
    pub qty: f64,
    pub kind: OrderKind,
    pub stop: Option<f64>,
    pub take_profit: Option<f64>,
}

/// The open part of a round trip.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct OpenTrade {
    pub side: i8,
    pub entry_ts: i64,
    pub entry_price: f64,
    pub qty: f64,
    pub stop_init: f64,
    pub fees: f64,
    pub funding: f64,
    pub mfe: f64,
    pub mae: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Position {
    pub qty: f64,
    pub last: f64,
    pub stop: Option<f64>,
    pub take_profit: Option<f64>,
    pub open: Option<OpenTrade>,
    pub pending: Option<PendingOrder>,
}

impl Default for Position {
    fn default() -> Self {
        Position {
            qty: 0.0,
            last: f64::NAN,
            stop: None,
            take_profit: None,
            open: None,
            pending: None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Portfolio {
    pub cash: f64,
    pub positions: Vec<Position>,
}

fn sign(x: f64) -> f64 {
    if x > 0.0 {
        1.0
    } else if x < 0.0 {
        -1.0
    } else {
        0.0
    }
}

impl Portfolio {
    pub fn new(cash: f64, n_symbols: usize) -> Self {
        Portfolio {
            cash,
            positions: vec![Position::default(); n_symbols],
        }
    }

    /// Cash plus the marked value of every open position, summed in symbol order.
    pub fn equity(&self) -> f64 {
        let mut eq = self.cash;
        for p in &self.positions {
            if p.qty != 0.0 {
                eq += p.qty * p.last;
            }
        }
        eq
    }

    /// Sum of |position value|, in symbol order.
    pub fn gross(&self) -> f64 {
        let mut g = 0.0;
        for p in &self.positions {
            if p.qty != 0.0 {
                g += (p.qty * p.last).abs();
            }
        }
        g
    }

    /// Update the excursions of an open trade with a price range seen while it was open.
    pub fn touch(&mut self, sym: usize, high: f64, low: f64) {
        if let Some(t) = self.positions[sym].open.as_mut() {
            let (fav, adv) = if t.side > 0 {
                (
                    (high - t.entry_price) / t.entry_price,
                    (t.entry_price - low) / t.entry_price,
                )
            } else {
                (
                    (t.entry_price - low) / t.entry_price,
                    (high - t.entry_price) / t.entry_price,
                )
            };
            if fav > t.mfe {
                t.mfe = fav;
            }
            if adv > t.mae {
                t.mae = adv;
            }
        }
    }

    /// Charge a funding settlement on the position of `sym`.
    pub fn fund(&mut self, sym: usize, rate: f64) -> f64 {
        let p = &mut self.positions[sym];
        if p.qty == 0.0 || !p.last.is_finite() {
            return 0.0;
        }
        let pay = p.qty * p.last * rate;
        self.cash -= pay;
        if let Some(t) = p.open.as_mut() {
            t.funding += pay;
        }
        pay
    }

    /// Book a fill. Closes, flips or scales the position and appends closed round trips.
    ///
    /// `protection` is the (stop, take-profit) that came with the order; it is installed on a
    /// freshly opened position and overrides the existing one when given for a kept side.
    #[allow(clippy::too_many_arguments)]
    pub fn apply_fill(
        &mut self,
        ts: i64,
        sym: usize,
        qty: f64,
        price: f64,
        fee: f64,
        reason: FillReason,
        protection: (Option<f64>, Option<f64>),
        closed: &mut Vec<ClosedTrade>,
    ) {
        self.cash = self.cash - qty * price - fee;
        let p = &mut self.positions[sym];
        let mut remaining = qty;
        let mut fee_left = fee;
        let mut opened_fresh = false;

        if p.qty != 0.0 && sign(qty) != sign(p.qty) {
            let full = qty.abs() >= p.qty.abs();
            let close_qty = if full { p.qty.abs() } else { qty.abs() };
            let close_fee = fee * (close_qty / qty.abs());
            let t = p
                .open
                .as_mut()
                .expect("open position without a trade record");
            let portion = close_qty / t.qty;
            let entry_fees = t.fees * portion;
            let funding = t.funding * portion;
            let side = t.side as f64;
            let gross = (price - t.entry_price) * close_qty * side;
            let fees = entry_fees + close_fee;
            let net = gross - fees - funding;
            let r = if t.stop_init.is_finite() {
                net / ((t.entry_price - t.stop_init).abs() * close_qty)
            } else {
                f64::NAN
            };
            closed.push(ClosedTrade {
                sym: sym as u32,
                side: t.side,
                entry_ts: t.entry_ts,
                exit_ts: ts,
                entry_price: t.entry_price,
                exit_price: price,
                qty: close_qty,
                gross_pnl: gross,
                fees,
                funding,
                net_pnl: net,
                r_multiple: r,
                mfe: t.mfe,
                mae: t.mae,
                exit_reason: reason,
            });
            if full {
                remaining = qty + p.qty;
                fee_left = fee - close_fee;
                p.qty = 0.0;
                p.open = None;
                p.stop = None;
                p.take_profit = None;
            } else {
                t.qty -= close_qty;
                t.fees -= entry_fees;
                t.funding -= funding;
                p.qty += qty;
                remaining = 0.0;
            }
        }

        if remaining != 0.0 {
            if p.qty == 0.0 {
                p.open = Some(OpenTrade {
                    side: if remaining > 0.0 { 1 } else { -1 },
                    entry_ts: ts,
                    entry_price: price,
                    qty: remaining.abs(),
                    stop_init: protection.0.unwrap_or(f64::NAN),
                    fees: fee_left,
                    funding: 0.0,
                    mfe: 0.0,
                    mae: 0.0,
                });
                p.qty = remaining;
                opened_fresh = true;
            } else {
                let t = p
                    .open
                    .as_mut()
                    .expect("open position without a trade record");
                let add = remaining.abs();
                let new_qty = t.qty + add;
                t.entry_price = (t.entry_price * t.qty + price * add) / new_qty;
                t.qty = new_qty;
                t.fees += fee_left;
                p.qty += remaining;
            }
        }

        if opened_fresh {
            p.stop = protection.0;
            p.take_profit = protection.1;
        } else if p.qty != 0.0 {
            if protection.0.is_some() {
                p.stop = protection.0;
            }
            if protection.1.is_some() {
                p.take_profit = protection.1;
            }
        }
    }
}
