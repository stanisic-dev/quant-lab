//! Plain data types shared by the engine, the bindings and the tests.

/// One OHLCV bar. `ts` is the bar *open* time in milliseconds.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Bar {
    pub ts: i64,
    pub sym: u32,
    pub open: f64,
    pub high: f64,
    pub low: f64,
    pub close: f64,
    pub volume: f64,
}

/// One aggregated trade print.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Tick {
    pub ts: i64,
    pub sym: u32,
    pub price: f64,
    pub qty: f64,
}

/// A perpetual funding settlement. Positive `rate` means longs pay shorts.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Funding {
    pub ts: i64,
    pub sym: u32,
    pub rate: f64,
}

/// A market event. The engine consumes these in timestamp order.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Event {
    Bar(Bar),
    Tick(Tick),
    Funding(Funding),
}

impl Event {
    pub fn ts(&self) -> i64 {
        match self {
            Event::Bar(b) => b.ts,
            Event::Tick(t) => t.ts,
            Event::Funding(f) => f.ts,
        }
    }
    pub fn sym(&self) -> u32 {
        match self {
            Event::Bar(b) => b.sym,
            Event::Tick(t) => t.sym,
            Event::Funding(f) => f.sym,
        }
    }
}

/// How the order that moves a position to its target is placed.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum OrderKind {
    Market,
    /// Limit at an absolute price. Good until the next target for the same symbol.
    Limit(f64),
}

/// A strategy decision: "from `ts` on, hold `target` × equity of `sym`".
///
/// `target` is signed (negative = short). `stop` and `take_profit` are absolute prices that
/// protect the resulting position; `None` leaves the current protection as it is when the
/// position keeps its side, and clears it when the position is opened fresh.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Target {
    pub ts: i64,
    pub sym: u32,
    pub target: f64,
    pub kind: OrderKind,
    pub stop: Option<f64>,
    pub take_profit: Option<f64>,
}

/// Cost model. All values are in basis points of traded notional.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Costs {
    pub taker_bps: f64,
    pub maker_bps: f64,
    /// Fixed adverse slippage applied to market and stop fills.
    pub slippage_bps: f64,
    /// Square-root impact: `impact_bps * sqrt(qty / bar_volume)` added to slippage on bars.
    pub impact_bps: f64,
}

impl Default for Costs {
    fn default() -> Self {
        Costs {
            taker_bps: 5.0,
            maker_bps: 2.0,
            slippage_bps: 2.0,
            impact_bps: 0.0,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Config {
    pub initial_cash: f64,
    pub costs: Costs,
    /// Orders smaller than this notional are ignored (protection is still updated).
    pub min_notional: f64,
}

impl Default for Config {
    fn default() -> Self {
        Config {
            initial_cash: 100_000.0,
            costs: Costs::default(),
            min_notional: 1e-9,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum FillReason {
    Market = 0,
    Limit = 1,
    Stop = 2,
    TakeProfit = 3,
}

impl FillReason {
    pub fn as_str(&self) -> &'static str {
        match self {
            FillReason::Market => "market",
            FillReason::Limit => "limit",
            FillReason::Stop => "stop",
            FillReason::TakeProfit => "take_profit",
        }
    }
}

/// An executed fill. `qty` is signed (positive = buy).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Fill {
    pub ts: i64,
    pub sym: u32,
    pub qty: f64,
    pub price: f64,
    pub fee: f64,
    pub reason: FillReason,
}

/// A closed round trip.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ClosedTrade {
    pub sym: u32,
    /// +1 long, -1 short.
    pub side: i8,
    pub entry_ts: i64,
    pub exit_ts: i64,
    pub entry_price: f64,
    pub exit_price: f64,
    pub qty: f64,
    pub gross_pnl: f64,
    pub fees: f64,
    pub funding: f64,
    pub net_pnl: f64,
    /// Net P&L divided by the initial risk (|entry − stop| × qty); NaN without a stop.
    pub r_multiple: f64,
    /// Maximum favourable excursion, as a fraction of the entry price (≥ 0).
    pub mfe: f64,
    /// Maximum adverse excursion, as a fraction of the entry price (≥ 0).
    pub mae: f64,
    pub exit_reason: FillReason,
}

/// One point of the equity curve, recorded after every timestamp group.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct EquityPoint {
    pub ts: i64,
    pub equity: f64,
    pub gross_exposure: f64,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct RunResult {
    pub fills: Vec<Fill>,
    pub trades: Vec<ClosedTrade>,
    pub equity: Vec<EquityPoint>,
    pub fees_paid: f64,
    pub funding_paid: f64,
    pub events_processed: u64,
}
