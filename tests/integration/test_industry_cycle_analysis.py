"""SQLite persistence and migration tests for Industry Cycle Analysis."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from cyclescope.application.dto.industry_cycle import AnalyzeIndustryCycleRequest
from cyclescope.application.use_cases.industry_cycle import AnalyzeIndustryCycle
from cyclescope.domain.entities.industry_cycle import IndustryCycleConfig
from cyclescope.domain.services.industry_cycle import calculate_industry_cycle
from cyclescope.infrastructure.database.models.master_data import IndustryModel
from cyclescope.infrastructure.database.models.region import RegionModel
from cyclescope.infrastructure.database.repositories.industry_cycle import (
    SQLAlchemyIndustryCycleRepository,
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
