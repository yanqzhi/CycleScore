"""Domain-owned CRUD repository contracts for master data."""

from abc import ABC, abstractmethod
from datetime import date, datetime

from cyclescope.domain.entities import Industry
from cyclescope.domain.entities.classification import (
    ClassificationScheme,
    ClassificationVersion,
    IndustryClassificationMapping,
)
from cyclescope.domain.entities.company import Company
from cyclescope.domain.entities.company_industry_exposure import CompanyIndustryExposure
from cyclescope.domain.entities.cycle_score import CycleScore
from cyclescope.domain.entities.daily_price import DailyPrice
from cyclescope.domain.entities.data_source import DataSource
from cyclescope.domain.entities.exchange import Exchange
from cyclescope.domain.entities.facility_capacity import (
    CapacityAggregateMember,
    CapacityAggregateScope,
    CapacityBaseline,
    CapacityEvent,
    CapacityProduct,
    CapacitySourcePolicy,
    Facility,
    FacilityCapacityAggregate,
    FacilityCapacitySnapshot,
    FacilityClassificationHistory,
    FacilityCompanyRelationship,
    FacilityExternalIdentifier,
    FacilityRevision,
)
from cyclescope.domain.entities.financial_data import (
    FinancialItem,
    FinancialItemMapping,
    FinancialStatement,
    FinancialStatementItem,
)
from cyclescope.domain.entities.fx_rate import FxRate
from cyclescope.domain.entities.industry_cycle import IndustryCycleSnapshot
from cyclescope.domain.entities.industry_cycle_calibration import (
    IndustryCycleCalibrationRun,
)
from cyclescope.domain.entities.industry_inventory import IndustryInventorySnapshot
from cyclescope.domain.entities.industry_signal import (
    IndustrySignalObservation,
    IndustrySignalType,
)
from cyclescope.domain.entities.industry_signal_aggregate import (
    IndustrySignalAggregateSnapshot,
)
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandSnapshot,
)
from cyclescope.domain.entities.ingestion import IngestionRun, RawDataRecord
from cyclescope.domain.entities.inventory import InventorySnapshot
from cyclescope.domain.entities.listing import Listing
from cyclescope.domain.entities.listing_status_event import ListingStatusEvent
from cyclescope.domain.entities.normalized_earnings import (
    EarningsMetric,
    NormalizedEarningsResult,
)
from cyclescope.domain.entities.region import Region, RegionRelationship
from cyclescope.domain.entities.security import Security
from cyclescope.domain.entities.security_identifier import SecurityIdentifier
from cyclescope.domain.entities.sub_industry import SubIndustry
from cyclescope.domain.entities.valuation import (
    ValuationMetricCode,
    ValuationMetricDefinition,
    ValuationMetricValue,
)
from cyclescope.domain.entities.valuation_percentile import (
    ValuationPercentileResult,
)
from cyclescope.domain.entities.value_score import ValueScore
from cyclescope.domain.value_objects.financial_data import (
    ConsolidationScope,
    FiscalPeriod,
    StatementType,
)
from cyclescope.domain.value_objects.market_data import CurrencyPair, MarketDataPeriod
from cyclescope.domain.value_objects.security_identifier import (
    IdentifierUniquenessScope,
)


class Repository[EntityT](ABC):
    """CRUD contract for an immutable domain entity."""

    @abstractmethod
    def create(self, entity: EntityT) -> EntityT:
        """Persist an entity and return it with its assigned identity."""

    @abstractmethod
    def get_by_id(self, entity_id: int) -> EntityT | None:
        """Return an entity by identifier, or ``None`` when it is absent."""

    @abstractmethod
    def list(self, *, limit: int = 100, offset: int = 0) -> list[EntityT]:
        """Return a page of entities."""

    @abstractmethod
    def update(self, entity: EntityT) -> EntityT | None:
        """Update an entity and return it, or ``None`` when it is absent."""

    @abstractmethod
    def delete(self, entity_id: int) -> bool:
        """Delete by identifier and report whether a row was removed."""


class FacilityCapacityRepository(ABC):
    """Append-only Sprint 22 persistence port; methods flush only."""

    @abstractmethod
    def create_facility(self, entity: Facility) -> Facility: ...

    @abstractmethod
    def get_facility(self, facility_id: int) -> Facility | None: ...

    @abstractmethod
    def list_facility_revisions(
        self, facility_id: int
    ) -> tuple[FacilityRevision, ...]: ...

    @abstractmethod
    def create_product(self, entity: CapacityProduct) -> CapacityProduct: ...

    @abstractmethod
    def get_product_id(self, product_process_code: str) -> int | None: ...

    @abstractmethod
    def get_sub_industry_parent_id(self, sub_industry_id: int) -> int | None: ...

    @abstractmethod
    def create_facility_revision(
        self, entity: FacilityRevision
    ) -> FacilityRevision: ...

    @abstractmethod
    def create_external_identifier(
        self, entity: FacilityExternalIdentifier
    ) -> FacilityExternalIdentifier: ...

    @abstractmethod
    def find_external_identifier(
        self, source_id: int, namespace: str, external_id: str, as_of: datetime
    ) -> FacilityExternalIdentifier | None: ...

    @abstractmethod
    def create_company_relationship(
        self, entity: FacilityCompanyRelationship
    ) -> FacilityCompanyRelationship: ...

    @abstractmethod
    def list_company_relationships(
        self, facility_id: int
    ) -> tuple[FacilityCompanyRelationship, ...]: ...

    @abstractmethod
    def create_classification(
        self, entity: FacilityClassificationHistory
    ) -> FacilityClassificationHistory: ...

    @abstractmethod
    def list_classifications(
        self, facility_id: int
    ) -> tuple[FacilityClassificationHistory, ...]: ...

    @abstractmethod
    def create_source_policy(
        self, entity: CapacitySourcePolicy
    ) -> CapacitySourcePolicy: ...

    @abstractmethod
    def get_source_policy(self, policy_id: int) -> CapacitySourcePolicy | None: ...

    @abstractmethod
    def create_baseline(self, entity: CapacityBaseline) -> CapacityBaseline: ...

    @abstractmethod
    def list_baselines(self, facility_id: int) -> tuple[CapacityBaseline, ...]: ...

    @abstractmethod
    def create_event(self, entity: CapacityEvent) -> CapacityEvent: ...

    @abstractmethod
    def list_events(self, facility_id: int) -> tuple[CapacityEvent, ...]: ...

    @abstractmethod
    def create_snapshot(
        self, entity: FacilityCapacitySnapshot
    ) -> FacilityCapacitySnapshot: ...

    @abstractmethod
    def list_snapshots(
        self, facility_ids: tuple[int, ...]
    ) -> tuple[FacilityCapacitySnapshot, ...]: ...

    @abstractmethod
    def create_aggregate_scope(
        self, entity: CapacityAggregateScope
    ) -> CapacityAggregateScope: ...

    @abstractmethod
    def create_aggregate_member(
        self, scope_id: int, entity: CapacityAggregateMember
    ) -> CapacityAggregateMember: ...

    @abstractmethod
    def finalize_aggregate_scope(
        self, scope_id: int, facility_ids: tuple[int, ...]
    ) -> None: ...

    @abstractmethod
    def create_aggregate(
        self, entity: FacilityCapacityAggregate
    ) -> FacilityCapacityAggregate: ...

    @abstractmethod
    def get_aggregate_by_scope(
        self, scope_id: int
    ) -> FacilityCapacityAggregate | None: ...


class IndustryRepository(Repository[Industry], ABC):
    """Industry persistence contract."""


class SubIndustryRepository(Repository[SubIndustry], ABC):
    """Sub-industry persistence contract."""


class CompanyRepository(Repository[Company], ABC):
    """Company persistence contract."""


class SecurityRepository(Repository[Security], ABC):
    """Security persistence contract."""


class ExchangeRepository(Repository[Exchange], ABC):
    """Exchange master persistence contract."""


class SecurityIdentifierRepository(Repository[SecurityIdentifier], ABC):
    """Security identifier persistence contract."""

    @abstractmethod
    def list_by_security(self, security_id: int) -> list[SecurityIdentifier]:
        """Return current and historical identifiers in effective-date order."""

    @abstractmethod
    def list_by_identifier(
        self,
        identifier_type: str,
        identifier_value: str,
        scope: IdentifierUniquenessScope,
    ) -> list[SecurityIdentifier]:
        """Return identifiers sharing a provider-neutral identifier scope."""


class ListingRepository(Repository[Listing], ABC):
    """Append-oriented exchange listing history persistence contract."""

    @abstractmethod
    def list_by_security(self, security_id: int) -> list[Listing]:
        """Return listing lifecycle records for one security."""

    @abstractmethod
    def list_by_exchange_ticker(self, exchange_id: int, ticker: str) -> list[Listing]:
        """Return lifecycle records for a ticker on one exchange."""


class ListingStatusEventRepository(ABC):
    """Append-only listing status history contract."""

    @abstractmethod
    def create(self, event: ListingStatusEvent) -> ListingStatusEvent:
        """Persist a status transition event."""

    @abstractmethod
    def list_by_listing(self, listing_id: int) -> list[ListingStatusEvent]:
        """Return chronological listing status transitions."""


class CompanyIndustryExposureRepository(Repository[CompanyIndustryExposure], ABC):
    """Company industry exposure persistence contract."""

    @abstractmethod
    def list_by_company(self, company_id: int) -> list[CompanyIndustryExposure]:
        """Return all effective and historical exposures for one company."""


class DataSourceRepository(Repository[DataSource], ABC):
    """Data source persistence contract."""


class IndustrySignalObservationRepository(ABC):
    """Append-only PIT industry signal repository contract."""

    @abstractmethod
    def create(
        self, observation: IndustrySignalObservation
    ) -> IndustrySignalObservation:
        """Insert one immutable signal revision."""

    @abstractmethod
    def exists_revision(self, observation: IndustrySignalObservation) -> bool:
        """Check the natural signal key and revision number."""

    @abstractmethod
    def list_available_as_of(
        self,
        industry_id: int,
        as_of: datetime,
        *,
        signal_type: IndustrySignalType | None = None,
        sub_industry_id: int | None = None,
        region_code: str | None = None,
        source_id: int | None = None,
    ) -> list[IndustrySignalObservation]:
        """Return source-scoped rows visible by ``as_of``.

        Apply both the availability cutoff and the observation date/period-end
        cutoff. Revision selection is left to Application after PIT filtering.
        """


class IndustrySignalAggregateRepository(ABC):
    """Append-only aggregate snapshot persistence; callers own transactions."""

    @abstractmethod
    def create(
        self, aggregate: IndustrySignalAggregateSnapshot
    ) -> IndustrySignalAggregateSnapshot:
        """Append the snapshot and all provenance contributors atomically."""

    @abstractmethod
    def get_by_id(self, aggregate_id: int) -> IndustrySignalAggregateSnapshot | None:
        """Retrieve one snapshot with its exact contributor audit rows."""

    @abstractmethod
    def list_by_industry(
        self,
        industry_id: int,
        *,
        signal_type: IndustrySignalType | None = None,
        as_of: datetime | None = None,
    ) -> list[IndustrySignalAggregateSnapshot]:
        """List immutable snapshots, optionally filtered by type and cutoff."""


class IndustryInventoryRepository(ABC):
    """Append-only industry inventory cycle analysis snapshots."""

    @abstractmethod
    def create(self, snapshot: IndustryInventorySnapshot) -> IndustryInventorySnapshot:
        """Append analysis and exact scope/input provenance; caller owns transaction."""

    @abstractmethod
    def get_by_id(self, snapshot_id: int) -> IndustryInventorySnapshot | None:
        """Retrieve one immutable analysis with stored scope and input references."""

    @abstractmethod
    def list_by_industry(
        self, industry_id: int, *, as_of: datetime | None = None
    ) -> list[IndustryInventorySnapshot]:
        """List append-only analysis history, optionally with a PIT cutoff."""


class IndustrySupplyDemandRepository(ABC):
    """Append-only Industry Supply & Demand snapshots."""

    @abstractmethod
    def create(
        self, snapshot: IndustrySupplyDemandSnapshot
    ) -> IndustrySupplyDemandSnapshot:
        """Append a snapshot and its scope/input audit rows; caller owns transaction."""

    @abstractmethod
    def get_by_id(self, snapshot_id: int) -> IndustrySupplyDemandSnapshot | None:
        """Retrieve a snapshot with deterministic scope and input provenance."""

    @abstractmethod
    def list_by_industry(
        self, industry_id: int, *, as_of: datetime | None = None
    ) -> list[IndustrySupplyDemandSnapshot]:
        """List append-only snapshots, optionally filtered by point-in-time cutoff."""


class IndustryCycleRepository(ABC):
    """Append-only point-in-time industry cycle assessments."""

    @abstractmethod
    def create(self, snapshot: IndustryCycleSnapshot) -> IndustryCycleSnapshot:
        """Append snapshot, scopes, and input audit rows; caller owns transaction."""

    @abstractmethod
    def get_by_id(self, snapshot_id: int) -> IndustryCycleSnapshot | None:
        """Retrieve a snapshot with its persisted scopes and inputs."""

    @abstractmethod
    def list_by_industry(
        self, industry_id: int, *, as_of: datetime | None = None
    ) -> list[IndustryCycleSnapshot]:
        """List append-only results with an optional PIT visibility cutoff."""


class IndustryCycleCalibrationRepository(ABC):
    """Append-only calibration reports; never a production-config store."""

    @abstractmethod
    def create(self, run: IndustryCycleCalibrationRun) -> IndustryCycleCalibrationRun:
        """Append a run and all candidate/fold/input audit rows."""

    @abstractmethod
    def get_by_id(self, run_id: int) -> IndustryCycleCalibrationRun | None:
        """Retrieve an immutable report with its complete audit trail."""


class ClassificationSchemeRepository(ABC):
    """Read and append classification scheme identities."""

    @abstractmethod
    def create(self, scheme: ClassificationScheme) -> ClassificationScheme: ...

    @abstractmethod
    def get_by_id(self, scheme_id: int) -> ClassificationScheme | None: ...

    @abstractmethod
    def get_by_code(self, scheme_code: str) -> ClassificationScheme | None: ...

    @abstractmethod
    def list(
        self, *, limit: int = 100, offset: int = 0
    ) -> list[ClassificationScheme]: ...


class ClassificationVersionRepository(ABC):
    """Read and append immutable classification releases."""

    @abstractmethod
    def create(self, version: ClassificationVersion) -> ClassificationVersion: ...

    @abstractmethod
    def get_by_id(self, version_id: int) -> ClassificationVersion | None: ...

    @abstractmethod
    def get_by_scheme_and_code(
        self, scheme_id: int, version_code: str
    ) -> ClassificationVersion | None: ...

    @abstractmethod
    def list_by_scheme(self, scheme_id: int) -> list[ClassificationVersion]: ...


class IndustryClassificationMappingRepository(ABC):
    """Read and append historical external-to-internal classification maps."""

    @abstractmethod
    def create(
        self, mapping: IndustryClassificationMapping
    ) -> IndustryClassificationMapping: ...

    @abstractmethod
    def get_by_id(self, mapping_id: int) -> IndustryClassificationMapping | None: ...

    @abstractmethod
    def list_by_version_and_code(
        self, version_id: int, external_code: str
    ) -> list[IndustryClassificationMapping]: ...


class RegionRepository(ABC):
    """Read and append stable region identities."""

    @abstractmethod
    def create(self, region: Region) -> Region: ...

    @abstractmethod
    def get_by_id(self, region_id: int) -> Region | None: ...

    @abstractmethod
    def get_by_code(self, region_code: str) -> Region | None: ...

    @abstractmethod
    def list(self) -> list[Region]: ...


class RegionRelationshipRepository(ABC):
    """Read and append containment edges in the region graph."""

    @abstractmethod
    def create(self, relationship: RegionRelationship) -> RegionRelationship: ...

    @abstractmethod
    def exists(self, relationship: RegionRelationship) -> bool: ...

    @abstractmethod
    def list_all(self) -> list[RegionRelationship]: ...

    @abstractmethod
    def list_by_parent(self, parent_region_id: int) -> list[RegionRelationship]: ...

    @abstractmethod
    def list_by_child(self, child_region_id: int) -> list[RegionRelationship]: ...


class DailyPriceRepository(ABC):
    """Append-only repository for daily price revisions."""

    @abstractmethod
    def save(self, price: DailyPrice) -> bool:
        """Insert a new revision; return false if its unique key already exists."""

    @abstractmethod
    def get_by_security_and_period(
        self,
        security_id: int,
        period: MarketDataPeriod,
        as_of: datetime,
        source_id: int | None = None,
    ) -> list[DailyPrice]:
        """Return eligible latest revisions per source/date, ordered by date/source.

        Implementations must require aware ``as_of``, apply both
        ``available_at <= as_of`` and ``observation_date <= UTC-date(as_of)``,
        and choose the highest eligible revision for each source/date key.
        """

    @abstractmethod
    def get_preceding_by_security(
        self,
        security_id: int,
        start_date: date,
        as_of: datetime,
        source_id: int | None = None,
        *,
        limit_per_source: int = 20,
    ) -> list[DailyPrice]:
        """Return up to N latest eligible observations before start per source.

        Availability, future-date, and revision-selection rules match the period query.
        """

    @abstractmethod
    def get_latest_available(
        self, security_id: int, as_of: datetime, source_id: int | None = None
    ) -> DailyPrice | None:
        """Return one deterministic newest observation available by ``as_of``.

        Use ``get_latest_by_source`` when results must preserve every source.
        """

    @abstractmethod
    def get_latest_by_source(
        self, security_id: int, as_of: datetime, source_id: int | None = None
    ) -> list[DailyPrice]:
        """Return one latest eligible observation for each selected source.

        Availability, future-date, and revision-selection rules match the period query.
        """

    @abstractmethod
    def exists(
        self,
        security_id: int,
        observation_date: date,
        source_id: int,
        revision_number: int,
    ) -> bool:
        """Check the unique observation and revision key."""

    @abstractmethod
    def get_revisions(
        self, security_id: int, observation_date: date, source_id: int
    ) -> list[DailyPrice]:
        """Return every stored revision for one source/date in revision order."""


class FxRateRepository(ABC):
    """Append-only repository for FX rate revisions."""

    @abstractmethod
    def save(self, rate: FxRate) -> bool:
        """Insert a new revision; return false if its unique key already exists."""

    @abstractmethod
    def get_by_pair_and_period(
        self,
        pair: CurrencyPair,
        period: MarketDataPeriod,
        as_of: datetime,
        source_id: int | None = None,
    ) -> list[FxRate]:
        """Return eligible latest revisions per source/date, ordered by date/source.

        Implementations must require aware ``as_of``, apply both
        ``available_at <= as_of`` and ``observation_date <= UTC-date(as_of)``,
        and choose the highest eligible revision for each source/date key.
        """

    @abstractmethod
    def get_preceding_by_pair(
        self,
        pair: CurrencyPair,
        start_date: date,
        as_of: datetime,
        source_id: int | None = None,
        *,
        limit_per_source: int = 20,
    ) -> list[FxRate]:
        """Return up to N latest eligible rates before start per source.

        Availability, future-date, and revision-selection rules match the period query.
        """

    @abstractmethod
    def get_latest_available(
        self, pair: CurrencyPair, as_of: datetime, source_id: int | None = None
    ) -> FxRate | None:
        """Return one deterministic newest rate available by ``as_of``.

        Use ``get_latest_by_source`` when results must preserve every source.
        """

    @abstractmethod
    def get_latest_by_source(
        self, pair: CurrencyPair, as_of: datetime, source_id: int | None = None
    ) -> list[FxRate]:
        """Return one latest eligible rate for each selected source.

        Availability, future-date, and revision-selection rules match the period query.
        """

    @abstractmethod
    def exists(
        self,
        pair: CurrencyPair,
        observation_date: date,
        source_id: int,
        revision_number: int,
    ) -> bool:
        """Check the unique pair/date/source/revision key."""

    @abstractmethod
    def get_revisions(
        self, pair: CurrencyPair, observation_date: date, source_id: int
    ) -> list[FxRate]:
        """Return every stored revision for one source/date in revision order."""


class FinancialStatementRepository(ABC):
    """Append-only statements with source-specific as-of revisions."""

    @abstractmethod
    def create(self, entity: FinancialStatement) -> FinancialStatement: ...
    @abstractmethod
    def get_by_id(self, entity_id: int) -> FinancialStatement | None: ...
    @abstractmethod
    def list_by_company(self, company_id: int) -> list[FinancialStatement]: ...
    @abstractmethod
    def get_available_as_of(
        self,
        company_id: int,
        as_of: datetime,
        *,
        statement_type: StatementType | None = None,
        source_id: int | None = None,
    ) -> list[FinancialStatement]: ...
    @abstractmethod
    def get_revisions(
        self,
        company_id: int,
        source_id: int,
        statement_type: StatementType,
        period_start: date | None,
        period_end: date,
        accounting_standard: str,
        consolidation_scope: ConsolidationScope,
        fiscal_year: int,
        fiscal_period: FiscalPeriod,
    ) -> list[FinancialStatement]: ...
    @abstractmethod
    def exists_revision(self, entity: FinancialStatement) -> bool: ...


class FinancialItemRepository(ABC):
    @abstractmethod
    def create(self, entity: FinancialItem) -> FinancialItem: ...
    @abstractmethod
    def get_by_id(self, entity_id: int) -> FinancialItem | None: ...
    @abstractmethod
    def get_by_code(self, item_code: str) -> FinancialItem | None: ...
    @abstractmethod
    def list_by_statement_type(
        self, statement_type: StatementType
    ) -> list[FinancialItem]: ...


class FinancialStatementItemRepository(ABC):
    @abstractmethod
    def create(self, entity: FinancialStatementItem) -> FinancialStatementItem: ...
    @abstractmethod
    def list_by_statement(self, statement_id: int) -> list[FinancialStatementItem]: ...


class FinancialItemMappingRepository(ABC):
    @abstractmethod
    def create(self, entity: FinancialItemMapping) -> FinancialItemMapping: ...
    @abstractmethod
    def exists_mapping(
        self, source_id: int, source_item_code: str, accounting_standard: str | None
    ) -> bool: ...
    @abstractmethod
    def resolve_source_item(
        self,
        source_id: int,
        source_item_code: str,
        accounting_standard: str | None = None,
    ) -> FinancialItemMapping | None: ...


class ValuationMetricRepository(ABC):
    """Read and register versioned standardized metric definitions."""

    @abstractmethod
    def create(
        self, metric: ValuationMetricDefinition
    ) -> ValuationMetricDefinition: ...

    @abstractmethod
    def get_by_code(
        self, metric_code: ValuationMetricCode
    ) -> ValuationMetricDefinition | None: ...

    @abstractmethod
    def list_active(self) -> list[ValuationMetricDefinition]: ...


class ValuationMetricValueRepository(ABC):
    """Append-only persistence and point-in-time retrieval for metric values."""

    @abstractmethod
    def create(self, value: ValuationMetricValue) -> ValuationMetricValue: ...

    @abstractmethod
    def get_as_of(
        self,
        security_id: int,
        metric_code: ValuationMetricCode,
        observation_date: date,
        as_of: datetime,
    ) -> ValuationMetricValue | None: ...

    @abstractmethod
    def get_by_id(self, snapshot_id: int) -> ValuationMetricValue | None: ...

    @abstractmethod
    def list_by_security(
        self,
        security_id: int,
        metric_code: ValuationMetricCode | None = None,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        as_of: datetime | None = None,
    ) -> list[ValuationMetricValue]: ...


class RawDataRecordRepository(ABC):
    """Append-only raw acquisition storage contract."""

    @abstractmethod
    def create(self, record: RawDataRecord) -> RawDataRecord:
        """Persist payload bytes and their verified checksum without mutation."""

    @abstractmethod
    def get_by_id(self, record_id: int) -> RawDataRecord | None:
        """Retrieve the original immutable payload and provenance."""


class IngestionRunRepository(ABC):
    """Persistence contract for auditable ingestion lifecycle records."""

    @abstractmethod
    def create(self, run: IngestionRun) -> IngestionRun: ...

    @abstractmethod
    def update(self, run: IngestionRun) -> IngestionRun: ...

    @abstractmethod
    def get_by_id(self, run_id: int) -> IngestionRun | None: ...


class NormalizedEarningsRepository(ABC):
    """Append-only normalized earnings result persistence contract."""

    @abstractmethod
    def create(self, result: NormalizedEarningsResult) -> NormalizedEarningsResult:
        """Append a calculation and return it with a new identity."""

    @abstractmethod
    def get_by_id(self, result_id: int) -> NormalizedEarningsResult | None:
        """Read one persisted normalized earnings calculation."""

    @abstractmethod
    def list_by_company(
        self,
        company_id: int,
        *,
        metric: EarningsMetric | None = None,
        as_of: datetime | None = None,
        start_date: date | None = None,
    ) -> list[NormalizedEarningsResult]:
        """List calculations with optional metric and PIT cutoff filters."""


class ValuationPercentileRepository(ABC):
    """Append-only percentile snapshot persistence contract."""

    @abstractmethod
    def create(self, result: ValuationPercentileResult) -> ValuationPercentileResult:
        """Append one result and its exact observation audit rows."""

    @abstractmethod
    def get_by_id(self, result_id: int) -> ValuationPercentileResult | None:
        """Retrieve a stored percentile snapshot."""

    @abstractmethod
    def list_by_security(
        self, security_id: int, *, as_of: datetime | None = None
    ) -> list[ValuationPercentileResult]:
        """Read immutable snapshots optionally restricted by their cutoff."""


class ValueScoreRepository(ABC):
    """Append-only Value Score persistence contract."""

    @abstractmethod
    def create(self, result: ValueScore) -> ValueScore:
        """Append a score snapshot; callers own the transaction."""

    @abstractmethod
    def get_by_id(self, result_id: int) -> ValueScore | None:
        """Read one immutable Value Score snapshot."""

    @abstractmethod
    def list_by_security(
        self, security_id: int, *, as_of: datetime | None = None
    ) -> list[ValueScore]:
        """Read immutable score snapshots optionally restricted by cutoff."""


class CycleScoreRepository(ABC):
    """Append-only Cycle Score persistence contract."""

    @abstractmethod
    def create(self, result: CycleScore) -> CycleScore:
        """Append one Cycle Score snapshot; caller owns the transaction."""

    @abstractmethod
    def get_by_id(self, result_id: int) -> CycleScore | None:
        """Read one immutable Cycle Score snapshot."""

    @abstractmethod
    def list_by_company(
        self, company_id: int, *, as_of: datetime | None = None
    ) -> list[CycleScore]:
        """Read immutable company snapshots optionally restricted by cutoff."""


class InventorySnapshotRepository(ABC):
    """Append-only company-level inventory calculation snapshots."""

    @abstractmethod
    def create(self, result: InventorySnapshot) -> InventorySnapshot:
        """Append a calculation snapshot; caller owns the transaction."""

    @abstractmethod
    def list_by_company(
        self, company_id: int, *, as_of: datetime | None = None
    ) -> list[InventorySnapshot]:
        """Read snapshots without changing historical records."""
