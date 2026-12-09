# One entry point per task. `make verify` runs everything CI runs.
PY ?= python3
.PHONY: dev build test test-rust test-py lint lint-rust lint-py typecheck docs e2e bench verify clean

dev:            ## editable install with dev tools (builds the Rust core)
	$(PY) -m pip install -e ".[dev]"

build:          ## release build of the extension into the active environment
	maturin develop --release

test: test-rust test-py

test-rust:
	cargo test --workspace --all-targets

test-py:
	$(PY) -m pytest --cov=quantlab --cov-report=term-missing:skip-covered

lint: lint-rust lint-py

lint-rust:
	cargo fmt --all --check
	cargo clippy --workspace --all-targets -- -D warnings

lint-py:
	ruff check python tests tools bench
	ruff format --check python tests tools bench

typecheck:
	mypy

docs:           ## rebuild the three demo reports from the committed data
	$(PY) tools/build_docs.py

e2e:            ## browser tests of docs/ (needs Node 22+)
	cd e2e && npm ci && npx playwright test

bench:
	$(PY) bench/bench.py
	cargo bench -p quantlab-core --bench throughput

verify: lint typecheck build test docs e2e

clean:
	rm -rf target dist .pytest_cache .mypy_cache .ruff_cache e2e/node_modules e2e/test-results
