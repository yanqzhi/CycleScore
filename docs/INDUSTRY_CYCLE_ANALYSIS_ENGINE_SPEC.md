# Industry Cycle Analysis Engine v1

## Purpose and boundaries

Sprint 20 classifies an industry's descriptive business-cycle phase from
persisted Sprint 17–19 analytical outputs. It is not an investment signal and
does not estimate returns, rank securities, or make recommendations. V1 uses
transparent rules, not a numerical score: there is no empirically calibrated
weight set or cycle-label training data in the repository.

The engine does not redo Industry Signal aggregation, inventory calculations,
or Sprint 19 supply-demand calculations. Its primary time-series input is the
append-only Sprint 19 `IndustrySupplyDemandSnapshot`, which already carries
the selected Sprint 17 production/shipments aggregates and compatible Sprint
18 inventory context. V1 may read a same-date Sprint 17
`CAPACITY_UTILIZATION` aggregate as supplemental peak-pressure context. It
does not use raw Sprint 15 observations, sales/orders fallback, or closure and
addition events.

## Decisions required by existing contracts

1. **Rule model rather than weighted score.** The repository has no calibrated
   industry-cycle training set or validated weights. A score would create
   false precision. Output is a phase plus explicit components, availability,
   and reasons; confidence is `NULL` in v1.
2. **Sprint 19 as the source of flow and inventory context.** Sprint 19 already
   enforces exact-period Production/Shipments matching, source isolation, PIT,
   region composition, and exact inventory links. Re-querying and recalculate
   these inputs would duplicate that logic. The cycle engine consumes its
   persisted snapshot and preserves the nested aggregate/inventory references.
3. **Capacity limitation.** Sprint 17 supports point capacity/utilization
   aggregates, so a compatible same-date utilization aggregate can supplement
   peak evidence. Sprint 17 rejects event aggregates; therefore announced and
   completed closures/additions are excluded in v1. Announced closures are
   never treated as removed capacity. Adding event evidence requires a
   separately specified event identity/effective-date contract.
4. **Conservative period continuity.** The stored period shape has no
   frequency code. Consecutive-cycle comparisons therefore require adjacent
   boundaries (`prior.period_end + 1 day == current.period_start`) and equal
   elapsed period duration. The engine does not infer monthly/quarterly
   frequency, annualize, interpolate, or bridge gaps. This may yield UNKNOWN
   for otherwise understandable calendar quarters of unequal day count; a
   future frequency-aware contract could relax this safely.
5. **No defaults for thresholds.** No empirical thresholds are introduced.
   Directional comparisons use strict Decimal sign/order comparisons and
   existing Sprint 19 categorical phases and Sprint 18 inventory categories.
   A caller supplies a versioned `confirmation_periods` policy; v1 requires
   at least two consecutive compatible periods for confirmed phase persistence.

## Domain vocabulary and result

`IndustryCyclePhase`: `UNKNOWN`, `CONTRACTION`, `TROUGH`, `EARLY_RECOVERY`,
`EXPANSION`, `PEAK`.

`IndustryCycleStatus`: `AVAILABLE`, `PARTIAL`, `INSUFFICIENT_DATA`.

`IndustryCycleConfirmation`: `CONFIRMED`, `TENTATIVE`, `UNKNOWN`.

`IndustryCycleConfig` is mandatory and contains positive config and
`transition_policy_version` integers, minimum regional coverage, minimum
evidence coverage, and positive `confirmation_periods` (at least 2). All
Decimal bounds are finite and within `[0, 1]`. There are no default config
instances or empirical numeric phase thresholds. The confirmation count is a
documented persistence policy, not a market-calibrated parameter.
The implementation supports transition policy version 1 and rejects unknown
policy versions rather than applying v1 rules under an unrecognized label.

The immutable append-only result records the target industry/sub-industry,
aggregate region, requested and actual contributing region sets, source,
unit/currency, exact period, `as_of`, `calculated_at`, phase and confirmation,
previous phase when derivable, transition and direction, persistence count,
component assessments, coverage/evidence coverage, null confidence, complete
versioned configuration, an explicit calculation version, selected and excluded input references, and explicit
unavailable/exclusion reasons. No phase score is persisted in v1.

Component results are a deterministic mapping for `DEMAND`, `PRODUCTION`,
`INVENTORY`, `BALANCE`, and optional `CAPACITY_PRESSURE`. Each records its
availability, status/value or categorical result, source period, and reason.
Decimal component values are retained as strings in the JSON snapshot to
preserve precision. `phase` stores the current candidate; `previous_phase`,
confirmation, transition, and direction are separate output fields.

## Inputs and cohort compatibility

The Application request requires `target_period_end`, `as_of`, explicit
constituent scope, industry and a complete versioned config. `source_id` may
be supplied; without it, multiple otherwise eligible current source cohorts
are an ambiguity error. Missing target-period data never falls back to a
latest period.

For the current Sprint 19 row, require a persisted ID, exact target period end,
valid non-`INSUFFICIENT_DATA` status, a non-null compatible flow pair,
`as_of <= request.as_of`, period end no later than the UTC cutoff date, and
included nested references with `available_at <= request.as_of`. Compare
industry/sub-industry, aggregate region ID/code, requested scope, actual
contributing regions, source, unit/currency, Sprint 19 config version, and
the nested production/shipments classification, aggregation policy/version,
and calculation-version signatures before using history. No current Region
Master traversal is allowed.

Historical Sprint 19 snapshots are eligible only when they satisfy the same
PIT and cohort rules. For comparisons, require exact adjacency and equal
elapsed duration. Select one snapshot per exact period deterministically by
`(as_of, id)` after PIT filtering. Select the latest exact target-period row
only after source ambiguity checks. A historical row from a different source,
classification, requested/actual scope, unit/currency, policy, calculation
version, or Sprint 19 config version is excluded with a reason; sources are
never blended.

Optional capacity-utilization evidence must be a persisted Sprint 17 aggregate
with exact `observation_date == target_period_end`, matching industry,
sub-industry, source, aggregate region, requested constituent IDs/codes,
actual measurement contributors, and classification signature. It must be
PIT eligible and have a valid percentage value. Utilization is supplemental;
it cannot establish a phase by itself. A value of 100% is the only saturation
boundary recognized in v1 because the existing Domain contract bounds the
percentage to `[0, 100]`; this boundary is used only with independent demand
and inventory evidence. Missing capacity is not zero and does not make an
otherwise classifiable phase unavailable.

## Components and directional facts

The Domain service derives only these facts from the selected S19 history:

- **Demand:** the persisted Sprint 19 shipment YoY value and categorical
  supply-demand phase. A negative value is weakening; non-negative is not by
  itself proof of recovery.
- **Production:** compare equal-duration adjacent-period Production values
  from compatible S19 references. Lower is adjusting downward, equal is
  stable, higher is increasing. A missing/non-positive previous value or
  incompatible period makes the comparison unavailable; there is no
  annualization.
- **Inventory:** reuse Sprint 19's copied Sprint 18 classification, trend,
  YoY and acceleration. Accumulation means `ACCUMULATION` or
  `RAPID_ACCUMULATION`. Normalization/easing means `DECELERATING`,
  `NORMALIZATION`, or `DRAWDOWN`, or a strictly lower inventory YoY than the
  adjacent compatible period. The engine does not recalculate inventory.
- **Balance:** reuse the stored Sprint 19 phase and flow-gap ratio. Never
  interpret production minus shipments as physical inventory change.
- **Capacity pressure:** optional same-date compatible utilization. Saturation
  is supporting evidence only, never a standalone peak rule.

Comparisons use raw Decimal values and do not convert units or currencies.
Persisted quantitative component values use `NUMERIC(38,12)`, are finite and
within 26 integer digits, and round half-even only at the persistence boundary.
Decimal arithmetic failures become `DomainValidationError`.

## Phase rules

Rules are evaluated in this order. An unmet precondition, contradiction, or
missing required fact gives `UNKNOWN`; later rules cannot fill missing data.
Every classified phase requires multiple dimensions. Confirmation is based on
the explicit `confirmation_periods` count of consecutive compatible
observations; a one-period condition is at most `TENTATIVE`.

Before applying the phase rules, coverage below `minimum_coverage` or evidence
coverage below `minimum_evidence_coverage` forces `UNKNOWN`.

| Phase | Necessary evidence and safeguards |
| --- | --- |
| `PEAK` | To enter `PEAK`, the previous compatible period's candidate is `EXPANSION`; to persist in `PEAK`, the previous candidate may be `PEAK`. Current persisted supply-demand is `DEMAND_SLOWDOWN` or `OVERSUPPLY`; shipment YoY is strictly lower than in the previous period; and inventory is accumulating or same-date utilization is exactly 100%. Demand deterioration plus an independent inventory/capacity-pressure fact is required. High utilization, high production, or an S19 phase label alone cannot establish a peak. |
| `CONTRACTION` | Current Sprint 19 phase is `DEMAND_SLOWDOWN` or `OVERSUPPLY`, and at least one independent supply/inventory condition is present: production declined from the equal-duration adjacent period, or inventory is accumulating. A negative shipment YoY alone is insufficient. |
| `TROUGH` | A compatible `CONTRACTION` candidate occurs within the preceding `confirmation_periods` compatible periods; current demand/supply balance is `BALANCED` or `DEMAND_RECOVERY`; shipment YoY is not lower than the previous period; production has stopped declining (current production is at least the previous comparable value); and inventory is easing. A low inventory or production level alone never indicates a trough. |
| `EARLY_RECOVERY` | Current Sprint 19 phase is `DEMAND_RECOVERY`; shipment YoY is non-negative and strictly improving relative to the previous compatible period; inventory is easing; and production is stable or increasing. Requiring both period-to-period improvement and cross-dimension inventory/supply support prevents a single temporary change from confirming recovery. |
| `EXPANSION` | Current and previous compatible Sprint 19 phases are both `EXPANSION`; shipment YoY is positive in both and not lower in the current period; production is stable or increasing; and inventory is not accumulating. This requires persistent demand and supply support. |
| `UNKNOWN` | No rule above is fully supported, required history is absent, coverage is insufficient, evidence conflicts, compatibility fails, or source selection is ambiguous. |

Peak is tested before contraction because a confirmed move from prior
expansion into deterioration with pressure is a peak transition. Trough is
tested before early recovery because the prior-contraction stabilization rule
is more specific. Contradictions include an S19 `EXPANSION` phase paired with
negative shipment YoY, `DEMAND_RECOVERY` paired with rapid inventory
accumulation and falling production, incompatible direction facts, or a
non-comparable historical period. Contradictory cases are UNKNOWN, never
resolved by arbitrary precedence.

## Confirmation, transitions, and status

The current candidate is the phase whose rules match and is `UNKNOWN` if no
rule matches. The pure service evaluates the eligible S19 series in
chronological order under the same request config, deriving each historical
candidate from only that period and its earlier compatible inputs. It never
uses a later Sprint 20 result as an input. `persistence_periods` counts the
consecutive compatible periods ending at the target for which that same phase
rule is supported. `confirmation_periods` is required and at least two; the
candidate is `CONFIRMED` only after that many periods, otherwise it is
`TENTATIVE`. The result's `phase` is the candidate so tentative assessments
remain explicit; `confirmation` prevents clients from treating them as
established.

`previous_phase` is the derived candidate for the immediately preceding
compatible period. A phase label difference alone never marks a transition
confirmed. `transition` is confirmed only when the transition is one step in
the versioned order
`CONTRACTION -> TROUGH -> EARLY_RECOVERY -> EXPANSION -> PEAK -> CONTRACTION`
and the target candidate is confirmed by the independent evidence rules above.
Otherwise it is tentative or unknown. Direction is `IMPROVING` for the first
three forward transitions, `DETERIORATING` for `EXPANSION -> PEAK` and
`PEAK -> CONTRACTION`, `STABLE` for no phase change, and `UNKNOWN` when the
comparison is unavailable or skips a phase. This is a descriptive transition
policy, not a forecast.

Coverage is the current S19 regional coverage. Evidence coverage is the
fraction of three required domains available: current balance/flow, adjacent
history with the required comparison values, and classified inventory
context. The optional
capacity context is audited separately and does not increase evidence
coverage. Status is `INSUFFICIENT_DATA` when current S19 data is missing or
invalid, coverage is unknown, or current coverage is below config minimum;
`AVAILABLE` when a non-UNKNOWN phase is `CONFIRMED` and all required evidence
and coverage are complete; otherwise a usable but tentative, UNKNOWN, or
partially covered assessment is `PARTIAL`. Confidence is null in v1.

## Point-in-time and persistence

All reads share one UTC-normalized `as_of`. Require Sprint 19 snapshot
`as_of <= as_of`, nested selected references `available_at <= as_of`, and
target period end no later than the UTC date of `as_of`. Capacity aggregate
availability follows the same rule. `collected_at` is never used. Future and
incompatible rows are excluded with audit reasons. Historical cycle snapshot
selection itself also requires its `as_of <= request.as_of`. Recalculation
appends a new result; no prior snapshot or upstream record is updated or
deleted. The repository flushes only and the caller owns commit/rollback.

Migration is additive and points to the current Alembic head. It adds
`industry_cycle_snapshots`, `industry_cycle_inputs`, and
`industry_cycle_scopes`. Snapshot component/config/reason structures use JSON
with Decimal values serialized as strings. Input rows link exactly one
Sprint 19 supply-demand snapshot, Sprint 17 aggregate, or Sprint 18 inventory
snapshot and preserve role, eligibility, availability, and exclusion reason.
Requested and actual scopes are separate ordered rows. Foreign keys use
RESTRICT; downgrade removes only these Sprint 20 tables.

## Test requirements

Unit tests cover every rule and boundary, transition ordering, persistence
confirmation, insufficient and contradictory evidence, optional capacity
support, Decimal precision/overflow, and deterministic candidate selection.
SQLite integration tests cover PIT source/scope matching, capacity
compatibility, round-trip and audit reconstruction, append-only recalculation,
rollback, migration upgrade/downgrade, and preservation of Sprint 15–19
records. Tests must prove no future input or collected timestamp is used and
no phase is inferred from one indicator.

## Known limitations

There is no industry-specific empirical calibration or backtesting; phase
labels are descriptive. No score, confidence, seasonality adjustment,
forecast, unit/currency conversion, frequency inference, interpolation,
Orders/Sales fallback, raw observation aggregation, company allocation, or
automated event identity is included. V1's strict equal-duration adjacency
can make transitions unavailable for irregular or unequal-length calendar
periods. Capacity events are not consumable until upstream event aggregation
and event effective-time semantics are specified. Cycle snapshots are
reproducible only with their recorded input IDs/configuration and visible PIT
history.
