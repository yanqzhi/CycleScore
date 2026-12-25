"""Sprint 22 command DTOs; requests contain Domain data, never ORM objects."""

from dataclasses import dataclass
from datetime import date, datetime

from cyclescope.domain.entities.facility_capacity import (
    CapacityBaseline,
    CapacityEvent,
    CapacityProduct,
    CapacitySourcePolicy,
    Facility,
    FacilityClassificationHistory,
    FacilityCompanyRelationship,
    FacilityExternalIdentifier,
    FacilityRevision,
)


@dataclass(frozen=True, slots=True)
class RegisterFacilityInput:
    facility: Facility
    revision: FacilityRevision
    external_identifier: FacilityExternalIdentifier | None = None


@dataclass(frozen=True, slots=True)
class RegisterFacilityOutput:
    facility: Facility
    revision: FacilityRevision
    external_identifier: FacilityExternalIdentifier | None


@dataclass(frozen=True, slots=True)
class ResolveFacilityIdentityInput:
    source_id: int
    namespace: str
    external_facility_id: str
    as_of: datetime


@dataclass(frozen=True, slots=True)
class FacilityIdentityResolution:
    facility_id: int | None
    candidate_facility_ids: tuple[int, ...]
    reason: str
    exact_match: bool


@dataclass(frozen=True, slots=True)
class CalculateFacilityCapacityInput:
    facility_id: int
    product_process_code: str
    metric_code: str
    unit_code: str
    currency_code: str | None
    target_date: date
    as_of: datetime
    source_policy_id: int
    calculation_version: int = 1


@dataclass(frozen=True, slots=True)
class AggregateFacilityCapacityInput:
    scope_type: str
    target_date: date
    as_of: datetime
    product_process_code: str
    metric_code: str
    unit_code: str
    currency_key: str
    source_policy_id: int
    source_policy_hash: str
    calculation_version: int
    requested_facility_ids: tuple[int, ...]
    company_id: int | None = None
    industry_id: int | None = None
    sub_industry_id: int | None = None
    region_id: int | None = None
    attribution_policy: str | None = None


@dataclass(frozen=True, slots=True)
class ImportCapacityEventInput:
    event: CapacityEvent


@dataclass(frozen=True, slots=True)
class RegisterSourcePolicyInput:
    policy: CapacitySourcePolicy


@dataclass(frozen=True, slots=True)
class RegisterCompanyRelationshipInput:
    relationship: FacilityCompanyRelationship


@dataclass(frozen=True, slots=True)
class RegisterCapacityProductInput:
    product: CapacityProduct


@dataclass(frozen=True, slots=True)
class ImportCapacityBaselineInput:
    baseline: CapacityBaseline


@dataclass(frozen=True, slots=True)
class ImportFacilityClassificationInput:
    classification: FacilityClassificationHistory
