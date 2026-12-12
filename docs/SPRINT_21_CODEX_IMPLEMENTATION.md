# Codex Implementation Instructions — Sprint 21

Implement `Industry Cycle Calibration Engine` only after reading
`INDUSTRY_CYCLE_CALIBRATION_SPEC.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`,
`ROADMAP.md`, the Sprint 17 aggregation, Sprint 18 inventory, Sprint 19 supply
and demand, and Sprint 20 cycle specs and implementations.

## Required implementation

- Keep Domain pure and immutable. Add a caller-supplied candidate grid for the
  Sprint 20 coverage and persistence gates. Never add empirical defaults,
  weights, labels, or selected/production configs.
- Add an Application use case with constructor-injected Sprint 20 and Sprint 19
  read repositories and a calibration write repository. Resolve Sprint 19
  lineage by the immutable IDs in Sprint 20 input references. Apply PIT checks
  before cohort selection and deterministic fold generation. No implicit
  commit.
- Match a complete cohort, including source, classification/policy signatures,
  requested and actual region composition, units/currency, Sprint 19 and Sprint
  20 config values/versions, and calculation versions. Reject missing or
  ambiguous provenance; preserve exclusion reasons.
- Add Infrastructure mappings/repositories and an additive Alembic migration
  from the actual current head. Calibration results and audit children are
  append-only, use caller-owned transactions, and cannot be consumed as Sprint
  20 config.
- Add unit and SQLite integration tests for the specification, including PIT,
  walk-forward separation, deterministic grid/hash, insufficient samples,
  comparability, rollback, and migration upgrade/downgrade.
- Update architecture, roadmap, and database design. Do not edit prior
  migrations or Sprint 17–20 behavior.

## Quality and completion

Run pytest with coverage, Ruff, Mypy, and migration tests. Report exact
commands/results, migration revision and parent, changed files, known
limitations, and confirmation that no GitHub commit or push occurred. Do not
claim completion with P1/P2 findings or failing quality gates.
