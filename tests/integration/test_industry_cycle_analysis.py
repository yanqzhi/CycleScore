"""SQLite persistence and migration tests for Industry Cycle Analysis."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from cyclescope.application.dto.industry_cycle import AnalyzeIndustryCycleRequest
from cyclescope.application.use_cases.industry_cycle import AnalyzeIndustryCycle
from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleConfig,
    IndustryCycleInputReference,
)
from cyclescope.domain.entities.industry_signal import (
    IndustrySignalObservation,
    IndustrySignalTemporalKind,
    IndustrySignalType,
    IndustrySignalUnit,
)
from cyclescope.domain.entities.industry_signal_aggregate import (
    AggregateInputRole,
    AggregateScopeRole,
    AggregateStatus,
    AggregationOperation,
    AggregationPolicyCode,
    IndustrySignalAggregateContributor,
    IndustrySignalAggregateScope,
    IndustrySignalAggregateSnapshot,
)
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandConfig,
    IndustrySupplyDemandInputReference,
    IndustrySupplyDemandPhase,
    IndustrySupplyDemandSnapshot,
    IndustrySupplyDemandStatus,
)
from cyclescope.domain.services.industry_cycle import calculate_industry_cycle
from cyclescope.infrastructure.database.models.master_data import (
    DataSourceModel,
    IndustryModel,
)
from cyclescope.infrastructure.database.models.region import RegionModel
from cyclescope.infrastructure.database.repositories.industry_cycle import (
    SQLAlchemyIndustryCycleRepository,
)
from cyclescope.infrastructure.database.repositories.industry_signal import (
    SQLAlchemyIndustrySignalObservationRepository,
)
from cyclescope.infrastructure.database.repositories.industry_signal_aggregate import (
    SQLAlchemyIndustrySignalAggregateRepository,
)
from cyclescope.infrastructure.database.repositories.industry_supply_demand import (
    SQLAlchemyIndustrySupplyDemandRepository,
)
from cyclescope.infrastructure.database.session import create_database_engine

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _result():
    return calculate_industry_cycle(
        supply_demand_snapshots=(),
        capacity_aggregates=(),
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        target_period_end=date(2025, 12, 31),
        as_of=NOW,
        calculated_at=NOW,
        config=IndustryCycleConfig(
            version=1,
            transition_policy_version=1,
            minimum_coverage=Decimal("0.8"),
            minimum_evidence_coverage=Decimal("0.5"),
            confirmation_periods=2,
        ),
    )


def test_cycle_snapshot_round_trip_and_caller_rollback(session: Session) -> None:
    session.add(IndustryModel(id=1, code="TEST", name="Test industry"))
    session.add(
        RegionModel(
            id=1,
            region_code="WORLD",
            name="World",
            region_type="GLOBAL",
            is_active=True,
        )
    )
    session.add(
        RegionModel(
            id=2,
            region_code="JP",
            name="Japan",
            region_type="COUNTRY",
            country_code="JP",
            is_active=True,
        )
    )
    session.flush()
    repository = SQLAlchemyIndustryCycleRepository(session)
    stored = repository.create(_result())
    session.commit()

    restored = repository.get_by_id(stored.id or 0)
    assert restored is not None
    assert restored.requested_scope == ((2, "JP"),)
    assert restored.contributing_regions == ()
    assert restored.config == _result().config
    assert restored.calculation_version == 1
    assert repository.list_by_industry(1, as_of=NOW) == [restored]

    repository.create(_result())
    session.rollback()
    assert len(repository.list_by_industry(1, as_of=NOW)) == 1


def test_persisted_capacity_aggregate_is_preserved_in_cycle_audit(
    session: Session,
) -> None:
    session.add(IndustryModel(id=1, code="TEST", name="Test industry"))
    session.add(
        DataSourceModel(
            id=1,
            code="TEST_SOURCE",
            name="Test source",
            provider_type="test",
        )
    )
    session.add_all(
        [
            RegionModel(
                id=1,
                region_code="WORLD",
                name="World",
                region_type="GLOBAL",
                is_active=True,
            ),
            RegionModel(
                id=2,
                region_code="JP",
                name="Japan",
                region_type="COUNTRY",
                country_code="JP",
                is_active=True,
            ),
        ]
    )
    session.flush()
    observation = SQLAlchemyIndustrySignalObservationRepository(session).create(
        IndustrySignalObservation(
            industry_id=1,
            source_id=1,
            signal_type=IndustrySignalType.CAPACITY_UTILIZATION,
            region_code="JP",
            unit_code=IndustrySignalUnit.PERCENTAGE,
            value=Decimal(100),
            publication_date=date(2025, 12, 31),
            publication_datetime=NOW,
            available_at=NOW,
            collected_at=NOW,
            revision_number=1,
            observation_date=date(2025, 12, 31),
        )
    )
    contributor = IndustrySignalAggregateContributor(
        observation_id=observation.id or 0,
        source_id=1,
        revision_number=1,
        region_code="JP",
        observation_date=date(2025, 12, 31),
        period_start=None,
        period_end=None,
        publication_date=date(2025, 12, 31),
        publication_datetime=NOW,
        available_at=NOW,
        collected_at=NOW,
        source_reference="capacity-utilization-901",
        role=AggregateInputRole.MEASURE,
        value=Decimal(100),
        unit_code=IndustrySignalUnit.PERCENTAGE,
        currency_code=None,
        classification_version_id=None,
        classification_mapping_id=None,
        included=True,
    )
    capacity = IndustrySignalAggregateSnapshot(
        industry_id=1,
        sub_industry_id=None,
        signal_type=IndustrySignalType.CAPACITY_UTILIZATION,
        temporal_kind=IndustrySignalTemporalKind.POINT,
        aggregate_region_code="WORLD",
        aggregate_region_id=1,
        requested_scopes=(
            IndustrySignalAggregateScope(1, "WORLD", AggregateScopeRole.AGGREGATE),
            IndustrySignalAggregateScope(2, "JP", AggregateScopeRole.CONSTITUENT),
        ),
        scope_complete=True,
        source_id=1,
        unit_code=IndustrySignalUnit.PERCENTAGE,
        currency_code=None,
        observation_date=date(2025, 12, 31),
        period_start=None,
        period_end=None,
        as_of=NOW,
        calculated_at=NOW,
        policy_code=AggregationPolicyCode.CAPACITY_WEIGHTED_UTILIZATION,
        policy_version=1,
        calculation_version=1,
        operation=AggregationOperation.CAPACITY_WEIGHTED_AVERAGE,
        minimum_coverage=Decimal("0.8"),
        value=Decimal(100),
        status=AggregateStatus.AVAILABLE,
        expected_contributor_count=1,
        actual_contributor_count=1,
        coverage_ratio=Decimal(1),
        confidence=None,
        missing_reasons=(),
        validation_warnings=(),
        contributors=(contributor,),
    )
    aggregates = SQLAlchemyIndustrySignalAggregateRepository(session)
    stored_capacity = aggregates.create(capacity)
    restored_capacity = aggregates.get_by_id(stored_capacity.id or 0)
    assert restored_capacity is not None
    reference = IndustryCycleInputReference(
        role="CURRENT_CAPACITY_UTILIZATION",
        supply_demand_snapshot_id=None,
        aggregate_id=stored_capacity.id,
        inventory_snapshot_id=None,
        period_start=None,
        period_end=date(2025, 12, 31),
        source_id=1,
        unit_code=IndustrySignalUnit.PERCENTAGE.value,
        currency_code=None,
        available_at=NOW,
        contributing_regions=((2, "JP"),),
        coverage=Decimal(1),
    )
    cycle = replace(_result(), source_id=1, input_references=(reference,))
    cycles = SQLAlchemyIndustryCycleRepository(session)
    saved = cycles.create(cycle)
    session.commit()
    restored = cycles.get_by_id(saved.id or 0)
    assert restored is not None
    assert restored.input_references == (reference,)
    assert restored_capacity.value == Decimal(100)


def _signal_snapshot(
    signal: IndustrySignalType,
    *,
    aggregate_id: int,
    observation_id: int,
    value: str,
    source_id: int = 1,
    policy_version: int = 1,
    calculation_version: int = 1,
) -> IndustrySignalAggregateSnapshot:
    period_end = date(2025, 12, 31)
    is_capacity = signal is IndustrySignalType.CAPACITY_UTILIZATION
    contributor = IndustrySignalAggregateContributor(
        observation_id=observation_id,
        source_id=source_id,
        revision_number=1,
        region_code="JP",
        observation_date=period_end if is_capacity else None,
        period_start=None if is_capacity else date(2025, 12, 1),
        period_end=None if is_capacity else period_end,
        publication_date=period_end,
        publication_datetime=NOW,
        available_at=NOW,
        collected_at=NOW,
        source_reference=f"signal-{aggregate_id}",
        role=AggregateInputRole.MEASURE,
        value=Decimal(value),
        unit_code=(
            IndustrySignalUnit.PERCENTAGE if is_capacity else IndustrySignalUnit.TONNE
        ),
        currency_code=None,
        classification_version_id=None,
        classification_mapping_id=None,
        included=True,
    )
    return IndustrySignalAggregateSnapshot(
        industry_id=1,
        sub_industry_id=None,
        signal_type=signal,
        temporal_kind=(
            IndustrySignalTemporalKind.POINT
            if is_capacity
            else IndustrySignalTemporalKind.PERIOD
        ),
        aggregate_region_code="WORLD",
        aggregate_region_id=1,
        requested_scopes=(
            IndustrySignalAggregateScope(1, "WORLD", AggregateScopeRole.AGGREGATE),
            IndustrySignalAggregateScope(2, "JP", AggregateScopeRole.CONSTITUENT),
        ),
        scope_complete=True,
        source_id=source_id,
        unit_code=(
            IndustrySignalUnit.PERCENTAGE if is_capacity else IndustrySignalUnit.TONNE
        ),
        currency_code=None,
        observation_date=period_end if is_capacity else None,
        period_start=None if is_capacity else date(2025, 12, 1),
        period_end=None if is_capacity else period_end,
        as_of=NOW,
        calculated_at=NOW,
        policy_code=(
            AggregationPolicyCode.CAPACITY_WEIGHTED_UTILIZATION
            if is_capacity
            else AggregationPolicyCode.FLOW_SUM
        ),
        policy_version=policy_version,
        calculation_version=calculation_version,
        operation=(
            AggregationOperation.CAPACITY_WEIGHTED_AVERAGE
            if is_capacity
            else AggregationOperation.SUM
        ),
        minimum_coverage=Decimal("0.8"),
        value=Decimal(value),
        status=AggregateStatus.AVAILABLE,
        expected_contributor_count=1,
        actual_contributor_count=1,
        coverage_ratio=Decimal(1),
        confidence=None,
        missing_reasons=(),
        validation_warnings=(),
        contributors=(contributor,),
        id=aggregate_id,
    )


def test_capacity_is_selected_from_persisted_s17_and_s19_repositories(
    session: Session,
) -> None:
    session.add(IndustryModel(id=1, code="TEST", name="Test industry"))
    session.add(
        DataSourceModel(
            id=1,
            code="TEST_SOURCE",
            name="Test source",
            provider_type="test",
        )
    )
    session.add_all(
        [
            RegionModel(
                id=1,
                region_code="WORLD",
                name="World",
                region_type="GLOBAL",
                is_active=True,
            ),
            RegionModel(
                id=2,
                region_code="JP",
                name="Japan",
                region_type="COUNTRY",
                country_code="JP",
                is_active=True,
            ),
        ]
    )
    session.flush()
    aggregates = SQLAlchemyIndustrySignalAggregateRepository(session)
    observations = SQLAlchemyIndustrySignalObservationRepository(session)
    production_observation = observations.create(
        IndustrySignalObservation(
            industry_id=1,
            source_id=1,
            signal_type=IndustrySignalType.PRODUCTION,
            region_code="JP",
            unit_code=IndustrySignalUnit.TONNE,
            value=Decimal(110),
            publication_date=date(2025, 12, 31),
            publication_datetime=NOW,
            available_at=NOW,
            collected_at=NOW,
            revision_number=1,
            period_start=date(2025, 12, 1),
            period_end=date(2025, 12, 31),
        )
    )
    shipments_observation = observations.create(
        IndustrySignalObservation(
            industry_id=1,
            source_id=1,
            signal_type=IndustrySignalType.SHIPMENTS,
            region_code="JP",
            unit_code=IndustrySignalUnit.TONNE,
            value=Decimal(100),
            publication_date=date(2025, 12, 31),
            publication_datetime=NOW,
            available_at=NOW,
            collected_at=NOW,
            revision_number=1,
            period_start=date(2025, 12, 1),
            period_end=date(2025, 12, 31),
        )
    )
    capacity_observation = observations.create(
        IndustrySignalObservation(
            industry_id=1,
            source_id=1,
            signal_type=IndustrySignalType.CAPACITY_UTILIZATION,
            region_code="JP",
            unit_code=IndustrySignalUnit.PERCENTAGE,
            value=Decimal(100),
            publication_date=date(2025, 12, 31),
            publication_datetime=NOW,
            available_at=NOW,
            collected_at=NOW,
            revision_number=1,
            observation_date=date(2025, 12, 31),
        )
    )
    production = aggregates.create(
        _signal_snapshot(
            IndustrySignalType.PRODUCTION,
            aggregate_id=701,
            observation_id=production_observation.id or 0,
            value="110",
        )
    )
    shipments = aggregates.create(
        _signal_snapshot(
            IndustrySignalType.SHIPMENTS,
            aggregate_id=702,
            observation_id=shipments_observation.id or 0,
            value="100",
        )
    )
    capacity = aggregates.create(
        _signal_snapshot(
            IndustrySignalType.CAPACITY_UTILIZATION,
            aggregate_id=703,
            observation_id=capacity_observation.id or 0,
            value="100",
        )
    )
    unsupported_capacity = aggregates.create(
        _signal_snapshot(
            IndustrySignalType.CAPACITY_UTILIZATION,
            aggregate_id=704,
            observation_id=capacity_observation.id or 0,
            value="99",
            policy_version=2,
        )
    )
    flow_references = tuple(
        IndustrySupplyDemandInputReference(
            role=role,
            aggregate_id=aggregate.id,
            inventory_snapshot_id=None,
            period_start=date(2025, 12, 1),
            period_end=date(2025, 12, 31),
            source_id=1,
            unit_code=IndustrySignalUnit.TONNE.value,
            currency_code=None,
            available_at=NOW,
            contributing_regions=((2, "JP"),),
            coverage=Decimal(1),
            policy_code=AggregationPolicyCode.FLOW_SUM.value,
            policy_version=1,
            calculation_version=1,
            classification_references=((None, None),),
            contributor_revisions=((aggregate.id or 1, 1, 1),),
        )
        for role, aggregate in (
            ("CURRENT_PRODUCTION", production),
            ("CURRENT_SHIPMENTS", shipments),
        )
    )
    supply_demand = IndustrySupplyDemandSnapshot(
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        contributing_regions=((2, "JP"),),
        source_id=1,
        unit_code=IndustrySignalUnit.TONNE.value,
        currency_code=None,
        period_start=date(2025, 12, 1),
        period_end=date(2025, 12, 31),
        observation_date=date(2025, 12, 31),
        as_of=NOW,
        calculated_at=NOW,
        phase=IndustrySupplyDemandPhase.BALANCED,
        status=IndustrySupplyDemandStatus.PARTIAL,
        production_value=Decimal(110),
        shipments_value=Decimal(100),
        flow_gap=Decimal(10),
        flow_gap_ratio=Decimal("0.1"),
        shipment_growth_yoy=Decimal("0.02"),
        inventory_snapshot_id=None,
        inventory_classification=None,
        inventory_trend=None,
        inventory_yoy_growth=None,
        inventory_growth_acceleration=None,
        inventory_coverage=None,
        inventory_confidence=None,
        coverage=Decimal(1),
        evidence_coverage=Decimal("0.6666667"),
        confidence=None,
        config=IndustrySupplyDemandConfig(
            version=1,
            minimum_coverage=Decimal("0.8"),
            flow_gap_tolerance=Decimal("0.1"),
            strong_demand_growth=Decimal("0.1"),
            negative_demand_growth=Decimal("-0.05"),
            inventory_accumulation_yoy=Decimal("0.1"),
            inventory_drawdown_yoy=Decimal("-0.1"),
            minimum_evidence_coverage=Decimal("0.5"),
        ),
        input_references=flow_references,
        unavailable_reasons=("Inventory evidence unavailable.",),
    )
    flow_repository = SQLAlchemyIndustrySupplyDemandRepository(session)
    stored_flow = flow_repository.create(supply_demand)
    cycle_repository = SQLAlchemyIndustryCycleRepository(session)
    result = AnalyzeIndustryCycle(
        flow_repository, aggregates, cycle_repository
    ).execute(
        AnalyzeIndustryCycleRequest(
            industry_id=1,
            aggregate_region_code="WORLD",
            aggregate_region_id=1,
            requested_scope=((2, "JP"),),
            target_period_end=date(2025, 12, 31),
            as_of=NOW,
            config=_result().config,
        )
    )
    capacity_reference = next(
        reference
        for reference in result.snapshot.input_references
        if reference.aggregate_id == capacity.id
    )
    assert capacity_reference.included
    assert capacity_reference.role == "CURRENT_CAPACITY_UTILIZATION"
    unsupported_reference = next(
        reference
        for reference in result.snapshot.input_references
        if reference.aggregate_id == unsupported_capacity.id
    )
    assert not unsupported_reference.included
    assert "Unsupported capacity utilization aggregation policy version" in (
        unsupported_reference.exclusion_reason or ""
    )
    assert result.snapshot.phase.value == "UNKNOWN"
    assert stored_flow.id is not None
    session.commit()
    restored = cycle_repository.get_by_id(result.snapshot.id or 0)
    assert restored is not None
    assert capacity_reference in restored.input_references
    assert unsupported_reference in restored.input_references


def test_application_use_case_uses_one_pit_cutoff_and_appends(session: Session) -> None:
    session.add(IndustryModel(id=1, code="TEST", name="Test industry"))
    session.add(
        RegionModel(
            id=1,
            region_code="WORLD",
            name="World",
            region_type="GLOBAL",
            is_active=True,
        )
    )
    session.add(
        RegionModel(
            id=2,
            region_code="JP",
            name="Japan",
            region_type="COUNTRY",
            country_code="JP",
            is_active=True,
        )
    )
    session.flush()

    class EmptyInputs:
        def __init__(self) -> None:
            self.cutoffs: list[datetime] = []

        def list_by_industry(
            self, industry_id: int, *, as_of: datetime
        ) -> list[object]:
            assert industry_id == 1
            self.cutoffs.append(as_of)
            return []

    supply = EmptyInputs()
    signals = EmptyInputs()
    cycles = SQLAlchemyIndustryCycleRepository(session)
    use_case = AnalyzeIndustryCycle(supply, signals, cycles)  # type: ignore[arg-type]
    result = use_case.execute(
        AnalyzeIndustryCycleRequest(
            industry_id=1,
            aggregate_region_code="WORLD",
            aggregate_region_id=1,
            requested_scope=((2, "JP"),),
            target_period_end=date(2025, 12, 31),
            as_of=datetime(2026, 1, 1, 9, tzinfo=timezone(timedelta(hours=9))),
            config=_result().config,
        )
    )
    assert supply.cutoffs == [NOW]
    assert signals.cutoffs == [NOW]
    assert result.snapshot.status.value == "INSUFFICIENT_DATA"
    assert cycles.get_by_id(result.snapshot.id or 0) is not None


def test_cycle_migration_is_additive_and_reversible(tmp_path: Path) -> None:
    database = tmp_path / "cycle_migration.db"
    config = Config(str(Path.cwd() / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0027_industry_supply_demand_engine")
    engine = create_database_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO industries "
            "(code, name, is_active, created_at, updated_at) "
            "VALUES ('KEEP', 'Keep row', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
    command.upgrade(config, "0028_industry_cycle_analysis")
    assert {
        "industry_cycle_snapshots",
        "industry_cycle_inputs",
        "industry_cycle_scopes",
    } <= set(inspect(engine).get_table_names())
    command.downgrade(config, "0027_industry_supply_demand_engine")
    assert not {
        "industry_cycle_snapshots",
        "industry_cycle_inputs",
        "industry_cycle_scopes",
    } & set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert (
            connection.exec_driver_sql(
                "SELECT name FROM industries WHERE code = 'KEEP'"
            ).scalar_one()
            == "Keep row"
        )
    engine.dispose()
