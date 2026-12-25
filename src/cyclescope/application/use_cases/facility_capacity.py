"""Application workflows for facility identity and effective capacity."""

from __future__ import annotations

from datetime import UTC, date, datetime

from cyclescope.application.dto.facility_capacity import (
    AggregateFacilityCapacityInput,
    CalculateFacilityCapacityInput,
    FacilityIdentityResolution,
    ImportCapacityBaselineInput,
    ImportFacilityClassificationInput,
    RegisterCapacityProductInput,
    RegisterCompanyRelationshipInput,
    RegisterFacilityInput,
    RegisterFacilityOutput,
    RegisterSourcePolicyInput,
    ResolveFacilityIdentityInput,
)
from cyclescope.domain.entities.facility_capacity import (
    AggregateScopeType,
    CapacityBaseline,
    CapacityEvent,
    CapacityMetric,
    CapacityProduct,
    CapacitySourcePolicy,
    FacilityCapacityAggregate,
    FacilityCapacitySnapshot,
    FacilityClassificationHistory,
    FacilityCompanyRelationship,
    FacilityExternalIdentifier,
    FacilityRelationshipRole,
    FacilityRevision,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.repositories.contracts import FacilityCapacityRepository
from cyclescope.domain.services.facility_capacity import (
    aggregate_capacity_snapshots,
    calculate_effective_capacity,
)


class RegisterFacility:
    """Create the immutable facility identity shell and first description."""

    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, request: RegisterFacilityInput) -> RegisterFacilityOutput:
        if request.revision.revision_number != 1 or (
            request.revision.supersedes_revision_id is not None
        ):
            raise DomainValidationError(
                "The first facility description must be revision 1 "
                "without a predecessor."
            )
        facility = self._repository.create_facility(request.facility)
        revision = self._repository.create_facility_revision(
            FacilityRevision(
                facility_id=facility.id or 0,
                revision_number=request.revision.revision_number,
                canonical_name=request.revision.canonical_name,
                country_code=request.revision.country_code,
                facility_type=request.revision.facility_type,
                address=request.revision.address,
                latitude=request.revision.latitude,
                longitude=request.revision.longitude,
                available_at=request.revision.available_at,
                collected_at=request.revision.collected_at,
                status=request.revision.status,
                supersedes_revision_id=request.revision.supersedes_revision_id,
            )
        )
        external = request.external_identifier
        if external is not None:
            external = self._repository.create_external_identifier(
                FacilityExternalIdentifier(
                    facility_id=facility.id or 0,
                    source_id=external.source_id,
                    namespace=external.namespace,
                    external_facility_id=external.external_facility_id,
                    revision_number=external.revision_number,
                    available_at=external.available_at,
                    collected_at=external.collected_at,
                    source_reported_name=external.source_reported_name,
                    first_observed_date=external.first_observed_date,
                    last_observed_date=external.last_observed_date,
                    mapping_status=external.mapping_status,
                )
            )
        return RegisterFacilityOutput(facility, revision, external)


class ReviseFacility:
    """Append a new descriptive revision to an existing facility identity."""

    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, revision: FacilityRevision) -> FacilityRevision:
        if self._repository.get_facility(revision.facility_id) is None:
            raise DomainValidationError("Facility identity does not exist.")
        revisions = self._repository.list_facility_revisions(revision.facility_id)
        latest = max(revisions, key=lambda item: item.revision_number, default=None)
        if latest is None or revision.revision_number != latest.revision_number + 1:
            raise DomainValidationError(
                "Facility revision number must follow the latest revision."
            )
        if revision.supersedes_revision_id != latest.id:
            raise DomainValidationError(
                "Facility revision must identify its exact predecessor."
            )
        return self._repository.create_facility_revision(revision)


class RegisterCapacityProduct:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, request: RegisterCapacityProductInput) -> CapacityProduct:
        return self._repository.create_product(request.product)


class ImportFacilityCapacityBaseline:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, request: ImportCapacityBaselineInput) -> CapacityBaseline:
        return self._repository.create_baseline(request.baseline)


class ImportFacilityClassification:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(
        self, request: ImportFacilityClassificationInput
    ) -> FacilityClassificationHistory:
        return self._repository.create_classification(request.classification)


class RegisterFacilityCompanyRelationship:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(
        self, request: RegisterCompanyRelationshipInput
    ) -> FacilityCompanyRelationship:
        return self._repository.create_company_relationship(request.relationship)


class ResolveFacilityIdentity:
    """Resolve only exact source/namespace IDs; never merge fuzzy candidates."""

    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(
        self, request: ResolveFacilityIdentityInput
    ) -> FacilityIdentityResolution:
        cutoff = request.as_of.astimezone(UTC)
        match = self._repository.find_external_identifier(
            request.source_id, request.namespace, request.external_facility_id, cutoff
        )
        if match is None:
            return FacilityIdentityResolution(
                None, (), "NO_EXACT_EXTERNAL_ID_MATCH", False
            )
        return FacilityIdentityResolution(
            match.facility_id, (match.facility_id,), "EXACT_EXTERNAL_ID_MATCH", True
        )


class RegisterCapacitySourcePolicy:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, request: RegisterSourcePolicyInput) -> CapacitySourcePolicy:
        return self._repository.create_source_policy(request.policy)


class ImportFacilityCapacityEvent:
    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(self, event: CapacityEvent) -> CapacityEvent:
        return self._repository.create_event(event)


class CalculateFacilityCapacity:
    """Load exact source series, calculate PIT state, and append one snapshot."""

    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(
        self, request: CalculateFacilityCapacityInput
    ) -> FacilityCapacitySnapshot:
        policy = self._repository.get_source_policy(request.source_policy_id)
        if policy is None:
            raise DomainValidationError(
                "Requested capacity source policy does not exist."
            )
        if policy.available_at > request.as_of.astimezone(UTC):
            raise DomainValidationError(
                "Capacity source policy is not available at the requested as_of."
            )
        if policy.status != "ACTIVE":
            raise DomainValidationError("Capacity source policy is inactive.")
        try:
            metric = CapacityMetric(request.metric_code)
        except ValueError as exc:
            raise DomainValidationError("Unsupported capacity metric.") from exc
        snapshot = calculate_effective_capacity(
            facility_id=request.facility_id,
            product_process_code=request.product_process_code,
            metric=metric,
            unit_code=request.unit_code,
            currency_code=request.currency_code,
            target_date=request.target_date,
            as_of=request.as_of,
            source_policy=policy,
            baselines=self._repository.list_baselines(request.facility_id),
            events=self._repository.list_events(request.facility_id),
            calculation_version=request.calculation_version,
            calculated_at=datetime.now(UTC),
        )
        return self._repository.create_snapshot(snapshot)


class AggregateFacilityCapacity:
    """Persist a finalized explicit requested-set ledger and sole aggregate."""

    def __init__(self, repository: FacilityCapacityRepository) -> None:
        self._repository = repository

    def execute(
        self, request: AggregateFacilityCapacityInput
    ) -> FacilityCapacityAggregate:
        try:
            scope_type = AggregateScopeType(request.scope_type)
            metric = CapacityMetric(request.metric_code)
        except ValueError as exc:
            raise DomainValidationError(
                "Unsupported capacity aggregate scope or metric."
            ) from exc
        role: FacilityRelationshipRole | None = None
        if request.attribution_policy is not None:
            try:
                role = FacilityRelationshipRole(request.attribution_policy)
            except ValueError as exc:
                raise DomainValidationError(
                    "Company attribution policy must be OPERATOR or OWNER."
                ) from exc
        if scope_type is AggregateScopeType.COMPANY and role is None:
            raise DomainValidationError(
                "Company roll-up requires explicit attribution policy."
            )
        policy = self._repository.get_source_policy(request.source_policy_id)
        if policy is None or policy.payload_sha256 != request.source_policy_hash:
            raise DomainValidationError(
                "Aggregate source policy identity or digest mismatch."
            )
        if policy.available_at > request.as_of.astimezone(UTC):
            raise DomainValidationError(
                "Aggregate source policy is not available at the requested as_of."
            )
        if policy.status != "ACTIVE":
            raise DomainValidationError("Aggregate source policy is inactive.")
        from cyclescope.domain.entities.facility_capacity import CapacityAggregateScope

        scope = self._repository.create_aggregate_scope(
            CapacityAggregateScope(
                scope_type=scope_type,
                target_date=request.target_date,
                as_of=request.as_of,
                product_process_code=request.product_process_code,
                metric=metric,
                unit_code=request.unit_code,
                currency_key=request.currency_key,
                source_policy_id=request.source_policy_id,
                source_policy_hash=request.source_policy_hash,
                calculation_version=request.calculation_version,
                requested_facility_ids=request.requested_facility_ids,
                company_id=request.company_id,
                industry_id=request.industry_id,
                sub_industry_id=request.sub_industry_id,
                region_id=request.region_id,
                attribution_policy=role,
            )
        )
        snapshots = self._repository.list_snapshots(request.requested_facility_ids)
        by_id: dict[int, list[FacilityCapacitySnapshot]] = {}
        for candidate in snapshots:
            by_id.setdefault(candidate.facility_id, []).append(candidate)
        excluded: dict[int, str] = {}
        valid: list[FacilityCapacitySnapshot] = []
        provenance: dict[int, tuple[tuple[tuple[str, int], ...], int | None]] = {}
        cutoff = request.as_of.astimezone(UTC)
        for facility_id in request.requested_facility_ids:
            facility = self._repository.get_facility(facility_id)
            if facility is None:
                excluded[facility_id] = "FACILITY_NOT_FOUND"
                continue
            visible_revisions = [
                revision
                for revision in self._repository.list_facility_revisions(facility_id)
                if revision.available_at <= cutoff
            ]
            identity = max(
                visible_revisions,
                key=lambda revision: (
                    revision.revision_number,
                    revision.available_at,
                    revision.id or 0,
                ),
                default=None,
            )
            if identity is None or identity.status.value != "VERIFIED":
                excluded[facility_id] = "FACILITY_IDENTITY_UNRESOLVED"
                continue
            classification_ids: list[tuple[str, int]] = []
            relationship_id: int | None = None
            if scope_type is AggregateScopeType.COMPANY:
                assert request.company_id is not None
                assert role is not None
                relationship = _select_relationship(
                    self._repository.list_company_relationships(facility_id),
                    company_id=request.company_id,
                    role=role,
                    target_date=request.target_date,
                    as_of=cutoff,
                )
                if relationship is None:
                    excluded[facility_id] = "COMPANY_ATTRIBUTION_UNAVAILABLE"
                    continue
                relationship_id = relationship.id
            elif scope_type in {AggregateScopeType.INDUSTRY, AggregateScopeType.REGION}:
                classification, classification_reason = _select_classification(
                    self._repository.list_classifications(facility_id),
                    scope_type=scope_type,
                    target_date=request.target_date,
                    as_of=cutoff,
                    industry_id=request.industry_id,
                    sub_industry_id=request.sub_industry_id,
                    region_id=request.region_id,
                )
                if not classification:
                    excluded[facility_id] = classification_reason
                    continue
                if request.sub_industry_id is not None:
                    actual_parent = self._repository.get_sub_industry_parent_id(
                        request.sub_industry_id
                    )
                    if actual_parent is None:
                        excluded[facility_id] = "SUB_INDUSTRY_UNRESOLVED"
                        continue
                    if actual_parent != request.industry_id:
                        excluded[facility_id] = "SUB_INDUSTRY_PARENT_MISMATCH"
                        continue
                classification_ids.extend(
                    (item.dimension, item.id or 0) for item in classification
                )
            candidates = by_id.get(facility_id, [])
            compatible = [
                candidate
                for candidate in candidates
                if candidate.target_date == request.target_date
                and candidate.as_of == cutoff
                and candidate.product_process_code == request.product_process_code
                and candidate.metric is metric
                and candidate.unit_code == request.unit_code
                and (candidate.currency_code or "") == request.currency_key
                and candidate.source_policy_hash == request.source_policy_hash
                and candidate.calculation_version == request.calculation_version
            ]
            item = max(
                compatible, key=lambda candidate: candidate.id or 0, default=None
            )
            if item is None:
                excluded[facility_id] = (
                    "NO_ELIGIBLE_SNAPSHOT"
                    if not candidates
                    else "INCOMPATIBLE_CAPACITY_SNAPSHOT_COHORT"
                )
                continue
            valid.append(item)
            provenance[facility_id] = (tuple(classification_ids), relationship_id)
        aggregate = aggregate_capacity_snapshots(
            scope_id=scope.id or 0,
            requested_facility_ids=request.requested_facility_ids,
            snapshots=tuple(valid),
            excluded_reasons=excluded,
            provenance=provenance,
        )
        for member in aggregate.members:
            self._repository.create_aggregate_member(scope.id or 0, member)
        self._repository.finalize_aggregate_scope(
            scope.id or 0, request.requested_facility_ids
        )
        return self._repository.create_aggregate(aggregate)


def _select_relationship(
    rows: tuple[FacilityCompanyRelationship, ...],
    *,
    company_id: int,
    role: FacilityRelationshipRole,
    target_date: date,
    as_of: datetime,
) -> FacilityCompanyRelationship | None:
    eligible = [
        row
        for row in rows
        if row.company_id == company_id
        and row.role is role
        and row.available_at <= as_of
        and row.effective_from <= target_date
        and (row.effective_to is None or target_date < row.effective_to)
    ]
    superseded = {
        row.supersedes_relationship_id
        for row in eligible
        if row.supersedes_relationship_id
    }
    heads = [row for row in eligible if row.id not in superseded]
    if len(heads) > 1:
        raise DomainValidationError("Company attribution relationship is ambiguous.")
    return heads[0] if heads else None


def _select_classification(
    rows: tuple[FacilityClassificationHistory, ...],
    *,
    scope_type: AggregateScopeType,
    target_date: date,
    as_of: datetime,
    industry_id: int | None,
    sub_industry_id: int | None,
    region_id: int | None,
) -> tuple[tuple[FacilityClassificationHistory, ...], str]:
    if scope_type is AggregateScopeType.REGION:
        dimensions: tuple[str, ...] = ("REGION",)
    else:
        dimensions = (
            ("INDUSTRY", "SUB_INDUSTRY")
            if sub_industry_id is not None
            else ("INDUSTRY",)
        )
    selected: list[FacilityClassificationHistory] = []
    for dimension in dimensions:
        visible = [
            row
            for row in rows
            if row.dimension == dimension and row.available_at <= as_of
        ]
        natural_keys: dict[
            tuple[int, date, str], list[FacilityClassificationHistory]
        ] = {}
        for row in visible:
            natural_keys.setdefault(
                (row.source_id, row.effective_from, row.source_record_key), []
            ).append(row)
        assignments: list[FacilityClassificationHistory] = []
        for revisions in natural_keys.values():
            by_id = {row.id: row for row in revisions}
            revision_numbers = [row.revision_number for row in revisions]
            if len(revision_numbers) != len(set(revision_numbers)):
                raise DomainValidationError(
                    "Classification revision number is duplicated "
                    "within a source assertion."
                )
            children: dict[int, list[int]] = {}
            for row in revisions:
                parent_id = row.supersedes_revision_id
                if parent_id is not None and parent_id in by_id:
                    children.setdefault(parent_id, []).append(row.id or 0)
            if any(len(child_ids) > 1 for child_ids in children.values()):
                raise DomainValidationError(
                    "Classification revision lineage branches "
                    "within a source assertion."
                )
            heads = [row for row in revisions if row.id not in children]
            if len(heads) != 1:
                raise DomainValidationError(
                    "Classification revision lineage has no unique visible tip."
                )
            row = heads[0]
            if row.status != "ACTIVE":
                continue
            if row.effective_from <= target_date and (
                row.effective_to is None or target_date < row.effective_to
            ):
                assignments.append(row)
        if len(assignments) > 1:
            return (), "CLASSIFICATION_AMBIGUOUS"
        if not assignments:
            return (), "CLASSIFICATION_UNAVAILABLE_OR_MISMATCHED"
        row = assignments[0]
        if dimension == "INDUSTRY" and row.industry_id != industry_id:
            return (), "CLASSIFICATION_UNAVAILABLE_OR_MISMATCHED"
        if dimension == "SUB_INDUSTRY" and row.sub_industry_id != sub_industry_id:
            return (), "CLASSIFICATION_UNAVAILABLE_OR_MISMATCHED"
        if dimension == "REGION" and row.region_id != region_id:
            return (), "CLASSIFICATION_UNAVAILABLE_OR_MISMATCHED"
        selected.append(row)
    return tuple(selected), ""
