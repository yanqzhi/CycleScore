"""Domain tests for Sprint 20 period selection and transition safeguards."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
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
from cyclescope.domain.entities.industry_signal import (
    IndustrySignalTemporalKind,
    IndustrySignalType,
    IndustrySignalUnit,
)
from cyclescope.domain.entities.industry_signal_aggregate import (
    AggregateInputRole,
    AggregateScopeRole,
    AggregateStatus,
    AggregationOperation,
    AggregationPolicyCode,
    IndustrySignalAggregateContributor,
    IndustrySignalAggregateScope,
    IndustrySignalAggregateSnapshot,
)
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
    rows: tuple[IndustrySupplyDemandSnapshot, ...],
    *,
    source_id: int | None = None,
    capacities: tuple[IndustrySignalAggregateSnapshot, ...] = (),
    as_of: datetime = AS_OF,
):
    return calculate_industry_cycle(
        supply_demand_snapshots=rows,
        capacity_aggregates=capacities,
        industry_id=1,
        sub_industry_id=None,
        aggregate_region_id=1,
        aggregate_region_code="WORLD",
        requested_scope=rows[-1].requested_scope,
        target_period_end=rows[-1].period_end,  # type: ignore[arg-type]
        as_of=as_of,
        calculated_at=AS_OF,
        config=_config(),
        source_id=source_id,
    )


def _capacity(
    period_end: date,
    *,
    identity: int = 901,
    value: str = "100",
    source_id: int = 1,
    requested_scope: tuple[tuple[int, str], ...] = SCOPE,
    contributing_region: str = "JP",
    classification: tuple[int | None, int | None] = (1, 1),
    policy_version: int = 1,
    calculation_version: int = 1,
    policy_code: AggregationPolicyCode = (
        AggregationPolicyCode.CAPACITY_WEIGHTED_UTILIZATION
    ),
    operation: AggregationOperation = (AggregationOperation.CAPACITY_WEIGHTED_AVERAGE),
    as_of: datetime = AS_OF,
    available_at: datetime = AS_OF,
) -> IndustrySignalAggregateSnapshot:
    scopes = (
        IndustrySignalAggregateScope(1, "WORLD", AggregateScopeRole.AGGREGATE),
        *(
            IndustrySignalAggregateScope(
                region_id, code, AggregateScopeRole.CONSTITUENT
            )
            for region_id, code in requested_scope
        ),
    )
    contributor = IndustrySignalAggregateContributor(
        observation_id=identity,
        source_id=source_id,
        revision_number=1,
        region_code=contributing_region,
        observation_date=period_end,
        period_start=None,
        period_end=None,
        publication_date=period_end,
        publication_datetime=available_at,
        available_at=available_at,
        collected_at=available_at,
        source_reference=f"capacity-{identity}",
        role=AggregateInputRole.MEASURE,
        value=Decimal(value),
        unit_code=IndustrySignalUnit.PERCENTAGE,
        currency_code=None,
        classification_version_id=classification[0],
        classification_mapping_id=classification[1],
        included=True,
    )
    result = IndustrySignalAggregateSnapshot(
        industry_id=1,
        sub_industry_id=None,
        signal_type=IndustrySignalType.CAPACITY_UTILIZATION,
        temporal_kind=IndustrySignalTemporalKind.POINT,
        aggregate_region_code="WORLD",
        aggregate_region_id=1,
        requested_scopes=tuple(
            sorted(
                scopes,
                key=lambda scope: (
                    scope.role.value,
                    scope.region_code,
                    scope.region_id,
                ),
            )
        ),
        scope_complete=True,
        source_id=source_id,
        unit_code=IndustrySignalUnit.PERCENTAGE,
        currency_code=None,
        observation_date=period_end,
        period_start=None,
        period_end=None,
        as_of=as_of,
        calculated_at=as_of,
        policy_code=AggregationPolicyCode.CAPACITY_WEIGHTED_UTILIZATION,
        policy_version=policy_version,
        calculation_version=calculation_version,
        operation=AggregationOperation.CAPACITY_WEIGHTED_AVERAGE,
        minimum_coverage=Decimal("0.5"),
        value=Decimal(value),
        status=AggregateStatus.AVAILABLE,
        expected_contributor_count=1,
        actual_contributor_count=1,
        coverage_ratio=Decimal(1),
        confidence=None,
        missing_reasons=(),
        validation_warnings=(),
        contributors=(contributor,),
        id=identity,
    )
    # The aggregate entity rejects these mismatches by design. Mutate the
    # frozen value only in this fixture to exercise the cycle service's
    # defensive policy check on malformed legacy/persisted input.
    object.__setattr__(result, "policy_code", policy_code)
    object.__setattr__(result, "operation", operation)
    return result


def test_configuration_rejects_invalid_confirmation_and_coverage() -> None:
    with pytest.raises(DomainValidationError, match="at least 2"):
        _config(confirmation_periods=1)
    with pytest.raises(DomainValidationError, match=r"within \[0, 1\]"):
        _config(minimum_coverage=Decimal("1.1"))
    with pytest.raises(DomainValidationError, match="finite"):
        _config(minimum_evidence_coverage=Decimal("NaN"))


@pytest.mark.parametrize("invalid", [datetime(2025, 12, 31), "2025-12-31", None])
def test_cycle_request_rejects_non_calendar_date(invalid: object) -> None:
    with pytest.raises(DomainValidationError, match="calendar date"):
        calculate_industry_cycle(
            supply_demand_snapshots=(),
            capacity_aggregates=(),
            industry_id=1,
            sub_industry_id=None,
            aggregate_region_id=1,
            aggregate_region_code="WORLD",
            requested_scope=SCOPE,
            target_period_end=invalid,  # type: ignore[arg-type]
            as_of=AS_OF,
            calculated_at=AS_OF,
            config=_config(),
        )


def test_cycle_entity_rejects_datetime_target_and_future_calendar_date() -> None:
    snapshot = _analyze(
        (_snapshot(2, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"),)
    )
    with pytest.raises(DomainValidationError, match="calendar date"):
        replace(snapshot, target_period_end=datetime(2025, 3, 31))  # type: ignore[arg-type]
    with pytest.raises(DomainValidationError, match="calendar date"):
        replace(snapshot, target_period_end="2025-03-31")  # type: ignore[arg-type]
    with pytest.raises(DomainValidationError, match="must not exceed"):
        replace(snapshot, target_period_end=date(2026, 1, 2))


def test_service_rejects_target_date_after_as_of() -> None:
    with pytest.raises(DomainValidationError, match="must not exceed"):
        calculate_industry_cycle(
            supply_demand_snapshots=(),
            capacity_aggregates=(),
            industry_id=1,
            sub_industry_id=None,
            aggregate_region_id=1,
            aggregate_region_code="WORLD",
            requested_scope=SCOPE,
            target_period_end=date(2026, 1, 2),
            as_of=AS_OF,
            calculated_at=AS_OF,
            config=_config(),
        )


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


def test_valid_one_hundred_percent_capacity_is_audited_but_supplemental() -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    result = _analyze((row,), capacities=(_capacity(row.period_end),))  # type: ignore[arg-type]
    capacity_refs = [
        reference
        for reference in result.input_references
        if reference.role == "CURRENT_CAPACITY_UTILIZATION"
    ]
    assert result.phase is IndustryCyclePhase.UNKNOWN
    assert len(capacity_refs) == 1
    assert capacity_refs[0].included
    assert capacity_refs[0].aggregate_id == 901
    assert result.components[-1].categorical_value == "SATURATED"


def test_below_one_hundred_utilization_does_not_establish_peak() -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    result = _analyze((row,), capacities=(_capacity(row.period_end, value="99.9"),))  # type: ignore[arg-type]
    assert result.phase is IndustryCyclePhase.UNKNOWN
    assert result.components[-1].categorical_value == "BELOW_BOUNDARY"


@pytest.mark.parametrize(
    ("capacity_overrides", "reason"),
    [
        ({"source_id": 2}, "source differs"),
        (
            {"requested_scope": ((3, "US"),), "contributing_region": "US"},
            "requested scope differs",
        ),
        ({"contributing_region": "US"}, "actual contributor regions differ"),
        ({"classification": (2, 2)}, "classification cohort differs"),
        (
            {
                "as_of": AS_OF + timedelta(days=1),
                "available_at": AS_OF + timedelta(days=1),
            },
            "after the PIT cutoff",
        ),
        ({"available_at": AS_OF + timedelta(days=1)}, "violates the PIT/source policy"),
    ],
)
def test_incompatible_capacity_is_excluded_with_reason(
    capacity_overrides: dict[str, object], reason: str
) -> None:
    capacity_overrides = dict(capacity_overrides)
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    request_scope = SCOPE
    if (
        capacity_overrides.get("contributing_region") == "US"
        and "requested_scope" not in capacity_overrides
    ):
        request_scope = ((2, "JP"), (3, "US"))
        row = replace(row, requested_scope=request_scope)
        capacity_overrides["requested_scope"] = request_scope
    capacity = _capacity(row.period_end, **capacity_overrides)  # type: ignore[arg-type]
    result = _analyze((row,), capacities=(capacity,))
    excluded = [
        reference
        for reference in result.input_references
        if reference.aggregate_id == capacity.id and not reference.included
    ]
    assert len(excluded) == 1
    assert reason.lower() in (excluded[0].exclusion_reason or "").lower()


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        (
            {"policy_code": AggregationPolicyCode.CAPACITY_SUM},
            "CAPACITY_WEIGHTED_UTILIZATION policy",
        ),
        (
            {"operation": AggregationOperation.SUM},
            "CAPACITY_WEIGHTED_AVERAGE operation",
        ),
        (
            {"policy_version": 2},
            "Unsupported capacity utilization aggregation policy version",
        ),
        (
            {"calculation_version": 2},
            "Unsupported capacity utilization calculation version",
        ),
    ],
)
def test_unsupported_capacity_policy_is_excluded_with_reason(
    overrides: dict[str, object], reason: str
) -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    capacity = _capacity(row.period_end, **overrides)  # type: ignore[arg-type]
    result = _analyze((row,), capacities=(capacity,))
    excluded = [
        reference
        for reference in result.input_references
        if reference.aggregate_id == capacity.id and not reference.included
    ]
    assert len(excluded) == 1
    assert reason in (excluded[0].exclusion_reason or "")


def test_multiple_capacity_policy_cohorts_select_only_supported_policy() -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    supported = _capacity(row.period_end, identity=901)
    unsupported = _capacity(row.period_end, identity=902, policy_version=2)
    result = _analyze((row,), capacities=(unsupported, supported))
    references = {
        reference.aggregate_id: reference for reference in result.input_references
    }
    assert references[901].included
    assert references[902].included is False
    assert "Unsupported capacity utilization aggregation policy version" in (
        references[902].exclusion_reason or ""
    )


def test_capacity_is_matched_to_its_exact_historical_period() -> None:
    rows = (
        _snapshot(1, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"),
        _snapshot(2, IndustrySupplyDemandPhase.BALANCED, growth="0", production="5"),
    )
    earlier_capacity = _capacity(rows[0].period_end, identity=910)  # type: ignore[arg-type]
    result = _analyze(rows, capacities=(earlier_capacity,))
    history_refs = [
        reference
        for reference in result.input_references
        if reference.aggregate_id == 910
    ]
    assert len(history_refs) == 1
    assert history_refs[0].included
    assert history_refs[0].role.startswith("HISTORY_")


def test_missing_capacity_is_explicit_unavailable_component() -> None:
    row = _snapshot(
        2,
        IndustrySupplyDemandPhase.BALANCED,
        growth="0",
        production="5",
    )
    result = _analyze((row,))
    assert result.phase is IndustryCyclePhase.UNKNOWN
    assert result.components[-1].available is False
    assert "No compatible" in (result.components[-1].reason or "")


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


def test_utilization_only_supports_peak_with_prior_expansion_and_slowing_demand() -> (
    None
):
    rows = (
        _snapshot(
            0, IndustrySupplyDemandPhase.EXPANSION, growth="0.05", production="5"
        ),
        _snapshot(
            1, IndustrySupplyDemandPhase.EXPANSION, growth="0.06", production="6"
        ),
        _snapshot(
            2, IndustrySupplyDemandPhase.DEMAND_SLOWDOWN, growth="0.03", production="7"
        ),
    )
    target_capacity = _capacity(rows[-1].period_end)  # type: ignore[arg-type]
    with_capacity = _analyze(rows, capacities=(target_capacity,))
    without_capacity = _analyze(rows)
    assert with_capacity.phase is IndustryCyclePhase.PEAK
    assert without_capacity.phase is IndustryCyclePhase.UNKNOWN
