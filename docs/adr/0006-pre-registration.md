# 0006 · Pre-registration before the holdout

**Status:** accepted · 0.5.0

## Context
A holdout protects against overfitting only if it is looked at once, after every choice is fixed.
In practice people peek, adjust a parameter range, "fix a bug", and look again. After the second look
the holdout is just more in-sample data, but the report still calls it out of sample.

## Decision
A study can be **pre-registered**: a JSON plan with hypothesis, strategy, parameter grid, selection
metric, minimum trades, cost model, splits, success criteria, the holdout start and a fingerprint of
the in-sample data. `Preregistration.lock()` writes it once (refuses to overwrite) with a `.sha256`
next to it. `open_holdout()` returns holdout data only when the hash verifies and the in-sample
fingerprint matches, and appends every opening to a log. The report shows the digest, lock time and
the number of openings; more than one is a red warning.

## Consequences
- Editing the plan after the fact is detectable; re-pointing it at other data is refused.
- The lock is only as good as the history around it: commit the lock before the results (this repo's
  Donchian demo does — see the git log).
- It is a tool for honesty, not enforcement against a determined cheater.
