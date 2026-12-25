# Database design

All tables use integer primary keys and UTC `created_at` / `updated_at` timestamps. Dates representing listings or exposure validity use SQL `DATE`; revenue shares use `NUMERIC(8, 7)` and are constrained to `[0, 1]`.

| Table | Purpose and constraints |
| --- | --- |
| `industries` | Unique code; active flag. |
| `sub_industries` | Required industry FK (`RESTRICT`); unique code within an industry. |
| `companies` | Issuer master data; indexed country code. |
| `securities` | Required company FK (`RESTRICT`); instrument/share-class data only. Legacy listing columns are removed by migration 0004 after normalization. |
| `exchanges` | Stable exchange code, display name, country, market region, timezone, currency, active flag. |
| `security_identifiers` | Typed text identifiers with optional exchange scope, validity dates, and security/exchange FKs. Application rejects overlapping reuse in the same scope. |
| `listings` | Security/exchange FKs, ticker, trading currency, listing and delisting dates, current status. Ticker reuse is validated by overlapping effective dates in Application. |
| `listing_status_events` | Append-only listing status transitions keyed by effective date. |
| `legacy_listing_reconciliation` | Original legacy listing fields and a reason for rows that cannot be safely mapped to an Exchange/Listing. Unique per Security. |
| `company_industry_exposures` | Company and sub-industry FKs (`RESTRICT`), optional source FK (`SET NULL`), share and date-range checks. Supports multiple and historical exposures. |
| `data_sources` | Provider metadata only; no API credentials. Unique code. |
| `daily_prices` | Security and source FKs (`RESTRICT`); decimal OHLC and adjusted close; integer volume; observation/publication dates; availability and collection timestamps; revision. Unique security/date/source/revision. |
| `fx_rates` | Source FK (`RESTRICT`); decimal quote-per-base rate; currency pair; observation/publication dates; availability and collection timestamps; revision. Unique pair/date/source/revision. |
| `cycle_scores` | Append-only company and optional Security snapshots with PIT cutoff, score/phase/coverage/confidence, source/currency, normalized-result FK, versioned configuration, component JSON, and exact annual statement input references. |
| `inventory_snapshots` | Append-only company-level annual inventory metrics with PIT cutoff, fiscal-year values, trend/status, coverage/confidence, configuration, and statement-line provenance. |

SQLite foreign-key enforcement is enabled on every connection. Alembic owns schema changes; initialization upgrades to `head` and inserts missing initial industries without overwriting existing rows. No market time-series tables are included in Sprint 01.

The application validates that each company's revenue shares across all time-overlapping exposure records sum to no more than `1`. The validator must receive the complete company exposure set, including proposed changes. This aggregate rule is deliberately application-level; the schema retains only per-record range and date-order checks.

Market data was added by migration `0002_market_data`; multi-market reference data by `0003_multimarket_master_data`; and Security/Listing normalization by `0004_security_listing_normalization`. Migrations `0001_master_data`, `0002_market_data`, and `0003_multimarket_master_data` are preserved. All existing Security IDs remain stable and market-data foreign keys continue to target `securities.id`. Recognized legacy listings move to Listing rows; unmappable rows are retained in `legacy_listing_reconciliation`; legacy listing columns and the old Security ticker uniqueness are then removed. Daily price values use `NUMERIC(20, 8)`, FX rates use `NUMERIC(24, 12)`, and volume uses `BIGINT`. Database checks reject negative prices/volume, invalid OHLC relationships, non-positive FX rates, identical FX currencies, and non-positive revisions. Zero stock prices are permitted. Market observation dates and listing lifecycle dates use `DATE`; timestamps are stored as UTC-aware datetimes. SQLite foreign keys are enabled during normal application use. Alembic temporarily disables them only around SQLite table rebuilds, then re-enables and runs `foreign_key_check`. See [MARKET_DATA_SPEC.md](MARKET_DATA_SPEC.md) for query and revision policy and [MASTER_DATA_SPEC.md](MASTER_DATA_SPEC.md) for master-data semantics and concurrency rules.

Migration `0011_market_data_access_indexes` adds composite indexes for source-scoped point-in-time price and FX reads. Price queries lead with `security_id`; FX queries lead with the currency pair. Both continue through `source_id`, observation date, `available_at`, and revision number to support scope filtering, cutoff filtering, and latest-eligible-revision ordering. The existing security/date and pair/date indexes remain useful for broad-source date-range scans. No standalone `available_at` index was added because supported queries first constrain a security or pair; a low-selectivity global timestamp index would not be as targeted.
## Financial data foundation

Migration `0005_financial_data_foundation` adds provider-neutral statement, standardized item, statement line, and source mapping tables. Statements are append-only revisions partitioned by company, period, standard, consolidation scope, and source. `available_at` controls historical visibility; sources remain separate in every query. Financial line values use `NUMERIC(38, 12)` to support large issuer totals and fractional per-share/ratio-like observations without using binary floats; values outside this fixed precision must be rejected before persistence.

Migration `0007_ingestion_pipeline` adds `raw_data_records` and `ingestion_runs`. Raw events have a surrogate key and non-unique checksum index: repeated identical acquisitions remain separate events. Normalized idempotency continues to use each dataset's natural keys and source-specific revision semantics. Run rows reference raw records with RESTRICT semantics and retain lifecycle status, timestamps, metrics, and errors. The Application boundary enforces the configurable payload byte limit.

Migration `0008_market_data_quality` adds `data_quality_reports` and `data_anomalies`. Reports store scope, range, UTC as-of time, expected/available/missing sessions, coverage, first/last available dates, scoring version and configuration snapshot, component explanations, severity counts, score, and status. JSON stores typed component detail without copying price/rate rows. Anomaly records preserve an observation natural key and may link to its existing price or FX row; they also store detection rule/version, severity, detected/expected values, and lifecycle state. Report and anomalies persist atomically inside one SAVEPOINT; the caller owns commit/rollback. Existing market-data tables and revisions are unchanged.

## Valuation foundation

Migration `0012_valuation_data_foundation` adds `valuation_metrics`, `historical_valuation_metrics`, and `valuation_snapshot_inputs`. Definitions are keyed by metric code and store unit, currency applicability, required inputs, formula method/version, validity rules, and active state. Historical results reference Security and metric definitions, and may reference the exact DailyPrice row. Result rows are append-preserved: no natural-key unique constraint blocks a recalculation from producing a distinct snapshot. The input-reference table links every used price or statement line to its original source row, statement, and data source with RESTRICT semantics, and retains revision, availability, publication, and fiscal-period metadata. Snapshot numeric values use `NUMERIC(38, 12)`; inputs and status explanations are stored separately so missing values are never represented as zero. Initialization inserts missing initial metric definitions without overwriting existing customizations. See [VALUATION_SPEC.md](VALUATION_SPEC.md).

Snapshot provenance is metric-specific: only the price and financial statement lines used for that formula are linked. A recalculation inserts a new historical result and input-reference set; existing snapshots and their provenance are never replaced.

Migration `0015_valuation_percentiles` adds append-only `valuation_percentile_results` and `valuation_percentile_inputs`. A result stores the security/company, metric, lookback and ECDF method, point-in-time cutoff, actual observation bounds, current and historical statistics, valid/excluded/expected session counts, coverage, confidence and quality labels, comparability metadata, version, and status reason. Each audit input links to its source Sprint 09 valuation snapshot and, for normalized metrics, also to the Sprint 10 normalized earnings result; it stores inclusion/exclusion rationale and source IDs. RESTRICT foreign keys preserve lineage; percentile and input rows are never updated or deleted by the repositories. Downgrade removes only the two Sprint 11 tables and their indexes; earlier schema and data remain intact. See [HISTORICAL_VALUATION_PERCENTILE_SPEC.md](HISTORICAL_VALUATION_PERCENTILE_SPEC.md).

Migration `0013_normalized_earnings` adds append-only `normalized_earnings_results` and `normalized_earnings_input_refs`. Results reference Company and optional Security; input references are foreign-keyed to source, financial statement and statement line, or the exact daily-price row. Decimal statistics and normalized valuation values use `NUMERIC(38, 12)`. No uniqueness rule blocks a recalculation from creating another historical result. See [NORMALIZED_EARNINGS_SPEC.md](NORMALIZED_EARNINGS_SPEC.md).

Migration `0014_normalized_earnings_currency_windows` adds persisted currency and unit metadata, the common fiscal-year window bounds, and the D&A sign convention to normalized earnings results. Existing rows are retained; EPS rows are backfilled with `PER_SHARE`, other metrics with `CURRENCY_AMOUNT`, currencies remain unknown (`NULL`), and legacy D&A conventions are `UNKNOWN`. New schema changes are additive and preserve append-only result history.

# Cycle Score snapshots (Sprint 13)

Migration `0017_cycle_scores` adds one append-only `cycle_scores` table. It
references the company, optional security, selected financial source, and exact
normalized operating-profit result with RESTRICT semantics. The config, four
component assessments, and statement-line audit references are stored as JSON
so the complete point-in-time calculation can be read back without update or
delete APIs. The caller owns the transaction, which also includes normalized
earnings results created for the calculation. Downgrade removes only the Cycle
Score table and its indexes; it leaves all financial statements and normalized
earnings history intact. See [CYCLE_SCORE_SPEC.md](CYCLE_SCORE_SPEC.md).
# Value Score snapshots (Sprint 12)

Migration `0016_value_scores` adds an append-only `value_scores` table. Each row
stores UTC `as_of`, score/status, coverage/confidence, configuration version
and snapshot, and six serialized component audit records with weights, measures,
exclusion explanations, peers, and source references. There are no update or
delete methods on the Domain repository contract. The create operation flushes
inside the caller's transaction; it never commits. Downgrade drops only the new
table and index. Historical score inputs are stored as stable JSON references
because they span several source tables and immutable calculation types.

# Inventory snapshots (Sprint 14)

Migration `0018_inventory_snapshots` adds the append-only `inventory_snapshots`
table. Numeric values use `NUMERIC(38, 12)`; input references, unavailable
reasons, and the calculation configuration are JSON snapshots. Company,
optional Security, and source references use RESTRICT foreign keys. No unique
constraint blocks recalculation. The repository exposes create and read only,
and flushes without committing; the caller owns transaction boundaries.
Downgrade removes only this new table and indexes. See
[INVENTORY_ENGINE_SPEC.md](INVENTORY_ENGINE_SPEC.md).

Initialization also inserts missing `INVENTORIES` and `COST_OF_GOODS_SOLD`
financial item definitions. It never updates existing item definitions or
source mappings.

# Industry signal observations (Sprint 15)

Migration `0020_industry_signal_observations` adds an append-only table keyed by
industry, optional sub-industry, source, signal type, temporal observation key,
region, and revision number. `NUMERIC(38, 12)` stores values; `NULL` values
require an explicit missing reason. RESTRICT foreign keys preserve industry,
sub-industry, and source identities. Shape, type/unit, currency, publication,
and revision constraints are paired with partial unique indexes that avoid SQL
`NULL` uniqueness gaps for optional sub-industries and period/date columns.
Availability/date and scope indexes support PIT reads. The repository exposes
create, existence, and PIT-list operations only and never commits. Downgrade
drops only this new table and its indexes. See
[INDUSTRY_SIGNAL_SPEC.md](INDUSTRY_SIGNAL_SPEC.md).

## Classification and regions (Sprint 16)

Migration `0021_classification_and_region_masters` adds classification scheme,
version, and mapping tables plus independent region nodes and containment
edges. Effective dates and uniqueness are constrained; overlap and graph-cycle
validation are performed in Application within caller-owned transactions.
Industry Signal receives two nullable RESTRICT references that must be both
null or both present. No historical row is backfilled, and downgrade removes
only these columns and the five new master tables. See
[CLASSIFICATION_MASTER_SPEC.md](CLASSIFICATION_MASTER_SPEC.md) and
[REGION_MASTER_SPEC.md](REGION_MASTER_SPEC.md).

Migration `0022_region_membership_relationships` extends the region edge
constraint from `CONTAINS` to `CONTAINS` or `MEMBER_OF`; it preserves existing
region and relationship IDs. `CONTAINS` edges alone participate in geographic
hierarchy traversal and cycle detection. `MEMBER_OF` links countries to
economic/market regions and is queried separately. Downgrade refuses to remove
the new contract if `MEMBER_OF` rows remain, avoiding silent data loss.

## Industry Signal Aggregates (Sprint 17)

Migration `0023_industry_signal_aggregates` adds append-only aggregate snapshots
and contributor provenance. The snapshot stores explicit policy/calculation
versions, source and region scope, PIT cutoff, status, value, and coverage;
contributor rows preserve the original observation, source, revision, region,
availability/publication metadata, value, and classification references.
Foreign keys use RESTRICT. The repository flushes parent and contributors in the
caller-owned transaction and exposes no update/delete contract. Downgrade drops
only these new tables. See `INDUSTRY_SIGNAL_AGGREGATION_SPEC.md`.

Migration `0024_industry_signal_aggregate_scopes` adds the optional aggregate
region foreign key, a `scope_complete` compatibility marker, and a normalized
scope table containing aggregate and constituent region IDs, codes, and roles.
Existing snapshots are not assigned inferred constituents: known aggregate
identities are backfilled while old scopes remain incomplete. New snapshots
persist every requested constituent, including regions without eligible
observations. Downgrade removes the new scope table and added columns while
leaving Sprint 17 snapshots and contributor records from 0023 intact.

## Industry Supply & Demand (Sprint 19)

Migration `0027_industry_supply_demand_engine` adds append-only
`industry_supply_demand_snapshots`, `industry_supply_demand_inputs`, and
`industry_supply_demand_scopes` tables. It follows the actual prior head,
`0026_industry_inventory_input_composition`, and does not alter earlier
migrations or existing Sprint 15–18 rows. The snapshot stores the complete
versioned configuration, phase/status, values, coverage measures, and reasons.
Input rows retain selected and excluded source snapshot provenance, including
actual contributor regions and revision references. Scope rows separately
preserve the requested region set and actual contributing region set; retrieval
does not reconstruct constituents from Region relationships. Foreign keys use
RESTRICT, numeric fields follow the existing NUMERIC precision contracts, and
the repository flushes parent/children without committing. Downgrade removes
only the three Sprint 19 tables. See
`INDUSTRY_SUPPLY_DEMAND_ENGINE_SPEC.md`.

## Industry Cycle Analysis (Sprint 20)

Migration `0028_industry_cycle_analysis` follows
`0027_industry_supply_demand_engine` and additively creates
`industry_cycle_snapshots`, `industry_cycle_inputs`, and
`industry_cycle_scopes`. Snapshots preserve phase, transition/persistence, the
complete versioned rule configuration, JSON component values (Decimal values
encoded as strings), calculation version, coverage, PIT timestamps, and unavailable reasons. Input
rows reference selected or excluded Sprint 17–19 snapshots with availability,
source, period, coverage, and reason metadata. Scope rows retain requested and
actual contributing regions separately. Foreign keys use RESTRICT; the
repository appends and flushes only. Downgrade removes only the three Sprint 20
tables.

## Industry Cycle Calibration (Sprint 21)

Migration `0029_industry_cycle_calibration` follows
`0028_industry_cycle_analysis`. It additively creates append-only run,
candidate, fold, and input-audit tables. Runs preserve a canonical request hash,
PIT cutoff and complete candidate request; fold rows keep train/validation
boundaries and nullable metrics; input rows reference Sprint 20 snapshots and
retain inclusion/exclusion reasons and the full cohort signature. Sprint 19
lineage is resolved from the referenced immutable snapshots, including Demand
Region, source/unit/currency, config values/versions, calculation versions, and
classification/policy references. The schema enforces that no candidate is
automatically selected. Existing Sprint 19 and Sprint 20 data is read-only,
foreign keys use RESTRICT, repository writes flush only, and downgrade removes
only these four tables. See `INDUSTRY_CYCLE_CALIBRATION_SPEC.md`.

## Facility Capacity Engine (Sprint 22)

Migration `0030_sprint22_facility_capacity` follows the observed Alembic head
`0029_industry_cycle_calibration`. It is additive and creates the facility
identity shell and descriptive revisions, source-scoped external identifiers,
effective-dated operator/owner relationships, bitemporal classification
history, controlled capacity products, immutable source-policy versions,
baselines, event revisions, facility snapshots/input audit, aggregate scope
headers/member ledgers, and aggregate result rows. Earlier migrations and
Sprint 15–21 tables are not altered.

The `facilities` table contains only its stable identifier and creation audit
timestamps. Mutable descriptive attributes and identity status are held in
append-only `facility_revisions`; historical aggregation filters those rows by
`available_at <= as_of` before selecting the visible revision.
Classification revision natural keys include facility, dimension, effective
start, source, and stable source record key. Supersession foreign keys remain
inside that natural key, allowing deterministic PIT tip selection without
cross-source revision mixing. Source-policy rows persist their availability
time and status alongside the canonical payload and digest.

All facility, source, company, industry, sub-industry, region, product, policy,
baseline, event, snapshot, and aggregate lineage uses RESTRICT foreign keys.
Composite `(record_id, facility_id)` keys prevent an input or scope member from
referencing another facility's revision/snapshot. Series natural keys include
product/process, metric, unit, currency key, source, effective date, and
revision. Partial unique indexes enforce a single active external identity and
a single finalized deterministic scope request. Scope members have one unique
row per `(aggregate_scope_id, facility_id)`; headers store the requested-member
count and canonical SHA-256 manifest. The header is the request authority and
the separate `facility_capacity_aggregates` row is the only aggregate numeric
authority.

Policy payloads are stored as binary-collated SQLite TEXT with exact CJSON-1
UTF-8 bytes and SHA-256. Append-only triggers guard facility revisions,
policies, capacity evidence, snapshots, inputs, members, and result rows. Scope
headers may transition once from BUILDING to FINALIZED; members can be inserted
only while BUILDING, and result insertion requires a finalized header. Empty
requested sets finalize with the empty-byte digest and persist an UNAVAILABLE,
NULL result with `EMPTY_REQUESTED_SET`. Repository writes flush only. Downgrade
drops Sprint 22 triggers, indexes, and tables in dependency order, preserving
all earlier rows.
