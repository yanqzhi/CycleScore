"""SQLite persistence, transaction, and migration tests for Sprint 22."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cyclescope.application.dto.facility_capacity import (
    AggregateFacilityCapacityInput,
    CalculateFacilityCapacityInput,
    ImportFacilityClassificationInput,
    RegisterCompanyRelationshipInput,
)
from cyclescope.application.use_cases.facility_capacity import (
    AggregateFacilityCapacity,
    CalculateFacilityCapacity,
    ImportFacilityClassification,
    RegisterFacilityCompanyRelationship,
)
from cyclescope.domain.entities.facility_capacity import (
    CapacityBaseline,
    CapacityDirection,
    CapacityEvent,
    CapacityEventStatus,
    CapacityEventType,
    CapacityMetric,
    CapacitySourceMode,
    CapacitySourcePolicy,
    Facility,
    FacilityClassificationHistory,
    FacilityCompanyRelationship,
    FacilityIdentityStatus,
    FacilityRelationshipRole,
    FacilityRevision,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.infrastructure.database import models as _all_models  # noqa: F401
from cyclescope.infrastructure.database.models.facility_capacity import (
    FacilityCapacityAggregateModel,
    FacilityCapacityAggregateScopeMemberModel,
    FacilityCapacityAggregateScopeModel,
    FacilityCapacitySnapshotInputModel,
    FacilityCapacitySnapshotModel,
    FacilityModel,
)
from cyclescope.infrastructure.database.models.master_data import (
    CompanyModel,
    DataSourceModel,
    IndustryModel,
)
from cyclescope.infrastructure.database.models.region import RegionModel
from cyclescope.infrastructure.database.repositories.facility_capacity import (
    SQLAlchemyFacilityCapacityRepository,
)
from cyclescope.infrastructure.database.session import create_database_engine

AS_OF = datetime(2026, 8, 1, 12, tzinfo=UTC)


def _seed(session: Session) -> tuple[int, int]:
    session.add(
        DataSourceModel(
            id=1, code="FACILITY_SOURCE", name="Facility Source", provider_type="test"
        )
    )
    session.flush()
    repository = SQLAlchemyFacilityCapacityRepository(session)
    facility = repository.create_facility(Facility())
    repository.create_facility_revision(
        FacilityRevision(
            facility.id or 0,
            1,
            "Test Facility",
            "JP",
            "PLANT",
            AS_OF,
            AS_OF,
            status=FacilityIdentityStatus.VERIFIED,
        )
    )
    repository.create_product(_capacity_product())
    policy = repository.create_source_policy(
        CapacitySourcePolicy(
            "FACILITY_POLICY",
            1,
            1,
            CapacitySourceMode.SAME_AS_BASELINE,
            (),
            "HIGHEST_VISIBLE_REVISION",
            1,
            AS_OF,
        )
    )
    repository.create_baseline(
        CapacityBaseline(
            facility.id or 0,
            "STEEL",
            CapacityMetric.EFFECTIVE_CAPACITY,
            "TONNE_PER_YEAR",
            None,
            Decimal("100"),
            date(2020, 1, 1),
            1,
            1,
            AS_OF,
            AS_OF,
        )
    )
    repository.create_event(
        CapacityEvent(
            facility_id=facility.id or 0,
            canonical_event_id="project-1",
            event_type=CapacityEventType.CAPACITY_ADDITION,
            status=CapacityEventStatus.COMPLETED,
            product_process_code="STEEL",
            metric=CapacityMetric.EFFECTIVE_CAPACITY,
            unit_code="TONNE_PER_YEAR",
            currency_code=None,
            direction=CapacityDirection.ADD,
            capacity_delta=Decimal("12.3456789012345"),
            source_id=1,
            external_event_id="project-1-r1",
            revision_number=1,
            available_at=AS_OF,
            collected_at=AS_OF,
            actual_effective_date=date(2025, 1, 1),
            event_sequence=1,
        )
    )
    return facility.id or 0, policy.id or 0


def _capacity_product():
    from cyclescope.domain.entities.facility_capacity import CapacityProduct

    return CapacityProduct("STEEL", "Steel")


def test_sqlite_repository_round_trip_flush_and_caller_rollback(
    session: Session,
) -> None:
    facility_id, policy_id = _seed(session)
    repository = SQLAlchemyFacilityCapacityRepository(session)
    snapshot = CalculateFacilityCapacity(repository).execute(
        CalculateFacilityCapacityInput(
            facility_id,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            None,
            date(2026, 7, 31),
            AS_OF,
            policy_id,
        )
    )
    assert snapshot.value == Decimal("112.345678901234")
    stored = session.get(FacilityCapacitySnapshotModel, snapshot.id)
    assert stored is not None
    assert stored.value == Decimal("112.345678901234")
    assert (
        session.scalar(
            select(func.count()).select_from(FacilityCapacitySnapshotInputModel)
        )
        == 2
    )

    aggregate = AggregateFacilityCapacity(repository).execute(
        AggregateFacilityCapacityInput(
            "FACILITY_COHORT",
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy_id,
            snapshot.source_policy_hash,
            1,
            (facility_id,),
        )
    )
    assert aggregate.status.value == "AVAILABLE"
    assert aggregate.value == Decimal("112.345678901234")
    assert (
        session.scalar(
            select(func.count()).select_from(FacilityCapacityAggregateScopeModel)
        )
        == 1
    )
    assert (
        session.scalar(
            select(func.count()).select_from(FacilityCapacityAggregateScopeMemberModel)
        )
        == 1
    )
    assert (
        session.scalar(select(func.count()).select_from(FacilityCapacityAggregateModel))
        == 1
    )
    restored = repository.get_aggregate_by_scope(aggregate.scope_id)
    assert restored is not None
    assert restored.requested_member_manifest == str(facility_id)
    assert restored.value == aggregate.value
    assert restored.members[0].snapshot_id == snapshot.id
    assert restored.members[0].unit_code == "TONNE_PER_YEAR"
    assert restored.members[0].currency_key == ""

    session.rollback()
    assert session.scalar(select(func.count()).select_from(FacilityModel)) == 0
    assert (
        session.scalar(select(func.count()).select_from(FacilityCapacitySnapshotModel))
        == 0
    )
    assert (
        session.scalar(
            select(func.count()).select_from(FacilityCapacityAggregateScopeModel)
        )
        == 0
    )
    assert (
        session.scalar(
            select(func.count()).select_from(FacilityCapacityAggregateScopeMemberModel)
        )
        == 0
    )
    assert (
        session.scalar(select(func.count()).select_from(FacilityCapacityAggregateModel))
        == 0
    )


def test_empty_requested_scope_persists_unavailable_null_and_empty_hash(
    session: Session,
) -> None:
    session.add(
        DataSourceModel(
            id=1, code="FACILITY_SOURCE", name="Facility Source", provider_type="test"
        )
    )
    repository = SQLAlchemyFacilityCapacityRepository(session)
    repository.create_product(_capacity_product())
    policy = repository.create_source_policy(
        CapacitySourcePolicy(
            "EMPTY_POLICY",
            1,
            1,
            CapacitySourceMode.SAME_AS_BASELINE,
            (),
            "HIGHEST_VISIBLE_REVISION",
            1,
            AS_OF,
        )
    )
    aggregate = AggregateFacilityCapacity(repository).execute(
        AggregateFacilityCapacityInput(
            "FACILITY_COHORT",
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy.id or 0,
            policy.payload_sha256 or "",
            1,
            (),
        )
    )
    assert aggregate.status.value == "UNAVAILABLE"
    assert aggregate.value is None
    assert aggregate.reason == "EMPTY_REQUESTED_SET"
    scope = session.get(FacilityCapacityAggregateScopeModel, aggregate.scope_id)
    assert scope is not None
    assert scope.requested_member_count == 0
    assert (
        scope.requested_member_set_sha256
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    assert scope.membership_status == "FINALIZED"
    row = session.scalar(
        select(FacilityCapacityAggregateModel).where(
            FacilityCapacityAggregateModel.scope_id == aggregate.scope_id
        )
    )
    assert row is not None and row.status == "UNAVAILABLE" and row.value is None


def test_company_industry_and_region_rollups_use_pit_revisions(
    session: Session,
) -> None:
    facility_id, policy_id = _seed(session)
    session.add_all(
        [
            CompanyModel(id=1, name="Operator", country_code="JP"),
            IndustryModel(id=1, code="STEEL", name="Steel"),
            RegionModel(
                id=1,
                region_code="JP",
                name="Japan",
                region_type="COUNTRY",
                country_code="JP",
                is_active=True,
            ),
        ]
    )
    session.flush()
    repository = SQLAlchemyFacilityCapacityRepository(session)
    RegisterFacilityCompanyRelationship(repository).execute(
        RegisterCompanyRelationshipInput(
            FacilityCompanyRelationship(
                facility_id,
                1,
                FacilityRelationshipRole.OPERATOR,
                date(2020, 1, 1),
                AS_OF,
                AS_OF,
            )
        )
    )
    industry_revision = ImportFacilityClassification(repository).execute(
        ImportFacilityClassificationInput(
            FacilityClassificationHistory(
                facility_id,
                "INDUSTRY",
                date(2020, 1, 1),
                AS_OF,
                AS_OF,
                1,
                "industry-1",
                industry_id=1,
            )
        )
    )
    region_revision = ImportFacilityClassification(repository).execute(
        ImportFacilityClassificationInput(
            FacilityClassificationHistory(
                facility_id,
                "REGION",
                date(2020, 1, 1),
                AS_OF,
                AS_OF,
                1,
                "region-1",
                region_id=1,
                region_code="JP",
            )
        )
    )
    snapshot = CalculateFacilityCapacity(repository).execute(
        CalculateFacilityCapacityInput(
            facility_id,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            None,
            date(2026, 7, 31),
            AS_OF,
            policy_id,
        )
    )
    aggregate_use_case = AggregateFacilityCapacity(repository)

    def request(scope_type: str, **identity: object) -> AggregateFacilityCapacityInput:
        return AggregateFacilityCapacityInput(
            scope_type,
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy_id,
            snapshot.source_policy_hash,
            1,
            (facility_id,),
            **identity,
        )  # type: ignore[arg-type]

    company = aggregate_use_case.execute(
        request("COMPANY", company_id=1, attribution_policy="OPERATOR")
    )
    industry = aggregate_use_case.execute(request("INDUSTRY", industry_id=1))
    region = aggregate_use_case.execute(request("REGION", region_id=1))
    assert company.value == industry.value == region.value == snapshot.value
    assert company.members[0].relationship_revision_id is not None
    assert industry.members[0].classification_revision_ids == (
        ("INDUSTRY", industry_revision.id or 0),
    )
    assert region.members[0].classification_revision_ids == (
        ("REGION", region_revision.id or 0),
    )
    assert repository.get_aggregate_by_scope(region.scope_id or 0) == region


def test_future_classification_is_excluded_from_historical_rollup(
    session: Session,
) -> None:
    facility_id, policy_id = _seed(session)
    session.add(IndustryModel(id=1, code="STEEL", name="Steel"))
    session.flush()
    repository = SQLAlchemyFacilityCapacityRepository(session)
    future = datetime(2026, 8, 1, 12, 0, 1, tzinfo=UTC)
    ImportFacilityClassification(repository).execute(
        ImportFacilityClassificationInput(
            FacilityClassificationHistory(
                facility_id,
                "INDUSTRY",
                date(2020, 1, 1),
                future,
                future,
                1,
                "industry-future",
                industry_id=1,
            )
        )
    )
    snapshot = CalculateFacilityCapacity(repository).execute(
        CalculateFacilityCapacityInput(
            facility_id,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            None,
            date(2026, 7, 31),
            AS_OF,
            policy_id,
        )
    )
    aggregate = AggregateFacilityCapacity(repository).execute(
        AggregateFacilityCapacityInput(
            "INDUSTRY",
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy_id,
            snapshot.source_policy_hash,
            1,
            (facility_id,),
            industry_id=1,
        )
    )
    assert aggregate.status.value == "UNAVAILABLE"
    assert aggregate.value is None
    assert (
        aggregate.members[0].reason_code == "CLASSIFICATION_UNAVAILABLE_OR_MISMATCHED"
    )


def test_future_facility_status_revision_does_not_change_historical_rollup(
    session: Session,
) -> None:
    facility_id, policy_id = _seed(session)
    repository = SQLAlchemyFacilityCapacityRepository(session)
    repository.create_facility_revision(
        FacilityRevision(
            facility_id,
            2,
            "Closed Facility",
            "JP",
            "PLANT",
            datetime(2026, 8, 2, tzinfo=UTC),
            datetime(2026, 8, 2, tzinfo=UTC),
            status=FacilityIdentityStatus.INACTIVE,
            supersedes_revision_id=1,
        )
    )
    snapshot = CalculateFacilityCapacity(repository).execute(
        CalculateFacilityCapacityInput(
            facility_id,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            None,
            date(2026, 7, 31),
            AS_OF,
            policy_id,
        )
    )
    aggregate = AggregateFacilityCapacity(repository).execute(
        AggregateFacilityCapacityInput(
            "FACILITY_COHORT",
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy_id,
            snapshot.source_policy_hash,
            1,
            (facility_id,),
        )
    )
    assert aggregate.status.value == "AVAILABLE"
    assert aggregate.members[0].status.value == "INCLUDED"


def test_multiple_active_classification_sources_are_excluded_as_ambiguous(
    session: Session,
) -> None:
    facility_id, policy_id = _seed(session)
    session.add(IndustryModel(id=1, code="STEEL", name="Steel"))
    session.add(
        DataSourceModel(
            id=2, code="OTHER_CLASSIFIER", name="Other Classifier", provider_type="test"
        )
    )
    session.flush()
    repository = SQLAlchemyFacilityCapacityRepository(session)
    for source_id, source_key in ((1, "primary"), (2, "secondary")):
        ImportFacilityClassification(repository).execute(
            ImportFacilityClassificationInput(
                FacilityClassificationHistory(
                    facility_id,
                    "INDUSTRY",
                    date(2020, 1, 1),
                    AS_OF,
                    AS_OF,
                    source_id,
                    source_key,
                    industry_id=1,
                )
            )
        )
    snapshot = CalculateFacilityCapacity(repository).execute(
        CalculateFacilityCapacityInput(
            facility_id,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            None,
            date(2026, 7, 31),
            AS_OF,
            policy_id,
        )
    )
    aggregate = AggregateFacilityCapacity(repository).execute(
        AggregateFacilityCapacityInput(
            "INDUSTRY",
            date(2026, 7, 31),
            AS_OF,
            "STEEL",
            "EFFECTIVE_CAPACITY",
            "TONNE_PER_YEAR",
            "",
            policy_id,
            snapshot.source_policy_hash,
            1,
            (facility_id,),
            industry_id=1,
        )
    )
    assert aggregate.status.value == "UNAVAILABLE"
    assert aggregate.members[0].reason_code == "CLASSIFICATION_AMBIGUOUS"


def test_future_source_policy_is_rejected_for_historical_capacity(
    session: Session,
) -> None:
    facility_id, _ = _seed(session)
    repository = SQLAlchemyFacilityCapacityRepository(session)
    policy = repository.create_source_policy(
        CapacitySourcePolicy(
            "FUTURE_POLICY",
            1,
            1,
            CapacitySourceMode.SAME_AS_BASELINE,
            (),
            "HIGHEST_VISIBLE_REVISION",
            1,
            datetime(2026, 8, 2, tzinfo=UTC),
        )
    )
    with pytest.raises(DomainValidationError, match="not available at the requested"):
        CalculateFacilityCapacity(repository).execute(
            CalculateFacilityCapacityInput(
                facility_id,
                "STEEL",
                "EFFECTIVE_CAPACITY",
                "TONNE_PER_YEAR",
                None,
                date(2026, 7, 31),
                AS_OF,
                policy.id or 0,
            )
        )


def test_migration_upgrade_and_downgrade_preserve_existing_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "sprint22_migration.db"
    config = Config(str(Path.cwd() / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    command.upgrade(config, "0029_industry_cycle_calibration")
    engine = create_database_engine(f"sqlite:///{db_path.as_posix()}")
    with Session(engine) as session:
        session.add(
            DataSourceModel(
                id=91, code="PRESERVED", name="Preserved", provider_type="test"
            )
        )
        session.commit()
    command.upgrade(config, "head")
    inspector = inspect(engine)
    assert "facilities" in inspector.get_table_names()
    assert "facility_capacity_aggregate_scope_members" in inspector.get_table_names()
    with Session(engine) as session:
        assert session.get(DataSourceModel, 91) is not None
        assert (
            session.connection().exec_driver_sql("PRAGMA foreign_keys").scalar_one()
            == 1
        )
    command.downgrade(config, "0029_industry_cycle_calibration")
    assert "facilities" not in inspect(engine).get_table_names()
    with Session(engine) as session:
        assert session.get(DataSourceModel, 91) is not None
    engine.dispose()


def test_sqlite_rejects_cross_facility_snapshot_input(session: Session) -> None:
    session.add(
        DataSourceModel(
            id=1, code="FACILITY_SOURCE", name="Facility Source", provider_type="test"
        )
    )
    session.flush()
    repository = SQLAlchemyFacilityCapacityRepository(session)
    first = repository.create_facility(Facility())
    second = repository.create_facility(Facility())
    repository.create_product(_capacity_product())
    policy = repository.create_source_policy(
        CapacitySourcePolicy(
            "FK_POLICY",
            1,
            1,
            CapacitySourceMode.SAME_AS_BASELINE,
            (),
            "HIGHEST_VISIBLE_REVISION",
            1,
            AS_OF,
        )
    )
    baseline = repository.create_baseline(
        CapacityBaseline(
            first.id or 0,
            "STEEL",
            CapacityMetric.EFFECTIVE_CAPACITY,
            "TONNE_PER_YEAR",
            None,
            Decimal("1"),
            date(2020, 1, 1),
            1,
            1,
            AS_OF,
            AS_OF,
        )
    )
    snapshot = FacilityCapacitySnapshotModel(
        facility_id=second.id,
        product_process_id=1,
        metric_code="EFFECTIVE_CAPACITY",
        unit_code="TONNE_PER_YEAR",
        currency_code=None,
        currency_key="",
        target_date=date(2026, 7, 31),
        as_of=AS_OF,
        calculated_at=AS_OF,
        source_policy_id=policy.id,
        source_policy_hash=policy.payload_sha256,
        calculation_version=1,
        status="AVAILABLE",
        value=Decimal("1"),
        unavailable_reasons="[]",
    )
    session.add(snapshot)
    session.flush()
    bad_input = FacilityCapacitySnapshotInputModel(
        snapshot_id=snapshot.id,
        facility_id=second.id,
        kind="BASELINE",
        baseline_id=baseline.id,
        event_id=None,
        source_id=1,
        revision_number=1,
        included=True,
        reason=None,
    )
    session.add(bad_input)
    with pytest.raises(IntegrityError):
        session.flush()
