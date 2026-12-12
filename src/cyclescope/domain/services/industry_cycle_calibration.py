"""Deterministic walk-forward sensitivity review for Sprint 20 snapshots."""

import hashlib
import json
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleDirection,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
)
from cyclescope.domain.entities.industry_cycle_calibration import (
    CalibrationFoldResult,
    CalibrationFoldStatus,
    CalibrationInput,
    IndustryCycleCalibrationRequest,
    IndustryCycleCalibrationRun,
    review_candidate_gate,
)
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandSnapshot,
)
from cyclescope.domain.exceptions import DomainValidationError

_SUPERSEDED_REASON = "Superseded by a later PIT-visible snapshot for this period."


def _demand_signature(
    row: IndustryCycleSnapshot,
    snapshots_by_id: dict[int, IndustrySupplyDemandSnapshot],
    ambiguous_snapshot_ids: set[int],
) -> tuple[object, ...] | None:
    references = tuple(
        reference
        for reference in row.input_references
        if reference.included and reference.supply_demand_snapshot_id is not None
    )
    if not references:
        return ("NO_DEMAND_SNAPSHOT_REFERENCES",)

    signatures: set[tuple[object, ...]] = set()
    for reference in references:
        snapshot_id = reference.supply_demand_snapshot_id
        assert snapshot_id is not None
        if snapshot_id in ambiguous_snapshot_ids:
            return None
        demand = snapshots_by_id.get(snapshot_id)
        if demand is None or demand.id != snapshot_id:
            return None
        if (
            demand.industry_id != row.industry_id
            or demand.sub_industry_id != row.sub_industry_id
            or demand.aggregate_region_id != row.aggregate_region_id
            or demand.aggregate_region_code != row.aggregate_region_code
            or demand.requested_scope != row.requested_scope
            or demand.contributing_regions != row.contributing_regions
            or demand.contributing_regions != reference.contributing_regions
            or demand.source_id != reference.source_id
            or demand.source_id != row.source_id
            or demand.unit_code != reference.unit_code
            or demand.unit_code != row.unit_code
            or demand.currency_code != reference.currency_code
            or demand.currency_code != row.currency_code
            or demand.period_start != reference.period_start
            or demand.period_end != reference.period_end
            or demand.period_end is None
            or demand.period_end > row.target_period_end
            or demand.as_of > row.as_of
        ):
            return None
        config = demand.config
        lineage = tuple(
            sorted(
                {
                    (
                        item.role,
                        item.policy_code,
                        item.policy_version,
                        item.calculation_version,
                        item.classification_references,
                    )
                    for item in demand.input_references
                    if item.included
                },
                key=repr,
            )
        )
        signatures.add(
            (
                demand.industry_id,
                demand.sub_industry_id,
                demand.aggregate_region_id,
                demand.aggregate_region_code,
                demand.requested_scope,
                demand.contributing_regions,
                demand.source_id,
                demand.unit_code,
                demand.currency_code,
                demand.status.value,
                config.version,
                config.minimum_coverage,
                config.flow_gap_tolerance,
                config.strong_demand_growth,
                config.negative_demand_growth,
                config.inventory_accumulation_yoy,
                config.inventory_drawdown_yoy,
                config.minimum_evidence_coverage,
                lineage,
            )
        )
    if len(signatures) != 1:
        return None
    return next(iter(signatures))


def _signature(
    row: IndustryCycleSnapshot,
    demand_snapshots_by_id: dict[int, IndustrySupplyDemandSnapshot],
    ambiguous_demand_snapshot_ids: set[int],
) -> tuple[object, ...] | None:
    demand_signature = _demand_signature(
        row, demand_snapshots_by_id, ambiguous_demand_snapshot_ids
    )
    if demand_signature is None:
        return None
    return (
        row.industry_id,
        row.sub_industry_id,
        row.aggregate_region_id,
        row.aggregate_region_code,
        row.requested_scope,
        row.contributing_regions,
        row.source_id,
        row.unit_code,
        row.currency_code,
        row.status.value,
        row.calculation_version,
        row.config.version,
        row.config.transition_policy_version,
        row.config.minimum_coverage,
        row.config.minimum_evidence_coverage,
        row.config.confirmation_periods,
        demand_signature,
    )


def _input_audit(
    row: IndustryCycleSnapshot,
    demand_snapshots_by_id: dict[int, IndustrySupplyDemandSnapshot],
    ambiguous_demand_snapshot_ids: set[int],
    *,
    included: bool,
    reason: str | None = None,
) -> CalibrationInput:
    if row.id is None:
        raise DomainValidationError(
            "Calibration audit requires persisted snapshot IDs."
        )
    available_at = max(
        (item.available_at for item in row.input_references if item.included),
        default=row.as_of,
    )
    return CalibrationInput(
        snapshot_id=row.id,
        target_period_end=row.target_period_end,
        as_of=row.as_of,
        available_at=available_at,
        cohort_signature=json.dumps(
            _signature(row, demand_snapshots_by_id, ambiguous_demand_snapshot_ids),
            separators=(",", ":"),
            default=str,
        ),
        source_id=row.source_id,
        phase=row.phase,
        direction=row.direction,
        coverage=row.coverage,
        evidence_coverage=row.evidence_coverage,
        persistence_periods=row.persistence_periods,
        included=included,
        exclusion_reason=reason,
    )


def _request_payload(request: IndustryCycleCalibrationRequest) -> dict[str, object]:
    return {
        "industry_id": request.industry_id,
        "sub_industry_id": request.sub_industry_id,
        "aggregate_region_id": request.aggregate_region_id,
        "aggregate_region_code": request.aggregate_region_code,
        "requested_scope": request.requested_scope,
        "target_period_end": request.target_period_end.isoformat(),
        "as_of": request.as_of.isoformat(),
        "source_id": request.source_id,
        "fold_count": request.fold_count,
        "validation_periods": request.validation_periods,
        "minimum_training_periods": request.minimum_training_periods,
        "minimum_validation_periods": request.minimum_validation_periods,
        "candidates": [
            {
                "minimum_coverage": str(item.minimum_coverage),
                "minimum_evidence_coverage": str(item.minimum_evidence_coverage),
                "confirmation_periods": item.confirmation_periods,
            }
            for item in request.candidates
        ],
    }


def _metrics(
    rows: tuple[IndustryCycleSnapshot, ...],
    candidate_index: int,
    request: IndustryCycleCalibrationRequest,
    fold_index: int,
    training_rows: tuple[IndustryCycleSnapshot, ...],
    validation_rows: tuple[IndustryCycleSnapshot, ...],
) -> CalibrationFoldResult:
    candidate = request.candidates[candidate_index]
    adequate = (
        len(training_rows) >= request.minimum_training_periods
        and len(validation_rows) >= request.minimum_validation_periods
    )
    start_validation = validation_rows[0].target_period_end
    end_validation = validation_rows[-1].target_period_end
    end_train = (
        training_rows[-1].target_period_end
        if training_rows
        else start_validation.fromordinal(start_validation.toordinal() - 1)
    )
    start_train = training_rows[0].target_period_end if training_rows else end_train
    if not adequate:
        return CalibrationFoldResult(
            candidate_index,
            fold_index,
            start_train,
            end_train,
            start_validation,
            end_validation,
            len(training_rows),
            len(validation_rows),
            CalibrationFoldStatus.INSUFFICIENT_SAMPLE,
            None,
            None,
            None,
            (),
            (),
        )
    train_passes = [review_candidate_gate(row, candidate) for row in training_rows]
    validation_passes = [
        review_candidate_gate(row, candidate) for row in validation_rows
    ]
    # Report candidate-period confirmation independently of the stored S20
    # confirmation, which was calculated under the historical production config.
    validation_confirmed = [
        row.phase is not IndustryCyclePhase.UNKNOWN
        and row.persistence_periods >= candidate.confirmation_periods
        for row in validation_rows
    ]
    phases = Counter(
        row.phase.value if passed else IndustryCyclePhase.UNKNOWN.value
        for row, passed in zip(validation_rows, validation_passes, strict=True)
    )
    transitions = Counter(
        row.direction.value
        for row, passed in zip(validation_rows, validation_passes, strict=True)
        if passed and row.direction is not IndustryCycleDirection.UNKNOWN
    )
    return CalibrationFoldResult(
        candidate_index=candidate_index,
        fold_index=fold_index,
        training_start=start_train,
        training_end=end_train,
        validation_start=start_validation,
        validation_end=end_validation,
        training_period_count=len(training_rows),
        validation_period_count=len(validation_rows),
        status=CalibrationFoldStatus.AVAILABLE,
        training_gate_pass_rate=_ratio(sum(train_passes), len(train_passes)),
        validation_gate_pass_rate=_ratio(
            sum(validation_passes), len(validation_passes)
        ),
        validation_confirmed_share=_ratio(
            sum(validation_confirmed), len(validation_rows)
        ),
        validation_phase_counts=tuple(sorted(phases.items())),
        validation_transition_counts=tuple(sorted(transitions.items())),
    )


def _ratio(numerator: int, denominator: int) -> Decimal:
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.000000000001"), rounding=ROUND_HALF_EVEN
    )


def calibrate_industry_cycle(
    snapshots: tuple[IndustryCycleSnapshot, ...],
    request: IndustryCycleCalibrationRequest,
    demand_snapshots: tuple[IndustrySupplyDemandSnapshot, ...] = (),
) -> IndustryCycleCalibrationRun:
    """Evaluate fixed candidate gates on deterministic expanding walk-forward folds."""
    if request.target_period_end > request.as_of.date():
        raise DomainValidationError("Target period exceeds the UTC PIT cutoff.")
    relevant: list[IndustryCycleSnapshot] = []
    audit: list[CalibrationInput] = []
    demand_snapshots_by_id: dict[int, IndustrySupplyDemandSnapshot] = {}
    ambiguous_demand_snapshot_ids: set[int] = set()
    for item in demand_snapshots:
        if item.id is None:
            continue
        existing = demand_snapshots_by_id.get(item.id)
        if existing is not None and existing != item:
            ambiguous_demand_snapshot_ids.add(item.id)
        else:
            demand_snapshots_by_id[item.id] = item
    for row in snapshots:
        reason: str | None = None
        if row.id is None:
            reason = "Snapshot is not persisted."
        elif (
            row.industry_id != request.industry_id
            or row.sub_industry_id != request.sub_industry_id
        ):
            reason = "Industry or sub-industry differs from request."
        elif row.aggregate_region_code != request.aggregate_region_code or (
            request.aggregate_region_id is not None
            and row.aggregate_region_id != request.aggregate_region_id
        ):
            reason = "Aggregate region differs from request."
        elif row.requested_scope != request.requested_scope:
            reason = "Requested scope differs from request."
        elif (
            row.target_period_end > request.target_period_end
            or row.target_period_end > request.as_of.date()
        ):
            reason = "Snapshot period is after the target or PIT date."
        elif row.as_of > request.as_of:
            reason = "Snapshot was calculated after the PIT cutoff."
        elif any(
            reference.included and reference.available_at > request.as_of
            for reference in row.input_references
        ):
            reason = "Included Sprint 20 inputs violate the PIT availability cutoff."
        elif request.source_id is not None and row.source_id != request.source_id:
            reason = "Source differs from explicit selection."
        elif (
            _signature(row, demand_snapshots_by_id, ambiguous_demand_snapshot_ids)
            is None
        ):
            reason = "Demand-region provenance is missing or incompatible."
        if reason is not None:
            if row.id is not None:
                audit.append(
                    _input_audit(
                        row,
                        demand_snapshots_by_id,
                        ambiguous_demand_snapshot_ids,
                        included=False,
                        reason=reason,
                    )
                )
            continue
        relevant.append(row)
    if not relevant:
        raise DomainValidationError(
            "No persisted PIT-visible Sprint 20 snapshots match the request."
        )
    exact_target = [
        row for row in relevant if row.target_period_end == request.target_period_end
    ]
    if not exact_target:
        raise DomainValidationError(
            "No Sprint 20 snapshot exists for the exact target period."
        )
    signatures = {
        _signature(row, demand_snapshots_by_id, ambiguous_demand_snapshot_ids)
        for row in exact_target
    }
    if len(signatures) != 1:
        raise DomainValidationError(
            "Target period has ambiguous source or analytical cohorts."
        )
    signature = next(iter(signatures))
    selected: dict[date, IndustryCycleSnapshot] = {}
    for row in relevant:
        reason = None
        if (
            _signature(row, demand_snapshots_by_id, ambiguous_demand_snapshot_ids)
            != signature
        ):
            reason = (
                "Historical cohort differs in region composition, source, units, "
                "or policy versions."
            )
        elif row.id is None:
            reason = "Snapshot is not persisted."
        if reason:
            if row.id is not None:
                audit.append(
                    _input_audit(
                        row,
                        demand_snapshots_by_id,
                        ambiguous_demand_snapshot_ids,
                        included=False,
                        reason=reason,
                    )
                )
            continue
        prior = selected.get(row.target_period_end)
        if prior is None or (row.as_of, row.id or 0) > (prior.as_of, prior.id or 0):
            if prior is not None and prior.id is not None:
                audit.append(
                    _input_audit(
                        prior,
                        demand_snapshots_by_id,
                        ambiguous_demand_snapshot_ids,
                        included=False,
                        reason=_SUPERSEDED_REASON,
                    )
                )
            selected[row.target_period_end] = row
        elif row.id is not None:
            audit.append(
                _input_audit(
                    row,
                    demand_snapshots_by_id,
                    ambiguous_demand_snapshot_ids,
                    included=False,
                    reason=_SUPERSEDED_REASON,
                )
            )
    history = tuple(selected[key] for key in sorted(selected))
    for row in history:
        audit.append(
            _input_audit(
                row,
                demand_snapshots_by_id,
                ambiguous_demand_snapshot_ids,
                included=True,
            )
        )
    folds: list[CalibrationFoldResult] = []
    window_count = min(
        request.fold_count,
        max(1, len(history) // request.validation_periods),
    )
    first_validation_index = max(
        0, len(history) - window_count * request.validation_periods
    )
    for fold_index in range(window_count):
        start = first_validation_index + fold_index * request.validation_periods
        validation = history[start : start + request.validation_periods]
        training = history[:start]
        for candidate_index in range(len(request.candidates)):
            folds.append(
                _metrics(
                    history,
                    candidate_index,
                    request,
                    fold_index,
                    training,
                    validation,
                )
            )
    audit.sort(
        key=lambda item: (
            item.target_period_end,
            item.as_of,
            item.snapshot_id,
            item.included,
        )
    )
    canonical = json.dumps(
        {
            "request": _request_payload(request),
            "inputs": [
                (
                    row.id,
                    row.target_period_end.isoformat(),
                    row.as_of.isoformat(),
                    row.config.version,
                    row.calculation_version,
                )
                for row in history
            ],
            "audit": [
                (
                    item.snapshot_id,
                    item.target_period_end.isoformat(),
                    item.as_of.isoformat(),
                    item.available_at.isoformat(),
                    item.cohort_signature,
                    item.included,
                    item.exclusion_reason,
                )
                for item in audit
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return IndustryCycleCalibrationRun(request, digest, tuple(audit), tuple(folds))
