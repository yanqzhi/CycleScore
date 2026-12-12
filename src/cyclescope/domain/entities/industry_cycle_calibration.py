"""Immutable threshold-sensitivity reports for descriptive industry cycles."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleDirection,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
)
from cyclescope.domain.exceptions import DomainValidationError


class CalibrationFoldStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"


@dataclass(frozen=True, slots=True)
class CalibrationCandidate:
    minimum_coverage: Decimal
    minimum_evidence_coverage: Decimal
    confirmation_periods: int

    def __post_init__(self) -> None:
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
            if int(value.as_tuple().exponent) < -12:
                raise DomainValidationError(f"{name} supports at most 12 decimals.")


@dataclass(frozen=True, slots=True)
class CalibrationFoldResult:
    candidate_index: int
    fold_index: int
    training_start: date
    training_end: date
    validation_start: date
    validation_end: date
    training_period_count: int
    validation_period_count: int
    status: CalibrationFoldStatus
    training_gate_pass_rate: Decimal | None
    validation_gate_pass_rate: Decimal | None
    validation_confirmed_share: Decimal | None
    validation_phase_counts: tuple[tuple[str, int], ...]
    validation_transition_counts: tuple[tuple[str, int], ...]

    def __post_init__(self) -> None:
        if self.candidate_index < 0 or self.fold_index < 0:
            raise DomainValidationError("Fold indexes cannot be negative.")
        if (
            self.training_start > self.training_end
            or self.validation_start > self.validation_end
        ):
            raise DomainValidationError("Fold date boundaries are invalid.")
        if self.training_end >= self.validation_start:
            raise DomainValidationError("Training must end before validation starts.")
        for value in (
            self.training_gate_pass_rate,
            self.validation_gate_pass_rate,
            self.validation_confirmed_share,
        ):
            if value is not None and (
                not value.is_finite() or not Decimal(0) <= value <= Decimal(1)
            ):
                raise DomainValidationError("Fold rates must be within [0, 1].")


@dataclass(frozen=True, slots=True)
class CalibrationInput:
    snapshot_id: int
    target_period_end: date
    as_of: datetime
    available_at: datetime
    cohort_signature: str
    source_id: int | None
    phase: IndustryCyclePhase
    direction: IndustryCycleDirection
    coverage: Decimal | None
    evidence_coverage: Decimal
    persistence_periods: int
    included: bool = True
    exclusion_reason: str | None = None

    def __post_init__(self) -> None:
        if self.snapshot_id < 1:
            raise DomainValidationError("Calibration input ID must be positive.")
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise DomainValidationError("Input as_of must be timezone-aware.")
        object.__setattr__(self, "as_of", self.as_of.astimezone(UTC))
        if self.available_at.tzinfo is None or self.available_at.utcoffset() is None:
            raise DomainValidationError("Input availability must be timezone-aware.")
        object.__setattr__(self, "available_at", self.available_at.astimezone(UTC))
        if not self.cohort_signature.strip():
            raise DomainValidationError("Input cohort signature is required.")
        if self.coverage is not None and (
            not self.coverage.is_finite()
            or not Decimal(0) <= self.coverage <= Decimal(1)
        ):
            raise DomainValidationError("Input coverage must be within [0, 1].")
        if not self.evidence_coverage.is_finite() or not (
            Decimal(0) <= self.evidence_coverage <= Decimal(1)
        ):
            raise DomainValidationError(
                "Input evidence coverage must be within [0, 1]."
            )
        if self.persistence_periods < 0:
            raise DomainValidationError("Input persistence periods cannot be negative.")
        if self.included == bool(self.exclusion_reason):
            raise DomainValidationError(
                "Input inclusion and exclusion reason disagree."
            )


@dataclass(frozen=True, slots=True)
class IndustryCycleCalibrationRequest:
    industry_id: int
    aggregate_region_code: str
    requested_scope: tuple[tuple[int, str], ...]
    target_period_end: date
    as_of: datetime
    candidates: tuple[CalibrationCandidate, ...]
    fold_count: int
    validation_periods: int
    minimum_training_periods: int
    minimum_validation_periods: int
    aggregate_region_id: int | None = None
    sub_industry_id: int | None = None
    source_id: int | None = None

    def __post_init__(self) -> None:
        if self.industry_id < 1 or not self.aggregate_region_code.strip():
            raise DomainValidationError("Calibration identity is invalid.")
        if any(
            identifier is not None and identifier < 1
            for identifier in (
                self.aggregate_region_id,
                self.sub_industry_id,
                self.source_id,
            )
        ):
            raise DomainValidationError("Optional calibration IDs must be positive.")
        if not isinstance(self.target_period_end, date) or isinstance(
            self.target_period_end, datetime
        ):
            raise DomainValidationError("target_period_end must be a calendar date.")
        if not self.candidates or len(self.candidates) > 200:
            raise DomainValidationError("Candidate grid must contain 1 to 200 rows.")
        keys = tuple(
            (c.minimum_coverage, c.minimum_evidence_coverage, c.confirmation_periods)
            for c in self.candidates
        )
        if keys != tuple(sorted(set(keys))):
            raise DomainValidationError(
                "Candidates must be unique and deterministically ordered."
            )
        if not self.requested_scope or self.requested_scope != tuple(
            sorted(set(self.requested_scope))
        ):
            raise DomainValidationError("Requested scope must be unique and ordered.")
        if any(
            region_id < 1 or not code.strip()
            for region_id, code in self.requested_scope
        ):
            raise DomainValidationError("Requested region identities must be valid.")
        if (
            min(
                self.fold_count,
                self.validation_periods,
                self.minimum_training_periods,
                self.minimum_validation_periods,
            )
            < 1
        ):
            raise DomainValidationError(
                "Fold and minimum sample counts must be positive."
            )
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise DomainValidationError("as_of must be timezone-aware.")
        object.__setattr__(self, "as_of", self.as_of.astimezone(UTC))
        if self.target_period_end > self.as_of.date():
            raise DomainValidationError("Target date cannot be after the PIT cutoff.")


@dataclass(frozen=True, slots=True)
class IndustryCycleCalibrationRun:
    request: IndustryCycleCalibrationRequest
    request_hash: str
    inputs: tuple[CalibrationInput, ...]
    folds: tuple[CalibrationFoldResult, ...]
    selected_candidate_index: int | None = None
    calculation_version: int = 1
    id: int | None = None

    def __post_init__(self) -> None:
        if len(self.request_hash) != 64:
            raise DomainValidationError("request_hash must be a SHA-256 hex digest.")
        try:
            int(self.request_hash, 16)
        except ValueError as exc:
            raise DomainValidationError("request_hash must be hexadecimal.") from exc
        if self.selected_candidate_index is not None:
            raise DomainValidationError("Sprint 21 never auto-selects a candidate.")
        if self.calculation_version != 1:
            raise DomainValidationError("Unsupported calibration calculation version.")
        if any(
            item.included
            and (
                item.as_of > self.request.as_of
                or item.available_at > self.request.as_of
                or item.target_period_end > self.request.target_period_end
            )
            for item in self.inputs
        ):
            raise DomainValidationError(
                "Included calibration input violates PIT boundaries."
            )
        keys = tuple((fold.candidate_index, fold.fold_index) for fold in self.folds)
        if len(keys) != len(set(keys)) or any(
            candidate_index >= len(self.request.candidates)
            or fold_index >= self.request.fold_count
            for candidate_index, fold_index in keys
        ):
            raise DomainValidationError("Calibration fold audit indexes are invalid.")


def review_candidate_gate(
    snapshot: IndustryCycleSnapshot, candidate: CalibrationCandidate
) -> bool:
    """Review gates on existing phase output; never recalculate phase rules."""
    return (
        snapshot.phase is not IndustryCyclePhase.UNKNOWN
        and snapshot.coverage is not None
        and snapshot.coverage >= candidate.minimum_coverage
        and snapshot.evidence_coverage >= candidate.minimum_evidence_coverage
        and snapshot.persistence_periods >= candidate.confirmation_periods
    )
