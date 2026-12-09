# Contributing

Thanks for looking. The project has one rule above the others: **a change must not make a backtest
look better than it is.** New features that touch fills, costs, timestamps or statistics need a test
that would fail if the result became more optimistic.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"        # builds the Rust core with maturin
make verify                    # everything CI runs
```

You need a stable Rust toolchain (`rustup`) and Python 3.11+.

## Layout

- Rust: `crates/quantlab-core` (engine, no dependencies) and `crates/quantlab-py` (bindings).
- Python: `python/quantlab`. Tests in `tests/`, browser tests in `e2e/`.

## Rules for engine changes

1. Change `engine.rs`/`portfolio.rs` **and** `engine_ref.py` in the same commit, keeping operand order
   identical. `tests/test_golden.py` compares them bit for bit.
2. Add a unit test in `crates/quantlab-core/tests/engine.rs` that pins the new rule with numbers.
3. If an accounting identity changes, update `tests/properties.rs`.
4. Write an ADR in `docs/adr/` when a rule changes what users see in results.

## Commits and PRs

Conventional commits (`feat(core): …`, `fix(report): …`, `test: …`, `docs: …`). One logical change
per PR; the PR template asks how the change could make results more optimistic and how that is tested.

## Releases

Bump the version in `Cargo.toml`, add a `CHANGELOG.md` section, tag `vX.Y.Z`. The release workflow
builds wheels for Linux, macOS and Windows and publishes a GitHub Release with the changelog notes.
