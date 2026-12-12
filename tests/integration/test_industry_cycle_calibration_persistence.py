"""SQLite audit, rollback, and migration tests for Sprint 21."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleConfig,
    IndustryCycleConfirmation,
    IndustryCycleDirection,
    IndustryCycleInputReference,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
    IndustryCycleStatus,
    IndustryCycleTransition,
)
from cyclescope.domain.entities.industry_cycle_calibration import (
    CalibrationCandidate,
    IndustryCycleCalibrationRequest,
)
from cyclescope.domain.services.industry_cycle_calibration import (
    calibrate_industry_cycle,
)
from cyclescope.infrastructure.database import models as _all_models  # noqa: F401
from cyclescope.infrastructure.database.models.industry_cycle_calibration import (
    IndustryCycleCalibrationRunModel,
)
from cyclescope.infrastructure.database.models.industry_supply_demand import (
    IndustrySupplyDemandScopeModel,
    IndustrySupplyDemandSnapshotModel,
)
from cyclescope.infrastructure.database.models.master_data import (
    DataSourceModel,
    IndustryModel,
)
from cyclescope.infrastructure.database.models.region import RegionModel
from cyclescope.infrastructure.database.repositories.industry_cycle import (
    SQLAlchemyIndustryCycleRepository,
)
from cyclescope.infrastructure.database.repositories.industry_cycle_calibration import (
    SQLAlchemyIndustryCycleCalibrationRepository,
)
from cyclescope.infrastructure.database.repositories.industry_supply_demand import (
    SQLAlchemyIndustrySupplyDemandRepository,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _cycle(
    period: date, *, demand_snapshot_id: int | None = None
) -> IndustryCycleSnapshot:
    return IndustryCycleSnapshot(
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        contributing_regions=((2, "JP"),),
        source_id=1,
        unit_code="TONNE",
        currency_code=None,
        target_period_end=period,
        period_start=period - timedelta(days=20),
        as_of=NOW,
        calculated_at=NOW,
        phase=IndustryCyclePhase.EXPANSION,
        previous_phase=IndustryCyclePhase.EXPANSION,
        confirmation=IndustryCycleConfirmation.CONFIRMED,
        transition=IndustryCycleTransition.NONE,
        direction=IndustryCycleDirection.STABLE,
        persistence_periods=3,
        status=IndustryCycleStatus.PARTIAL,
        coverage=Decimal("0.9"),
        evidence_coverage=Decimal("0.9"),
        confidence=None,
        calculation_version=1,
        config=IndustryCycleConfig(1, 1, Decimal("0.8"), Decimal("0.8"), 2),
        components=(),
        input_references=(
            (
                IndustryCycleInputReference(
                    role="SUPPLY_DEMAND",
                    supply_demand_snapshot_id=demand_snapshot_id,
                    aggregate_id=None,
                    inventory_snapshot_id=None,
                    period_start=period - timedelta(days=20),
                    period_end=period,
                    source_id=1,
                    unit_code="TONNE",
                    currency_code=None,
                    available_at=NOW,
                    contributing_regions=((2, "JP"),),
                    coverage=Decimal("0.9"),
                ),
            )
            if demand_snapshot_id is not None
            else ()
        ),
        unavailable_reasons=(),
    )


def _request() -> IndustryCycleCalibrationRequest:
    return IndustryCycleCalibrationRequest(
        industry_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        target_period_end=date(2025, 12, 31),
        as_of=NOW,
        candidates=(CalibrationCandidate(Decimal("0.8"), Decimal("0.8"), 2),),
        fold_count=1,
        validation_periods=1,
        minimum_training_periods=1,
        minimum_validation_periods=1,
        aggregate_region_id=1,
        source_id=1,
    )


def test_calibration_round_trip_and_caller_rollback(session: Session) -> None:
    session.add_all(
        [
            IndustryModel(id=1, code="TEST", name="Test industry"),
            DataSourceModel(
                id=1, code="TEST_SOURCE", name="Test source", provider_type="test"
            ),
        ]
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
    cycle_repo = SQLAlchemyIndustryCycleRepository(session)
    first = cycle_repo.create(_cycle(date(2025, 9, 30)))
    target = cycle_repo.create(_cycle(date(2025, 12, 31)))
    session.commit()
    run = calibrate_industry_cycle((first, target), _request())
    repository = SQLAlchemyIndustryCycleCalibrationRepository(session)
    stored = repository.create(run)
    session.commit()
    restored = repository.get_by_id(stored.id or 0)
    assert restored is not None
    assert restored.request_hash == run.request_hash
    assert restored.request == run.request
    assert restored.inputs == run.inputs
    assert restored.folds == run.folds
    repository.create(run)
    session.rollback()
    assert (
        session.scalar(
            select(func.count()).select_from(IndustryCycleCalibrationRunModel)
        )
        == 1
    )


def test_persisted_demand_config_mismatch_isolated_before_walk_forward(
    session: Session,
) -> None:
    session.add_all(
        [
            IndustryModel(id=1, code="TEST", name="Test industry"),
            DataSourceModel(
                id=1, code="TEST_SOURCE", name="Test source", provider_type="test"
            ),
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
    for snapshot_id, period, config_version in (
        (5001, date(2025, 9, 30), 2),
        (5002, date(2025, 12, 31), 1),
    ):
        session.add(
            IndustrySupplyDemandSnapshotModel(
                id=snapshot_id,
                industry_id=1,
                aggregate_region_id=1,
                aggregate_region_code="WORLD",
                source_id=1,
                unit_code="TONNE",
                period_start=period - timedelta(days=20),
                period_end=period,
                observation_date=period,
                as_of=NOW.replace(tzinfo=None),
                calculated_at=NOW.replace(tzinfo=None),
                phase="UNKNOWN",
                status="INSUFFICIENT_DATA",
                evidence_coverage=Decimal(0),
                config_version=config_version,
                config_snapshot={
                    "version": config_version,
                    "minimum_coverage": "0.8",
                    "flow_gap_tolerance": "0.1",
                    "strong_demand_growth": "0.1",
                    "negative_demand_growth": "-0.05",
                    "inventory_accumulation_yoy": "0.1",
                    "inventory_drawdown_yoy": "-0.1",
                    "minimum_evidence_coverage": "0.5",
                },
                unavailable_reasons=["Insufficient source data."],
                validation_warnings=[],
            )
        )
        session.flush()
        for scope_role in ("REQUESTED", "CONTRIBUTING"):
            session.add(
                IndustrySupplyDemandScopeModel(
                    snapshot_id=snapshot_id,
                    region_id=2,
                    region_code="JP",
                    scope_role=scope_role,
                )
            )
    session.flush()

    cycles = SQLAlchemyIndustryCycleRepository(session)
    historical = cycles.create(_cycle(date(2025, 9, 30), demand_snapshot_id=5001))
    target = cycles.create(_cycle(date(2025, 12, 31), demand_snapshot_id=5002))
    session.flush()
    demand_history = SQLAlchemyIndustrySupplyDemandRepository(session).list_by_industry(
        1
    )
    run = calibrate_industry_cycle(
        (historical, target), _request(), tuple(demand_history)
    )
    historical_audit = next(
        item for item in run.inputs if item.snapshot_id == historical.id
    )
    assert not historical_audit.included
    assert "Historical cohort" in (historical_audit.exclusion_reason or "")
    assert run.folds[0].training_period_count == 0
    assert run.folds[0].status.value == "INSUFFICIENT_SAMPLE"


def test_calibration_migration_is_additive_and_reversible(tmp_path: Path) -> None:
    database = tmp_path / "calibration_migration.db"
    config = Config(str(Path.cwd() / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0028_industry_cycle_analysis")
    engine_url = f"sqlite:///{database}"
    from cyclescope.infrastructure.database.session import create_database_engine

    engine = create_database_engine(engine_url)
    command.upgrade(config, "0029_industry_cycle_calibration")
    tables = set(inspect(engine).get_table_names())
    assert {
        "industry_cycle_calibration_runs",
        "industry_cycle_calibration_candidates",
        "industry_cycle_calibration_folds",
        "industry_cycle_calibration_inputs",
    } <= tables
    command.downgrade(config, "0028_industry_cycle_analysis")
    tables = set(inspect(engine).get_table_names())
    assert (
        not {
            "industry_cycle_calibration_runs",
            "industry_cycle_calibration_candidates",
            "industry_cycle_calibration_folds",
            "industry_cycle_calibration_inputs",
        }
        & tables
    )
    assert "industry_cycle_snapshots" in tables
    engine.dispose()
