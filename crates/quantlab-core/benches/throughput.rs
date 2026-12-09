use criterion::{criterion_group, criterion_main, Criterion, Throughput};
use quantlab_core::*;
use std::hint::black_box;

/// Deterministic random walk: `n_sym` symbols × `n_bars` bars, a target every 10 bars.
fn synth(n_sym: u32, n_bars: i64) -> (Vec<Event>, Vec<Target>) {
    let mut seed: u64 = 0x9E37_79B9_7F4A_7C15;
    let mut rnd = || {
        seed ^= seed << 13;
        seed ^= seed >> 7;
        seed ^= seed << 17;
        (seed >> 11) as f64 / (1u64 << 53) as f64 - 0.5
    };
    let mut ev = Vec::new();
    let mut tg = Vec::new();
    let mut px = vec![100.0; n_sym as usize];
    for i in 0..n_bars {
        for s in 0..n_sym {
            let o = px[s as usize];
            let c = o * (1.0 + 0.01 * rnd());
            let h = o.max(c) * (1.0 + 0.003 * rnd().abs());
            let l = o.min(c) * (1.0 - 0.003 * rnd().abs());
            px[s as usize] = c;
            ev.push(Event::Bar(Bar {
                ts: i * 60_000,
                sym: s,
                open: o,
                high: h,
                low: l,
                close: c,
                volume: 1e6,
            }));
            if i % 10 == 9 {
                let t = if rnd() > 0.0 { 0.1 } else { -0.1 };
                tg.push(Target {
                    ts: i * 60_000 + 59_999,
                    sym: s,
                    target: t,
                    kind: OrderKind::Market,
                    stop: Some(if t > 0.0 { c * 0.98 } else { c * 1.02 }),
                    take_profit: None,
                });
            }
        }
    }
    (ev, tg)
}

fn bench(c: &mut Criterion) {
    let (ev, tg) = synth(10, 100_000);
    let mut g = c.benchmark_group("engine");
    g.throughput(Throughput::Elements(ev.len() as u64));
    g.sample_size(10);
    g.bench_function("1M bars, 10 symbols", |b| {
        b.iter(|| run(Config::default(), black_box(&ev), black_box(&tg)))
    });
    g.finish();
}

criterion_group!(benches, bench);
criterion_main!(benches);
