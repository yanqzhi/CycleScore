"""Immutable facility identity, capacity evidence, and roll-up entities."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from cyclescope.domain.exceptions import DomainValidationError


class FacilityIdentityStatus(StrEnum):
    VERIFIED = "VERIFIED"
    PROVISIONAL = "PROVISIONAL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    INACTIVE = "INACTIVE"


class FacilityRelationshipRole(StrEnum):
    OPERATOR = "OPERATOR"
    OWNER = "OWNER"


class CapacityMetric(StrEnum):
    NAMEPLATE_CAPACITY = "NAMEPLATE_CAPACITY"
    OPERATIONAL_CAPACITY = "OPERATIONAL_CAPACITY"
    EFFECTIVE_CAPACITY = "EFFECTIVE_CAPACITY"


PHYSICAL_CAPACITY_UNITS = frozenset(
    {
        "TONNE_PER_YEAR",
        "THOUSAND_TONNE_PER_YEAR",
        "BARREL_PER_DAY",
        "WAFER_STARTS_PER_MONTH",
        "TEU",
        "VESSELS",
        "MW",
    }
)


def _validate_capacity_unit(unit_code: str, currency_code: str | None) -> None:
    if unit_code in PHYSICAL_CAPACITY_UNITS:
        if currency_code is not None:
            raise DomainValidationError(
                "Physical capacity units cannot carry currency."
            )
        return
    if unit_code == "CURRENCY_PER_YEAR":
        if (
            currency_code is None
            or len(currency_code) != 3
            or not currency_code.isascii()
            or not currency_code.isalpha()
            or not currency_code.isupper()
        ):
            raise DomainValidationError(
                "CURRENCY_PER_YEAR capacity requires an ISO currency code."
            )
        return
    raise DomainValidationError("Unsupported capacity unit code.")


@dataclass(frozen=True, slots=True)
class CapacityProduct:
    product_process_code: str
    name: str
    id: int | None = None
    process_code: str | None = None
    source_description: str | None = None
    is_active: bool = True

    def __post_init__(self) -> None:
        if not self.product_process_code.strip() or not self.name.strip():
            raise DomainValidationError("Capacity product code and name are required.")
        _positive_id("capacity product id", self.id)


class CapacityEventType(StrEnum):
    CAPACITY_ADDITION = "CAPACITY_ADDITION"
    CAPACITY_EXPANSION = "CAPACITY_EXPANSION"
    CAPACITY_RETIREMENT = "CAPACITY_RETIREMENT"
    CAPACITY_SUSPENSION = "CAPACITY_SUSPENSION"
    CAPACITY_RESTART = "CAPACITY_RESTART"
    CAPACITY_REDUCTION = "CAPACITY_REDUCTION"
    CAPACITY_CORRECTION = "CAPACITY_CORRECTION"


class CapacityEventStatus(StrEnum):
    ANNOUNCED = "ANNOUNCED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    POSTPONED = "POSTPONED"
    UNKNOWN = "UNKNOWN"


class CapacityDirection(StrEnum):
    ADD = "ADD"
    REMOVE = "REMOVE"


class CapacitySourceMode(StrEnum):
    SAME_AS_BASELINE = "SAME_AS_BASELINE"
    EXPLICIT_ALLOWLIST = "EXPLICIT_ALLOWLIST"


class CapacityStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class AggregateScopeType(StrEnum):
    COMPANY = "COMPANY"
    INDUSTRY = "INDUSTRY"
    REGION = "REGION"
    FACILITY_COHORT = "FACILITY_COHORT"


class AggregateMembershipStatus(StrEnum):
    INCLUDED = "INCLUDED"
    EXCLUDED = "EXCLUDED"


def _utc(name: str, value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise DomainValidationError(f"{name} must be timezone-aware.")
    return value.astimezone(UTC)


def _positive_id(name: str, value: int | None) -> None:
    if value is not None and (type(value) is not int or value <= 0):
        raise DomainValidationError(f"{name} must be a positive integer.")


def _date_value(name: str, value: date | None, *, allow_none: bool = False) -> None:
    if value is None and allow_none:
        return
    if type(value) is not date:
        raise DomainValidationError(f"{name} must be a datetime.date.")


def _capacity_decimal(
    name: str, value: Decimal | None, *, allow_none: bool = False
) -> None:
    if value is None and allow_none:
        return
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise DomainValidationError(f"{name} must be a finite non-negative Decimal.")


@dataclass(frozen=True, slots=True)
class Facility:
    """Stable identity shell; mutable descriptions live in revisions."""

    id: int | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _positive_id("facility id", self.id)
        if self.created_at is not None:
            object.__setattr__(self, "created_at", _utc("created_at", self.created_at))


@dataclass(frozen=True, slots=True)
class FacilityRevision:
    facility_id: int
    revision_number: int
    canonical_name: str
    country_code: str
    facility_type: str
    available_at: datetime
    collected_at: datetime
    id: int | None = None
    address: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    status: FacilityIdentityStatus = FacilityIdentityStatus.PROVISIONAL
    supersedes_revision_id: int | None = None

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("supersedes_revision_id", self.supersedes_revision_id)
        if self.revision_number <= 0 or not self.canonical_name.strip():
            raise DomainValidationError("Facility revision identity is invalid.")
        if (
            len(self.country_code) != 2
            or not self.country_code.isascii()
            or not self.country_code.isalpha()
            or not self.country_code.isupper()
        ):
            raise DomainValidationError("country_code must be two uppercase letters.")
        if not self.facility_type.strip():
            raise DomainValidationError("facility_type is required.")
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )


@dataclass(frozen=True, slots=True)
class FacilityExternalIdentifier:
    facility_id: int
    source_id: int
    namespace: str
    external_facility_id: str
    revision_number: int
    available_at: datetime
    collected_at: datetime
    id: int | None = None
    source_reported_name: str | None = None
    first_observed_date: date | None = None
    last_observed_date: date | None = None
    mapping_status: str = "ACTIVE"

    def __post_init__(self) -> None:
        for name in ("facility_id", "source_id"):
            _positive_id(name, getattr(self, name))
        _date_value("first_observed_date", self.first_observed_date, allow_none=True)
        _date_value("last_observed_date", self.last_observed_date, allow_none=True)
        if not self.namespace.strip() or not self.external_facility_id.strip():
            raise DomainValidationError(
                "External identifier namespace and value are required."
            )
        if self.revision_number <= 0:
            raise DomainValidationError("revision_number must be positive.")
        if (
            self.first_observed_date is not None
            and self.last_observed_date is not None
            and self.last_observed_date < self.first_observed_date
        ):
            raise DomainValidationError(
                "External identifier observation dates are invalid."
            )
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )


@dataclass(frozen=True, slots=True)
class FacilityCompanyRelationship:
    facility_id: int
    company_id: int
    role: FacilityRelationshipRole
    effective_from: date
    available_at: datetime
    collected_at: datetime
    id: int | None = None
    effective_to: date | None = None
    revision_number: int = 1
    supersedes_relationship_id: int | None = None

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("company_id", self.company_id)
        _date_value("effective_from", self.effective_from)
        _date_value("effective_to", self.effective_to, allow_none=True)
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise DomainValidationError(
                "Relationship effective interval must be non-empty."
            )
        if self.revision_number <= 0 or not isinstance(
            self.role, FacilityRelationshipRole
        ):
            raise DomainValidationError("Company relationship revision is invalid.")
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )


@dataclass(frozen=True, slots=True)
class FacilityClassificationHistory:
    facility_id: int
    dimension: str
    effective_from: date
    available_at: datetime
    collected_at: datetime
    source_id: int
    source_record_key: str
    id: int | None = None
    industry_id: int | None = None
    sub_industry_id: int | None = None
    region_id: int | None = None
    region_code: str | None = None
    effective_to: date | None = None
    revision_number: int = 1
    status: str = "ACTIVE"
    supersedes_revision_id: int | None = None

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("source_id", self.source_id)
        if not self.source_record_key.strip():
            raise DomainValidationError("source_record_key is required.")
        _date_value("effective_from", self.effective_from)
        _date_value("effective_to", self.effective_to, allow_none=True)
        if self.dimension not in {"INDUSTRY", "SUB_INDUSTRY", "REGION"}:
            raise DomainValidationError(
                "Unsupported facility classification dimension."
            )
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise DomainValidationError("Classification effective interval is invalid.")
        if self.revision_number <= 0:
            raise DomainValidationError("revision_number must be positive.")
        if self.status not in {"ACTIVE", "RETRACTED"}:
            raise DomainValidationError("Unsupported classification revision status.")
        _positive_id("supersedes_revision_id", self.supersedes_revision_id)
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )


@dataclass(frozen=True, slots=True)
class CapacitySourcePolicy:
    code: str
    version: int
    baseline_source_id: int
    event_source_mode: CapacitySourceMode
    event_source_ids: tuple[int, ...]
    canonical_event_policy: str
    canonical_event_policy_version: int
    available_at: datetime
    status: str = "ACTIVE"
    id: int | None = None
    canonical_payload_text: str | None = None
    payload_sha256: str | None = None

    def __post_init__(self) -> None:
        _positive_id("baseline_source_id", self.baseline_source_id)
        if not self.code.strip() or self.version <= 0:
            raise DomainValidationError("Source policy code and version are required.")
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        if self.status not in {"ACTIVE", "INACTIVE"}:
            raise DomainValidationError("Unsupported source policy status.")
        if not isinstance(self.event_source_mode, CapacitySourceMode):
            raise DomainValidationError("event_source_mode is invalid.")
        if self.canonical_event_policy_version <= 0:
            raise DomainValidationError(
                "Canonical event policy version must be positive."
            )
        if any(type(value) is not int or value <= 0 for value in self.event_source_ids):
            raise DomainValidationError("Event source IDs must be positive integers.")
        if len(set(self.event_source_ids)) != len(self.event_source_ids):
            raise DomainValidationError("Event source IDs must be unique.")
        if (
            self.event_source_mode is CapacitySourceMode.SAME_AS_BASELINE
            and self.event_source_ids
        ):
            raise DomainValidationError(
                "SAME_AS_BASELINE cannot specify an event allowlist."
            )
        if (
            self.event_source_mode is CapacitySourceMode.EXPLICIT_ALLOWLIST
            and not self.event_source_ids
        ):
            raise DomainValidationError("EXPLICIT_ALLOWLIST requires event sources.")
        if self.canonical_event_policy not in {
            "HIGHEST_VISIBLE_REVISION",
            "SOURCE_PRIORITY_THEN_REVISION",
        }:
            raise DomainValidationError("Unsupported canonical event policy.")
        payload = {
            "baseline_source_id": str(self.baseline_source_id),
            "canonical_event_policy": self.canonical_event_policy,
            "canonical_event_policy_version": str(self.canonical_event_policy_version),
            "code": self.code,
            "event_source_ids": [str(value) for value in self.event_source_ids],
            "event_source_mode": self.event_source_mode.value,
            "version": str(self.version),
        }
        canonical_text, _, digest = canonical_json(payload)
        if (
            self.canonical_payload_text is not None
            and self.canonical_payload_text != canonical_text
        ):
            raise DomainValidationError(
                "Source policy canonical payload does not match its fields."
            )
        if self.payload_sha256 is not None and self.payload_sha256 != digest:
            raise DomainValidationError(
                "Source policy payload digest does not match its fields."
            )
        object.__setattr__(self, "canonical_payload_text", canonical_text)
        object.__setattr__(self, "payload_sha256", digest)


@dataclass(frozen=True, slots=True)
class CapacityBaseline:
    facility_id: int
    product_process_code: str
    metric: CapacityMetric
    unit_code: str
    currency_code: str | None
    value: Decimal
    effective_from: date
    source_id: int
    revision_number: int
    available_at: datetime
    collected_at: datetime
    id: int | None = None
    effective_to: date | None = None
    measurement_method: str = "SOURCE_REPORTED"
    evidence_reference: str | None = None
    currency_key: str = ""

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("source_id", self.source_id)
        _date_value("effective_from", self.effective_from)
        _date_value("effective_to", self.effective_to, allow_none=True)
        _capacity_decimal("baseline value", self.value)
        if not self.product_process_code.strip() or not self.unit_code.strip():
            raise DomainValidationError(
                "Capacity series product/process and unit are required."
            )
        if not isinstance(self.metric, CapacityMetric):
            raise DomainValidationError("Capacity metric is invalid.")
        _validate_capacity_unit(self.unit_code, self.currency_code)
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise DomainValidationError("Baseline effective interval is invalid.")
        if self.revision_number <= 0:
            raise DomainValidationError("revision_number must be positive.")
        expected_key = self.currency_code or ""
        if self.currency_key not in {"", expected_key}:
            raise DomainValidationError("currency_key must match currency_code.")
        object.__setattr__(self, "currency_key", expected_key)
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )


@dataclass(frozen=True, slots=True)
class CapacityEvent:
    facility_id: int
    canonical_event_id: str
    event_type: CapacityEventType
    status: CapacityEventStatus
    product_process_code: str
    metric: CapacityMetric
    unit_code: str
    currency_code: str | None
    direction: CapacityDirection | None
    capacity_delta: Decimal | None
    source_id: int
    external_event_id: str
    revision_number: int
    available_at: datetime
    collected_at: datetime
    id: int | None = None
    announced_at: datetime | None = None
    planned_effective_date: date | None = None
    actual_effective_date: date | None = None
    event_sequence: int | None = None
    reverses_event_id: int | None = None
    supersedes_event_revision_id: int | None = None
    measurement_method: str = "SOURCE_REPORTED"
    currency_key: str = ""

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("source_id", self.source_id)
        _positive_id("reverses_event_id", self.reverses_event_id)
        _positive_id("supersedes_event_revision_id", self.supersedes_event_revision_id)
        if not self.canonical_event_id.strip() or not self.external_event_id.strip():
            raise DomainValidationError("Capacity event identity is required.")
        if self.revision_number <= 0:
            raise DomainValidationError("revision_number must be positive.")
        _date_value(
            "actual_effective_date", self.actual_effective_date, allow_none=True
        )
        _date_value(
            "planned_effective_date", self.planned_effective_date, allow_none=True
        )
        if self.announced_at is not None and (
            self.announced_at.tzinfo is None or self.announced_at.utcoffset() is None
        ):
            raise DomainValidationError("announced_at must be timezone-aware.")
        if not isinstance(self.event_type, CapacityEventType) or not isinstance(
            self.status, CapacityEventStatus
        ):
            raise DomainValidationError("Capacity event type or status is invalid.")
        if not isinstance(self.metric, CapacityMetric):
            raise DomainValidationError("Capacity metric is invalid.")
        _validate_capacity_unit(self.unit_code, self.currency_code)
        if (
            self.status is CapacityEventStatus.COMPLETED
            and self.actual_effective_date is None
        ):
            raise DomainValidationError(
                "Completed events require actual_effective_date."
            )
        if self.event_type is CapacityEventType.CAPACITY_CORRECTION:
            if (
                self.supersedes_event_revision_id is None
                or self.capacity_delta is not None
                or self.direction is not None
            ):
                raise DomainValidationError(
                    "Corrections must supersede a revision and cannot carry a delta."
                )
        else:
            _capacity_decimal("capacity_delta", self.capacity_delta, allow_none=True)
            if self.capacity_delta is not None and self.capacity_delta <= 0:
                raise DomainValidationError(
                    "Known event capacity_delta must be positive."
                )
            expected_direction = (
                CapacityDirection.ADD
                if self.event_type
                in {
                    CapacityEventType.CAPACITY_ADDITION,
                    CapacityEventType.CAPACITY_EXPANSION,
                    CapacityEventType.CAPACITY_RESTART,
                }
                else CapacityDirection.REMOVE
            )
            if self.direction is not None and self.direction is not expected_direction:
                raise DomainValidationError(
                    "Event direction conflicts with event type."
                )
        if (
            self.event_type is CapacityEventType.CAPACITY_RESTART
            and self.reverses_event_id is None
        ):
            raise DomainValidationError(
                "A restart must reference its suspension event."
            )
        if self.event_type in {
            CapacityEventType.CAPACITY_SUSPENSION,
            CapacityEventType.CAPACITY_RESTART,
        }:
            if self.metric is CapacityMetric.NAMEPLATE_CAPACITY:
                raise DomainValidationError(
                    "Suspension/restart cannot affect nameplate capacity."
                )
        expected_key = self.currency_code or ""
        if self.currency_key not in {"", expected_key}:
            raise DomainValidationError("currency_key must match currency_code.")
        object.__setattr__(self, "currency_key", expected_key)
        object.__setattr__(
            self, "available_at", _utc("available_at", self.available_at)
        )
        object.__setattr__(
            self, "collected_at", _utc("collected_at", self.collected_at)
        )
        if self.announced_at is not None:
            object.__setattr__(
                self, "announced_at", _utc("announced_at", self.announced_at)
            )


@dataclass(frozen=True, slots=True)
class CapacityCalculationInput:
    kind: str
    record_id: int | None
    source_id: int | None
    revision_number: int | None
    included: bool
    reason: str | None = None
    running_active_capacity: Decimal | None = None
    running_suspended_capacity: Decimal | None = None


@dataclass(frozen=True, slots=True)
class FacilityCapacitySnapshot:
    facility_id: int
    product_process_code: str
    metric: CapacityMetric
    unit_code: str
    currency_code: str | None
    target_date: date
    as_of: datetime
    source_policy_id: int
    source_policy_hash: str
    calculation_version: int
    status: CapacityStatus
    value: Decimal | None
    inputs: tuple[CapacityCalculationInput, ...]
    id: int | None = None
    calculated_at: datetime | None = None
    unavailable_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        _positive_id("source_policy_id", self.source_policy_id)
        _date_value("target_date", self.target_date)
        if self.calculation_version <= 0:
            raise DomainValidationError("calculation_version must be positive.")
        object.__setattr__(self, "as_of", _utc("as_of", self.as_of))
        if self.calculated_at is not None:
            object.__setattr__(
                self, "calculated_at", _utc("calculated_at", self.calculated_at)
            )
        _capacity_decimal("snapshot value", self.value, allow_none=True)
        if (
            self.status
            in {CapacityStatus.UNAVAILABLE, CapacityStatus.INSUFFICIENT_DATA}
            and self.value is not None
        ):
            raise DomainValidationError(
                "Unavailable snapshots cannot contain a numeric value."
            )


@dataclass(frozen=True, slots=True)
class CapacityAggregateScope:
    scope_type: AggregateScopeType
    target_date: date
    as_of: datetime
    product_process_code: str
    metric: CapacityMetric
    unit_code: str
    currency_key: str
    source_policy_id: int
    source_policy_hash: str
    calculation_version: int
    requested_facility_ids: tuple[int, ...]
    id: int | None = None
    company_id: int | None = None
    industry_id: int | None = None
    sub_industry_id: int | None = None
    region_id: int | None = None
    attribution_policy: FacilityRelationshipRole | None = None
    membership_finalized: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "as_of", _utc("as_of", self.as_of))
        _date_value("target_date", self.target_date)
        _positive_id("source_policy_id", self.source_policy_id)
        if any(type(i) is not int or i <= 0 for i in self.requested_facility_ids):
            raise DomainValidationError(
                "Requested facility IDs must be positive exact integers."
            )
        if len(set(self.requested_facility_ids)) != len(self.requested_facility_ids):
            raise DomainValidationError(
                "Requested facility IDs must not contain duplicates."
            )
        if (
            self.scope_type is AggregateScopeType.COMPANY
            and self.attribution_policy is None
        ):
            raise DomainValidationError(
                "Company aggregation requires OPERATOR or OWNER attribution."
            )
        if (
            self.scope_type is not AggregateScopeType.COMPANY
            and self.attribution_policy is not None
        ):
            raise DomainValidationError(
                "Attribution policy applies only to company scope."
            )


@dataclass(frozen=True, slots=True)
class FacilityCapacityAggregate:
    scope_id: int
    status: CapacityStatus
    value: Decimal | None
    included_count: int
    reason: str | None
    requested_member_count: int
    requested_member_manifest: str
    requested_member_set_sha256: str
    members: tuple[CapacityAggregateMember, ...] = ()
    id: int | None = None

    def __post_init__(self) -> None:
        _positive_id("scope_id", self.scope_id)
        _capacity_decimal("aggregate value", self.value, allow_none=True)
        if self.included_count < 0 or self.requested_member_count < 0:
            raise DomainValidationError("Aggregate counts cannot be negative.")
        if self.status is CapacityStatus.UNAVAILABLE and self.value is not None:
            raise DomainValidationError("Unavailable aggregate value must be NULL.")


@dataclass(frozen=True, slots=True)
class CapacityAggregateMember:
    facility_id: int
    status: AggregateMembershipStatus
    reason_code: str | None
    snapshot_id: int | None
    contributed_value: Decimal | None
    classification_revision_ids: tuple[tuple[str, int], ...] = ()
    relationship_revision_id: int | None = None
    unit_code: str | None = None
    currency_key: str | None = None

    def __post_init__(self) -> None:
        _positive_id("facility_id", self.facility_id)
        if (
            self.status is AggregateMembershipStatus.INCLUDED
            and self.contributed_value is None
        ):
            raise DomainValidationError(
                "Included aggregate members require a contribution."
            )
        if self.status is AggregateMembershipStatus.EXCLUDED and not self.reason_code:
            raise DomainValidationError("Excluded aggregate members require a reason.")


def requested_member_manifest(
    facility_ids: tuple[int, ...] | list[int],
) -> tuple[str, str]:
    """Return canonical numeric-order manifest and literal SHA-256 digest."""
    ids = tuple(facility_ids)
    if any(type(value) is not int or value < 0 for value in ids):
        raise DomainValidationError("facility IDs must be non-negative exact integers.")
    if len(set(ids)) != len(ids):
        raise DomainValidationError("facility IDs must not contain duplicates.")
    text = "\n".join(str(value) for value in sorted(ids))
    return text, hashlib.sha256(text.encode("ascii")).hexdigest()


def canonical_json(value: Any) -> tuple[str, bytes, str]:
    """CycleScope-CJSON-1 canonical object serializer and digest."""
    if unicodedata.unidata_version != "15.0.0":
        raise DomainValidationError("CycleScope-CJSON-1 requires UCD 15.0.0.")

    def validate(item: Any) -> None:
        if item is None or type(item) is bool:
            return
        if isinstance(item, str):
            if unicodedata.normalize("NFC", item) != item:
                raise DomainValidationError(
                    "Canonical JSON strings must be NFC-normalized."
                )
            return
        if isinstance(item, list):
            for child in item:
                validate(child)
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise DomainValidationError(
                        "Canonical JSON object keys must be strings."
                    )
                validate(key)
                validate(child)
            return
        raise DomainValidationError(
            "Canonical JSON forbids numeric and unsupported values."
        )

    if not isinstance(value, dict):
        raise DomainValidationError("Canonical JSON payload must be an object.")
    validate(value)

    def quote(text_value: str) -> str:
        output = ['"']
        for character in text_value:
            codepoint = ord(character)
            if character == '"':
                output.append('\\"')
            elif character == "\\":
                output.append("\\\\")
            elif codepoint <= 0x1F:
                output.append(f"\\u{codepoint:04x}")
            else:
                output.append(character)
        output.append('"')
        return "".join(output)

    def serialize(item: Any) -> str:
        if item is None:
            return "null"
        if type(item) is bool:
            return "true" if item else "false"
        if isinstance(item, str):
            return quote(item)
        if isinstance(item, list):
            return "[" + ",".join(serialize(child) for child in item) + "]"
        if isinstance(item, dict):
            return (
                "{"
                + ",".join(
                    quote(key) + ":" + serialize(item[key]) for key in sorted(item)
                )
                + "}"
            )
        raise DomainValidationError(
            "Canonical JSON forbids numeric and unsupported values."
        )

    text = serialize(value)
    encoded = text.encode("utf-8", errors="strict")
    return text, encoded, hashlib.sha256(encoded).hexdigest()


def parse_canonical_json(text: str) -> dict[str, Any]:
    """Parse policy text while rejecting duplicate keys and numeric tokens."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise DomainValidationError(
                    "Canonical JSON contains duplicate object keys."
                )
            result[key] = value
        return result

    def reject_number(_: str) -> Any:
        raise DomainValidationError("Canonical JSON numeric tokens are forbidden.")

    try:
        result = json.loads(
            text,
            object_pairs_hook=pairs,
            parse_int=reject_number,
            parse_float=reject_number,
        )
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise DomainValidationError("Invalid canonical JSON text.") from exc
    if not isinstance(result, dict):
        raise DomainValidationError("Canonical JSON payload must be an object.")
    canonical_text, _, _ = canonical_json(result)
    if canonical_text != text:
        raise DomainValidationError("Stored policy text is not canonical.")
    return result
