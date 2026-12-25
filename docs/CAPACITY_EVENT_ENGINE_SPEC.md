# Capacity Event & Effective Capacity Engine v1.6

- Project: CycleScope
- Sprint: 22
- Status: Formal design baseline — v1.6 empty-manifest and strict integer-ID clarifications; implementation HOLD until accepted
- Decision: Facility is the canonical capacity aggregation unit.
- Baseline: repository state reviewed at `bd45b8e`
- Dependencies: Sprint 15 Industry Signal Data Foundation; Sprint 16 Classification & Region Master; Sprint 17 Industry Signal Aggregation; Sprint 19 Industry Supply & Demand; Sprint 20 Industry Cycle Analysis; Sprint 21 Industry Cycle Calibration.

## 1. Purpose

Sprint 22 introduces a facility-aware capacity data foundation and a deterministic engine that reconstructs capacity states from explicit facility baselines and point-in-time capacity events.

The engine answers:
- Which physical facility does a capacity observation or event describe?
- What was the facility's capacity at a requested effective date, using only information available at a requested `as_of`?
- How much capacity was added, retired, suspended, restarted, or otherwise changed?
- Which facility-level capacity records can safely be aggregated without mixing units, products, processes, periods, or overlapping scopes?

The engine is descriptive infrastructure. It is not a price forecast, investment signal, company valuation, or recommendation.

## 2. Binding architecture decisions

### 2.1 Facility is the canonical unit

A `Facility` is a physical industrial production or extraction site that can be independently identified and whose capacity can be measured. Examples include a semiconductor fab, chemical plant, steel mill, smelter, mine, refinery, LNG terminal, or shipyard.

A company is not a facility. A company may operate multiple facilities; a facility may have historical operator changes. A facility is not a production line. Production lines may be recorded as descriptive metadata in a later extension, but Sprint 22 v1 does not require line-level IDs and does not sum line-level capacity.

### 2.2 Stable identity

`facility_id` is an internally generated, immutable primary key. It is never derived from a facility name, ticker, address string, or provider ID.

Facility matching must not rely on name-only fuzzy matching. Source-specific facility identifiers are stored as external identifiers and are unique only within their source/namespace scope. Names, aliases, coordinates, address, operator, facility type, and industry classification are matching evidence, not individually sufficient identity keys.

Automatic matching is allowed only for an exact, unambiguous external identifier in the same source namespace. Other candidate matches must be returned for review; ambiguous records must not be merged automatically. A new facility may be created with an unresolved-identity flag when evidence is insufficient, but it must not enter company/industry capacity aggregation until its required classification and scope are resolved.

A rename, ticker change, or operator change does not create a new facility. A genuinely different physical site does. A relocation to a distinct physical site creates a new facility and may be linked to the predecessor/successor through an explicit relationship; it must not silently reuse the old identity.

### 2.3 Facility ownership and operation

Facility records distinguish:
- `operator_company_id`: current/known operating company, nullable when unknown.
- `owner_company_id`: current/known owner, nullable when unknown.
- `industry_id`, optional `sub_industry_id`, `region_id`, and normalized `region_code` on the facility master are descriptive current-state convenience fields only. Historical calculations and roll-ups must use the bitemporal classification history defined in §15.1.

Operator and owner relationships are time-sensitive facts. V1 stores effective-dated relationship records or immutable relationship revisions; it must not overwrite historical attribution. Company aggregation requires an explicit `OPERATOR` or `OWNER` attribution policy on every request; no implicit default is permitted. The selected policy and effective-dated relationship revision must be recorded. These rules are detailed in §15.5.

### 2.4 Capacity aggregation grain

The canonical facility capacity series key is:

`facility_id × product/process × capacity_metric × unit × currency(if applicable)`

Each observation additionally carries:
- `observation_date` (the effective state date);
- `available_at` and `collected_at`;
- source and source-scoped revision;
- classification and region references;
- status and explicit missing/unavailable reason.

The database may store more than one metric for the same facility/product/process. It must not combine different metrics, units, currencies, product/process definitions, or incompatible periods.

### 2.5 Capacity concepts

The following metrics are distinct and must never be silently substituted:

- `NAMEPLATE_CAPACITY`: rated/design capacity under stated operating assumptions.
- `OPERATIONAL_CAPACITY`: capacity currently available for production, after known outages and constraints.
- `EFFECTIVE_CAPACITY`: reconstructed capacity for the requested effective date from a valid baseline and eligible events.
- `ACTUAL_PRODUCTION`: realized output; not a capacity metric.
- `CAPACITY_UTILIZATION`: actual production divided by a compatible capacity denominator, represented as a separate percentage measure.

A source-reported operational figure is not automatically equivalent to a reconstructed effective capacity. Store the measurement method and source metric. No implicit conversion between nameplate and operational/effective capacity.

## 3. Scope

### In scope

- Facility master and source-scoped external identity mapping.
- Effective-dated facility operator/owner attribution.
- Facility-level capacity baseline observations.
- Facility-level capacity event records and revisions.
- Event lifecycle and effective-date semantics.
- Deterministic effective-capacity reconstruction.
- Facility-level snapshots with complete input provenance.
- Safe company, regional, and industry roll-up of facility snapshots.
- PIT filtering, ambiguity handling, append-only persistence, migration, tests, and documentation.

### Out of scope

- Production-line-level capacity aggregation.
- Automated web scraping or live provider integrations.
- Fuzzy automatic facility merges.
- Forecasting planned capacity before it becomes effective.
- Inferred capacity baselines where no explicit baseline exists.
- Unit/currency conversion or product equivalence conversion.
- Automatic allocation of a multi-product facility's shared capacity.
- Facility-level utilization calculation or inference (deferred to a future input-contract design).
- Estimating utilization from unrelated production data.
- Capacity-weighted cycle scores or investment recommendations.
- Changes to existing Sprint 15 observations or Sprint 17–21 calculations.

## 4. Domain model

### 4.1 Facility

Required fields:
- `id`
- `canonical_name`
- `country_code`
- `region_id` and `region_code` as optional current-state convenience fields
- `facility_type`
- optional current `industry_id` / `sub_industry_id` convenience fields; never use these for historical PIT roll-up selection
- optional coordinates and normalized address
- identity status (`VERIFIED`, `PROVISIONAL`, `NEEDS_REVIEW`, `INACTIVE`)
- created/updated audit timestamps

Optional descriptive fields include local-language name, website, capacity notes, and aliases. Aliases must be separate values with provenance and validity where practical.

A facility must have a stable internal ID. `canonical_name` is descriptive and mutable through revision/history, not an identity key. Industry/sub-industry/region master fields are convenience current-state values only; historical selection uses §15.1.

### 4.2 Facility external identifiers

A source identity mapping contains:
- `facility_id`
- `source_id`
- `namespace`
- `external_facility_id`
- source-reported name
- first/last observed dates
- `available_at`, `collected_at`
- revision number and mapping status

Uniqueness is `(source_id, namespace, external_facility_id)` for an active mapping revision. If a source reuses an external ID, the mapping must be effective-dated and reviewed; the system must not attach it to two simultaneously active facilities.

### 4.3 Product/process

Use controlled, stable internal codes for the capacity-bearing product or process. Examples: crude steel, hot-rolled coil, alumina, lithium carbonate, wafer starts at a specified wafer diameter, ethylene, crude oil, LNG liquefaction.

Product/process identity must be explicit. Free-text labels are retained as source descriptions but are not aggregation keys. If a source does not identify the product/process sufficiently, preserve the source record but mark it ineligible for roll-up.

### 4.4 Capacity metric and unit

Metric codes are controlled. V1 supports at minimum `NAMEPLATE_CAPACITY`, `OPERATIONAL_CAPACITY`, and `EFFECTIVE_CAPACITY`. Unit codes must be explicit and dimensionally meaningful, e.g. `TONNE_PER_YEAR`, `THOUSAND_TONNE_PER_YEAR`, `BARREL_PER_DAY`, `WAFER_STARTS_PER_MONTH`, `TEU`, `VESSELS`, `MW`. `PERCENTAGE` is reserved for utilization, not capacity amount.

No implicit scaling is applied. `TONNE_PER_YEAR` and `THOUSAND_TONNE_PER_YEAR` are incompatible until a separately versioned conversion policy is introduced. Capacity values are finite `Decimal` values validated against `NUMERIC(38,12)` at persistence boundaries. Negative capacity is invalid; zero may be valid only when the source explicitly reports a zero state or an event leaves zero capacity.

### 4.5 Capacity baseline

A baseline is an explicit facility capacity state at an effective date. It contains:
- facility/product/process/metric/unit key;
- baseline value;
- `effective_from`;
- source and source-scoped revision;
- `available_at`, `collected_at`;
- measurement method and evidence reference;
- optional `effective_to` when the source explicitly bounds validity.

A baseline is not inferred from a later event. If no eligible baseline exists for the requested effective date, the engine returns `UNAVAILABLE` with a reason and does not calculate an absolute capacity from deltas alone.

Overlapping baselines for the same series key and effective interval are ambiguous unless source selection and revision rules yield exactly one eligible baseline. Baselines from different providers are never summed or averaged.

## 5. Capacity event contract

### 5.1 Event semantics

A capacity event describes a discrete change to one facility's capacity series. It must reference one `facility_id` and one product/process/metric/unit key. A single real-world project affecting multiple products or facilities is represented by multiple explicitly linked event records, not by an implicit multi-facility event.

V1 event types:
- `CAPACITY_ADDITION`: positive capacity commissioned/added.
- `CAPACITY_EXPANSION`: positive incremental capacity from an existing facility.
- `CAPACITY_RETIREMENT`: permanent negative capacity change.
- `CAPACITY_SUSPENSION`: temporary unavailable capacity.
- `CAPACITY_RESTART`: restoration of previously suspended capacity.
- `CAPACITY_REDUCTION`: permanent or indefinite negative change when the source does not distinguish retirement.
- `CAPACITY_CORRECTION`: source correction represented as a new revision, not a business change.

Event lifecycle status:
- `ANNOUNCED`
- `IN_PROGRESS`
- `COMPLETED`
- `CANCELLED`
- `POSTPONED`
- `UNKNOWN`

Only completed events with a valid actual effective date affect historical effective capacity in v1. Announced/in-progress/postponed/cancelled events are retained for pipeline visibility and scenario context but do not alter effective capacity. An announced event must never be treated as installed or removed capacity.

### 5.2 Event time fields

Keep the following timestamps/dates separate:
- `announced_at`: when the event was publicly announced.
- `planned_effective_date`: expected operational date from the source.
- `actual_effective_date`: date the capacity change became effective.
- `available_at`: when this event information/revision became available to the system/user.
- `collected_at`: when CycleScope collected it.

For completed events, `actual_effective_date` is mandatory. `available_at` must be timezone-aware and normalized to UTC. `collected_at` is audit metadata only. A record is PIT-visible only if `available_at <= as_of`.

### 5.3 Quantity and sign

Store `capacity_delta` as a non-negative magnitude and `direction` as `ADD` or `REMOVE`; do not encode sign ambiguously in both fields. For suspension/restart, store the affected capacity quantity. An event with unknown quantity may be retained but cannot change a numeric effective-capacity result.

A `CAPACITY_CORRECTION` does not apply as a delta. It supersedes/corrects a prior event revision through explicit source-scoped revision lineage. The original row remains immutable.

### 5.4 Duplicate and identity controls

A source event identity is source-scoped. Natural idempotency key: `(source_id, external_event_id, revision_number)`. If no external event ID exists, the importer must use a deterministic source-record fingerprint plus a reviewable duplicate status; it must not deduplicate solely by facility/date/quantity because distinct projects can share those values.

Cross-source reports of the same real-world event remain separate evidence records unless a reviewed cross-source event identity link is supplied. The engine must not sum duplicate reports as separate changes. A canonical event may have multiple source evidence records; one selected evidence revision is used for a calculation and all excluded candidates are audited.

## 6. Effective capacity calculation

### 6.1 Request

The calculation request requires:
- facility ID;
- product/process code;
- metric code;
- unit code;
- effective target date;
- timezone-aware UTC-normalized `as_of`;
- explicit source selection when multiple eligible source cohorts exist;
- calculation version and policy version.

### 6.2 Eligibility

A baseline/event is eligible only when:
1. `available_at <= as_of`;
2. its effective date is not after the requested target date for completed state reconstruction;
3. source and revision are selected after PIT filtering;
4. facility, product/process, metric, and unit match exactly;
5. identity and facility classification are sufficiently resolved;
6. event lifecycle is `COMPLETED` with `actual_effective_date` for events applied to effective capacity.

`collected_at` never determines historical visibility. Future-known events are excluded from a historical `as_of` even if their effective date is earlier.

### 6.3 Formula

For one facility series:

`effective_capacity(target_date) = baseline_capacity + sum(eligible additions) - sum(eligible permanent removals) - sum(eligible suspensions) + sum(eligible restarts)`

The event terms include only one selected canonical evidence record per real-world event and only events whose `actual_effective_date <= target_date`.

The formula is applied to one metric series and one unit. The event's sign/direction is validated against event type. A restart cannot exceed the currently suspended quantity; a suspension cannot make available capacity negative; a removal cannot make the reconstructed capacity negative. Invalid sequences produce a domain validation failure or an explicit unavailable result; they are not clamped to zero.

Suspension is temporary operational unavailability and therefore affects `OPERATIONAL_CAPACITY`/`EFFECTIVE_CAPACITY`, not `NAMEPLATE_CAPACITY`. Permanent additions/retirements may affect nameplate and operational/effective capacity only when the event explicitly identifies the affected metric. V1 does not infer metric propagation. Event-to-metric applicability is explicit.

If an event does not specify enough information to determine its impact on the requested metric, it is excluded with a reason. Do not silently assume that a nameplate addition changes operational capacity on the same date.

### 6.4 Baseline and event revision selection

Filter by `available_at <= as_of` first. Then select the highest eligible revision within each source-scoped natural event/baseline key, using deterministic tie-breaks `(revision_number, available_at, id)`. Source selection is explicit; cross-source consensus is not defined.

If two selected records represent the same canonical event, use the canonical event link to select one evidence record according to an explicit source policy. Without a policy or explicit source selection, return ambiguity rather than double-count.

### 6.5 Status and reasons

- `AVAILABLE`: one valid baseline and all applicable event effects are resolved.
- `PARTIAL`: a usable baseline exists but one or more potentially relevant events have unknown quantity or unresolved evidence; numeric result may be withheld if the unknown event could materially change it.
- `UNAVAILABLE`: no eligible baseline or no compatible series.
- `INSUFFICIENT_DATA`: invalid/contradictory event sequence or required evidence below an explicit caller-supplied gate.

Missing is not zero. A missing baseline cannot be replaced by zero. A missing event quantity cannot be replaced by zero.

## 7. Aggregation and roll-up

### 7.1 Facility first

Facility is the only canonical aggregation unit in v1. All effective-capacity calculations are completed and persisted per facility before any higher-level roll-up.

The facility series key remains exact across aggregation:
`product/process + metric + unit + effective date + as_of + source policy + calculation version`.

### 7.2 Company roll-up

Company capacity is the sum of eligible facility snapshots only when:
- each facility is assigned to the same company under the explicitly selected attribution policy (`OPERATOR` or `OWNER`);
- all snapshots share product/process, metric, unit, target date, `as_of`, source policy, and calculation version;
- facility IDs are unique in the contributor set;
- no facility is included twice through aliases, joint ventures, subsidiaries, or overlapping company scopes;
- coverage denominator, if used, is explicit.

Company aggregation does not multiply capacity by revenue exposure. It does not add the capacities of a parent company and its subsidiary when both scopes include the same facility.

### 7.3 Regional and industry roll-up

Regional and industry aggregates use explicit facility contributor sets. Current Region Master relationships are not traversed to infer historical membership. Requested and actual contributor sets are stored separately, including facilities with missing data.

Only facilities with matching industry/sub-industry, product/process, metric, unit, target date, `as_of`, classification cohort, source policy, and calculation version can be combined. Geographic containment and economic `MEMBER_OF` semantics remain distinct. No implicit country-to-region inference.

A region/industry aggregate must reject overlapping scopes or duplicate facility contributors. If non-overlap cannot be proven, aggregation is rejected. Missing facilities remain in requested scope and affect coverage only when an explicit expected denominator is supplied.

### 7.4 Utilization — deferred

Sprint 22 does not calculate facility-level utilization. The existing Sprint 15 production observations are regional-scope and Sprint 17 utilization aggregates are percentage aggregates, not facility production inputs. Sprint 20 utilization remains read-only and its existing selection conditions are unchanged. A facility production input contract and utilization formula require a separate future design; see §15.2.

## 8. Point-in-time, provenance, and reproducibility

Every facility snapshot stores:
- request `as_of`, effective target date, and `calculated_at`;
- resolved `source_policy_id` and immutable policy payload/version;
- selected classification revision references when uniquely resolvable, otherwise explicit unresolved markers;
- facility and series identity;
- baseline ID and source/revision;
- selected event IDs, revisions, event dates, quantities, and source references;
- excluded event/baseline candidates with explicit reasons;
- full policy/config snapshot and calculation version;
- status, value, unit, and unavailable reasons;
- requested and actual contributor identities for roll-ups.

All instants are UTC-aware. `available_at` controls PIT visibility. `collected_at` is audit-only. Recalculation appends a new snapshot; prior observations, events, and snapshots are never updated/deleted through repository contracts.

## 9. Integration with existing Sprint 15–21

- Sprint 15 remains the generic observation foundation. Its existing `CAPACITY` point observations are not reinterpreted as facility baselines unless an explicit facility link and compatible metric metadata are provided.
- Sprint 15 event signal records remain historical source observations; Sprint 22 introduces a normalized facility event model with effective-time semantics. No automatic backfill or identity inference.
- Sprint 17 aggregation remains unchanged. Sprint 22 persists facility snapshots and facility-derived roll-ups only in Sprint 22-owned tables. No Sprint 17 adapter or compatible aggregate input contract is implemented in this sprint; any future connection requires a separate versioned design.
- Sprint 19/20/21 remain read-only consumers and are not modified in this sprint. Sprint 20 optional utilization remains usable only if an exact compatible aggregate exists; Sprint 22 does not relax its cohort rules.
- Existing source, classification, region, PIT, Decimal, append-only, and caller-owned transaction conventions are preserved.

## 10. Persistence design

Proposed additive tables (final names may follow repository naming conventions, but semantic boundaries are mandatory):

1. `facilities`
2. `facility_external_identifiers`
3. `facility_company_relationships` (effective-dated operator/owner)
4. `facility_classification_history` (bitemporal industry/sub-industry/region assignments)
5. `capacity_products` or reuse an existing controlled product/process master if present
6. `facility_capacity_baselines`
7. `facility_capacity_events`
8. `facility_capacity_snapshots`
9. `facility_capacity_snapshot_inputs`
10. `facility_capacity_aggregates`
11. `facility_capacity_aggregate_scopes` (one row per aggregate calculation/scope header)
12. `facility_capacity_aggregate_scope_members` (one row per requested facility, including included and excluded members)
13. `facility_revisions` (immutable descriptive facility revisions)
14. `facility_capacity_source_policies` (immutable, versioned Sprint 22 source-policy master)

`facility_capacity_aggregate_scopes` is the aggregate-scope header and stores target date, `as_of`, requested scope type/ID, policy IDs/hashes, attribution policy where relevant, calculation version, and aggregate status/value. `facility_capacity_aggregate_scope_members` is the authoritative contributor/exclusion ledger. It stores `aggregate_scope_id`, `facility_id`, `membership_status` (`INCLUDED`/`EXCLUDED`), `exclusion_reason_code` and detail, `facility_capacity_snapshot_id` (nullable only when no eligible snapshot exists), selected classification revision IDs for industry/sub-industry/region, selected company relationship revision ID for company roll-ups, and the exact amount/unit/currency contributed when included. A facility requested but excluded must still have a member row. Enforce at most one member row per `(aggregate_scope_id, facility_id)`. The aggregate must be reproducible from these member rows and referenced immutable snapshots; do not store a second competing contributor list in JSON.

`facility_revisions` stores immutable descriptive state (`facility_id`, revision number, canonical name, country, facility type, address/coordinates and other mutable descriptive attributes, `available_at`, `collected_at`, status, optional `supersedes_revision_id`). The `facilities` row is an identity shell only: immutable ID and creation audit fields. Do not update canonical name or mutable descriptive fields in place.

`facility_capacity_source_policies` is a Sprint 22-owned immutable master, not a reuse of Sprint 17 aggregation policy. It stores surrogate `id`, stable `policy_code`, `version`, canonical JSON payload, canonical payload SHA-256, creation/availability timestamps, and status. Unique `(policy_code, version)` and unique `(policy_code, payload_hash)` constraints apply. `source_policy_id` on requests/snapshots is a FK to this table; persist the payload hash as well. Policy rows are append-only. A policy edit creates a new version/row; historical snapshots retain their FK and hash. The payload supplied by a caller must canonicalize to the stored hash or the request is rejected.

Use integer surrogate primary keys consistent with the existing database. Foreign keys use `RESTRICT` for historical lineage. Natural-key uniqueness must account for nullable sub-industry and date fields with partial indexes where required by SQLite. JSON snapshots may store canonical config/reason structures, but exact upstream IDs must be FK-backed where feasible.

Repositories expose create/read operations only for immutable observations, events, snapshots, policy versions, and facility revisions. `facilities` is an identity shell; mutable descriptive attributes are stored only in `facility_revisions`. Repositories flush only and never commit. The caller owns transaction boundaries.

Migration must be additive from the actual current Alembic head. It must not edit migrations `0001`–`0029`, delete/rewrite existing data, or silently backfill facility IDs. Downgrade removes only Sprint 22 objects and must respect RESTRICT dependencies.

## 11. Validation rules

- Facility canonical name and country are required; industry classification and geographic region are required before industry/region aggregation.
- `sub_industry_id` must belong to `industry_id`.
- External identifiers are unique within source/namespace and effective mapping interval.
- Capacity values and deltas are finite Decimal; capacity is non-negative; event direction and type are consistent.
- Completed events require actual effective date.
- Non-completed events cannot affect effective-capacity state.
- Event effective date cannot precede the facility's valid existence date where that date is known.
- Currency is required only for monetary units; physical capacity units forbid currency. The canonical series key and all uniqueness/roll-up comparisons include `currency_key`: ISO 4217 currency code for monetary units, empty-string sentinel for non-monetary units; `currency_code` itself remains NULL for non-monetary units.
- Baseline/event product, process, metric, and unit must match exactly.
- A series cannot have overlapping selected baselines.
- Event application cannot create negative effective or suspended capacity.
- Every persisted result must retain exact input IDs and explicit exclusions.

## 12. Testing requirements

### Domain unit tests
- stable facility identity independent of name/alias/operator changes;
- exact source-scoped external-ID match and ambiguous-match rejection;
- event lifecycle: announced/in-progress/cancelled/postponed do not affect state;
- completed event requires actual effective date;
- baseline plus addition, expansion, retirement, suspension, and restart;
- event effective-date boundary and PIT `available_at` boundary;
- correction/revision selection and cross-source ambiguity;
- unknown event quantity and missing baseline behavior;
- no negative capacity; suspension/restart sequence constraints;
- product/process/metric/unit mismatch rejection;
- Decimal precision, quantization, and overflow;
- deterministic contributor ordering and hash.

### SQLite integration tests
- additive migration upgrade/downgrade from current head;
- all new FK and uniqueness constraints;
- append-only event/baseline/snapshot behavior;
- transaction rollback removes parent and children together;
- historical `as_of` excludes later-known revisions;
- operator/owner attribution and effective-date changes;
- company/region/industry roll-up prevents duplicate facility IDs;
- requested versus actual facility scope round-trip;
- no changes to Sprint 15–21 records or behavior.

## 13. Acceptance criteria

Sprint 22 is complete only when:
1. Facility identity is stable and ambiguous identity is never auto-merged.
2. Capacity baseline and event data are stored with explicit source, revision, availability, and effective dates.
3. Effective capacity is calculated only from a valid baseline and completed, PIT-visible events.
4. Facility-level snapshots are reproducible from immutable input references.
5. Higher-level roll-ups enforce exact compatibility and deduplicate facility IDs.
6. No unit, currency, product, metric, or period conversion is inferred.
7. Existing Sprint 15–21 contracts and persisted records remain unchanged.
8. All unit/integration tests and quality gates pass.
9. Architecture, database design, roadmap, and this specification are updated.
10. No investment signal or recommendation is emitted.

## 14. Known limitations and future work

V1 does not model production lines, facility-level shared capacity allocation across products, probabilistic identity resolution, event confidence calibration, source consensus, planned-capacity scenarios, unit conversion, or seasonality. A future version may add line-level decomposition only when source coverage supports it and the line-to-facility relationship prevents double counting.

---

## 15. Sprint 22 v1.1 implementation clarifications (authoritative)

This section resolves the pre-implementation review findings. Where this section conflicts with an earlier v1 paragraph, **Section 15 takes precedence**.

### 15.1 Effective-dated facility classification and geography (P1)

`industry_id`, `sub_industry_id`, `region_id`, and `region_code` are not authoritative mutable attributes for historical calculation. They are versioned classification facts with:
- `facility_id`;
- classification dimension (`INDUSTRY`, `SUB_INDUSTRY`, `REGION`);
- assigned value/reference;
- `effective_from` inclusive and `effective_to` exclusive (nullable open end);
- `available_at` and `collected_at`;
- source/provenance, revision, and status.

Classification selection is bitemporal: for a snapshot with `target_date` and `as_of`, select the classification revision whose effective interval contains `target_date` and whose `available_at <= as_of`; apply revision selection only after PIT filtering. If the result is missing or ambiguous, the facility capacity snapshot remains valid, but the corresponding industry/region roll-up must exclude the facility with a recorded reason. Do not substitute today's classification for a historical date.

Facility-level capacity reconstruction does **not** require industry, sub-industry, or region classification. The snapshot stores selected classification reference IDs when uniquely resolvable, otherwise explicit null/unresolved status. Roll-ups resolve and validate classification independently using the snapshot's target date and `as_of`. Persist the selected immutable classification revision IDs (or immutable classification cohort reference) in every roll-up scope so that the same PIT inputs reproduce the same membership.

### 15.2 Utilization is excluded from Sprint 22 (P1)

Sprint 22 does not calculate, infer, import, or persist facility-level `CAPACITY_UTILIZATION`. The current Sprint 15 production observations are regional-scope and do not satisfy a facility production input contract. Sprint 17 utilization aggregates are not facility production inputs. No interpolation, allocation, proxy, or inference from regional production is permitted.

Sprint 20's existing utilization behavior remains read-only and unchanged. Its current compatibility and cohort selection conditions must not be relaxed. Any future facility utilization feature requires a separate design defining facility-level production observations, product/process and unit, period basis, PIT availability, facility identity, source selection, and denominator compatibility. The ratio formula in §7.4 is therefore deferred and is not an implementation requirement for Sprint 22.

### 15.3 Baseline and event source policy (P1)

Every calculation request must carry a versioned `source_policy_id` and a fully resolved source policy payload. The policy separately records:
- `baseline_source_id` (exactly one source);
- `event_source_mode` (`SAME_AS_BASELINE` or `EXPLICIT_ALLOWLIST`);
- when `EXPLICIT_ALLOWLIST` is selected, the ordered `event_source_ids` and deterministic source-priority rule;
- canonical-event deduplication/reconciliation policy and version.

Default and safe mode is `SAME_AS_BASELINE`: the baseline and all applied events must come from the same source. A calculation must not silently mix a baseline from one provider with events from another.

Cross-source event evidence is permitted only when the caller explicitly selects `EXPLICIT_ALLOWLIST`, names every permitted source, and the policy version defines deterministic event-level source precedence and canonical duplicate resolution. This does not permit summing duplicate reports. For a canonical event, select one authoritative revision/evidence record under the policy; retain all competing eligible evidence as excluded inputs with reasons. If evidence cannot be reconciled to one canonical event or a deterministic authoritative record, reject the calculation as ambiguous.

The resolved source policy, baseline source, each applied event source, excluded competing source evidence, and policy version must be persisted in the request/snapshot and audit inputs. Source selection is applied after `available_at <= as_of` filtering and before canonical event deduplication. Baseline and event source policy must never be inferred from whichever rows happen to be returned by a query.

### 15.4 Historical target date and PIT cutoff (P1)

Sprint 22 v1 is a historical/as-known reconstruction engine, not a future scenario engine. Require:

`target_date <= UTC_DATE(as_of)`

`as_of` must be timezone-aware and normalized to UTC before deriving `UTC_DATE(as_of)`. A target date later than this cutoff is a validation error; it must not return a forecast or apply planned events. Events are eligible only when `available_at <= as_of`, `status = COMPLETED`, and `actual_effective_date <= target_date`.

### 15.5 Company attribution policy is mandatory (P1)

Company roll-up requests must explicitly provide `attribution_policy = OPERATOR` or `OWNER`. There is no implicit default in the domain service, application use case, persistence layer, or API. Missing policy is a validation error. The selected policy and the effective-dated relationship revision used for every facility are persisted in the aggregate and contributor audit. OPERATOR and OWNER results are separate cohorts and must never be combined.

### 15.6 Baseline interval and selection rules

Baseline validity uses a half-open interval: `effective_from <= target_date < effective_to`; null `effective_to` means unbounded. A baseline with `effective_from` after `target_date` is ineligible.

After PIT filtering and source-policy filtering, select the eligible baseline with the greatest `effective_from` not later than `target_date`. For that exact start date and source-scoped baseline natural key, select the highest valid revision visible at `as_of`. If two distinct baseline records remain eligible at the same latest `effective_from` after revision selection, the series is ambiguous and calculation must fail explicitly. Do not average, sum, or choose by insertion order. Any overlap that is not resolved by the above deterministic rule is a data-quality error.

### 15.7 Event correction and replacement lineage

A correction must identify the exact event revision it supersedes through `supersedes_event_revision_id` (FK to the replaced revision) and retain the stable `canonical_event_id`. A correction is a new append-only revision; it never mutates the replaced row. For each canonical event, first PIT-filter revisions, then follow explicit supersession lineage and select the unique latest non-superseded revision visible at `as_of`. Branching supersession chains, cycles, missing targets, or multiple surviving revisions are errors. A correction that changes event identity must be represented as cancellation/retraction of the old canonical event plus a separately identified new event, not by silently reusing the old identity.

### 15.8 Suspension, partial restart, and event ordering

Suspensions are tracked as separate outstanding suspended-capacity balances keyed by the originating suspension event. A suspension must have a strictly positive quantity no greater than currently active capacity. It decreases active effective capacity and increases that suspension event's outstanding suspended balance.

A restart must reference one specific prior suspension via `reverses_event_id`; its quantity must be strictly positive and no greater than the outstanding balance for that suspension. Partial restart is allowed. It decreases that suspension's outstanding balance and increases active effective capacity by the same quantity. Multiple independent suspensions may coexist and must be tracked separately; a restart cannot consume another suspension's balance. A suspension with a zero outstanding balance is fully restarted.

Permanent retirement/reduction may remove only currently active capacity; it cannot implicitly consume suspended balance. A restart cannot exceed its referenced suspension balance, and a suspension cannot exceed active capacity at the point it is applied. Events are applied in deterministic order `(actual_effective_date, event_sequence, canonical_event_id, event_id)`. `event_sequence` is mandatory when multiple state-changing events for the same series share an effective date; absent or duplicate sequence values make that date's event order ambiguous and the calculation must fail. Each intermediate active and suspended balance must remain non-negative. Snapshot audit stores the running balances after each event.

### 15.9 Sprint 17 integration boundary

Sprint 22 persists facility snapshots and facility-derived roll-ups only in Sprint 22-owned tables. It does not insert synthetic observations into Sprint 15, and does not write or reinterpret Sprint 17 aggregate snapshots. The proposed adapter in §9 is deferred: no adapter or Sprint 17-compatible input contract is implemented in Sprint 22. Any future connection requires a separate versioned contract and compatibility review.

### 15.10 Acceptance criteria additions

- Historical classification and region membership are selected bitemporally and referenced immutably by roll-up snapshots.
- Facility snapshots can be calculated without industry/region classification; unresolved facilities are excluded only from the affected roll-ups with reasons.
- Utilization is not implemented in Sprint 22; Sprint 20 utilization remains unchanged and read-only.
- Every calculation persists an explicit baseline/event source policy; cross-source use is impossible unless an allowlist policy explicitly permits it.
- `target_date` cannot exceed the UTC calendar date of `as_of`.
- Company roll-ups require explicit `OPERATOR` or `OWNER` attribution.
- Baseline intervals, correction lineage, and partial suspension/restart balances follow §§15.6–15.8.
- Sprint 22 does not implement a Sprint 17 adapter or write to Sprint 15/Sprint 17 tables.


---

## 16. Sprint 22 v1.2 implementation contract (authoritative)

This section resolves the remaining implementation-contract findings from the v1.1 review. It supersedes any earlier conflicting shorthand in this document and in the implementation instructions.

### 16.1 Classification revision identity, conflict, retraction, and hierarchy (P1)

A classification assertion is identified by the natural key `(facility_id, classification_dimension, effective_from, source_id, source_record_key)`. Each assertion has immutable revision rows with `revision_number`, `available_at`, `collected_at`, `status` (`ACTIVE` or `RETRACTED`), and optional `supersedes_classification_revision_id` referencing the exact prior revision. `source_record_key` is a stable source-scoped assertion identity; it is not derived from the assigned industry/region value. A retraction is an append-only revision with status `RETRACTED`; it does not delete the assertion.

For a given natural key, filter revisions by `available_at <= as_of`, then select the unique surviving tip of the explicit supersession chain. A later revision may supersede only one exact prior revision. Branches, cycles, missing targets, duplicate revision numbers with distinct payloads, or multiple surviving tips are integrity errors. A visible retraction means that assertion contributes no assignment. Across different natural keys/sources, if more than one active assignment for the same facility and dimension covers `target_date`, the result is `AMBIGUOUS`; do not choose by source priority, insertion order, latest collection time, or lexical ID. The roll-up excludes that facility for the affected dimension with `CLASSIFICATION_AMBIGUOUS`.

For each facility/date/as_of, there must be at most one selected active assignment for each dimension. `SUB_INDUSTRY` is valid only when its referenced sub-industry belongs to the selected `INDUSTRY` at the same target date and PIT cutoff. Missing industry, missing parent, or parent mismatch yields unresolved hierarchy; industry roll-up may use a uniquely selected industry, but sub-industry roll-up excludes the facility with `SUB_INDUSTRY_PARENT_MISMATCH` or `SUB_INDUSTRY_UNRESOLVED`. Region is resolved independently. Persist all selected revision IDs and resolution statuses.

### 16.2 Aggregate scope and contributor/exclusion persistence (P1)

`facility_capacity_aggregate_scopes` is the immutable aggregate-run/scope header. Add `facility_capacity_aggregate_scope_members` as a mandatory child table and sole authoritative facility membership ledger. One row is required for every facility in the requested candidate set, whether included or excluded. Required columns: `id`, `aggregate_scope_id`, `facility_id`, `membership_status` (`INCLUDED`/`EXCLUDED`), `exclusion_reason_code`, `exclusion_detail`, nullable `facility_capacity_snapshot_id`, nullable `industry_classification_revision_id`, `sub_industry_classification_revision_id`, `region_classification_revision_id`, `company_relationship_revision_id`, nullable `contributed_value`, `unit_code`, `currency_key`, and audit timestamps. Add unique `(aggregate_scope_id, facility_id)` and appropriate RESTRICT FKs.

For `INCLUDED`, snapshot and contributed value are mandatory and exclusion fields are null. For `EXCLUDED`, exclusion reason is mandatory; snapshot may be null only if no compatible snapshot exists. Classification and relationship revision FKs are populated when selection succeeded, even if another condition later excludes the facility. The header stores requested scope identity and scope type; member rows preserve requested candidates and actual contributors without duplicating a JSON contributor list. Aggregate value must equal the Decimal sum of included member values exactly under the declared unit/currency key.

### 16.3 Source policy identity and immutability (P2)

`source_policy_id` is a FK to the new Sprint 22 table `facility_capacity_source_policies`, not a Sprint 17 aggregation-policy ID and not a free-form snapshot-local string. Each immutable row has `(id, policy_code, version, canonical_payload_json, payload_sha256, created_at, available_at, status)`. Unique `(policy_code, version)` is mandatory. `payload_sha256` is computed from canonical JSON (UTF-8, sorted keys, normalized scalar representation); the application must verify that the request payload hashes to the referenced row's hash. Policy changes create a new version and row; no update-in-place. Snapshots persist both FK and hash, so later policy versions cannot alter historical results.

### 16.4 Currency in the canonical capacity series key (P2)

The canonical series key is `facility_id × product_process_id × capacity_metric × unit_code × currency_key`. `currency_code` is a nullable ISO 4217 code: required for monetary units and NULL for physical units. `currency_key` is a non-null normalized uniqueness component equal to `currency_code` for monetary units and `''` for non-monetary units. Every baseline/event uniqueness key, snapshot key, compatibility check, and roll-up grouping includes `currency_key`. Different currencies are never aggregated. No FX conversion is in scope.

### 16.5 Facility identity shell and descriptive revisions (P2)

`facilities` is an immutable identity shell containing only stable identity and creation metadata. All mutable descriptive fields, including canonical name, country, facility type, address/coordinates, aliases summary, and lifecycle status, live in append-only `facility_revisions`. Each revision references `facility_id`, has a monotonic revision number, `available_at`, `collected_at`, and explicit supersession lineage. PIT selection uses the same filter-before-revision-selection rule. Descriptive revisions do not change `facility_id` and do not implicitly change classification or operator/owner relationships; those remain separate histories.

### 16.6 Unknown event quantity and integrity-failure contract (P2)

A selected, completed, otherwise applicable event with unknown/null quantity is always potentially material. The engine must persist a snapshot with `status = PARTIAL`, `effective_capacity_value = NULL`, and reason `UNKNOWN_APPLICABLE_EVENT_QUANTITY`; it must not guess whether the event materially changes capacity. All known selected inputs and the unknown event are retained in snapshot inputs. A missing valid baseline yields `UNAVAILABLE`, null numeric value, and `BASELINE_NOT_FOUND`.

Integrity violations are not availability states. Invalid correction lineage, classification revision branches/cycles, same-date event-order ambiguity, over-suspension, over-restart, negative intermediate balances, incompatible series keys, or multiple conflicting active classifications raise the established typed domain integrity/ambiguity error and abort the caller-owned transaction; no snapshot is persisted. `PARTIAL` is reserved for valid, auditable inputs whose numeric result is withheld solely because an applicable input quantity is unknown.

### 16.7 v1.2 acceptance and test additions

- Classification natural-key revision chains: valid replacement, retraction, PIT exclusion of later-known correction, branch/cycle/missing-target rejection, and multiple active assertions across sources produce explicit ambiguity.
- Sub-industry/industry parent consistency at the same target date and PIT cutoff; region resolution independent of industry.
- Aggregate member round-trip for every requested facility, included/excluded status, snapshot FK, classification revision FKs, relationship revision FK, exclusion reason, and contributed value; aggregate equals included-member sum.
- `source_policy_id` FK, payload hash verification, immutable versioning, and historical snapshot stability after a new policy version is inserted.
- Monetary units with different currencies cannot share a series or roll-up; physical units use NULL `currency_code` and empty `currency_key`.
- Facility descriptive revision round-trip and historical canonical-name selection without changing facility identity.
- Unknown applicable event quantity always produces `PARTIAL` with null numeric value and reason; integrity errors produce no snapshot and roll back.


## 16. v1.3 SQLite and deterministic persistence contract (authoritative)

This section resolves the remaining implementation-level questions raised in the v1.2 review. If an earlier section is less specific or conflicts with this section, §16 takes precedence.

### 16.1 SQLite UNIQUE, partial indexes, and active revisions

Use ordinary `UNIQUE` constraints only for unconditional uniqueness. Conditions such as “one active/current row” MUST be implemented as explicit SQLite partial unique indexes in Alembic migrations, using a literal stable predicate such as `WHERE is_active = 1` or `WHERE status = 'ACTIVE'`. Do not emulate partial uniqueness with nullable columns or application-only checks.

For bitemporal revision tables, uniqueness is defined at two levels:

- Immutable revision identity: `UNIQUE(id)` and `UNIQUE(natural_key_columns..., revision_no)` where the source contract defines a monotonic revision number.
- Single active lineage tip: a partial unique index on the lineage identity with predicate `WHERE is_lineage_tip = 1 AND record_state = 'ACTIVE'`.

If a table uses supersession links rather than a materialized tip flag, enforce unique replacement semantics with a partial unique index on `supersedes_revision_id` for non-retracted replacement rows, and validate the resulting graph in the domain layer. The database constraint is a final guard, not a substitute for graph validation.

SQLite NULL semantics MUST be accounted for explicitly. Any logical key component that participates in uniqueness MUST be NOT NULL or normalized to a documented sentinel key. In particular, use non-null `currency_key` (`''` for physical units, ISO 4217 code for monetary units). Do not assume `UNIQUE(a,b,NULL)` prevents duplicates.

Migrations MUST create named indexes with stable names. Integration tests MUST inspect `sqlite_master` (or SQLAlchemy Inspector where it exposes the predicate) and prove duplicate active rows are rejected while historical inactive/retracted rows remain insertable.

### 16.2 Composite foreign keys that prove same-facility ownership

Every child row that references both a facility and a facility-owned parent record MUST prove that both references belong to the same facility. Add a matching parent candidate key and composite FK; a scalar FK to the parent ID alone is insufficient.

Required pattern:

- Parent `facility_capacity_snapshots`: `UNIQUE(id, facility_id)`.
- Child `facility_capacity_aggregate_scope_members`: nullable `facility_capacity_snapshot_id` plus `facility_id`, with composite FK `(facility_capacity_snapshot_id, facility_id) REFERENCES facility_capacity_snapshots(id, facility_id) ON DELETE RESTRICT`.

Apply the same pattern to other facility-owned children where the child independently stores `facility_id` (including baseline/event audit references if applicable). For relationship/classification revision references, use a composite candidate key `(id, facility_id)` and composite FK `(revision_id, facility_id)` so a revision for Facility A cannot be attached to Facility B. Company relationship rows may additionally include the company ID in the composite key where the child persists it.

For nullable optional references, SQLite's composite-FK NULL behavior is acceptable only when the entire nullable reference tuple is NULL. Add CHECK constraints requiring the tuple to be either fully NULL or fully populated; prohibit partially NULL composite references. Enable and verify `PRAGMA foreign_keys=ON` on every test connection.

### 16.3 Requested-member set completeness and immutable scope manifest

`facility_capacity_aggregate_scope_members` remains the sole authoritative per-facility inclusion/exclusion ledger. The aggregate-scope header MUST also persist a requested-set manifest sufficient to prove completeness:

- `requested_member_count` (non-negative integer);
- `requested_member_set_sha256` (64 lowercase hexadecimal characters);
- `membership_finalized_at` (nullable until finalization);
- `membership_status` (`BUILDING` / `FINALIZED`).

The requested set is the duplicate-free list of internal integer `facility_id` values selected by the request's scope resolver before eligibility filtering. Sort IDs by **numeric ascending order** (never lexicographically), then serialize each as a base-10 ASCII string with no leading zeros (`0` is the sole representation of zero). Canonical manifest bytes are the UTF-8/ASCII encoding of those strings joined by a single LF (`\n`), with no leading/trailing LF and no terminal newline. The hash is SHA-256 of those exact bytes. The member ledger must contain exactly one row for every requested facility, including excluded facilities; no unrequested facility may appear.

SQLite cannot express “child rows exactly equal an arbitrary request-time set” as a simple row CHECK. Therefore finalization is an application/domain transaction contract:

1. Create scope header as `BUILDING` with expected count and hash.
2. Insert one member row for each requested facility; enforce `UNIQUE(scope_id, facility_id)`.
3. In the same caller-owned transaction, re-read sorted member facility IDs, recompute count and manifest hash, and compare both with the header.
4. Verify all row-level inclusion/exclusion and composite-FK invariants.
5. Set `FINALIZED` and `membership_finalized_at` only if every check passes.
6. Persist the aggregate result only after successful finalization, in the same transaction.

A `FINALIZED` scope and its members are append-only. Repositories only flush; the caller owns commit/rollback. A partially built scope must never be exposed as a valid aggregate. Reads must reject or hide `BUILDING` scopes. Add a unique/partial constraint preventing more than one finalized result for the same deterministic request identity, where that identity is defined by scope type, target date, as_of, source policy hash, attribution policy, calculation version, and requested-set hash.

### 16.4 Canonical JSON: exact byte contract

The source-policy payload hash is SHA-256 over a precisely defined byte sequence, not over a database's pretty-printed JSON or an implementation-dependent serializer output.

For v1.3, use the following restricted canonical JSON profile (`CycleScope-CJSON-1`):

1. Input must be a JSON object. Reject duplicate object keys during parsing.
2. Object keys and string values MUST be Unicode NFC normalized. The supported normalization profile is pinned to Unicode Character Database (UCD) **15.0.0**. The implementation MUST verify `unicodedata.unidata_version == "15.0.0"` at startup and in tests; otherwise canonicalization is unavailable and MUST fail closed. Reject non-NFC input rather than silently normalizing it after signature/hash calculation. Runtime/library upgrades that change UCD require an explicit canonicalization-profile review; do not silently broaden accepted text.
3. Object keys are sorted lexicographically by their Unicode scalar-value sequence (code-point order).
4. Emit UTF-8 without BOM; `ensure_ascii = false` semantics; no insignificant whitespace; separators are exactly `,` and `:`.
5. Strings use JSON escaping only for quotation mark, reverse solidus, and control characters U+0000–U+001F. Control characters use lowercase `\u00xx`; do not escape `/` or non-ASCII characters.
6. Booleans and null are exactly `true`, `false`, and `null` in lowercase.
7. JSON numeric tokens are prohibited in policy payloads. Integers, decimals, thresholds, and weights MUST be represented as strings in a schema-defined normalized decimal form (no leading `+`, no exponent, no unnecessary leading/trailing zeros; zero is `0`). This avoids float and Decimal serializer differences.
8. Arrays preserve declared order. Any semantically set-like array MUST be sorted by its schema-defined stable key before canonicalization; duplicate entries are rejected.
9. Hash input is exactly the resulting UTF-8 byte sequence. Store the canonical text and lowercase hex SHA-256. On read, canonicalize the parsed payload again and verify byte-for-byte equality and hash equality.

Canonicalization MUST be implemented once in a shared domain utility and used for policy creation, request verification, snapshot persistence, and tests. Never hash Python `repr`, database JSON text, platform-default encoding, or an object containing binary floating-point values.

### 16.5 Acceptance tests added

- Partial unique indexes reject duplicate active/current revisions but allow historical inactive/retracted revisions.
- Composite FKs reject a snapshot/classification/relationship revision belonging to a different facility; partially NULL composite references fail CHECK constraints.
- Scope finalization rejects missing, duplicate, and extra member rows; rejects count/hash mismatch; succeeds only when every requested facility has exactly one included/excluded row; rollback leaves no finalized aggregate.
- A finalized scope and its member ledger cannot be mutated or extended.
- Canonical JSON golden vectors assert exact UTF-8 bytes and SHA-256 for nested objects, non-ASCII NFC strings, escaped controls, arrays, booleans, and null.
- Duplicate keys, non-NFC strings, numeric JSON tokens, unsorted set-like arrays, and noncanonical stored text are rejected.
- Policy payload hash remains stable across process/platform runs and historical snapshots remain bound to the original immutable policy row.


## 17. v1.4 persistence authority and canonical-text contract (authoritative)

This section resolves the final implementation-contract clarifications. If any earlier section leaves the source of truth or storage representation ambiguous, this section takes precedence.

### 17.1 Aggregate scope header is the request/scope authority

`facility_capacity_aggregate_scopes` is the sole authoritative header for the requested aggregate run. It owns the immutable request identity and scope definition, including at minimum:

- scope ID and scope type (`COMPANY`, `INDUSTRY`, `REGION`, or explicitly supported facility cohort);
- target date and normalized UTC `as_of`;
- capacity series dimensions: product/process, capacity metric, unit code, and non-null currency key;
- source-policy FK and immutable policy hash;
- attribution policy for company scopes (required only for company scopes; NULL for other scope types);
- classification dimension/value and/or company ID required by the scope type;
- calculation algorithm/version;
- requested-member count, requested-member-set SHA-256, and membership finalization state.

These fields define what was requested and which exact candidate facility set was resolved before eligibility filtering. They MUST NOT be reconstructed from contributor rows or copied into competing mutable header records. The header becomes immutable when finalized. A retry with a different request identity or requested member set creates a new scope header; it does not mutate a finalized scope.

### 17.2 Aggregate value row is the numeric result authority

`facility_capacity_aggregates` is the sole authoritative persisted numeric result for a finalized scope. It stores the calculated aggregate value, result status, unit/currency key, included contributor count, calculation timestamp, and any aggregate-level unavailable/partial reason. Enforce exactly one aggregate result row per finalized scope with a unique FK to `facility_capacity_aggregate_scopes.id`.

`facility_capacity_aggregate_scope_members` is the authoritative membership and provenance ledger, not an alternative aggregate result store. Its `contributed_value` records each included member's exact contribution for audit and reconciliation; excluded members have NULL contribution. The aggregate result MUST equal the exact Decimal sum of included member contributions under the specified calculation version. The aggregate row remains the canonical value returned to readers; member sums are an invariant used to validate it, not a second independently selected source of truth. Persist the aggregate row only after member-set finalization and successful reconciliation, in the same caller-owned transaction. Do not duplicate aggregate numeric values in the scope header or member rows.

For an aggregate with no eligible contributors, persist the contractually defined status (`UNAVAILABLE` or `PARTIAL`, as applicable), NULL numeric value, zero included count, and explicit reason; do not persist numeric zero as a substitute for no data.

### 17.3 Canonical policy text storage type and byte identity

For `facility_capacity_source_policies`, persist the canonical payload in a SQLite `TEXT NOT NULL COLLATE BINARY` column named `canonical_payload_text`; persist its digest in `payload_sha256 TEXT NOT NULL` as 64 lowercase hexadecimal characters. Do not use SQLite JSON affinity, a JSONB/blob encoding, or an ORM-native JSON column as the authoritative canonical representation. A parsed JSON object may be exposed transiently by the repository, but `canonical_payload_text` is the persisted source of truth.

The canonical text is the UTF-8 decoding of the exact `CycleScope-CJSON-1` byte sequence defined in §16.4. Hash exactly `canonical_payload_text.encode('utf-8', errors='strict')`; no BOM, no newline suffix, no platform-default encoding, and no whitespace normalization at read/write time. SQLite TEXT is used for textual storage; byte identity is verified by strict UTF-8 re-encoding and equality against the canonicalizer output. The repository MUST reject invalid Unicode, non-NFC content, invalid UTF-8 boundaries, noncanonical text, or digest mismatch. The canonicalizer MUST return both `(canonical_text, canonical_utf8_bytes, sha256_hex)` so callers cannot independently serialize and hash.

Policy identity is immutable: the policy row's ID, version, canonical text, and digest cannot be updated. A changed policy creates a new policy row/version. Snapshots and aggregate scope headers retain both the policy FK and the exact digest used at calculation time.

### 17.4 Fixed golden-vector acceptance requirement

Canonical JSON tests MUST include literal, committed expected UTF-8 byte sequences and literal expected SHA-256 hex digests. A test that computes the expected digest by calling the production canonicalizer is not a golden test and is insufficient. At least one fixture must include nested objects, non-ASCII NFC text, escaped control characters, arrays, booleans, and null. Negative fixtures must cover duplicate keys, non-NFC text, JSON numeric tokens, duplicate set-like array members, and noncanonical stored text.

The golden fixture constants are part of the versioned serialization contract. Any intentional change to canonical bytes requires a new profile version (for example `CycleScope-CJSON-2`), migration/compatibility analysis, and new golden vectors; never silently change `CycleScope-CJSON-1`.

### 17.5 Normative `CycleScope-CJSON-1` golden vector

The following fixed vector is normative and MUST be copied literally into the canonicalizer test suite. The input object is semantically equivalent to the canonical text shown; the control value contains one U+000A LINE FEED character before canonicalization. Numeric values are represented as strings.

- Canonical text (no trailing newline):

```text
{"a":["x",true,null],"name":"東京","nested":{"control":"line\u000a","weight":"0.25"}}
```

- Exact UTF-8 bytes as lowercase hex (no BOM, no terminal `0a`):

```text
7b2261223a5b2278222c747275652c6e756c6c5d2c226e616d65223a22e69db1e4baac222c226e6573746564223a7b22636f6e74726f6c223a226c696e655c7530303061222c22776569676874223a22302e3235227d7d
```

- SHA-256: `459ba79e833b30f155501ffd9fe6ff1533ef8d64d4f16e3f467677ae5964124e`

Tests MUST compare the production output against these literal text, byte-hex, and digest constants. The test must not calculate its expected digest using the production canonicalizer. Additional vectors MUST cover empty strings/containers and all control characters U+0000 through U+001F, with expected canonical text, UTF-8 bytes, and SHA-256 stored as literal fixtures.

### 17.6 v1.5 acceptance criteria

- Scope header alone reconstructs the immutable requested run identity and candidate-set manifest; member rows cannot redefine the request.
- Exactly one aggregate result row exists per finalized scope; it is the sole canonical numeric result returned to readers.
- Aggregate value equals the Decimal sum of included member contributions; no eligible contributors never becomes numeric zero.
- Canonical source-policy payload is stored as `TEXT NOT NULL COLLATE BINARY`, with exact UTF-8 byte identity and SHA-256 verification.
- Fixed literal golden bytes and literal SHA-256 hashes pass independently of the production canonicalizer implementation, including all U+0000–U+001F controls.
- Requested-member manifests use numeric facility-ID ordering and canonical decimal ASCII serialization.
- Empty requested-member sets are accepted and use the literal empty-byte SHA-256 fixture; the result is `UNAVAILABLE`/NULL with `EMPTY_REQUESTED_SET`, never numeric zero.
- Python facility-ID validation rejects `True` and `False` using exact-type validation (`type(value) is int`).
- Canonicalization fails closed unless the runtime UCD version is exactly 15.0.0.
- Policy row and finalized scope/result/member records are immutable after finalization.


### 17.7 v1.5 normalization and manifest ordering addendum

The following rules are normative additions to `CycleScope-CJSON-1` and the requested-member manifest contract:

- `facility_id` is an integer identity. In Python, validate with `type(value) is int` (not `isinstance(value, int)`) so `True` and `False` are rejected even though `bool` subclasses `int`. Reject non-integer IDs, booleans, negative IDs, duplicate IDs, and textual IDs with signs, whitespace, or leading zeros at the serialization boundary.
- Sort requested facility IDs numerically ascending before serialization. For example, IDs `2` and `10` serialize in the order `2\n10`, never `10\n2`.
- Serialize each ID as its canonical base-10 ASCII representation without leading zeros. The manifest is ASCII bytes (also valid UTF-8), joined by one LF, without a terminal LF. An empty requested facility set is **allowed**: it serializes to the empty byte sequence (`b""`), has `requested_member_count = 0`, and uses the fixed SHA-256 fixture below. It is not silently converted to a zero-capacity result; the aggregate result is NULL with `UNAVAILABLE` and reason `EMPTY_REQUESTED_SET`.
- `CycleScope-CJSON-1` requires UCD 15.0.0 for NFC validation. The canonicalizer MUST fail closed if the runtime reports another `unicodedata.unidata_version`; deployments MUST pin a compatible Python/runtime image. Supporting another UCD version requires a reviewed profile version change and new golden vectors.

#### Fixed requested-member manifest vector

- Input IDs (int): `[10, 2, 1]`
- Numeric-sorted IDs: `[1, 2, 10]`
- Canonical manifest text: `1\n2\n10` (no terminal newline)
- Exact bytes hex: `310a320a3130`
- SHA-256: `881af7b459033bb64ca9409734a3357fde03846195317a9ac027be16814549db`

Tests MUST compare this digest as a checked-in literal; they MUST NOT derive the expected digest at runtime.

#### Fixed empty requested-member manifest vector

- Policy: an empty requested set is valid and is distinct from a non-empty requested set whose facilities are all excluded.
- Input IDs (int): `[]`
- Requested member count: `0`
- Canonical manifest text: empty string (zero bytes; no LF)
- Exact bytes hex: empty byte sequence (`""` in a hex fixture)
- SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- Expected aggregate: `UNAVAILABLE`, numeric value `NULL`, reason `EMPTY_REQUESTED_SET`, included contributor count `0`.

The digest above is the standard SHA-256 of zero bytes and MUST be stored as a literal fixture. Tests MUST assert empty text, zero-length bytes, count `0`, and the literal digest independently.

#### Facility ID type-validation tests

The Python serializer MUST use exact-type validation (`type(facility_id) is int`). Add negative tests proving `True`, `False`, floats such as `1.0`, strings such as `"1"`, negative integers, and duplicate integers are rejected. In particular, do not use `isinstance(facility_id, int)`, because Python `bool` is a subclass of `int`.

#### Fixed control-boundary vector

- Input string contains each code point U+0000 through U+001F exactly once, in ascending order.
- Canonical text (the `\uXXXX` sequences shown are six literal ASCII characters each):

```text
{"controls":"\u0000\u0001\u0002\u0003\u0004\u0005\u0006\u0007\u0008\u0009\u000a\u000b\u000c\u000d\u000e\u000f\u0010\u0011\u0012\u0013\u0014\u0015\u0016\u0017\u0018\u0019\u001a\u001b\u001c\u001d\u001e\u001f"}
```

- Exact UTF-8 bytes hex:

```text
7b22636f6e74726f6c73223a225c75303030305c75303030315c75303030325c75303030335c75303030345c75303030355c75303030365c75303030375c75303030385c75303030395c75303030615c75303030625c75303030635c75303030645c75303030655c75303030665c75303031305c75303031315c75303031325c75303031335c75303031345c75303031355c75303031365c75303031375c75303031385c75303031395c75303031615c75303031625c75303031635c75303031645c75303031655c7530303166227d
```

- SHA-256: `776929ecf2835c953b1f81c01b7132c0d521bb727dccacc177ac02fda13f2b70`

The control-boundary text, bytes, and digest above are normative literal fixtures.
