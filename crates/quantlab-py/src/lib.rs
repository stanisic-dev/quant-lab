//! `quantlab._core`: columnar entry points into the Rust engine.
//!
//! Everything crosses the boundary as NumPy arrays, so a backtest of a million events is one
//! call and no per-event Python objects are created.

use numpy::{IntoPyArray, PyReadonlyArray1};
use pyo3::prelude::*;
use pyo3::types::PyDict;
use quantlab_core::{
    run, Bar, ClosedTrade, Config, Costs, Event, FillReason, Funding, OrderKind, Target, Tick,
};

fn opt(x: f64) -> Option<f64> {
    if x.is_nan() {
        None
    } else {
        Some(x)
    }
}

/// Run a backtest.
///
/// Events: `ev_kind` 0 = bar, 1 = trade print, 2 = funding. For bars `a..e` are
/// open/high/low/close/volume, for prints `a` = price and `b` = quantity, for funding `a` = rate.
/// Targets: `tg_kind` 0 = market, 1 = limit at `tg_limit`; NaN stop / take-profit means none.
#[pyfunction]
#[pyo3(signature = (ev_kind, ev_ts, ev_sym, a, b, c, d, e, tg_ts, tg_sym, tg_target, tg_kind, tg_limit, tg_stop, tg_tp, initial_cash=100_000.0, taker_bps=5.0, maker_bps=2.0, slippage_bps=2.0, impact_bps=0.0, min_notional=1e-9))]
#[allow(clippy::too_many_arguments)]
fn run_backtest<'py>(
    py: Python<'py>,
    ev_kind: PyReadonlyArray1<'py, i8>,
    ev_ts: PyReadonlyArray1<'py, i64>,
    ev_sym: PyReadonlyArray1<'py, u32>,
    a: PyReadonlyArray1<'py, f64>,
    b: PyReadonlyArray1<'py, f64>,
    c: PyReadonlyArray1<'py, f64>,
    d: PyReadonlyArray1<'py, f64>,
    e: PyReadonlyArray1<'py, f64>,
    tg_ts: PyReadonlyArray1<'py, i64>,
    tg_sym: PyReadonlyArray1<'py, u32>,
    tg_target: PyReadonlyArray1<'py, f64>,
    tg_kind: PyReadonlyArray1<'py, i8>,
    tg_limit: PyReadonlyArray1<'py, f64>,
    tg_stop: PyReadonlyArray1<'py, f64>,
    tg_tp: PyReadonlyArray1<'py, f64>,
    initial_cash: f64,
    taker_bps: f64,
    maker_bps: f64,
    slippage_bps: f64,
    impact_bps: f64,
    min_notional: f64,
) -> PyResult<Bound<'py, PyDict>> {
    let (k, ts, sy) = (ev_kind.as_slice()?, ev_ts.as_slice()?, ev_sym.as_slice()?);
    let (a, b, c, d, e) = (
        a.as_slice()?,
        b.as_slice()?,
        c.as_slice()?,
        d.as_slice()?,
        e.as_slice()?,
    );
    let n = k.len();
    for (name, len) in [
        ("ev_ts", ts.len()),
        ("ev_sym", sy.len()),
        ("a", a.len()),
        ("b", b.len()),
        ("c", c.len()),
        ("d", d.len()),
        ("e", e.len()),
    ] {
        if len != n {
            return Err(pyo3::exceptions::PyValueError::new_err(format!(
                "{name} has length {len}, expected {n}"
            )));
        }
    }
    let mut events = Vec::with_capacity(n);
    for i in 0..n {
        let ev = match k[i] {
            0 => Event::Bar(Bar {
                ts: ts[i],
                sym: sy[i],
                open: a[i],
                high: b[i],
                low: c[i],
                close: d[i],
                volume: e[i],
            }),
            1 => Event::Tick(Tick {
                ts: ts[i],
                sym: sy[i],
                price: a[i],
                qty: b[i],
            }),
            2 => Event::Funding(Funding {
                ts: ts[i],
                sym: sy[i],
                rate: a[i],
            }),
            other => {
                return Err(pyo3::exceptions::PyValueError::new_err(format!(
                    "unknown event kind {other}"
                )))
            }
        };
        events.push(ev);
    }
    let (tts, tsy, ttg, tk, tl, tst, ttp) = (
        tg_ts.as_slice()?,
        tg_sym.as_slice()?,
        tg_target.as_slice()?,
        tg_kind.as_slice()?,
        tg_limit.as_slice()?,
        tg_stop.as_slice()?,
        tg_tp.as_slice()?,
    );
    let m = tts.len();
    for (name, len) in [
        ("tg_sym", tsy.len()),
        ("tg_target", ttg.len()),
        ("tg_kind", tk.len()),
        ("tg_limit", tl.len()),
        ("tg_stop", tst.len()),
        ("tg_tp", ttp.len()),
    ] {
        if len != m {
            return Err(pyo3::exceptions::PyValueError::new_err(format!(
                "{name} has length {len}, expected {m}"
            )));
        }
    }
    let targets: Vec<Target> = (0..m)
        .map(|i| Target {
            ts: tts[i],
            sym: tsy[i],
            target: ttg[i],
            kind: if tk[i] == 1 {
                OrderKind::Limit(tl[i])
            } else {
                OrderKind::Market
            },
            stop: opt(tst[i]),
            take_profit: opt(ttp[i]),
        })
        .collect();
    let cfg = Config {
        initial_cash,
        costs: Costs {
            taker_bps,
            maker_bps,
            slippage_bps,
            impact_bps,
        },
        min_notional,
    };
    let res = py.detach(|| run(cfg, &events, &targets));

    let out = PyDict::new(py);
    let f = &res.fills;
    out.set_item(
        "fill_ts",
        f.iter().map(|x| x.ts).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "fill_sym",
        f.iter().map(|x| x.sym).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "fill_qty",
        f.iter().map(|x| x.qty).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "fill_price",
        f.iter()
            .map(|x| x.price)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "fill_fee",
        f.iter().map(|x| x.fee).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "fill_reason",
        f.iter()
            .map(|x| x.reason as i8)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    let t = &res.trades;
    out.set_item(
        "tr_sym",
        t.iter().map(|x| x.sym).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "tr_side",
        t.iter()
            .map(|x| x.side)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_entry_ts",
        t.iter()
            .map(|x| x.entry_ts)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_exit_ts",
        t.iter()
            .map(|x| x.exit_ts)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_entry_price",
        t.iter()
            .map(|x| x.entry_price)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_exit_price",
        t.iter()
            .map(|x| x.exit_price)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_qty",
        t.iter().map(|x| x.qty).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "tr_gross",
        t.iter()
            .map(|x| x.gross_pnl)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_fees",
        t.iter()
            .map(|x| x.fees)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_funding",
        t.iter()
            .map(|x| x.funding)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_net",
        t.iter()
            .map(|x| x.net_pnl)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_r",
        t.iter()
            .map(|x| x.r_multiple)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "tr_mfe",
        t.iter().map(|x| x.mfe).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "tr_mae",
        t.iter().map(|x| x.mae).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "tr_exit_reason",
        t.iter()
            .map(|x| x.exit_reason as i8)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    let q = &res.equity;
    out.set_item(
        "eq_ts",
        q.iter().map(|x| x.ts).collect::<Vec<_>>().into_pyarray(py),
    )?;
    out.set_item(
        "eq_equity",
        q.iter()
            .map(|x| x.equity)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item(
        "eq_gross",
        q.iter()
            .map(|x| x.gross_exposure)
            .collect::<Vec<_>>()
            .into_pyarray(py),
    )?;
    out.set_item("fees_paid", res.fees_paid)?;
    out.set_item("funding_paid", res.funding_paid)?;
    out.set_item("events_processed", res.events_processed)?;
    Ok(out)
}

/// Summary metrics over an equity curve, its exposure and the trades' net P&L and R.
#[pyfunction]
fn summary<'py>(
    py: Python<'py>,
    equity: PyReadonlyArray1<'py, f64>,
    exposure: PyReadonlyArray1<'py, f64>,
    trade_net: PyReadonlyArray1<'py, f64>,
    trade_r: PyReadonlyArray1<'py, f64>,
    periods_per_year: f64,
) -> PyResult<Bound<'py, PyDict>> {
    let trades: Vec<ClosedTrade> = trade_net
        .as_slice()?
        .iter()
        .zip(trade_r.as_slice()?)
        .map(|(&n, &r)| ClosedTrade {
            sym: 0,
            side: 1,
            entry_ts: 0,
            exit_ts: 0,
            entry_price: 0.0,
            exit_price: 0.0,
            qty: 0.0,
            gross_pnl: 0.0,
            fees: 0.0,
            funding: 0.0,
            net_pnl: n,
            r_multiple: r,
            mfe: 0.0,
            mae: 0.0,
            exit_reason: FillReason::Market,
        })
        .collect();
    let s = quantlab_core::summary(
        equity.as_slice()?,
        exposure.as_slice()?,
        &trades,
        periods_per_year,
    );
    let d = PyDict::new(py);
    d.set_item("total_return", s.total_return)?;
    d.set_item("cagr", s.cagr)?;
    d.set_item("volatility", s.volatility)?;
    d.set_item("sharpe", s.sharpe)?;
    d.set_item("sortino", s.sortino)?;
    d.set_item("max_drawdown", s.max_drawdown)?;
    d.set_item("max_drawdown_len", s.max_drawdown_len)?;
    d.set_item("calmar", s.calmar)?;
    d.set_item("trades", s.trades)?;
    d.set_item("win_rate", s.win_rate)?;
    d.set_item("profit_factor", s.profit_factor)?;
    d.set_item("avg_r", s.avg_r)?;
    d.set_item("exposure", s.exposure)?;
    Ok(d)
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(run_backtest, m)?)?;
    m.add_function(wrap_pyfunction!(summary, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
