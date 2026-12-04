"""Domain tests for Sprint 20 period selection and transition safeguards."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleConfig,
    IndustryCycleConfirmation,
    IndustryCycleDirection,
    IndustryCyclePhase,
    IndustryCycleTransition,
)
from cyclescope.domain.entities.industry_inventory import (
    IndustryInventoryClassification,
    IndustryInventoryTrend,
)
from cyclescope.domain.entities.industry_signal import IndustrySignalUnit
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandConfig,
    IndustrySupplyDemandInputReference,
    IndustrySupplyDemandPhase,
    IndustrySupplyDemandSnapshot,
    IndustrySupplyDemandStatus,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.services.industry_cycle import (
    _transition,
    calculate_industry_cycle,
)

AS_OF = datetime(2026, 1, 1, tzinfo=UTC)
SCOPE = ((2, "JP"),)


def _config(**values: object) -> IndustryCycleConfig:
    settings: dict[str, object] = {
        "version": 1,
        "transition_policy_version": 1,
        "minimum_coverage": Decimal("0.8"),
        "minimum_evidence_coverage": Decimal("0.5"),
        "confirmation_periods": 2,
    }
    settings.update(values)
    return IndustryCycleConfig(**settings)  # type: ignore[arg-type]


def _snapshot(
    period: int,
    phase: IndustrySupplyDemandPhase,
    *,
    growth: str,
    production: str,
    inventory: IndustryInventoryClassification = (
        IndustryInventoryClassification.DRAWDOWN
    ),
    source_id: int = 1,
    as_of: datetime = AS_OF,
) -> IndustrySupplyDemandSnapshot:
    starts = (date(2025, 1, 1), date(2025, 1, 31), date(2025, 3, 2))
    start = starts[period]
    end = (
        start.replace(day=30)
        if period == 0
        else date(2025, 3, 1)
        if period == 1
        else date(2025, 3, 31)
    )
    # These intervals are exactly adjacent and each has 29 elapsed days.
    if period == 1:
        end = date(2025, 3, 1)
    references = [
        IndustrySupplyDemandInputReference(
            role=role,
            aggregate_id=100 + period * 2 + offset,
            inventory_snapshot_id=None,
            period_start=start,
            period_end=end,
            source_id=source_id,
            unit_code=IndustrySignalUnit.TONNE.value,
            currency_code=None,
            available_at=as_of,
            contributing_regions=SCOPE,
            coverage=Decimal(1),
            policy_code="FLOW_SUM",
            policy_version=1,
            calculation_version=1,
            classification_references=((1, 1),),
            contributor_revisions=((1000 + period * 2 + offset, source_id, 1),),
        )
        for offset, role in enumerate(("CURRENT_PRODUCTION", "CURRENT_SHIPMENTS"))
    ]
    references.append(
        IndustrySupplyDemandInputReference(
            role="INVENTORY_CONTEXT",
            aggregate_id=None,
            inventory_snapshot_id=500 + period,
            period_start=None,
            period_end=end,
            source_id=source_id,
            unit_code=IndustrySignalUnit.TONNE.value,
            currency_code=None,
            available_at=as_of,
            contributing_regions=SCOPE,
            coverage=Decimal(1),
        )
    )
    return IndustrySupplyDemandSnapshot(
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=SCOPE,
        contributing_regions=SCOPE,
        source_id=source_id,
        unit_code=IndustrySignalUnit.TONNE.value,
        currency_code=None,
        period_start=start,
        period_end=end,
        observation_date=end,
        as_of=as_of,
        calculated_at=as_of,
        phase=phase,
        status=IndustrySupplyDemandStatus.AVAILABLE,
        production_value=Decimal(production),
        shipments_value=Decimal(100),
        flow_gap=Decimal(1),
        flow_gap_ratio=Decimal("0.01"),
        shipment_growth_yoy=Decimal(growth),
        inventory_snapshot_id=500 + period,
        inventory_classification=inventory,
        inventory_trend=IndustryInventoryTrend.DECREASING,
        inventory_yoy_growth=Decimal("-0.1"),
        inventory_growth_acceleration=None,
        inventory_coverage=Decimal(1),
        inventory_confidence=None,
        coverage=Decimal(1),
        evidence_coverage=Decimal(1),
        confidence=None,
        config=IndustrySupplyDemandConfig(
            version=1,
            minimum_coverage=Decimal("0.8"),
            flow_gap_tolerance=Decimal("0.1"),
            strong_demand_growth=Decimal("0.1"),
            negative_demand_growth=Decimal("-0.05"),
            inventory_accumulation_yoy=Decimal("0.1"),
            inventory_drawdown_yoy=Decimal("-0.1"),
            minimum_evidence_coverage=Decimal("0.5"),
        ),
        input_references=tuple(references),
        unavailable_reasons=(),
        id=period + 1,
    )


def _analyze(
    rows: tuple[IndustrySupplyDemandSnapshot, ...], *, source_id: int | None = None
):
    return calculate_industry_cycle(
        supply_demand_snapshots=rows,
        capacity_aggregates=(),
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=SCOPE,
        target_period_end=rows[-1].period_end,  # type: ignore[arg-type]
        as_of=AS_OF,
        calculated_at=AS_OF,
        config=_config(),
        source_id=source_id,
    )


def test_configuration_rejects_invalid_confirmation_and_coverage() -> None:
    with pytest.raises(DomainValidationError, match="at least 2"):
        _config(confirmation_periods=1)
    with pytest.raises(DomainValidationError, match=r"within \[0, 1\]"):
        _config(minimum_coverage=Decimal("1.1"))
    with pytest.raises(DomainValidationError, match="finite"):
        _config(minimum_evidence_coverage=Decimal("NaN"))


def test_missing_exact_target_does_not_fall_back_to_latest_period() -> None:
    result = calculate_industry_cycle(
        supply_demand_snapshots=(),
        capacity_aggregates=(),
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=((2, "JP"),),
        target_period_end=date(2025, 12, 31),
        as_of=AS_OF,
        calculated_at=AS_OF,
        config=_config(),
    )
    assert result.phase is IndustryCyclePhase.UNKNOWN
    assert result.status.value == "INSUFFICIENT_DATA"
    assert any("No compatible" in reason for reason in result.unavailable_reasons)


def test_unknown_transition_policy_version_is_rejected() -> None:
    with pytest.raises(DomainValidationError, match="Unsupported.*policy version"):
        calculate_industry_cycle(
            supply_demand_snapshots=(),
            capacity_aggregates=(),
            industry_id=1,
            sub_industry_id=None,
            aggregate_region_id=1,
            aggregate_region_code="WORLD",
            requested_scope=SCOPE,
            target_period_end=date(2025, 12, 31),
            as_of=AS_OF,
            calculated_at=AS_OF,
            config=_config(transition_policy_version=2),
        )


def test_explicit_source_mismatch_is_excluded_with_reason() -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
        source_id=2,
    )
    result = _analyze((row,), source_id=1)
    assert result.status.value == "INSUFFICIENT_DATA"
    excluded = [item for item in result.input_references if not item.included]
    assert len(excluded) == 1
    assert "explicit selection" in (excluded[0].exclusion_reason or "")


def test_snapshot_after_as_of_is_never_selected() -> None:
    future_as_of = replace(
        _snapshot(
            2,
            IndustrySupplyDemandPhase.BALANCED,
            growth="0",
            production="5",
        ),
        as_of=datetime(2026, 1, 2, tzinfo=UTC),
        calculated_at=datetime(2026, 1, 2, tzinfo=UTC),
        input_references=tuple(
            replace(reference, available_at=datetime(2026, 1, 2, tzinfo=UTC))
            for reference in _snapshot(
                2,
                IndustrySupplyDemandPhase.BALANCED,
                growth="0",
                production="5",
            ).input_references
        ),
    )
    result = _analyze((future_as_of,))
    assert result.status.value == "INSUFFICIENT_DATA"
    assert result.phase is IndustryCyclePhase.UNKNOWN


def test_transition_requires_policy_order_and_confirmation() -> None:
    transition, direction = _transition(
        IndustryCyclePhase.CONTRACTION,
        IndustryCyclePhase.TROUGH,
        IndustryCycleConfirmation.CONFIRMED,
    )
    assert transition is IndustryCycleTransition.CONFIRMED
    assert direction is IndustryCycleDirection.IMPROVING
    skipped, skipped_direction = _transition(
        IndustryCyclePhase.CONTRACTION,
        IndustryCyclePhase.EXPANSION,
        IndustryCycleConfirmation.CONFIRMED,
    )
    assert skipped is IndustryCycleTransition.TENTATIVE
    assert skipped_direction is IndustryCycleDirection.UNKNOWN


def test_transition_without_confirmation_is_tentative() -> None:
    transition, direction = _transition(
        IndustryCyclePhase.EXPANSION,
        IndustryCyclePhase.PEAK,
        IndustryCycleConfirmation.TENTATIVE,
    )
    assert transition is IndustryCycleTransition.TENTATIVE
    assert direction is IndustryCycleDirection.DETERIORATING


def test_contraction_requires_weak_balance_and_supply_or_inventory_pressure() -> None:
    result = _analyze(
        (
            _snapshot(
                0, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"
            ),
            _snapshot(
                1,
                IndustrySupplyDemandPhase.DEMAND_SLOWDOWN,
                growth="-0.1",
                production="4",
            ),
        )
    )
    assert result.phase is IndustryCyclePhase.CONTRACTION
    assert result.confirmation is IndustryCycleConfirmation.TENTATIVE


def test_trough_requires_a_recent_contraction_and_stabilizing_evidence() -> None:
    result = _analyze(
        (
            _snapshot(
                0, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"
            ),
            _snapshot(
                1,
                IndustrySupplyDemandPhase.DEMAND_SLOWDOWN,
                growth="-0.1",
                production="4",
            ),
            _snapshot(
                2, IndustrySupplyDemandPhase.BALANCED, growth="0", production="4"
            ),
        )
    )
    assert result.phase is IndustryCyclePhase.TROUGH
    assert result.previous_phase is IndustryCyclePhase.CONTRACTION


def test_early_recovery_requires_improving_demand_and_other_dimensions() -> None:
    result = _analyze(
        (
            _snapshot(
                0, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"
            ),
            _snapshot(
                1, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"
            ),
            _snapshot(
                2,
                IndustrySupplyDemandPhase.DEMAND_RECOVERY,
                growth="0.1",
                production="6",
            ),
        )
    )
    assert result.phase is IndustryCyclePhase.EARLY_RECOVERY


def test_expansion_is_confirmed_only_after_consecutive_supporting_periods() -> None:
    result = _analyze(
        (
            _snapshot(
                0, IndustrySupplyDemandPhase.EXPANSION, growth="0.05", production="5"
            ),
            _snapshot(
                1, IndustrySupplyDemandPhase.EXPANSION, growth="0.06", production="6"
            ),
            _snapshot(
                2, IndustrySupplyDemandPhase.EXPANSION, growth="0.07", production="7"
            ),
        )
    )
    assert result.phase is IndustryCyclePhase.EXPANSION
    assert result.confirmation is IndustryCycleConfirmation.CONFIRMED
    assert result.status.value == "AVAILABLE"


def test_peak_requires_deteriorating_demand_and_inventory_pressure() -> None:
    result = _analyze(
        (
            _snapshot(
                0, IndustrySupplyDemandPhase.EXPANSION, growth="0.05", production="5"
            ),
            _snapshot(
                1, IndustrySupplyDemandPhase.EXPANSION, growth="0.06", production="6"
            ),
            _snapshot(
                2,
                IndustrySupplyDemandPhase.DEMAND_SLOWDOWN,
                growth="0.03",
                production="7",
                inventory=IndustryInventoryClassification.ACCUMULATION,
            ),
        )
    )
    assert result.phase is IndustryCyclePhase.PEAK
    assert result.previous_phase is IndustryCyclePhase.EXPANSION
