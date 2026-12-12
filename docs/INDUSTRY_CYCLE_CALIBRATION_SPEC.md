# Industry Cycle Calibration Engine (Sprint 21)

## Purpose and boundary

Sprint 21 provides a reproducible, point-in-time review of Sprint 20's three
explicit gate parameters: minimum regional coverage, minimum evidence
coverage, and consecutive confirmation periods. It evaluates a caller-supplied
finite candidate grid against persisted Sprint 20 descriptive snapshots and
reports per-fold availability, confirmed share, phase distribution, and
transition counts. It does not claim statistical truth, forecast returns,
select a winning threshold, or produce investment recommendations.

Sprint 20 has no observed ground-truth cycle labels and its phase rules contain
no numeric market thresholds. Sprint 21 therefore does not tune the phase
rules or pretend that a Sprint 20 label is an independent truth label. It
replays only the coverage and persistence gates over already calculated
descriptive snapshots. Results are diagnostics for human review.

## Scope

- Compare candidate `minimum_coverage`, `minimum_evidence_coverage`, and
  `confirmation_periods` values supplied explicitly by the caller.
- Require a sorted, duplicate-free candidate grid; preserve exact Decimal
  strings and order in the run record. Candidate enumeration is deterministic
  (lexicographic by the three parameters), with a hard maximum of 200
  combinations.
- Group and compare only like-for-like industry, sub-industry, region,
  requested and actual region composition, source, unit/currency, Sprint 20
  calculation version, and Sprint 20 config/transition policy version and
  parameter values (`minimum_coverage`, `minimum_evidence_coverage`, and
  `confirmation_periods`). A version number reused with changed values is a
  different cohort and cannot be mixed. Resolve every referenced Sprint 19
  supply-demand snapshot and include its demand-region scope, source, unit,
  currency, full config values, and included input policy code/version,
  calculation version, and classification references. Missing, conflicting,
  or internally inconsistent lineage is excluded with a reason. Sprint 19 and
  Sprint 20 data-availability statuses are also part of the signature so
  insufficient and complete rows cannot be pooled.
- Build expanding walk-forward folds. Every validation interval starts strictly
  after its training interval; no snapshot after the fold's validation end is
  visible to that fold. The first fold has an explicit minimum training
  history. Snapshots are PIT-filtered before grouping and ordering.
- When history cannot form every requested validation window, emit only the
  available non-overlapping chronological windows. Undersized windows remain
  `INSUFFICIENT_SAMPLE`; the engine never repeats or synthesizes periods.
- Record each candidate's per-fold counts and descriptive metrics, including
  usable/confirmed fractions, phase distribution, and observed descriptive
  transition counts. Insufficient sample groups are `INSUFFICIENT_SAMPLE`,
  have null comparative metrics, and are never silently pooled across cohorts.
- Persist append-only run, candidate, fold, and input snapshot audit rows.
  Record algorithm/version, cutoff, train/validation boundaries, cohort keys,
  exact parameter values, input IDs, and deterministic ordering. A canonical
  JSON payload hash makes an identical request reproducible and identifiable.

## Non-scope

No Sprint 17–20 calculation or persisted snapshot is changed. No raw input is
re-aggregated. No return or outcome label is synthesized. No learned,
recommended, default, promoted, or automatically activated threshold exists.
Calibration results are a separate artifact and cannot be loaded by Sprint 20
or mutate its configuration. No investment score, ranking, signal, forecast,
seasonality model, or backtest is produced.

## Data model

An immutable `IndustryCycleCalibrationRequest` specifies target identity and
scope, UTC `as_of`, a target period, explicit source selection if needed,
walk-forward fold count, minimum training/validation sample counts, validation
window length in periods, and the complete candidate grid. Validation requires
positive identifiers/counts, aware timestamps, valid dates no later than the
UTC cutoff, unique candidates, Decimal values in `[0,1]`, and confirmation
periods of at least two.

The immutable result contains request identity, canonical request SHA-256,
calculation version, complete PIT-visible Sprint 20 inputs, exclusions and
reasons, cohort signature, and candidate results. Each candidate stores the
three proposed gate values and fold metrics. Metrics are nullable if a fold
fails the explicit sample minimum. Counts are integers; ratios use Decimal and
are stored without binary float conversion. `selected_candidate` is always
null in v1.

The additive schema is `industry_cycle_calibration_runs`,
`industry_cycle_calibration_candidates`, `industry_cycle_calibration_folds`,
and `industry_cycle_calibration_inputs`; every child row references its run
with RESTRICT. Existing Sprint 20 tables are read-only inputs. Writes are
append-only and repository methods flush only; transaction and rollback remain
caller-owned.

## PIT, train/validation separation, and comparability

All snapshot selection applies `snapshot.as_of <= request.as_of` before any
latest-per-period choice, and requires `target_period_end <= UTC-date(as_of)`.
Inputs are ordered by `(target_period_end, as_of, id)` after PIT filtering.
`calculated_at` is audit metadata and never determines visibility. Future
snapshots are excluded with a reason.

The target request must resolve to one complete cohort. Ambiguous sources or
incompatible cohorts fail closed; the engine does not blend. Historical rows
must match all cohort dimensions including requested and actual region tuples,
source, units/currency, and cycle/supply-demand config signatures. Missing
composition is not treated as equal composition.
Sprint 19 signatures are derived from the immutable snapshots referenced by
Sprint 20 input IDs, not inferred from current settings. Demand-region and
classification/policy differences form distinct signatures. A referenced
Sprint 19 snapshot that is missing or disagrees with Sprint 20's recorded
industry, regions, source, units, currency, or point-in-time bounds cannot enter
the cohort. Rows without Sprint 19 references carry an explicit no-reference
signature and cannot mix with rows that have lineage.

Walk-forward fold boundaries are derived solely from the sorted eligible
period dates and request window/count. For every fold, training periods end
strictly before validation starts. Validation periods are disjoint from
training and later periods never affect the fold's training metrics. Candidate
parameters are caller-provided before analysis and are never generated from
validation observations. The engine reports train and validation metrics
separately. It does not use validation performance to choose a candidate.

For each snapshot, a candidate gate is met only when both non-null coverage
values meet their candidate minima and `persistence_periods` meets the
candidate confirmation count. The stored descriptive phase is retained when
the gate passes; when it fails the reviewed phase is `UNKNOWN`. No phase rule is
recomputed. The confirmed share uses the candidate confirmation-period value
and a non-`UNKNOWN` stored phase; it does not reuse Sprint 20's stored
confirmation enum, which may reflect a different config. The gate-pass rate
also applies both candidate coverage minima. Fold outputs are descriptive
gate-pass rate, candidate-confirmed share, phase counts, and stored transitions,
not predictive accuracy.

If any fold has fewer than the requested training or validation periods, that
fold is persisted with `INSUFFICIENT_SAMPLE`; rates are null. If the available
history cannot form all requested validation windows, fewer windows are
reported, with no overlapping validation data. No fallback, cross-region
pooling, or random resampling is permitted.

## Reproducibility and audit

Canonical request serialization sorts object keys, uses ISO dates/UTC
timestamps and fixed-point Decimal strings, and includes explicit algorithm,
calculation, and input snapshot IDs. SHA-256 covers the canonical request and
ordered PIT input identity/version list. Candidate and fold order is stable.
Rerunning creates a new immutable run even when the hash matches; it does not
overwrite prior audit evidence. The result stores exclusion reasons and each
included input ID, period, `as_of`, availability, cohort metadata, coverage,
evidence coverage, phase, confirmation, and persistence count.

## Validation and test requirements

Unit coverage includes request/config validation, canonical hash and stable
ordering, fold boundaries, strict time separation, gate boundaries, null
metrics for low sample counts, and cohort isolation. SQLite integration tests
cover PIT filtering, audit round-trip, append-only behavior, source ambiguity,
rollback of the entire run graph, and migration upgrade/downgrade while
preserving Sprint 20 rows. PIT tests prove future `as_of` rows and future
periods cannot enter training or validation, and `calculated_at` is ignored.

## Limitations

This is a threshold sensitivity and walk-forward reporting tool, not empirical
calibration against independent labels. A domain reviewer must define any
future target labels and promotion governance. Regional coverage quality,
underlying source quality, and Sprint 20's descriptive phase rules remain
unchanged. Sparse histories remain explicitly insufficient.
