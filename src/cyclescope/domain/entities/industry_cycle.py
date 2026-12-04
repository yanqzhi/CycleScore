"""Immutable, point-in-time Industry Cycle Analysis domain values."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

from cyclescope.domain.exceptions import DomainValidationError


class IndustryCyclePhase(StrEnum):
    UNKNOWN = "UNKNOWN"
    CONTRACTION = "CONTRACTION"
    TROUGH = "TROUGH"
    EARLY_RECOVERY = "EARLY_RECOVERY"
    EXPANSION = "EXPANSION"
    PEAK = "PEAK"


class IndustryCycleStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class IndustryCycleConfirmation(StrEnum):
    CONFIRMED = "CONFIRMED"
    TENTATIVE = "TENTATIVE"
    UNKNOWN = "UNKNOWN"


class IndustryCycleTransition(StrEnum):
    NONE = "NONE"
    CONFIRMED = "CONFIRMED"
    TENTATIVE = "TENTATIVE"
    UNKNOWN = "UNKNOWN"


class IndustryCycleDirection(StrEnum):
    IMPROVING = "IMPROVING"
    DETERIORATING = "DETERIORATING"
    STABLE = "STABLE"
    UNKNOWN = "UNKNOWN"


class IndustryCycleComponentCode(StrEnum):
    DEMAND = "DEMAND"
    PRODUCTION = "PRODUCTION"
    INVENTORY = "INVENTORY"
    BALANCE = "BALANCE"
    CAPACITY_PRESSURE = "CAPACITY_PRESSURE"


@dataclass(frozen=True, slots=True)
class IndustryCycleConfig:
    """Explicit versioned coverage and phase-persistence policy."""

    version: int
    transition_policy_version: int
    minimum_coverage: Decimal
    minimum_evidence_coverage: Decimal
    confirmation_periods: int

    def __post_init__(self) -> None:
        if self.version < 1 or self.transition_policy_version < 1:
            raise DomainValidationError("Configuration versions must be positive.")
        if self.confirmation_periods < 2:
            raise DomainValidationError("confirmation_periods must be at least 2.")
        for name, value in (
            ("minimum_coverage", self.minimum_coverage),
            ("minimum_evidence_coverage", self.minimum_evidence_coverage),
        ):
            if not isinstance(value, Decimal) or not value.is_finite():
                raise DomainValidationError(f"{name} must be a finite Decimal.")
            if not Decimal(0) <= value <= Decimal(1):
                raise DomainValidationError(f"{name} must be within [0, 1].")


@dataclass(frozen=True, slots=True)
class IndustryCycleComponent:
    code: IndustryCycleComponentCode
    available: bool
    period_end: date | None
    numeric_value: Decimal | None = None
    categorical_value: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.numeric_value is not None and (
            not isinstance(self.numeric_value, Decimal)
            or not self.numeric_value.is_finite()
        ):
            raise DomainValidationError("Component numeric value must be finite.")
        if self.available:
            if self.numeric_value is None and not (
                self.categorical_value and self.categorical_value.strip()
            ):
                raise DomainValidationError(
                    "Available component requires a value or category."
                )
            if self.reason is not None:
                raise DomainValidationError(
                    "Available component cannot have an unavailable reason."
                )
        elif not (self.reason or "").strip():
            raise DomainValidationError("Unavailable component requires a reason.")


@dataclass(frozen=True, slots=True)
class IndustryCycleInputReference:
    role: str
    supply_demand_snapshot_id: int | None
    aggregate_id: int | None
    inventory_snapshot_id: int | None
    period_start: date | None
    period_end: date | None
    source_id: int | None
    unit_code: str | None
    currency_code: str | None
    available_at: datetime
    contributing_regions: tuple[tuple[int, str], ...]
    coverage: Decimal | None
    included: bool = True
    exclusion_reason: str | None = None

    def __post_init__(self) -> None:
        if not self.role.strip():
            raise DomainValidationError("Input role is required.")
        if (
            sum(
                value is not None
                for value in (
                    self.supply_demand_snapshot_id,
                    self.aggregate_id,
                    self.inventory_snapshot_id,
                )
            )
            != 1
        ):
            raise DomainValidationError(
                "Input reference must identify exactly one source snapshot."
            )
        if any(
            value is not None and value < 1
            for value in (
                self.supply_demand_snapshot_id,
                self.aggregate_id,
                self.inventory_snapshot_id,
                self.source_id,
            )
        ):
            raise DomainValidationError("Input identifiers must be positive.")
        if self.available_at.tzinfo is None or self.available_at.utcoffset() is None:
            raise DomainValidationError("Input availability must be timezone-aware.")
        object.__setattr__(self, "available_at", self.available_at.astimezone(UTC))
        if self.period_start is not None and self.period_end is not None:
            if self.period_start > self.period_end:
                raise DomainValidationError("Input period boundaries are invalid.")
        if self.contributing_regions != tuple(sorted(set(self.contributing_regions))):
            raise DomainValidationError(
                "Input contributor regions must be unique and ordered."
            )
        if self.coverage is not None and (
            not self.coverage.is_finite()
            or not Decimal(0) <= self.coverage <= Decimal(1)
        ):
            raise DomainValidationError("Input coverage must be within [0, 1].")
        if self.included and self.exclusion_reason is not None:
            raise DomainValidationError(
                "Included input cannot have an exclusion reason."
            )
        if not self.included and not (self.exclusion_reason or "").strip():
            raise DomainValidationError("Excluded input requires a reason.")


@dataclass(frozen=True, slots=True)
class IndustryCycleSnapshot:
    industry_id: int
    sub_industry_id: int | None
    aggregate_region_id: int | None
    aggregate_region_code: str
    requested_scope: tuple[tuple[int, str], ...]
    contributing_regions: tuple[tuple[int, str], ...]
    source_id: int | None
    unit_code: str | None
    currency_code: str | None
    target_period_end: date
    period_start: date | None
    as_of: datetime
    calculated_at: datetime
    phase: IndustryCyclePhase
    previous_phase: IndustryCyclePhase | None
    confirmation: IndustryCycleConfirmation
    transition: IndustryCycleTransition
    direction: IndustryCycleDirection
    persistence_periods: int
    status: IndustryCycleStatus
    coverage: Decimal | None
    evidence_coverage: Decimal
    confidence: Decimal | None
    calculation_version: int
    config: IndustryCycleConfig
    components: tuple[IndustryCycleComponent, ...]
    input_references: tuple[IndustryCycleInputReference, ...]
    unavailable_reasons: tuple[str, ...]
    validation_warnings: tuple[str, ...] = ()
    id: int | None = None

    def __post_init__(self) -> None:
        for name in ("as_of", "calculated_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise DomainValidationError(f"{name} must be timezone-aware.")
            object.__setattr__(self, name, value.astimezone(UTC))
        if self.industry_id < 1 or not self.aggregate_region_code.strip():
            raise DomainValidationError("Industry cycle identity is invalid.")
        if self.sub_industry_id is not None and self.sub_industry_id < 1:
            raise DomainValidationError("sub_industry_id must be positive.")
        if self.aggregate_region_id is not None and self.aggregate_region_id < 1:
            raise DomainValidationError("aggregate_region_id must be positive.")
        if not isinstance(self.target_period_end, date) or isinstance(
            self.target_period_end, datetime
        ):
            raise DomainValidationError("target_period_end must be a calendar date.")
        if self.target_period_end > self.as_of.date():
            raise DomainValidationError("Target period must not exceed as_of date.")
        if self.period_start is not None and self.period_start > self.target_period_end:
            raise DomainValidationError("Cycle period boundaries are invalid.")
        if not self.requested_scope or self.requested_scope != tuple(
            sorted(set(self.requested_scope))
        ):
            raise DomainValidationError(
                "Requested scope must be non-empty, unique, and ordered."
            )
        if self.contributing_regions != tuple(sorted(set(self.contributing_regions))):
            raise DomainValidationError(
                "Contributing regions must be unique and ordered."
            )
        if not set(self.contributing_regions).issubset(set(self.requested_scope)):
            raise DomainValidationError(
                "Contributors must belong to the requested region scope."
            )
        if self.source_id is not None and self.source_id < 1:
            raise DomainValidationError("source_id must be positive.")
        if self.coverage is not None and (
            not self.coverage.is_finite()
            or not Decimal(0) <= self.coverage <= Decimal(1)
        ):
            raise DomainValidationError("coverage must be within [0, 1].")
        if not self.evidence_coverage.is_finite() or not (
            Decimal(0) <= self.evidence_coverage <= Decimal(1)
        ):
            raise DomainValidationError("evidence_coverage must be within [0, 1].")
        if self.confidence is not None:
            raise DomainValidationError("Confidence is unknown in v1 and must be null.")
        if self.persistence_periods < 0:
            raise DomainValidationError("persistence_periods cannot be negative.")
        if self.calculation_version < 1:
            raise DomainValidationError("calculation_version must be positive.")
        if len({component.code for component in self.components}) != len(
            self.components
        ):
            raise DomainValidationError("Cycle components must be unique by code.")
        if self.status is IndustryCycleStatus.INSUFFICIENT_DATA and (
            self.phase is not IndustryCyclePhase.UNKNOWN
        ):
            raise DomainValidationError("Insufficient data must have UNKNOWN phase.")
        if self.phase is IndustryCyclePhase.UNKNOWN and (
            self.confirmation is not IndustryCycleConfirmation.UNKNOWN
        ):
            raise DomainValidationError("UNKNOWN phase must have UNKNOWN confirmation.")
        if self.phase is not IndustryCyclePhase.UNKNOWN and (
            self.confirmation is IndustryCycleConfirmation.UNKNOWN
        ):
            raise DomainValidationError(
                "Classified phase must be confirmed or tentative."
            )
        if self.status is IndustryCycleStatus.AVAILABLE and (
            self.phase is IndustryCyclePhase.UNKNOWN
            or self.confirmation is not IndustryCycleConfirmation.CONFIRMED
            or self.coverage != Decimal(1)
            or self.evidence_coverage != Decimal(1)
        ):
            raise DomainValidationError(
                "AVAILABLE requires a confirmed phase and full evidence/coverage."
            )
        if any(
            reference.included
            and (
                reference.available_at > self.as_of
                or (
                    reference.period_end is not None
                    and reference.period_end > self.target_period_end
                )
                or (
                    self.source_id is not None
                    and reference.source_id is not None
                    and reference.source_id != self.source_id
                )
            )
            for reference in self.input_references
        ):
            raise DomainValidationError(
                "Included cycle input violates PIT/source policy."
            )
