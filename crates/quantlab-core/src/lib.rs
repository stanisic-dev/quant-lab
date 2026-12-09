//! `quantlab-core` is the execution half of quant-lab.
//!
//! Strategies decide *what* they want (a target position per symbol, written down at a
//! timestamp). The engine decides *what they get*: it replays market events in time order,
//! turns targets into orders, fills them against later events only, charges fees, slippage
//! and funding, and keeps the books. Nothing in here knows about strategies.
//!
//! The rules are deliberately boring and conservative:
//!
//! * an order written at time `t` can only fill on an event with a timestamp strictly after `t`;
//! * a limit order fills only when price trades *through* the limit (touch is not a fill),
//!   unless the event opens beyond it, in which case it fills at the open;
//! * a stop fills at the stop price minus slippage, or at the open when the event gaps past it;
//! * when a stop and a take-profit are both inside one bar, the stop is assumed to come first.

pub mod engine;
pub mod metrics;
pub mod portfolio;
pub mod types;

pub use engine::{run, Engine};
pub use metrics::{summary, Summary};
pub use types::*;
