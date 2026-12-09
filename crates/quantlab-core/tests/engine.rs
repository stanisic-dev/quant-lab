use quantlab_core::*;

const DAY: i64 = 86_400_000;

fn bar(i: i64, o: f64, h: f64, l: f64, c: f64) -> Event {
    Event::Bar(Bar {
        ts: i * DAY,
        sym: 0,
        open: o,
        high: h,
        low: l,
        close: c,
        volume: 1_000.0,
    })
}

fn tgt(i: i64, target: f64) -> Target {
    Target {
        ts: i * DAY + DAY - 1,
        sym: 0,
        target,
        kind: OrderKind::Market,
        stop: None,
        take_profit: None,
    }
}

fn free() -> Config {
    Config {
        initial_cash: 10_000.0,
        costs: Costs {
            taker_bps: 0.0,
            maker_bps: 0.0,
            slippage_bps: 0.0,
            impact_bps: 0.0,
        },
        min_notional: 1e-9,
    }
}

#[test]
fn market_order_fills_at_next_open_never_same_bar() {
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 102.0, 103.0, 101.0, 102.0),
    ];
    let r = run(free(), &ev, &[tgt(0, 1.0)]);
    assert_eq!(r.fills.len(), 1);
    assert_eq!(r.fills[0].ts, DAY);
    assert_eq!(r.fills[0].price, 102.0);
    assert_eq!(r.fills[0].qty, 100.0); // 10_000 equity / close 100
}

#[test]
fn target_written_at_bar_open_time_still_waits_for_the_next_event() {
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 102.0, 103.0, 101.0, 102.0),
    ];
    let t = Target {
        ts: DAY,
        ..tgt(0, 1.0)
    };
    let r = run(free(), &ev, &[t]);
    assert!(
        r.fills.is_empty(),
        "an order at ts == bar ts must not fill on that bar"
    );
}

#[test]
fn slippage_and_fees_are_adverse() {
    let mut cfg = free();
    cfg.costs = Costs {
        taker_bps: 10.0,
        maker_bps: 0.0,
        slippage_bps: 5.0,
        impact_bps: 0.0,
    };
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 101.0, 99.0, 100.0),
        bar(2, 100.0, 101.0, 99.0, 100.0),
    ];
    let r = run(cfg, &ev, &[tgt(0, 1.0), tgt(1, 0.0)]);
    assert_eq!(r.fills.len(), 2);
    assert!((r.fills[0].price - 100.05).abs() < 1e-12);
    assert!((r.fills[1].price - 99.95).abs() < 1e-12);
    assert!(r.trades[0].net_pnl < 0.0);
    assert!((r.fees_paid - r.fills.iter().map(|f| f.fee).sum::<f64>()).abs() < 1e-9);
}

#[test]
fn limit_needs_a_trade_through_not_a_touch() {
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 101.0, 98.0, 100.0), // touches 98 exactly
        bar(2, 100.0, 101.0, 97.5, 100.0), // trades through
    ];
    let t = Target {
        kind: OrderKind::Limit(98.0),
        ..tgt(0, 1.0)
    };
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills.len(), 1);
    assert_eq!(r.fills[0].ts, 2 * DAY);
    assert_eq!(r.fills[0].price, 98.0);
    assert_eq!(r.fills[0].reason, FillReason::Limit);
}

#[test]
fn limit_gapped_through_fills_at_the_open() {
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 95.0, 96.0, 94.0, 95.0),
    ];
    let t = Target {
        kind: OrderKind::Limit(98.0),
        ..tgt(0, 1.0)
    };
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills[0].price, 95.0);
}

#[test]
fn stop_gap_fills_at_open_and_stop_beats_take_profit_in_one_bar() {
    let t = Target {
        stop: Some(95.0),
        take_profit: Some(110.0),
        ..tgt(0, 1.0)
    };
    // gap below the stop
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 101.0, 99.0, 100.0),
        bar(2, 90.0, 91.0, 89.0, 90.0),
    ];
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills[1].reason, FillReason::Stop);
    assert_eq!(r.fills[1].price, 90.0);
    // both inside one bar: stop first
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 101.0, 99.0, 100.0),
        bar(2, 100.0, 115.0, 90.0, 100.0),
    ];
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills[1].reason, FillReason::Stop);
    assert_eq!(r.fills[1].price, 95.0);
    assert!((r.trades[0].r_multiple + 1.0).abs() < 1e-12);
}

#[test]
fn take_profit_needs_a_trade_through() {
    let t = Target {
        stop: Some(95.0),
        take_profit: Some(110.0),
        ..tgt(0, 1.0)
    };
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 110.0, 99.0, 100.0),
        bar(2, 100.0, 111.0, 99.0, 100.0),
    ];
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills.len(), 2);
    assert_eq!(r.fills[1].ts, 2 * DAY);
    assert_eq!(r.fills[1].reason, FillReason::TakeProfit);
    assert!((r.trades[0].r_multiple - 2.0).abs() < 1e-12);
    assert!((r.trades[0].mfe - 0.11).abs() < 1e-12);
}

#[test]
fn flip_closes_and_reopens() {
    let ev: Vec<Event> = (0..4).map(|i| bar(i, 100.0, 101.0, 99.0, 100.0)).collect();
    let r = run(free(), &ev, &[tgt(0, 1.0), tgt(1, -1.0)]);
    assert_eq!(r.fills.len(), 2);
    assert_eq!(r.trades.len(), 1);
    assert_eq!(r.trades[0].side, 1);
    assert!((r.fills[1].qty + 200.0).abs() < 1e-9);
}

#[test]
fn funding_is_paid_by_longs_when_positive() {
    let ev = vec![
        bar(0, 100.0, 101.0, 99.0, 100.0),
        bar(1, 100.0, 101.0, 99.0, 100.0),
        Event::Funding(Funding {
            ts: DAY + 1,
            sym: 0,
            rate: 0.001,
        }),
        bar(2, 100.0, 101.0, 99.0, 100.0),
    ];
    let r = run(free(), &ev, &[tgt(0, 1.0), tgt(2, 0.0)]);
    assert!((r.funding_paid - 10.0).abs() < 1e-9);
    let ev2 = [ev.clone(), vec![bar(3, 100.0, 101.0, 99.0, 100.0)]].concat();
    let r = run(free(), &ev2, &[tgt(0, 1.0), tgt(2, 0.0)]);
    assert!((r.trades[0].funding - 10.0).abs() < 1e-9);
    assert!((r.trades[0].net_pnl + 10.0).abs() < 1e-9);
}

#[test]
fn ticks_fill_and_protect() {
    let tick = |ts: i64, p: f64| {
        Event::Tick(Tick {
            ts,
            sym: 0,
            price: p,
            qty: 1.0,
        })
    };
    let ev = vec![tick(1, 100.0), tick(3, 100.5), tick(4, 99.0), tick(5, 98.0)];
    let t = Target {
        ts: 2,
        sym: 0,
        target: 1.0,
        kind: OrderKind::Market,
        stop: Some(98.5),
        take_profit: None,
    };
    let r = run(free(), &ev, &[t]);
    assert_eq!(r.fills.len(), 2);
    assert_eq!(r.fills[0].price, 100.5);
    assert_eq!(r.fills[1].reason, FillReason::Stop);
    assert_eq!(r.fills[1].price, 98.0);
}

#[test]
fn equity_points_one_per_timestamp() {
    let mk = |i: i64, s: u32| {
        Event::Bar(Bar {
            ts: i * DAY,
            sym: s,
            open: 1.0,
            high: 1.0,
            low: 1.0,
            close: 1.0,
            volume: 1.0,
        })
    };
    let ev = vec![mk(0, 0), mk(0, 1), mk(1, 0), mk(1, 1)];
    let r = run(free(), &ev, &[]);
    assert_eq!(r.equity.len(), 2);
    assert_eq!(r.events_processed, 4);
}

#[test]
fn summary_on_a_known_curve() {
    let eq = [100.0, 110.0, 99.0, 121.0];
    let s = summary(&eq, &[1.0, 1.0, 0.0, 1.0], &[], 252.0);
    assert!((s.total_return - 0.21).abs() < 1e-12);
    assert!((s.max_drawdown - 0.1).abs() < 1e-12);
    assert_eq!(s.max_drawdown_len, 1);
    assert!((s.exposure - 0.75).abs() < 1e-12);
}
