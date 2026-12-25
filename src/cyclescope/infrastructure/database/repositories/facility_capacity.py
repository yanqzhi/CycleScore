"""Flush-only SQLAlchemy adapters for Sprint 22 immutable facility records."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext

from sqlalchemy import select
from sqlalchemy.orm import Session

from cyclescope.domain.entities.facility_capacity import (
    AggregateMembershipStatus,
    CapacityAggregateMember,
    CapacityAggregateScope,
    CapacityBaseline,
    CapacityCalculationInput,
    CapacityDirection,
    CapacityEvent,
    CapacityEventStatus,
    CapacityEventType,
    CapacityMetric,
    CapacityProduct,
    CapacitySourceMode,
    CapacitySourcePolicy,
    CapacityStatus,
    Facility,
    FacilityCapacityAggregate,
    FacilityCapacitySnapshot,
    FacilityClassificationHistory,
    FacilityCompanyRelationship,
    FacilityExternalIdentifier,
    FacilityIdentityStatus,
    FacilityRelationshipRole,
    FacilityRevision,
    requested_member_manifest,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.repositories.contracts import FacilityCapacityRepository
from cyclescope.infrastructure.database.models.facility_capacity import (
    CapacityProductModel,
    FacilityCapacityAggregateModel,
    FacilityCapacityAggregateScopeMemberModel,
    FacilityCapacityAggregateScopeModel,
    FacilityCapacityBaselineModel,
    FacilityCapacityEventModel,
    FacilityCapacitySnapshotInputModel,
    FacilityCapacitySnapshotModel,
    FacilityCapacitySourcePolicyModel,
    FacilityClassificationHistoryModel,
    FacilityCompanyRelationshipModel,
    FacilityExternalIdentifierModel,
    FacilityModel,
    FacilityRevisionModel,
)
from cyclescope.infrastructure.database.models.master_data import SubIndustryModel


def _persist_decimal(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if not value.is_finite() or value < 0:
        raise DomainValidationError(
            "Persisted capacity must be finite and non-negative."
        )
    try:
        with localcontext() as context:
            exponent = value.as_tuple().exponent
            exponent_magnitude = abs(exponent) if isinstance(exponent, int) else 0
            context.prec = max(
                80, len(value.as_tuple().digits) + exponent_magnitude + 8
            )
            rounded = value.quantize(
                Decimal("0.000000000001"), rounding=ROUND_HALF_EVEN
            )
    except (InvalidOperation, ValueError) as exc:
        raise DomainValidationError(
            "Capacity cannot be represented as NUMERIC(38,12)."
        ) from exc
    integer_digits = max(0, rounded.copy_abs().adjusted() + 1) if rounded else 0
    if integer_digits > 26:
        raise DomainValidationError(
            "Capacity exceeds NUMERIC(38,12) integer precision."
        )
    return rounded


class SQLAlchemyFacilityCapacityRepository(FacilityCapacityRepository):
    """Repository methods add and flush only; caller owns transaction boundaries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_facility(self, entity: Facility) -> Facility:
        model = FacilityModel()
        self._session.add(model)
        self._session.flush()
        return Facility(id=model.id, created_at=model.created_at)

    def get_facility(self, facility_id: int) -> Facility | None:
        row = self._session.get(FacilityModel, facility_id)
        if row is None:
            return None
        return Facility(row.id, _utc_value(row.created_at))

    def list_facility_revisions(self, facility_id: int) -> tuple[FacilityRevision, ...]:
        rows = self._session.scalars(
            select(FacilityRevisionModel)
            .where(FacilityRevisionModel.facility_id == facility_id)
            .order_by(FacilityRevisionModel.revision_number, FacilityRevisionModel.id)
        ).all()
        return tuple(
            FacilityRevision(
                row.facility_id,
                row.revision_number,
                row.canonical_name,
                row.country_code,
                row.facility_type,
                _utc_value(row.available_at),
                _utc_value(row.collected_at),
                row.id,
                row.address,
                row.latitude,
                row.longitude,
                FacilityIdentityStatus(row.status),
                row.supersedes_revision_id,
            )
            for row in rows
        )

    def create_product(self, entity: CapacityProduct) -> CapacityProduct:
        model = CapacityProductModel(
            product_process_code=entity.product_process_code,
            name=entity.name,
            process_code=entity.process_code,
            source_description=entity.source_description,
            is_active=entity.is_active,
        )
        self._session.add(model)
        self._session.flush()
        return CapacityProduct(
            entity.product_process_code,
            entity.name,
            model.id,
            entity.process_code,
            entity.source_description,
            entity.is_active,
        )

    def get_product_id(self, product_process_code: str) -> int | None:
        return self._session.scalar(
            select(CapacityProductModel.id).where(
                CapacityProductModel.product_process_code == product_process_code
            )
        )

    def get_sub_industry_parent_id(self, sub_industry_id: int) -> int | None:
        return self._session.scalar(
            select(SubIndustryModel.industry_id).where(
                SubIndustryModel.id == sub_industry_id
            )
        )

    def create_facility_revision(self, entity: FacilityRevision) -> FacilityRevision:
        model = FacilityRevisionModel(
            facility_id=entity.facility_id,
            revision_number=entity.revision_number,
            canonical_name=entity.canonical_name,
            country_code=entity.country_code.upper(),
            facility_type=entity.facility_type,
            address=entity.address,
            latitude=entity.latitude,
            longitude=entity.longitude,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            status=entity.status.value,
            supersedes_revision_id=entity.supersedes_revision_id,
        )
        self._session.add(model)
        self._session.flush()
        return FacilityRevision(
            entity.facility_id,
            entity.revision_number,
            entity.canonical_name,
            entity.country_code.upper(),
            entity.facility_type,
            entity.available_at,
            entity.collected_at,
            model.id,
            entity.address,
            entity.latitude,
            entity.longitude,
            entity.status,
            entity.supersedes_revision_id,
        )

    def create_external_identifier(
        self, entity: FacilityExternalIdentifier
    ) -> FacilityExternalIdentifier:
        model = FacilityExternalIdentifierModel(
            facility_id=entity.facility_id,
            source_id=entity.source_id,
            namespace=entity.namespace,
            external_facility_id=entity.external_facility_id,
            source_reported_name=entity.source_reported_name,
            first_observed_date=entity.first_observed_date,
            last_observed_date=entity.last_observed_date,
            revision_number=entity.revision_number,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            mapping_status=entity.mapping_status,
        )
        self._session.add(model)
        self._session.flush()
        return FacilityExternalIdentifier(
            entity.facility_id,
            entity.source_id,
            entity.namespace,
            entity.external_facility_id,
            entity.revision_number,
            entity.available_at,
            entity.collected_at,
            model.id,
            entity.source_reported_name,
            entity.first_observed_date,
            entity.last_observed_date,
            entity.mapping_status,
        )

    def find_external_identifier(
        self, source_id: int, namespace: str, external_id: str, as_of: datetime
    ) -> FacilityExternalIdentifier | None:
        row = self._session.scalar(
            select(FacilityExternalIdentifierModel)
            .where(
                FacilityExternalIdentifierModel.source_id == source_id,
                FacilityExternalIdentifierModel.namespace == namespace,
                FacilityExternalIdentifierModel.external_facility_id == external_id,
                FacilityExternalIdentifierModel.mapping_status == "ACTIVE",
                FacilityExternalIdentifierModel.available_at <= as_of,
            )
            .order_by(
                FacilityExternalIdentifierModel.revision_number.desc(),
                FacilityExternalIdentifierModel.available_at.desc(),
                FacilityExternalIdentifierModel.id.desc(),
            )
            .limit(1)
        )
        if row is None:
            return None
        return FacilityExternalIdentifier(
            row.facility_id,
            row.source_id,
            row.namespace,
            row.external_facility_id,
            row.revision_number,
            _utc_value(row.available_at),
            _utc_value(row.collected_at),
            row.id,
            row.source_reported_name,
            row.first_observed_date,
            row.last_observed_date,
            row.mapping_status,
        )

    def create_company_relationship(
        self, entity: FacilityCompanyRelationship
    ) -> FacilityCompanyRelationship:
        model = FacilityCompanyRelationshipModel(
            facility_id=entity.facility_id,
            company_id=entity.company_id,
            role=entity.role.value,
            effective_from=entity.effective_from,
            effective_to=entity.effective_to,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            revision_number=entity.revision_number,
            supersedes_relationship_id=entity.supersedes_relationship_id,
        )
        self._session.add(model)
        self._session.flush()
        return FacilityCompanyRelationship(
            entity.facility_id,
            entity.company_id,
            entity.role,
            entity.effective_from,
            entity.available_at,
            entity.collected_at,
            model.id,
            entity.effective_to,
            entity.revision_number,
            entity.supersedes_relationship_id,
        )

    def list_company_relationships(
        self, facility_id: int
    ) -> tuple[FacilityCompanyRelationship, ...]:
        rows = self._session.scalars(
            select(FacilityCompanyRelationshipModel)
            .where(FacilityCompanyRelationshipModel.facility_id == facility_id)
            .order_by(FacilityCompanyRelationshipModel.id)
        ).all()
        return tuple(
            FacilityCompanyRelationship(
                row.facility_id,
                row.company_id,
                FacilityRelationshipRole(row.role),
                row.effective_from,
                _utc_value(row.available_at),
                _utc_value(row.collected_at),
                row.id,
                row.effective_to,
                row.revision_number,
                row.supersedes_relationship_id,
            )
            for row in rows
        )

    def create_classification(
        self, entity: FacilityClassificationHistory
    ) -> FacilityClassificationHistory:
        model = FacilityClassificationHistoryModel(
            facility_id=entity.facility_id,
            dimension=entity.dimension,
            industry_id=entity.industry_id,
            sub_industry_id=entity.sub_industry_id,
            region_id=entity.region_id,
            region_code=entity.region_code,
            effective_from=entity.effective_from,
            effective_to=entity.effective_to,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            source_id=entity.source_id,
            source_record_key=entity.source_record_key,
            revision_number=entity.revision_number,
            status=entity.status,
            supersedes_revision_id=entity.supersedes_revision_id,
        )
        self._session.add(model)
        self._session.flush()
        return FacilityClassificationHistory(
            facility_id=entity.facility_id,
            dimension=entity.dimension,
            effective_from=entity.effective_from,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            source_id=entity.source_id,
            source_record_key=entity.source_record_key,
            id=model.id,
            industry_id=entity.industry_id,
            sub_industry_id=entity.sub_industry_id,
            region_id=entity.region_id,
            region_code=entity.region_code,
            effective_to=entity.effective_to,
            revision_number=entity.revision_number,
            status=entity.status,
            supersedes_revision_id=entity.supersedes_revision_id,
        )

    def list_classifications(
        self, facility_id: int
    ) -> tuple[FacilityClassificationHistory, ...]:
        rows = self._session.scalars(
            select(FacilityClassificationHistoryModel)
            .where(FacilityClassificationHistoryModel.facility_id == facility_id)
            .order_by(FacilityClassificationHistoryModel.id)
        ).all()
        return tuple(
            FacilityClassificationHistory(
                row.facility_id,
                row.dimension,
                row.effective_from,
                _utc_value(row.available_at),
                _utc_value(row.collected_at),
                row.source_id,
                row.source_record_key,
                row.id,
                row.industry_id,
                row.sub_industry_id,
                row.region_id,
                row.region_code,
                row.effective_to,
                row.revision_number,
                row.status,
                row.supersedes_revision_id,
            )
            for row in rows
        )

    def create_source_policy(
        self, entity: CapacitySourcePolicy
    ) -> CapacitySourcePolicy:
        model = FacilityCapacitySourcePolicyModel(
            code=entity.code,
            version=entity.version,
            baseline_source_id=entity.baseline_source_id,
            event_source_mode=entity.event_source_mode.value,
            event_source_ids=json.dumps(
                list(entity.event_source_ids), separators=(",", ":")
            ),
            canonical_event_policy=entity.canonical_event_policy,
            canonical_event_policy_version=entity.canonical_event_policy_version,
            available_at=entity.available_at,
            status=entity.status,
            canonical_payload_text=entity.canonical_payload_text or "",
            payload_sha256=entity.payload_sha256 or "",
        )
        self._session.add(model)
        self._session.flush()
        return CapacitySourcePolicy(
            entity.code,
            entity.version,
            entity.baseline_source_id,
            entity.event_source_mode,
            entity.event_source_ids,
            entity.canonical_event_policy,
            entity.canonical_event_policy_version,
            entity.available_at,
            entity.status,
            model.id,
            entity.canonical_payload_text,
            entity.payload_sha256,
        )

    def get_source_policy(self, policy_id: int) -> CapacitySourcePolicy | None:
        row = self._session.get(FacilityCapacitySourcePolicyModel, policy_id)
        if row is None:
            return None
        ids = tuple(json.loads(row.event_source_ids))
        result = CapacitySourcePolicy(
            row.code,
            row.version,
            row.baseline_source_id,
            CapacitySourceMode(row.event_source_mode),
            ids,
            row.canonical_event_policy,
            row.canonical_event_policy_version,
            _utc_value(row.available_at),
            row.status,
            row.id,
            row.canonical_payload_text,
            row.payload_sha256,
        )
        if (
            result.canonical_payload_text != row.canonical_payload_text
            or result.payload_sha256 != row.payload_sha256
        ):
            raise DomainValidationError(
                "Persisted source policy canonical payload or digest is invalid."
            )
        return result

    def create_baseline(self, entity: CapacityBaseline) -> CapacityBaseline:
        product_id = self.get_product_id(entity.product_process_code)
        if product_id is None:
            raise DomainValidationError(
                "Capacity product/process must be registered before baseline import."
            )
        model = FacilityCapacityBaselineModel(
            facility_id=entity.facility_id,
            product_process_id=product_id,
            metric_code=entity.metric.value,
            unit_code=entity.unit_code,
            currency_code=entity.currency_code,
            currency_key=entity.currency_key,
            value=_persist_decimal(entity.value),
            effective_from=entity.effective_from,
            effective_to=entity.effective_to,
            source_id=entity.source_id,
            revision_number=entity.revision_number,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            measurement_method=entity.measurement_method,
            evidence_reference=entity.evidence_reference,
        )
        self._session.add(model)
        self._session.flush()
        return _baseline_from_model(model, entity.product_process_code)

    def list_baselines(self, facility_id: int) -> tuple[CapacityBaseline, ...]:
        rows = self._session.execute(
            select(
                FacilityCapacityBaselineModel, CapacityProductModel.product_process_code
            )
            .join(
                CapacityProductModel,
                CapacityProductModel.id
                == FacilityCapacityBaselineModel.product_process_id,
            )
            .where(FacilityCapacityBaselineModel.facility_id == facility_id)
            .order_by(FacilityCapacityBaselineModel.id)
        ).all()
        return tuple(_baseline_from_model(row, code) for row, code in rows)

    def create_event(self, entity: CapacityEvent) -> CapacityEvent:
        product_id = self.get_product_id(entity.product_process_code)
        if product_id is None:
            raise DomainValidationError(
                "Capacity product/process must be registered before event import."
            )
        model = FacilityCapacityEventModel(
            facility_id=entity.facility_id,
            canonical_event_id=entity.canonical_event_id,
            event_type=entity.event_type.value,
            status=entity.status.value,
            product_process_id=product_id,
            metric_code=entity.metric.value,
            unit_code=entity.unit_code,
            currency_code=entity.currency_code,
            currency_key=entity.currency_key,
            direction=entity.direction.value if entity.direction else None,
            capacity_delta=_persist_decimal(entity.capacity_delta),
            source_id=entity.source_id,
            external_event_id=entity.external_event_id,
            revision_number=entity.revision_number,
            announced_at=entity.announced_at,
            planned_effective_date=entity.planned_effective_date,
            actual_effective_date=entity.actual_effective_date,
            available_at=entity.available_at,
            collected_at=entity.collected_at,
            event_sequence=entity.event_sequence,
            reverses_event_id=entity.reverses_event_id,
            supersedes_event_revision_id=entity.supersedes_event_revision_id,
            measurement_method=entity.measurement_method,
        )
        self._session.add(model)
        self._session.flush()
        return _event_from_model(model, entity.product_process_code)

    def list_events(self, facility_id: int) -> tuple[CapacityEvent, ...]:
        rows = self._session.execute(
            select(
                FacilityCapacityEventModel, CapacityProductModel.product_process_code
            )
            .join(
                CapacityProductModel,
                CapacityProductModel.id
                == FacilityCapacityEventModel.product_process_id,
            )
            .where(FacilityCapacityEventModel.facility_id == facility_id)
            .order_by(FacilityCapacityEventModel.id)
        ).all()
        return tuple(_event_from_model(row, code) for row, code in rows)

    def create_snapshot(
        self, entity: FacilityCapacitySnapshot
    ) -> FacilityCapacitySnapshot:
        product_id = self.get_product_id(entity.product_process_code)
        if product_id is None:
            raise DomainValidationError("Capacity product/process is not registered.")
        calculated_at = entity.calculated_at or datetime.now(UTC)
        model = FacilityCapacitySnapshotModel(
            facility_id=entity.facility_id,
            product_process_id=product_id,
            metric_code=entity.metric.value,
            unit_code=entity.unit_code,
            currency_code=entity.currency_code,
            currency_key=entity.currency_code or "",
            target_date=entity.target_date,
            as_of=entity.as_of,
            calculated_at=calculated_at,
            source_policy_id=entity.source_policy_id,
            source_policy_hash=entity.source_policy_hash,
            calculation_version=entity.calculation_version,
            status=entity.status.value,
            value=_persist_decimal(entity.value),
            unavailable_reasons=json.dumps(
                entity.unavailable_reasons, ensure_ascii=False, separators=(",", ":")
            ),
        )
        self._session.add(model)
        self._session.flush()
        for item in entity.inputs:
            input_model = FacilityCapacitySnapshotInputModel(
                snapshot_id=model.id,
                facility_id=entity.facility_id,
                kind=item.kind,
                baseline_id=item.record_id if item.kind == "BASELINE" else None,
                event_id=item.record_id if item.kind == "EVENT" else None,
                source_id=item.source_id,
                revision_number=item.revision_number,
                included=item.included,
                reason=item.reason,
                running_active_capacity=_persist_decimal(item.running_active_capacity),
                running_suspended_capacity=_persist_decimal(
                    item.running_suspended_capacity
                ),
            )
            self._session.add(input_model)
        self._session.flush()
        return FacilityCapacitySnapshot(
            entity.facility_id,
            entity.product_process_code,
            entity.metric,
            entity.unit_code,
            entity.currency_code,
            entity.target_date,
            entity.as_of,
            entity.source_policy_id,
            entity.source_policy_hash,
            entity.calculation_version,
            entity.status,
            _persist_decimal(entity.value),
            entity.inputs,
            model.id,
            calculated_at,
            entity.unavailable_reasons,
        )

    def list_snapshots(
        self, facility_ids: tuple[int, ...]
    ) -> tuple[FacilityCapacitySnapshot, ...]:
        if not facility_ids:
            return ()
        rows = self._session.execute(
            select(
                FacilityCapacitySnapshotModel, CapacityProductModel.product_process_code
            )
            .join(
                CapacityProductModel,
                CapacityProductModel.id
                == FacilityCapacitySnapshotModel.product_process_id,
            )
            .where(FacilityCapacitySnapshotModel.facility_id.in_(facility_ids))
            .order_by(FacilityCapacitySnapshotModel.id.desc())
        ).all()
        result: list[FacilityCapacitySnapshot] = []
        for row, code in rows:
            refs = self._session.scalars(
                select(FacilityCapacitySnapshotInputModel)
                .where(FacilityCapacitySnapshotInputModel.snapshot_id == row.id)
                .order_by(FacilityCapacitySnapshotInputModel.id)
            ).all()
            inputs = tuple(
                CapacityCalculationInput(
                    ref.kind,
                    ref.baseline_id if ref.kind == "BASELINE" else ref.event_id,
                    ref.source_id,
                    ref.revision_number,
                    bool(ref.included),
                    ref.reason,
                    ref.running_active_capacity,
                    ref.running_suspended_capacity,
                )
                for ref in refs
            )
            result.append(
                FacilityCapacitySnapshot(
                    row.facility_id,
                    code,
                    CapacityMetric(row.metric_code),
                    row.unit_code,
                    row.currency_code,
                    row.target_date,
                    _utc_value(row.as_of),
                    row.source_policy_id,
                    row.source_policy_hash,
                    row.calculation_version,
                    CapacityStatus(row.status),
                    row.value,
                    inputs,
                    row.id,
                    _utc_value(row.calculated_at),
                    tuple(json.loads(row.unavailable_reasons)),
                )
            )
        return tuple(result)

    def create_aggregate_scope(
        self, entity: CapacityAggregateScope
    ) -> CapacityAggregateScope:
        product_id = self.get_product_id(entity.product_process_code)
        if product_id is None:
            raise DomainValidationError("Capacity product/process is not registered.")
        _, digest = requested_member_manifest(entity.requested_facility_ids)
        model = FacilityCapacityAggregateScopeModel(
            scope_type=entity.scope_type.value,
            target_date=entity.target_date,
            as_of=entity.as_of,
            product_process_id=product_id,
            metric_code=entity.metric.value,
            unit_code=entity.unit_code,
            currency_key=entity.currency_key,
            source_policy_id=entity.source_policy_id,
            source_policy_hash=entity.source_policy_hash,
            calculation_version=entity.calculation_version,
            company_id=entity.company_id,
            industry_id=entity.industry_id,
            sub_industry_id=entity.sub_industry_id,
            region_id=entity.region_id,
            attribution_policy=entity.attribution_policy.value
            if entity.attribution_policy
            else None,
            requested_member_count=len(entity.requested_facility_ids),
            requested_member_set_sha256=digest,
            membership_status="BUILDING",
        )
        self._session.add(model)
        self._session.flush()
        return CapacityAggregateScope(
            entity.scope_type,
            entity.target_date,
            entity.as_of,
            entity.product_process_code,
            entity.metric,
            entity.unit_code,
            entity.currency_key,
            entity.source_policy_id,
            entity.source_policy_hash,
            entity.calculation_version,
            entity.requested_facility_ids,
            model.id,
            entity.company_id,
            entity.industry_id,
            entity.sub_industry_id,
            entity.region_id,
            entity.attribution_policy,
        )

    def create_aggregate_member(
        self, scope_id: int, entity: CapacityAggregateMember
    ) -> CapacityAggregateMember:
        model = FacilityCapacityAggregateScopeMemberModel(
            aggregate_scope_id=scope_id,
            facility_id=entity.facility_id,
            membership_status=entity.status.value,
            exclusion_reason_code=entity.reason_code,
            facility_capacity_snapshot_id=entity.snapshot_id,
            contributed_value=_persist_decimal(entity.contributed_value),
            industry_classification_revision_id=dict(
                entity.classification_revision_ids
            ).get("INDUSTRY"),
            sub_industry_classification_revision_id=dict(
                entity.classification_revision_ids
            ).get("SUB_INDUSTRY"),
            region_classification_revision_id=dict(
                entity.classification_revision_ids
            ).get("REGION"),
            company_relationship_revision_id=entity.relationship_revision_id,
            unit_code=entity.unit_code,
            currency_key=entity.currency_key,
        )
        self._session.add(model)
        self._session.flush()
        return entity

    def finalize_aggregate_scope(
        self, scope_id: int, facility_ids: tuple[int, ...]
    ) -> None:
        scope = self._session.get(FacilityCapacityAggregateScopeModel, scope_id)
        if scope is None or scope.membership_status != "BUILDING":
            raise DomainValidationError(
                "Aggregate scope is missing or already finalized."
            )
        rows = self._session.scalars(
            select(FacilityCapacityAggregateScopeMemberModel.facility_id)
            .where(
                FacilityCapacityAggregateScopeMemberModel.aggregate_scope_id == scope_id
            )
            .order_by(FacilityCapacityAggregateScopeMemberModel.facility_id)
        ).all()
        expected = tuple(sorted(facility_ids))
        if tuple(rows) != expected or len(rows) != scope.requested_member_count:
            raise DomainValidationError(
                "Aggregate scope member ledger does not match requested facility set."
            )
        _, digest = requested_member_manifest(expected)
        if digest != scope.requested_member_set_sha256:
            raise DomainValidationError(
                "Aggregate scope member manifest digest does not match header."
            )
        scope.membership_status = "FINALIZED"
        scope.membership_finalized_at = datetime.now(UTC)
        self._session.flush()

    def create_aggregate(
        self, entity: FacilityCapacityAggregate
    ) -> FacilityCapacityAggregate:
        scope = self._session.get(FacilityCapacityAggregateScopeModel, entity.scope_id)
        if scope is None or scope.membership_status != "FINALIZED":
            raise DomainValidationError("Aggregate result requires a finalized scope.")
        model = FacilityCapacityAggregateModel(
            scope_id=entity.scope_id,
            status=entity.status.value,
            value=_persist_decimal(entity.value),
            unit_code=scope.unit_code,
            currency_key=scope.currency_key,
            included_contributor_count=entity.included_count,
            calculated_at=datetime.now(UTC),
            unavailable_reason=entity.reason,
        )
        self._session.add(model)
        self._session.flush()
        return FacilityCapacityAggregate(
            entity.scope_id,
            entity.status,
            _persist_decimal(entity.value),
            entity.included_count,
            entity.reason,
            entity.requested_member_count,
            entity.requested_member_manifest,
            entity.requested_member_set_sha256,
            entity.members,
            model.id,
        )

    def get_aggregate_by_scope(self, scope_id: int) -> FacilityCapacityAggregate | None:
        scope = self._session.get(FacilityCapacityAggregateScopeModel, scope_id)
        if scope is None or scope.membership_status != "FINALIZED":
            return None
        result = self._session.scalar(
            select(FacilityCapacityAggregateModel).where(
                FacilityCapacityAggregateModel.scope_id == scope_id
            )
        )
        if result is None:
            return None
        rows = self._session.scalars(
            select(FacilityCapacityAggregateScopeMemberModel)
            .where(
                FacilityCapacityAggregateScopeMemberModel.aggregate_scope_id == scope_id
            )
            .order_by(FacilityCapacityAggregateScopeMemberModel.facility_id)
        ).all()
        facility_ids = tuple(row.facility_id for row in rows)
        manifest, digest = requested_member_manifest(facility_ids)
        if (
            len(facility_ids) != scope.requested_member_count
            or digest != scope.requested_member_set_sha256
        ):
            raise DomainValidationError(
                "Persisted capacity aggregate scope manifest is inconsistent."
            )
        members = tuple(
            CapacityAggregateMember(
                row.facility_id,
                AggregateMembershipStatus(row.membership_status),
                row.exclusion_reason_code,
                row.facility_capacity_snapshot_id,
                row.contributed_value,
                tuple(
                    (dimension, revision_id)
                    for dimension, revision_id in (
                        ("INDUSTRY", row.industry_classification_revision_id),
                        ("SUB_INDUSTRY", row.sub_industry_classification_revision_id),
                        ("REGION", row.region_classification_revision_id),
                    )
                    if revision_id is not None
                ),
                row.company_relationship_revision_id,
                row.unit_code,
                row.currency_key,
            )
            for row in rows
        )
        aggregate = FacilityCapacityAggregate(
            scope_id,
            CapacityStatus(result.status),
            result.value,
            result.included_contributor_count,
            result.unavailable_reason,
            scope.requested_member_count,
            manifest,
            digest,
            members,
            result.id,
        )
        included_sum = sum(
            (
                member.contributed_value or Decimal(0)
                for member in members
                if member.status is AggregateMembershipStatus.INCLUDED
            ),
            Decimal(0),
        )
        if aggregate.value is not None and included_sum != aggregate.value:
            raise DomainValidationError(
                "Persisted aggregate result does not reconcile with included members."
            )
        return aggregate


def _utc_value(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _baseline_from_model(
    row: FacilityCapacityBaselineModel, code: str
) -> CapacityBaseline:
    return CapacityBaseline(
        row.facility_id,
        code,
        CapacityMetric(row.metric_code),
        row.unit_code,
        row.currency_code,
        row.value,
        row.effective_from,
        row.source_id,
        row.revision_number,
        _utc_value(row.available_at),
        _utc_value(row.collected_at),
        row.id,
        row.effective_to,
        row.measurement_method,
        row.evidence_reference,
        row.currency_key,
    )


def _event_from_model(row: FacilityCapacityEventModel, code: str) -> CapacityEvent:
    return CapacityEvent(
        row.facility_id,
        row.canonical_event_id,
        CapacityEventType(row.event_type),
        CapacityEventStatus(row.status),
        code,
        CapacityMetric(row.metric_code),
        row.unit_code,
        row.currency_code,
        CapacityDirection(row.direction) if row.direction else None,
        row.capacity_delta,
        row.source_id,
        row.external_event_id,
        row.revision_number,
        _utc_value(row.available_at),
        _utc_value(row.collected_at),
        row.id,
        _utc_value(row.announced_at) if row.announced_at else None,
        row.planned_effective_date,
        row.actual_effective_date,
        row.event_sequence,
        row.reverses_event_id,
        row.supersedes_event_revision_id,
        row.measurement_method,
        row.currency_key,
    )
