# Architecture

CycleScope is a modular monolith packaged under `src/cyclescope`.

- `domain` contains framework-independent company, security, exchange, identifier, listing, exposure, market-data, valuation, Value Score, and Cycle Score entities/services, value objects, validation exceptions, and repository contracts.
- `application` contains typed master-data, market-data, financial-data, valuation, Value Score, and Cycle Score use cases, DTOs, and provider/repository ports.
- `infrastructure/config` loads validated Pydantic Settings. `infrastructure/logging` configures standard-library console and rotating-file handlers.
- `infrastructure/database` contains SQLAlchemy mappings, engine/session setup, Alembic migrations, and master-data and market-data repository adapters.
- `infrastructure/market_data` contains input adapters, including the CSV adapter. Providers implement Application acquisition ports and map their source data into common DTOs without changing domain entities or use cases.
- `engines` and `presentation` remain extension points; current score calculation rules live in Domain services and orchestration lives in Application.

Dependencies point inward: adapters depend on domain contracts, while domain types do not import database, UI, data-frame, or provider libraries. Session and engine factories are passed explicitly. Repository contracts use concrete domain entity types, and adapters explicitly map between SQLAlchemy rows and those entities. ORM models and persistence mappings stay inside Infrastructure.

Company industry revenue shares are individually constrained to `[0, 1]` in the database and domain. The application validates aggregate shares across all time-overlapping exposures for one company, requiring their total to be at most `1` on every date. This cross-row rule is not expressed as a database constraint because arbitrary time intervals cannot be safely enforced by a simple row check.

Company is the issuer; Security is the financial instrument/share class; Listing owns exchange-specific tickers, trading currencies, listing dates, and status. Exchange is a stable venue reference identified by a unique exchange code. One Security may have multiple Listings. Security identifiers are typed text records whose global or exchange scope is resolved by one Domain rule; overlapping reuse is rejected in Application. Status transitions are stored as append-only listing status events, while the listing keeps its current status. Migration 0004 maps recognized legacy listings and retains unmappable source fields for reconciliation while preserving Security IDs.

Application use cases own identifier, listing interval, and exposure aggregate rules. SQLite race-sensitive write units should use Infrastructure's `transaction(session_factory)`, which reserves the single writer with `BEGIN IMMEDIATE` before checks. For PostgreSQL, repository adapters can add advisory locks for natural-key scopes, Company row locks for exposure edits, and range exclusion constraints without moving validation into Presentation.

SQLite is the initial local store. SQLAlchemy types and Alembic migrations keep the schema portable to PostgreSQL, subject to normal migration review.

Market-data use cases receive provider and repository implementations through constructor injection. Providers receive `HistoricalPriceRequest` or `FxRateRequest` and return `RawDailyPriceRecord` or `RawFxRateRecord`; these DTOs contain typed dates, decimals, and integer volume, with row-level parsing errors where needed. Use cases own shared Domain validation, duplicate handling, provenance, and persistence. The CSV adapter alone accepts file paths and translates CSV cells into the common DTOs. A future IBKR adapter can translate its API response into the same DTOs and implement the same ports; no CSV behavior is part of that contract. Domain prices and rates retain source, observation date, publication date, availability time, collection time, and revision number. Stored observations are append-only: corrections are new revisions. `MarketDataAccess` provides typed price/FX reads for latest-by-source, periods, preceding observations, revisions, and date-specific as-of queries. Every read uses an explicit point-in-time cutoff, preserves source separation, and delegates SQL-level eligible-revision selection to the repository contract. See [MARKET_DATA_SPEC.md](MARKET_DATA_SPEC.md) for details.

### Financial statement foundation

Application use cases accept common financial statement input DTOs and typed Domain entities. The Infrastructure repositories map these entities to SQLAlchemy rows. No source-specific document format or live provider is part of Sprint 04. Historical revisions are immutable; the caller owns the transaction, including rollback on any line persistence failure. See [FINANCIAL_DATA_SPEC.md](FINANCIAL_DATA_SPEC.md).

### Valuation calculations

Valuation calculations use shared point-in-time price and statement access, then calculate with Domain `ValuationInputs`. Quarterly EPS is not summed; the assembler prefers a reported FY/TTM EPS or supplies aligned TTM net income and weighted-average shares for derivation. Each metric snapshot retains only the input-line and price references used by its formula. Snapshot history remains append-only and transaction ownership stays with the caller. See [VALUATION_SPEC.md](VALUATION_SPEC.md).

### Normalized earnings foundation

`CalculateNormalizedEarnings` assembles source-scoped annual FY records through `GetFinancialStatements`, then delegates to a pure Domain analyzer. One PIT-visible annual fiscal-year window is shared by all metrics, so missing latest-year facts reduce coverage instead of moving a metric's window. EBITDA requires a declared D&A sign convention. Normalized PER and EV/EBITDA reuse the existing valuation calculator and reject currency mismatches without conversion. Infrastructure stores currency/unit metadata, window bounds, convention, and FK-backed source references append-only through migrations `0013` and `0014`; the caller owns commit and rollback. See [NORMALIZED_EARNINGS_SPEC.md](NORMALIZED_EARNINGS_SPEC.md).

### Generic ingestion pipeline

`ExecuteDataIngestionPipeline` coordinates acquisition, raw retention, transformation, validation, and idempotent normalized persistence. Its request contains source and dataset identity plus scalar parameters; it does not carry a file path. For `prices.daily` and `fx.daily`, Infrastructure's `CsvMarketDataAdapter` reads configured files and persists their original bytes, and `CsvMarketDataTransformer` uses the existing CSV parser to produce shared market-data row DTOs. Application contexts carry the security/pair, source, and provenance needed for Domain construction. Dataset validators call the shared `daily_price_from_record` and `fx_rate_from_record` functions also used by the legacy import use cases. Normalized adapters use the existing market repositories and natural revision keys inside a SAVEPOINT. Run and raw repositories stay caller-transaction-bound, and the pipeline never commits. Future API or IBKR adapters can return the same raw batch format and common DTOs without CSV or filesystem dependencies. See [DATA_PIPELINE_SPEC.md](DATA_PIPELINE_SPEC.md).

### Market-data quality and revision review

Application's `MarketDataQualityAssessor` accepts Domain `DailyPrice`/`FxRate` records and a `TradingCalendar` port. It computes expected-session coverage, duplicate and cross-source consistency checks, configurable movement and rolling-volume outlier candidates, versioned component scores, and anomaly explanations. Missing calendar configuration is represented as unknown input; unexpected calendar failures propagate. Quality workflows query the full report period and at most 20 preceding eligible observations per source, keeping lookback rows out of report coverage and counts. SQLAlchemy stores immutable report snapshots and anomaly detection events. `transition_anomaly` is the supported status-change operation and writes a lifecycle event atomically with the state update; optimistic versioning rejects stale concurrent writes. Revision management uses existing append-only repositories, requires a source ID, and selects only records satisfying `available_at <= as_of`. Assessment and retrieval never change market data. See [MARKET_DATA_SPEC.md](MARKET_DATA_SPEC.md) and [ENGINE_SPEC.md](ENGINE_SPEC.md).

### Valuation data foundation

`BuildValuationInputs` composes the existing `GetFinancialStatements` and `MarketDataAccess` use cases and maps standardized `FinancialItem` rows into validated Domain inputs. A single aware cutoff controls both repositories; source and revision provenance is preserved. Domain services calculate versioned PER, PBR, EPS, BVPS, market capitalization, enterprise value, EBITDA, and EV/EBITDA from Decimal values. Historical snapshots use SQLAlchemy adapters and an additive migration; line-level source references have foreign keys and publication/availability metadata. Application has typed input and historical snapshot query DTOs. The valuation foundation itself is not a composite score or ranking engine. See [VALUATION_SPEC.md](VALUATION_SPEC.md).

### Historical valuation percentiles

`CalculateHistoricalValuationPercentile` reads append-only Sprint 09 daily metric snapshots and Sprint 10 normalized earnings results. A cached normalized result is reusable only when its historical cutoff, metric, configuration, and complete financial and market source sets match the request/base snapshot. Otherwise it reuses `BuildValuationInputs` and `CalculateNormalizedEarnings` at that historical snapshot's own `as_of` and source policy; it never replays historical periods using today's revised statements. The Domain ECDF service applies daily deduplication, metric validity, currency/unit/period/version comparability, configured count thresholds, and expected trading-session coverage. A selected financial source must be the complete source set; mixed and missing source metadata is excluded with an audit reason, while unsupported multi-source combinations without selection are rejected. Infrastructure persists immutable percentile snapshots plus links to included and excluded valuation or normalized snapshots; same-date source-ineligible snapshots do not supersede eligible rows. A caller-owned transaction covers reconstructed Sprint 10 outputs and percentile results. See [HISTORICAL_VALUATION_PERCENTILE_SPEC.md](HISTORICAL_VALUATION_PERCENTILE_SPEC.md).
# Value Score (Sprint 12)

The Value Score application workflow composes the existing PIT valuation
percentile and valuation-input use cases with Domain-owned score formulas. The
Domain has no SQLAlchemy dependencies. Infrastructure persists immutable score
snapshots through a create/read repository. See [VALUE_SCORE_SPEC.md](VALUE_SCORE_SPEC.md)
for component formulas, provenance, and limitations.

Expected missing data uses nullable values and explicit unavailable or
insufficient-data statuses from the existing valuation and percentile services.
The Value Score workflow does not convert `DomainValidationError` into a partial
result; source/PIT integrity failures propagate before persistence. See
`VALUE_SCORE_SPEC.md` for the deterministic peer-source cohort policy and
legacy coverage behavior.

# Cycle Score (Sprint 13)

`CalculateCycleScore` delegates PIT annual FY statement selection and
normalization to the existing `CalculateNormalizedEarnings` use case, then
passes the persisted `OPERATING_PROFIT.fiscal_year_values` and their statement
references to a framework-independent Domain analyzer. It does not treat the
normalized mean as an extra annual observation. Source selection, accounting
standard, consolidation scope, currency, FY period, availability, and revision
rules are validated before calculation. No input line or ORM model leaks into
Domain/Application from Infrastructure.

The Infrastructure repository appends a Cycle Score snapshot with its exact
versioned config, phase, coverage/confidence, components, and financial line
provenance. It has no update/delete or commit operation. The caller's transaction
covers both normalized earnings snapshots generated at the requested historical
cutoff and the Cycle Score row. Sprint 13 is an earnings-cycle proxy only; it
does not infer complete industry cycles from revenue exposure. See
`CYCLE_SCORE_SPEC.md`.

# Inventory Engine (Sprint 14)

`CalculateInventory` reuses the existing PIT `GetFinancialStatements` query and
standardized `INVENTORIES` / `COST_OF_GOODS_SOLD` items. Application assembles
annual FY observations only and rejects source, accounting-standard,
consolidation-scope, or currency mixing. The pure Domain service calculates
inventory level changes, average inventory, turnover, DIO, and a descriptive
versioned trend. SQLite persistence appends one snapshot per visible FY with
input statement and line provenance; repositories do not commit. No financial
input, PIT selection, or existing tables are modified. See
`INVENTORY_ENGINE_SPEC.md`.

# Industry Signal Data Foundation (Sprint 15)

Provider-neutral industry signal DTOs and Domain entities distinguish point,
period, and event observations by controlled signal type. Application import
validates existing industry/sub-industry/source references; the query applies
one UTC PIT cutoff and rejects ambiguous multi-source results unless a source
is selected. Infrastructure maps only Domain entities to append-only SQL rows
and selects revisions after availability and observation-date filtering. It
does not combine units, currencies, regions, industry scopes, or providers.
See `INDUSTRY_SIGNAL_SPEC.md`.

# Classification and Region Masters (Sprint 16)

The Domain keeps internal Industry/SubIndustry identities separate from
external versioned classification schemes and effective-dated mappings.
Application resolution requires an explicit scheme, version, code, and
effective date; mapping validity and version validity are both checked. No
fuzzy matching or version fallback is performed. Industry Signal observations
may retain nullable references to the exact classification version and mapping
used at import; legacy rows remain unchanged. Region relationships distinguish
`CONTAINS` (the geographic hierarchy) from `MEMBER_OF` (country membership in
economic/market regions). Only containment edges are traversed for ancestry and
checked for cycles; membership is queried separately and never triggers
aggregation. Repositories flush only; callers own transaction boundaries. See
`CLASSIFICATION_MASTER_SPEC.md` and `REGION_MASTER_SPEC.md`.

# Industry Signal Aggregation (Sprint 17)

The application workflow acquires normalized Domain observations through the
existing point-in-time `GetIndustrySignals` query. Versioned Domain policies
validate source, units, currency, periods, classification provenance, and
explicit Region Master scopes before calculating sums or capacity-weighted
utilization. Infrastructure persists append-only snapshots and exact input
contributors; transaction ownership remains with the caller. `CONTAINS` and
`MEMBER_OF` retain separate meanings. See
`INDUSTRY_SIGNAL_AGGREGATION_SPEC.md` for the calculation and limitations.

# Industry Supply & Demand (Sprint 19)

`AnalyzeIndustrySupplyDemand` reads the persisted Sprint 17 production and
shipments aggregates and Sprint 18 inventory snapshots at one UTC `as_of`.
The Domain service pairs only exact periods and compatible source, unit,
currency, classification, policy, requested-scope, and actual-contributor
cohorts. Historical shipment growth requires exact calendar-anniversary
periods. Every analysis request names a mandatory `target_period_end`; the
service never substitutes another latest period when that date has no valid
pair. Ratios and shipment growth retain expanded-precision Decimal values for
classification, then round at snapshot construction. Inventory context is
accepted only when it references the exact flow
aggregate IDs; the service never re-aggregates source observations or infers
scope from current Region Master relationships.

The engine reports a descriptive phase, not an investment signal. Coverage is
the regional coverage of the current flow pair; evidence coverage is the
fraction of current-flow, prior-year-flow, and inventory evidence groups
available. These measures are independent, and confidence remains null in v1.
`minimum_evidence_coverage` conservatively gates phase classification: below
the configured threshold, the result remains `UNKNOWN` even if the current
flow pair is sufficient to produce a partial snapshot. Repositories append
snapshot, scope, and input provenance rows and flush only; the caller owns the
transaction. See `INDUSTRY_SUPPLY_DEMAND_ENGINE_SPEC.md`.

# Industry Cycle Analysis (Sprint 20)

`AnalyzeIndustryCycle` composes persisted Sprint 19 supply-demand snapshots
with optional same-date Sprint 17 capacity-utilization aggregates. Its Domain
service does not recalculate aggregation, inventory, or supply-demand values.
It applies transparent directional rules to compatible historical snapshots;
there is no score or calibrated confidence. Exact target dates, UTC PIT
cutoffs, source/classification/policy signatures, requested and actual region
composition, and equal-duration adjacent periods are enforced. Selected and
excluded inputs are stored in append-only snapshots. The repository flushes
only, so the caller owns transaction boundaries. See
`INDUSTRY_CYCLE_ANALYSIS_ENGINE_SPEC.md`.

# Industry Cycle Calibration (Sprint 21)

`CalibrateIndustryCycle` reads persisted Sprint 20 snapshots and resolves their
referenced Sprint 19 demand snapshots through their respective repositories,
applies PIT and full cohort checks, and appends a separate walk-forward
threshold sensitivity report. The cohort signature covers demand-region
composition, source/unit/currency, configuration values and versions,
calculation versions, classification/policy references, and availability
status. Its Domain service reviews only the explicit coverage and persistence
gates; it does not recalculate phase rules or modify any Sprint 20 snapshot.
Candidate values are caller supplied, fold boundaries and input hashes are
deterministic, and insufficient samples remain null/explicit. Calibration
output has no production-config write path and the repository flushes only. See
`INDUSTRY_CYCLE_CALIBRATION_SPEC.md`.

# Facility Capacity Engine (Sprint 22)

Sprint 22 adds a facility-owned capacity module. Domain entities model stable
facility identity, append-only descriptive and classification history,
effective-dated company roles, source-scoped baselines and event revisions,
and immutable capacity snapshots. Domain services reconstruct one exact
capacity series from a PIT-visible baseline and completed events, then sum
explicit unique facility snapshots for a caller-resolved company, industry,
region, or facility cohort. No inference is made from current Region Master
relationships and Sprint 17/20 are not adapters or writers for this module.

Application use cases validate identity/source policy, UTC `as_of`, historical
target dates, effective-dated attribution, and requested-scope membership.
Facility identity status is read from the latest descriptive revision visible
at the requested cutoff; it is never taken from a mutable facility row.
Classification revisions are grouped by their source-scoped assertion key and
resolved through visible supersession tips; conflicting active assignments are
excluded as ambiguous. Source-policy availability is checked against the same
historical cutoff before a facility capacity snapshot is calculated.
Infrastructure owns SQLAlchemy mappings and the additive migration. Repository
methods flush only; the caller owns the transaction for the facility snapshot,
scope header, member ledger, and aggregate result. `facility_capacity_aggregates`
is the sole returned numeric aggregate authority. Source policies use the
shared Domain `CycleScope-CJSON-1` serializer and SHA-256; provider acquisition,
unit conversion, and facility utilization remain out of scope.
