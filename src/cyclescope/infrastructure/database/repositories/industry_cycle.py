"""SQLAlchemy mapping for immutable Industry Cycle Analysis snapshots."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleComponent,
    IndustryCycleComponentCode,
    IndustryCycleConfig,
    IndustryCycleConfirmation,
    IndustryCycleDirection,
    IndustryCycleInputReference,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
    IndustryCycleStatus,
    IndustryCycleTransition,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.repositories.contracts import IndustryCycleRepository
from cyclescope.infrastructure.database.models.industry_cycle import (
    IndustryCycleInputModel,
    IndustryCycleScopeModel,
    IndustryCycleSnapshotModel,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _config_dict(config: IndustryCycleConfig) -> dict[str, str | int]:
    return {
        "version": config.version,
        "transition_policy_version": config.transition_policy_version,
        "minimum_coverage": str(config.minimum_coverage),
        "minimum_evidence_coverage": str(config.minimum_evidence_coverage),
        "confirmation_periods": config.confirmation_periods,
    }


def _config_from(value: dict[str, str | int]) -> IndustryCycleConfig:
    return IndustryCycleConfig(
        version=int(value["version"]),
        transition_policy_version=int(value["transition_policy_version"]),
        minimum_coverage=Decimal(str(value["minimum_coverage"])),
        minimum_evidence_coverage=Decimal(str(value["minimum_evidence_coverage"])),
        confirmation_periods=int(value["confirmation_periods"]),
    )


def _component_dict(
    component: IndustryCycleComponent,
) -> dict[str, str | bool | None]:
    return {
        "code": component.code.value,
        "available": component.available,
        "period_end": (
            component.period_end.isoformat()
            if component.period_end is not None
            else None
        ),
        "numeric_value": (
            str(component.numeric_value)
            if component.numeric_value is not None
            else None
        ),
        "categorical_value": component.categorical_value,
        "reason": component.reason,
    }


def _component_from(value: dict[str, str | bool | None]) -> IndustryCycleComponent:
    available = value["available"]
    if not isinstance(available, bool):
        raise DomainValidationError("Stored component availability is invalid.")
    period_end_value = value["period_end"]
    if period_end_value is not None and not isinstance(period_end_value, str):
        raise DomainValidationError("Stored component period is invalid.")
    numeric = value["numeric_value"]
    category = value["categorical_value"]
    reason = value["reason"]
    if any(
        item is not None and not isinstance(item, str)
        for item in (numeric, category, reason)
    ):
        raise DomainValidationError("Stored component value is invalid.")
    return IndustryCycleComponent(
        code=IndustryCycleComponentCode(str(value["code"])),
        available=available,
        period_end=date.fromisoformat(period_end_value) if period_end_value else None,
        numeric_value=Decimal(numeric) if isinstance(numeric, str) else None,
        categorical_value=category if isinstance(category, str) else None,
        reason=reason if isinstance(reason, str) else None,
    )


def _input_to_domain(row: IndustryCycleInputModel) -> IndustryCycleInputReference:
    return IndustryCycleInputReference(
        role=row.role,
        supply_demand_snapshot_id=row.supply_demand_snapshot_id,
        aggregate_id=row.aggregate_id,
        inventory_snapshot_id=row.inventory_snapshot_id,
        period_start=row.period_start,
        period_end=row.period_end,
        source_id=row.source_id,
        unit_code=row.unit_code,
        currency_code=row.currency_code,
        available_at=_utc(row.available_at),
        contributing_regions=tuple(
            sorted(
                (int(item["region_id"]), str(item["region_code"]))
                for item in row.contributing_regions
            )
        ),
        coverage=row.coverage,
        included=row.included,
        exclusion_reason=row.exclusion_reason,
    )


def _to_domain(
    row: IndustryCycleSnapshotModel,
    references: tuple[IndustryCycleInputReference, ...],
    requested: tuple[tuple[int, str], ...],
    contributing: tuple[tuple[int, str], ...],
) -> IndustryCycleSnapshot:
    return IndustryCycleSnapshot(
        industry_id=row.industry_id,
        sub_industry_id=row.sub_industry_id,
        aggregate_region_id=row.aggregate_region_id,
        aggregate_region_code=row.aggregate_region_code,
        requested_scope=requested,
        contributing_regions=contributing,
        source_id=row.source_id,
        unit_code=row.unit_code,
        currency_code=row.currency_code,
        target_period_end=row.target_period_end,
        period_start=row.period_start,
        as_of=_utc(row.as_of),
        calculated_at=_utc(row.calculated_at),
        phase=IndustryCyclePhase(row.phase),
        previous_phase=(
            IndustryCyclePhase(row.previous_phase)
            if row.previous_phase is not None
            else None
        ),
        confirmation=IndustryCycleConfirmation(row.confirmation),
        transition=IndustryCycleTransition(row.transition),
        direction=IndustryCycleDirection(row.direction),
        persistence_periods=row.persistence_periods,
        status=IndustryCycleStatus(row.status),
        coverage=row.coverage,
        evidence_coverage=row.evidence_coverage,
        confidence=row.confidence,
        calculation_version=row.calculation_version,
        config=_config_from(row.config_snapshot),
        components=tuple(_component_from(item) for item in row.components_snapshot),
        input_references=references,
        unavailable_reasons=tuple(row.unavailable_reasons),
        validation_warnings=tuple(row.validation_warnings),
        id=row.id,
    )


class SQLAlchemyIndustryCycleRepository(IndustryCycleRepository):
    """Append result and all provenance rows in the caller's transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, snapshot: IndustryCycleSnapshot) -> IndustryCycleSnapshot:
        row = IndustryCycleSnapshotModel(
            industry_id=snapshot.industry_id,
            sub_industry_id=snapshot.sub_industry_id,
            aggregate_region_id=snapshot.aggregate_region_id,
            aggregate_region_code=snapshot.aggregate_region_code,
            source_id=snapshot.source_id,
            unit_code=snapshot.unit_code,
            currency_code=snapshot.currency_code,
            target_period_end=snapshot.target_period_end,
            period_start=snapshot.period_start,
            as_of=snapshot.as_of.replace(tzinfo=None),
            calculated_at=snapshot.calculated_at.replace(tzinfo=None),
            phase=snapshot.phase.value,
            previous_phase=(
                snapshot.previous_phase.value
                if snapshot.previous_phase is not None
                else None
            ),
            confirmation=snapshot.confirmation.value,
            transition=snapshot.transition.value,
            direction=snapshot.direction.value,
            persistence_periods=snapshot.persistence_periods,
            status=snapshot.status.value,
            coverage=snapshot.coverage,
            evidence_coverage=snapshot.evidence_coverage,
            confidence=snapshot.confidence,
            config_version=snapshot.config.version,
            calculation_version=snapshot.calculation_version,
            transition_policy_version=snapshot.config.transition_policy_version,
            config_snapshot=_config_dict(snapshot.config),
            components_snapshot=[_component_dict(item) for item in snapshot.components],
            unavailable_reasons=list(snapshot.unavailable_reasons),
            validation_warnings=list(snapshot.validation_warnings),
        )
        self._session.add(row)
        self._session.flush()
        for role, regions in (
            ("REQUESTED", snapshot.requested_scope),
            ("CONTRIBUTING", snapshot.contributing_regions),
        ):
            for region_id, region_code in regions:
                self._session.add(
                    IndustryCycleScopeModel(
                        snapshot_id=row.id,
                        region_id=region_id,
                        region_code=region_code,
                        scope_role=role,
                    )
                )
        for item in snapshot.input_references:
            self._session.add(
                IndustryCycleInputModel(
                    snapshot_id=row.id,
                    supply_demand_snapshot_id=item.supply_demand_snapshot_id,
                    aggregate_id=item.aggregate_id,
                    inventory_snapshot_id=item.inventory_snapshot_id,
                    role=item.role,
                    period_start=item.period_start,
                    period_end=item.period_end,
                    source_id=item.source_id,
                    unit_code=item.unit_code,
                    currency_code=item.currency_code,
                    available_at=item.available_at.replace(tzinfo=None),
                    contributing_regions=[
                        {"region_id": region_id, "region_code": region_code}
                        for region_id, region_code in item.contributing_regions
                    ],
                    coverage=item.coverage,
                    included=item.included,
                    exclusion_reason=item.exclusion_reason,
                )
            )
        self._session.flush()
        self._session.refresh(row)
        return replace(snapshot, id=row.id)

    def get_by_id(self, snapshot_id: int) -> IndustryCycleSnapshot | None:
        row = self._session.get(IndustryCycleSnapshotModel, snapshot_id)
        return self._restore(row) if row is not None else None

    def list_by_industry(
        self, industry_id: int, *, as_of: datetime | None = None
    ) -> list[IndustryCycleSnapshot]:
        query = select(IndustryCycleSnapshotModel).where(
            IndustryCycleSnapshotModel.industry_id == industry_id
        )
        if as_of is not None:
            if as_of.tzinfo is None or as_of.utcoffset() is None:
                raise DomainValidationError("as_of must be timezone-aware.")
            query = query.where(
                IndustryCycleSnapshotModel.as_of
                <= as_of.astimezone(UTC).replace(tzinfo=None)
            )
        rows = self._session.scalars(
            query.order_by(
                IndustryCycleSnapshotModel.target_period_end,
                IndustryCycleSnapshotModel.as_of,
                IndustryCycleSnapshotModel.id,
            )
        )
        return [self._restore(row) for row in rows]

    def _restore(self, row: IndustryCycleSnapshotModel) -> IndustryCycleSnapshot:
        scope_rows = self._session.scalars(
            select(IndustryCycleScopeModel)
            .where(IndustryCycleScopeModel.snapshot_id == row.id)
            .order_by(
                IndustryCycleScopeModel.scope_role,
                IndustryCycleScopeModel.region_code,
                IndustryCycleScopeModel.region_id,
            )
        )
        requested: list[tuple[int, str]] = []
        contributing: list[tuple[int, str]] = []
        for item in scope_rows:
            values = (item.region_id, item.region_code)
            (requested if item.scope_role == "REQUESTED" else contributing).append(
                values
            )
        input_rows = self._session.scalars(
            select(IndustryCycleInputModel)
            .where(IndustryCycleInputModel.snapshot_id == row.id)
            .order_by(
                IndustryCycleInputModel.role,
                IndustryCycleInputModel.period_end,
                IndustryCycleInputModel.supply_demand_snapshot_id,
                IndustryCycleInputModel.aggregate_id,
                IndustryCycleInputModel.inventory_snapshot_id,
                IndustryCycleInputModel.id,
            )
        )
        refs = tuple(_input_to_domain(item) for item in input_rows)
        return _to_domain(
            row,
            refs,
            tuple(requested),
            tuple(contributing),
        )
