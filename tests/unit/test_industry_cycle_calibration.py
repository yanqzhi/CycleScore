"""Unit tests for Sprint 21 deterministic walk-forward gate review."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from cyclescope.application.dto.industry_cycle_calibration import (
    CalibrateIndustryCycleRequest,
)
from cyclescope.application.use_cases.industry_cycle_calibration import (
    CalibrateIndustryCycle,
)
from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleConfig,
    IndustryCycleConfirmation,
    IndustryCycleDirection,
    IndustryCycleInputReference,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
    IndustryCycleStatus,
    IndustryCycleTransition,
)
from cyclescope.domain.entities.industry_cycle_calibration import (
    CalibrationCandidate,
    CalibrationFoldStatus,
    IndustryCycleCalibrationRequest,
)
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandConfig,
    IndustrySupplyDemandInputReference,
    IndustrySupplyDemandPhase,
    IndustrySupplyDemandSnapshot,
    IndustrySupplyDemandStatus,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.services.industry_cycle_calibration import (
    calibrate_industry_cycle,
)

AS_OF = datetime(2026, 1, 1, tzinfo=UTC)


def _row(
    index: int,
    *,
    as_of: datetime = AS_OF,
    phase: IndustryCyclePhase = IndustryCyclePhase.EXPANSION,
    demand_snapshot_id: int | None = None,
) -> IndustryCycleSnapshot:
    if index == 7:
        period_end = date(2025, 12, 31)
    elif index >= 8:
        period_end = date(2026, 1, 1)
    else:
        period_end = date(2024, 1, 1) + timedelta(days=90 * index)
    return IndustryCycleSnapshot(
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        contributing_regions=((2, "JP"),),
        source_id=1,
        unit_code="TONNE",
        currency_code=None,
        target_period_end=period_end,
        period_start=period_end - timedelta(days=30),
        as_of=as_of,
        calculated_at=as_of,
        phase=phase,
        previous_phase=None,
        confirmation=IndustryCycleConfirmation.CONFIRMED,
        transition=IndustryCycleTransition.NONE,
        direction=IndustryCycleDirection.STABLE,
        persistence_periods=3,
        status=IndustryCycleStatus.PARTIAL,
        coverage=Decimal("0.9"),
        evidence_coverage=Decimal("0.8"),
        confidence=None,
        calculation_version=1,
        config=IndustryCycleConfig(1, 1, Decimal("0.5"), Decimal("0.5"), 2),
        components=(),
        input_references=(
            (
                IndustryCycleInputReference(
                    role="SUPPLY_DEMAND",
                    supply_demand_snapshot_id=demand_snapshot_id,
                    aggregate_id=None,
                    inventory_snapshot_id=None,
                    period_start=period_end - timedelta(days=30),
                    period_end=period_end,
                    source_id=1,
                    unit_code="TONNE",
                    currency_code=None,
                    available_at=as_of,
                    contributing_regions=((2, "JP"),),
                    coverage=Decimal("0.9"),
                ),
            )
            if demand_snapshot_id is not None
            else ()
        ),
        unavailable_reasons=(),
        id=index + 1,
    )


def _demand_snapshot(
    snapshot_id: int,
    period_end: date,
    *,
    source_id: int = 1,
    unit_code: str = "TONNE",
    currency_code: str | None = None,
    requested_scope: tuple[tuple[int, str], ...] = ((2, "JP"),),
    contributing_regions: tuple[tuple[int, str], ...] = ((2, "JP"),),
    config_version: int = 1,
    flow_gap_tolerance: Decimal = Decimal("0.1"),
    policy_code: str = "FLOW_SUM",
    policy_version: int = 1,
    calculation_version: int = 1,
    classification_references: tuple[tuple[int | None, int | None], ...] = ((1, 1),),
    demand_status: IndustrySupplyDemandStatus = (
        IndustrySupplyDemandStatus.INSUFFICIENT_DATA
    ),
    as_of: datetime = AS_OF,
) -> IndustrySupplyDemandSnapshot:
    return IndustrySupplyDemandSnapshot(
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=requested_scope,
        contributing_regions=contributing_regions,
        source_id=source_id,
        unit_code=unit_code,
        currency_code=currency_code,
        period_start=period_end - timedelta(days=30),
        period_end=period_end,
        observation_date=period_end,
        as_of=as_of,
        calculated_at=as_of,
        phase=IndustrySupplyDemandPhase.UNKNOWN,
        status=demand_status,
        production_value=None,
        shipments_value=None,
        flow_gap=None,
        flow_gap_ratio=None,
        shipment_growth_yoy=None,
        inventory_snapshot_id=None,
        inventory_classification=None,
        inventory_trend=None,
        inventory_yoy_growth=None,
        inventory_growth_acceleration=None,
        inventory_coverage=None,
        inventory_confidence=None,
        coverage=None,
        evidence_coverage=Decimal(0),
        confidence=None,
        config=IndustrySupplyDemandConfig(
            version=config_version,
            minimum_coverage=Decimal("0.8"),
            flow_gap_tolerance=flow_gap_tolerance,
            strong_demand_growth=Decimal("0.1"),
            negative_demand_growth=Decimal("-0.05"),
            inventory_accumulation_yoy=Decimal("0.1"),
            inventory_drawdown_yoy=Decimal("-0.1"),
            minimum_evidence_coverage=Decimal("0.5"),
        ),
        input_references=(
            IndustrySupplyDemandInputReference(
                role="CURRENT_PRODUCTION",
                aggregate_id=1000 + snapshot_id,
                inventory_snapshot_id=None,
                period_start=period_end - timedelta(days=30),
                period_end=period_end,
                source_id=source_id,
                unit_code=unit_code,
                currency_code=currency_code,
                available_at=as_of,
                contributing_regions=contributing_regions,
                coverage=Decimal("0.9"),
                policy_code=policy_code,
                policy_version=policy_version,
                calculation_version=calculation_version,
                classification_references=classification_references,
            ),
        ),
        unavailable_reasons=("Insufficient source data.",),
        id=snapshot_id,
    )


def _request(
    *,
    fold_count: int = 2,
    validation_periods: int = 2,
    minimum_training_periods: int = 2,
) -> IndustryCycleCalibrationRequest:
    candidates = tuple(
        sorted(
            (
                CalibrationCandidate(Decimal("0.8"), Decimal("0.7"), 2),
                CalibrationCandidate(Decimal("0.9"), Decimal("0.8"), 3),
            ),
            key=lambda item: (
                item.minimum_coverage,
                item.minimum_evidence_coverage,
                item.confirmation_periods,
            ),
        )
    )
    return IndustryCycleCalibrationRequest(
        industry_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        target_period_end=date(2025, 12, 31),
        as_of=AS_OF,
        candidates=candidates,
        fold_count=fold_count,
        validation_periods=validation_periods,
        minimum_training_periods=minimum_training_periods,
        minimum_validation_periods=2,
        aggregate_region_id=1,
    )


def test_walk_forward_folds_are_strictly_separated_and_deterministic() -> None:
    rows = tuple(_row(index) for index in range(8))
    request = _request()
    first = calibrate_industry_cycle(rows, request)
    second = calibrate_industry_cycle(rows, request)
    assert first.request_hash == second.request_hash
    assert len(first.folds) == 4
    assert all(fold.training_end < fold.validation_start for fold in first.folds)
    assert all(fold.status is CalibrationFoldStatus.AVAILABLE for fold in first.folds)
    assert first.selected_candidate_index is None


def test_future_snapshot_is_excluded_and_calculated_at_does_not_control_pit() -> None:
    future = _row(7, as_of=AS_OF + timedelta(seconds=1))
    visible = _row(7)
    future_period = _row(8)
    visible = replace(visible, calculated_at=AS_OF + timedelta(days=30))
    result = calibrate_industry_cycle(
        (visible, future, future_period),
        _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
    )
    assert [item.snapshot_id for item in result.inputs if item.included] == [visible.id]
    assert any(
        not item.included and "PIT" in (item.exclusion_reason or "")
        for item in result.inputs
    )
    assert any(
        not item.included and "after the target" in (item.exclusion_reason or "")
        for item in result.inputs
    )


def test_insufficient_walk_forward_samples_have_null_metrics() -> None:
    result = calibrate_industry_cycle((_row(6), _row(7)), _request())
    assert result.folds
    assert any(
        fold.status is CalibrationFoldStatus.INSUFFICIENT_SAMPLE
        for fold in result.folds
    )
    assert all(
        fold.validation_gate_pass_rate is None
        for fold in result.folds
        if fold.status is CalibrationFoldStatus.INSUFFICIENT_SAMPLE
    )


def test_ambiguous_source_cohort_is_rejected() -> None:
    rows = (_row(7),)
    other = _row(7)
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (rows[0], replace(other, id=999, source_id=2)),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
        )


@pytest.mark.parametrize(
    "changed_demand",
    [
        {"config_version": 2},
        {"flow_gap_tolerance": Decimal("0.2")},
        {"policy_code": "FLOW_AVERAGE"},
        {"policy_version": 2},
        {"classification_references": ((1, 2),)},
        {"calculation_version": 2},
        {"demand_status": IndustrySupplyDemandStatus.PARTIAL},
    ],
)
def test_target_period_rejects_ambiguous_demand_cohorts(
    changed_demand: dict[str, object],
) -> None:
    target = _row(7, demand_snapshot_id=107)
    conflicting_target = replace(
        target,
        id=999,
        input_references=(
            replace(target.input_references[0], supply_demand_snapshot_id=1999),
        ),
    )
    demand_rows = (
        _demand_snapshot(107, target.target_period_end),
        _demand_snapshot(1999, target.target_period_end, **changed_demand),
    )
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (target, conflicting_target),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
            demand_rows,
        )


@pytest.mark.parametrize(
    "changed_demand",
    [
        {"source_id": 2},
        {"unit_code": "KILOGRAM"},
        {"unit_code": "CURRENCY", "currency_code": "USD"},
        {
            "requested_scope": ((3, "US"),),
            "contributing_regions": ((3, "US"),),
        },
    ],
)
def test_incompatible_demand_dimensions_are_excluded_from_cohort(
    changed_demand: dict[str, object],
) -> None:
    target = _row(7, demand_snapshot_id=107)
    incompatible_target = replace(
        target,
        id=999,
        input_references=(
            replace(target.input_references[0], supply_demand_snapshot_id=1999),
        ),
    )
    result = calibrate_industry_cycle(
        (target, incompatible_target),
        _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
        (
            _demand_snapshot(107, target.target_period_end),
            _demand_snapshot(1999, target.target_period_end, **changed_demand),
        ),
    )
    excluded = next(item for item in result.inputs if item.snapshot_id == 999)
    assert not excluded.included
    assert "Demand-region provenance" in (excluded.exclusion_reason or "")


def test_historical_demand_cohort_mismatch_is_not_used_for_training() -> None:
    rows = (
        _row(5, demand_snapshot_id=105),
        _row(6, demand_snapshot_id=106),
        _row(7, demand_snapshot_id=107),
    )
    demand_rows = (
        _demand_snapshot(105, rows[0].target_period_end, policy_version=2),
        _demand_snapshot(106, rows[1].target_period_end),
        _demand_snapshot(107, rows[2].target_period_end),
    )
    result = calibrate_industry_cycle(
        rows,
        _request(
            fold_count=1,
            validation_periods=2,
            minimum_training_periods=1,
        ),
        demand_rows,
    )
    assert all(
        item.snapshot_id != rows[0].id or not item.included for item in result.inputs
    )
    assert any(
        not item.included and "Historical cohort" in (item.exclusion_reason or "")
        for item in result.inputs
    )
    assert result.folds[0].training_period_count == 0
    assert result.folds[0].status is CalibrationFoldStatus.INSUFFICIENT_SAMPLE


def test_matching_demand_cohort_signature_and_hash_are_order_independent() -> None:
    rows = (
        _row(5, demand_snapshot_id=105),
        _row(6, demand_snapshot_id=106),
        _row(7, demand_snapshot_id=107),
    )
    demands = tuple(
        _demand_snapshot(100 + index, row.target_period_end)
        for index, row in zip((5, 6, 7), rows, strict=True)
    )
    request = _request(
        fold_count=1,
        validation_periods=2,
        minimum_training_periods=1,
    )
    forward = calibrate_industry_cycle(rows, request, demands)
    reverse = calibrate_industry_cycle(rows, request, tuple(reversed(demands)))
    assert forward.request_hash == reverse.request_hash
    assert forward.inputs == reverse.inputs
    assert forward.folds == reverse.folds


def test_demand_snapshot_after_cycle_as_of_is_rejected_by_pit() -> None:
    target = _row(7, demand_snapshot_id=107)
    demand = _demand_snapshot(
        107, target.target_period_end, as_of=AS_OF + timedelta(seconds=1)
    )
    with pytest.raises(DomainValidationError, match="No persisted PIT-visible"):
        calibrate_industry_cycle((target,), _request(), (demand,))


def test_sprint20_insufficient_status_is_an_isolated_cohort() -> None:
    target = _row(7)
    insufficient = replace(
        target,
        id=999,
        status=IndustryCycleStatus.INSUFFICIENT_DATA,
        phase=IndustryCyclePhase.UNKNOWN,
        confirmation=IndustryCycleConfirmation.UNKNOWN,
    )
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (target, insufficient),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
        )


def test_sprint20_calculation_version_is_an_isolated_cohort() -> None:
    target = _row(7)
    other_version = replace(target, id=999, calculation_version=2)
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (target, other_version),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
        )


def test_missing_demand_lineage_is_not_mixed_with_referenced_rows() -> None:
    without_lineage = _row(7)
    with_lineage = replace(
        without_lineage,
        id=999,
        input_references=(
            IndustryCycleInputReference(
                role="SUPPLY_DEMAND",
                supply_demand_snapshot_id=107,
                aggregate_id=None,
                inventory_snapshot_id=None,
                period_start=without_lineage.period_start,
                period_end=without_lineage.target_period_end,
                source_id=1,
                unit_code="TONNE",
                currency_code=None,
                available_at=AS_OF,
                contributing_regions=((2, "JP"),),
                coverage=Decimal("0.9"),
            ),
        ),
    )
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (without_lineage, with_lineage),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
            (_demand_snapshot(107, without_lineage.target_period_end),),
        )


def test_conflicting_demand_rows_with_same_id_fail_closed_order_independently() -> None:
    target = _row(7, demand_snapshot_id=107)
    first = _demand_snapshot(107, target.target_period_end)
    conflicting = _demand_snapshot(
        107, target.target_period_end, classification_references=((1, 2),)
    )
    for demand_rows in ((first, conflicting), (conflicting, first)):
        with pytest.raises(DomainValidationError, match="No persisted PIT-visible"):
            calibrate_industry_cycle((target,), _request(), demand_rows)


def test_same_config_version_with_different_values_is_not_comparable() -> None:
    row = _row(7)
    changed_config = replace(
        row,
        id=999,
        config=IndustryCycleConfig(1, 1, Decimal("0.6"), Decimal("0.5"), 2),
    )
    with pytest.raises(DomainValidationError, match="cohorts"):
        calibrate_industry_cycle(
            (row, changed_config),
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1),
        )


def test_confirmed_share_uses_candidate_confirmation_periods() -> None:
    row = replace(_row(7), persistence_periods=2)
    result = calibrate_industry_cycle(
        (_row(5), _row(6), row),
        _request(fold_count=1, validation_periods=2, minimum_training_periods=1),
    )
    stricter_candidate = next(
        fold for fold in result.folds if fold.candidate_index == 1
    )
    assert stricter_candidate.validation_confirmed_share == Decimal("0.500000000000")


def test_candidate_values_are_validated_and_sorted() -> None:
    with pytest.raises(DomainValidationError, match="[0, 1]"):
        CalibrationCandidate(Decimal("1.1"), Decimal("0.5"), 2)
    with pytest.raises(DomainValidationError, match="ordered"):
        IndustryCycleCalibrationRequest(
            industry_id=1,
            aggregate_region_code="WORLD",
            requested_scope=((2, "JP"),),
            target_period_end=date(2025, 12, 31),
            as_of=AS_OF,
            candidates=(
                CalibrationCandidate(Decimal("0.9"), Decimal("0.8"), 3),
                CalibrationCandidate(Decimal("0.8"), Decimal("0.7"), 2),
            ),
            fold_count=1,
            validation_periods=1,
            minimum_training_periods=1,
            minimum_validation_periods=1,
        )


def test_application_use_case_persists_a_separate_calibration_report() -> None:
    history = (
        _row(6, demand_snapshot_id=106),
        _row(7, demand_snapshot_id=107),
        replace(
            _row(7, as_of=AS_OF + timedelta(seconds=1), demand_snapshot_id=999),
            id=999,
        ),
    )

    class SnapshotReader:
        def list_by_industry(self, industry_id: int, *, as_of: datetime | None = None):
            assert industry_id == 1
            assert as_of is None
            return list(history)

    class RunWriter:
        def create(self, run):
            return replace(run, id=77)

    class DemandReader:
        def list_by_industry(self, industry_id: int, *, as_of: datetime | None = None):
            assert industry_id == 1
            assert as_of is None
            return [
                _demand_snapshot(106, history[0].target_period_end),
                _demand_snapshot(107, history[1].target_period_end),
                _demand_snapshot(999, history[2].target_period_end),
            ]

    result = CalibrateIndustryCycle(
        SnapshotReader(), DemandReader(), RunWriter()
    ).execute(
        CalibrateIndustryCycleRequest(
            _request(fold_count=1, validation_periods=1, minimum_training_periods=1)
        )
    )
    assert result.run.id == 77
    assert result.run.selected_candidate_index is None
    assert any(
        not item.included and "PIT" in (item.exclusion_reason or "")
        for item in result.run.inputs
    )
