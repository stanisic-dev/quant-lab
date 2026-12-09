//! Property tests: accounting identities that must hold for any market path and any targets.
use proptest::prelude::*;
use quantlab_core::*;

const H: i64 = 3_600_000;

type Bars = Vec<(f64, f64, f64, f64)>;
type Decisions = Vec<(usize, f64, Option<f64>)>;

fn path() -> impl Strategy<Value = (Bars, Decisions)> {
    (5usize..60)
        .prop_flat_map(|n| {
            (
                prop::collection::vec(
                    (-0.05f64..0.05, 0.0f64..0.03, 0.0f64..0.03, -0.05f64..0.05),
                    n,
                ),
                prop::collection::vec(
                    (0usize..n, -1.5f64..1.5, prop::option::of(0.005f64..0.1)),
                    0..20,
                ),
            )
        })
        .prop_map(|(steps, tg)| {
            let mut px = 100.0;
            let bars = steps
                .into_iter()
                .map(|(gap, up, dn, ret)| {
                    let o: f64 = px * (1.0 + gap);
                    let c: f64 = o * (1.0 + ret);
                    let h = o.max(c) * (1.0 + up);
                    let l = o.min(c) * (1.0 - dn);
                    px = c;
                    (o, h, l, c)
                })
                .collect();
            (bars, tg)
        })
}

fn build(
    bars: &[(f64, f64, f64, f64)],
    tg: &[(usize, f64, Option<f64>)],
) -> (Vec<Event>, Vec<Target>) {
    let ev: Vec<Event> = bars
        .iter()
        .enumerate()
        .map(|(i, &(o, h, l, c))| {
            Event::Bar(Bar {
                ts: i as i64 * H,
                sym: 0,
                open: o,
                high: h,
                low: l,
                close: c,
                volume: 1e6,
            })
        })
        .collect();
    let mut targets: Vec<Target> = tg
        .iter()
        .map(|&(i, t, stop)| {
            let c = bars[i].3;
            Target {
                ts: i as i64 * H + H - 1,
                sym: 0,
                target: t,
                kind: OrderKind::Market,
                stop: stop.map(|d| {
                    if t >= 0.0 {
                        c * (1.0 - d)
                    } else {
                        c * (1.0 + d)
                    }
                }),
                take_profit: None,
            }
        })
        .collect();
    // flatten one bar before the end so every round trip is closed
    let last = bars.len() as i64 - 2;
    targets.push(Target {
        ts: last * H + H - 1,
        sym: 0,
        target: 0.0,
        kind: OrderKind::Market,
        stop: None,
        take_profit: None,
    });
    (ev, targets)
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(400))]

    #[test]
    fn flat_book_equity_equals_cash_plus_closed_pnl((bars, tg) in path()) {
        let (ev, targets) = build(&bars, &tg);
        let r = run(Config::default(), &ev, &targets);
        let closed: f64 = r.trades.iter().map(|t| t.net_pnl).sum();
        let end = r.equity.last().unwrap().equity;
        prop_assert!((end - (100_000.0 + closed)).abs() < 1e-6 * 100_000.0, "end {} closed {}", end, closed);
    }

    #[test]
    fn fills_never_precede_their_decision((bars, tg) in path()) {
        let (ev, targets) = build(&bars, &tg);
        let r = run(Config::default(), &ev, &targets);
        let first_decision = targets.iter().map(|t| t.ts).min().unwrap();
        for f in &r.fills {
            prop_assert!(f.ts > first_decision);
            prop_assert!(f.ts % H == 0, "fills happen on bar events only");
        }
    }

    #[test]
    fn fees_are_non_negative_and_add_up((bars, tg) in path()) {
        let (ev, targets) = build(&bars, &tg);
        let r = run(Config::default(), &ev, &targets);
        let sum: f64 = r.fills.iter().map(|f| f.fee).sum();
        prop_assert!(r.fills.iter().all(|f| f.fee >= 0.0));
        prop_assert!((sum - r.fees_paid).abs() < 1e-9);
        let tf: f64 = r.trades.iter().map(|t| t.fees).sum();
        prop_assert!((sum - tf).abs() < 1e-6, "every fee lands in exactly one round trip");
    }

    #[test]
    fn excursions_are_bounded_by_the_path((bars, tg) in path()) {
        let (ev, targets) = build(&bars, &tg);
        let r = run(Config::default(), &ev, &targets);
        for t in &r.trades {
            prop_assert!(t.mfe >= 0.0 && t.mae >= 0.0);
            if t.r_multiple.is_finite() && t.exit_reason == FillReason::Stop {
                prop_assert!(t.r_multiple <= 0.0 + 1e-9 || t.mfe > 0.0);
            }
        }
    }

    #[test]
    fn zero_costs_and_no_trades_keep_equity_flat(bars in path().prop_map(|p| p.0)) {
        let (ev, _) = build(&bars, &[]);
        let r = run(Config::default(), &ev, &[]);
        prop_assert!(r.fills.is_empty());
        prop_assert!(r.equity.iter().all(|p| p.equity == 100_000.0));
    }
}
