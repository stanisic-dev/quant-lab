//! Fast summary metrics over an equity curve and a list of closed trades.

use crate::types::ClosedTrade;

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct Summary {
    pub total_return: f64,
    pub cagr: f64,
    pub volatility: f64,
    pub sharpe: f64,
    pub sortino: f64,
    pub max_drawdown: f64,
    /// Longest stretch below a previous peak, in periods.
    pub max_drawdown_len: u64,
    pub calmar: f64,
    pub trades: u64,
    pub win_rate: f64,
    pub profit_factor: f64,
    pub avg_r: f64,
    pub exposure: f64,
}

/// Simple per-period returns of an equity curve.
pub fn returns(equity: &[f64]) -> Vec<f64> {
    equity.windows(2).map(|w| w[1] / w[0] - 1.0).collect()
}

fn mean(x: &[f64]) -> f64 {
    if x.is_empty() {
        return f64::NAN;
    }
    x.iter().sum::<f64>() / x.len() as f64
}

fn std(x: &[f64]) -> f64 {
    if x.len() < 2 {
        return f64::NAN;
    }
    let m = mean(x);
    let v = x.iter().map(|v| (v - m) * (v - m)).sum::<f64>() / (x.len() - 1) as f64;
    v.sqrt()
}

/// Maximum drawdown (as a positive fraction) and its longest duration in periods.
pub fn drawdown(equity: &[f64]) -> (f64, u64) {
    let mut peak = f64::MIN;
    let mut mdd: f64 = 0.0;
    let (mut run, mut longest) = (0u64, 0u64);
    for &e in equity {
        if e >= peak {
            peak = e;
            run = 0;
        } else {
            run += 1;
            longest = longest.max(run);
            mdd = mdd.max(1.0 - e / peak);
        }
    }
    (mdd, longest)
}

/// Summary of a run. `periods_per_year` annualises (365 for daily crypto, 8760 for hourly).
pub fn summary(
    equity: &[f64],
    exposure: &[f64],
    trades: &[ClosedTrade],
    periods_per_year: f64,
) -> Summary {
    let mut s = Summary::default();
    if equity.len() >= 2 {
        let r = returns(equity);
        s.total_return = equity[equity.len() - 1] / equity[0] - 1.0;
        let years = r.len() as f64 / periods_per_year;
        s.cagr = if equity[equity.len() - 1] > 0.0 {
            (equity[equity.len() - 1] / equity[0]).powf(1.0 / years) - 1.0
        } else {
            -1.0
        };
        let m = mean(&r);
        let sd = std(&r);
        s.volatility = sd * periods_per_year.sqrt();
        s.sharpe = if sd > 0.0 {
            m / sd * periods_per_year.sqrt()
        } else {
            0.0
        };
        let downside: f64 = r.iter().map(|v| v.min(0.0).powi(2)).sum::<f64>() / r.len() as f64;
        s.sortino = if downside > 0.0 {
            m / downside.sqrt() * periods_per_year.sqrt()
        } else {
            0.0
        };
        let (mdd, len) = drawdown(equity);
        s.max_drawdown = mdd;
        s.max_drawdown_len = len;
        s.calmar = if mdd > 0.0 { s.cagr / mdd } else { 0.0 };
    }
    if !exposure.is_empty() {
        s.exposure = exposure.iter().filter(|&&g| g > 1e-12).count() as f64 / exposure.len() as f64;
    }
    s.trades = trades.len() as u64;
    if !trades.is_empty() {
        let wins = trades.iter().filter(|t| t.net_pnl > 0.0).count();
        s.win_rate = wins as f64 / trades.len() as f64;
        let gp: f64 = trades
            .iter()
            .filter(|t| t.net_pnl > 0.0)
            .map(|t| t.net_pnl)
            .sum();
        let gl: f64 = trades
            .iter()
            .filter(|t| t.net_pnl < 0.0)
            .map(|t| -t.net_pnl)
            .sum();
        s.profit_factor = if gl > 0.0 { gp / gl } else { f64::INFINITY };
        let rs: Vec<f64> = trades
            .iter()
            .map(|t| t.r_multiple)
            .filter(|r| r.is_finite())
            .collect();
        s.avg_r = mean(&rs);
    } else {
        s.win_rate = f64::NAN;
        s.profit_factor = f64::NAN;
        s.avg_r = f64::NAN;
    }
    s
}
