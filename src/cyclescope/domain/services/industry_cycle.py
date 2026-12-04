"""Pure PIT selection and conservative industry-cycle phase rules."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException, localcontext

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleComponent,
    IndustryCycleComponentCode,
    IndustryCycleConfig,
    IndustryCycleConfirmation,
    IndustryCycleDirection,
    IndustryCycleInputReference,
    IndustryCyclePhase,
    IndustryCycleSnapshot,
    IndustryCycleStatus,
    IndustryCycleTransition,
)
from cyclescope.domain.entities.industry_inventory import (
    IndustryInventoryClassification,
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
    IndustrySignalAggregateSnapshot,
)
from cyclescope.domain.entities.industry_supply_demand import (
    IndustrySupplyDemandInputReference,
    IndustrySupplyDemandPhase,
    IndustrySupplyDemandSnapshot,
    IndustrySupplyDemandStatus,
)
from cyclescope.domain.exceptions import DomainValidationError

_ZERO = Decimal(0)
_ONE = Decimal(1)
_TRANSITION_POLICY_VERSION = 1


@dataclass(frozen=True, slots=True)
class _Point:
    snapshot: IndustrySupplyDemandSnapshot
    signature: tuple[object, ...]
    flow_refs: tuple[
        IndustrySupplyDemandInputReference, IndustrySupplyDemandInputReference
    ]
    capacity: IndustrySignalAggregateSnapshot | None = None


def _requested_scope(
    row: IndustrySignalAggregateSnapshot,
) -> tuple[tuple[int, str], ...]:
    return tuple(
        sorted(
            (scope.region_id, scope.region_code)
            for scope in row.requested_scopes
            if scope.role is AggregateScopeRole.CONSTITUENT
        )
    )


def _actual_regions(
    row: IndustrySignalAggregateSnapshot,
) -> tuple[tuple[int, str], ...]:
    ids_by_code = {
        item.region_code: item.region_id
        for item in row.requested_scopes
        if item.role is AggregateScopeRole.CONSTITUENT
    }
    codes = {
        item.region_code
        for item in row.contributors
        if item.included and item.role is AggregateInputRole.MEASURE
    }
    if not codes.issubset(ids_by_code):
        raise DomainValidationError(
            "Included aggregate contributor is outside the requested scope."
        )
    return tuple(sorted((ids_by_code[code], code) for code in codes))


def _current_flow_refs(
    row: IndustrySupplyDemandSnapshot,
) -> (
    tuple[IndustrySupplyDemandInputReference, IndustrySupplyDemandInputReference] | None
):
    production = [
        ref
        for ref in row.input_references
        if ref.included and ref.role == "CURRENT_PRODUCTION"
    ]
    shipments = [
        ref
        for ref in row.input_references
        if ref.included and ref.role == "CURRENT_SHIPMENTS"
    ]
    if len(production) != 1 or len(shipments) != 1:
        return None
    return production[0], shipments[0]


def _flow_signature(row: IndustrySupplyDemandSnapshot) -> tuple[object, ...] | None:
    refs = _current_flow_refs(row)
    if refs is None:
        return None
    production, shipments = refs
    common_attributes = (
        "source_id",
        "unit_code",
        "currency_code",
        "contributing_regions",
        "coverage",
        "policy_code",
        "policy_version",
        "calculation_version",
        "classification_references",
    )
    if any(
        getattr(production, name) != getattr(shipments, name)
        for name in common_attributes
    ):
        return None
    if (
        production.period_start != row.period_start
        or shipments.period_start != row.period_start
        or production.period_end != row.period_end
        or shipments.period_end != row.period_end
        or production.source_id != row.source_id
        or production.unit_code != row.unit_code
        or production.currency_code != row.currency_code
        or production.contributing_regions != row.contributing_regions
        or production.coverage != row.coverage
    ):
        return None
    return tuple(getattr(production, name) for name in common_attributes)


def _cohort_signature(row: IndustrySupplyDemandSnapshot) -> tuple[object, ...] | None:
    flow_signature = _flow_signature(row)
    if flow_signature is None:
        return None
    config = row.config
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
        row.coverage,
        config.version,
        tuple(
            (name, getattr(config, name))
            for name in (
                "flow_gap_tolerance",
                "strong_demand_growth",
                "negative_demand_growth",
                "inventory_accumulation_yoy",
                "inventory_drawdown_yoy",
                "minimum_coverage",
                "minimum_evidence_coverage",
            )
        ),
        flow_signature,
    )


def _snapshot_reason(
    row: IndustrySupplyDemandSnapshot,
    *,
    industry_id: int,
    sub_industry_id: int | None,
    aggregate_region_id: int | None,
    aggregate_region_code: str,
    requested_scope: tuple[tuple[int, str], ...],
    source_id: int | None,
    as_of: datetime,
    target_period_end: date,
) -> str | None:
    if row.id is None:
        return "Supply-demand snapshot has no persisted ID."
    if row.industry_id != industry_id or row.sub_industry_id != sub_industry_id:
        return "Industry or sub-industry differs from the request."
    if row.aggregate_region_code != aggregate_region_code or (
        aggregate_region_id is not None
        and row.aggregate_region_id != aggregate_region_id
    ):
        return "Aggregate region differs from the request."
    if row.requested_scope != requested_scope:
        return "Requested constituent scope differs from the request."
    if row.period_end is None or row.period_start is None:
        return "Supply-demand period boundaries are missing."
    if row.period_end > target_period_end:
        return "Supply-demand period is after the target period."
    if row.period_end > as_of.date() or row.as_of > as_of:
        return "Supply-demand snapshot violates the PIT cutoff."
    if row.status is IndustrySupplyDemandStatus.INSUFFICIENT_DATA:
        return "Supply-demand status is INSUFFICIENT_DATA."
    if row.source_id is None:
        return "Supply-demand snapshot has no explicit source."
    if source_id is not None and row.source_id != source_id:
        return "Supply-demand source differs from the explicit selection."
    if row.coverage is None:
        return "Supply-demand regional coverage is unavailable."
    flow_refs = _current_flow_refs(row)
    if flow_refs is None or _flow_signature(row) is None:
        return "Current supply-demand flow references are incomplete or incompatible."
    if any(ref.available_at > as_of for ref in flow_refs):
        return "Included flow reference violates point-in-time availability."
    inventory_refs = [
        ref
        for ref in row.input_references
        if ref.role == "INVENTORY_CONTEXT" and ref.included
    ]
    if row.inventory_snapshot_id is not None and not any(
        ref.inventory_snapshot_id == row.inventory_snapshot_id
        and ref.available_at <= as_of
        for ref in inventory_refs
    ):
        return "Inventory context reference is inconsistent or unavailable at as_of."
    if row.inventory_snapshot_id is None and inventory_refs:
        return "Inventory reference exists without an inventory snapshot identity."
    if any(ref.included and ref.available_at > as_of for ref in row.input_references):
        return "Included supply-demand input violates point-in-time availability."
    return None


def _adjacent(previous: _Point, current: _Point) -> bool:
    prior = previous.snapshot
    target = current.snapshot
    if (
        prior.period_start is None
        or prior.period_end is None
        or target.period_start is None
        or target.period_end is None
    ):
        return False
    prior_duration = prior.period_end - prior.period_start
    target_duration = target.period_end - target.period_start
    return (
        prior.period_end.toordinal() + 1 == target.period_start.toordinal()
        and prior_duration == target_duration
    )


def _capacity_reason(
    row: IndustrySignalAggregateSnapshot,
    point: _Point,
    *,
    as_of: datetime,
) -> str | None:
    current = point.snapshot
    if row.id is None:
        return "Capacity utilization aggregate has no persisted ID."
    if row.signal_type is not IndustrySignalType.CAPACITY_UTILIZATION:
        return "Aggregate is not CAPACITY_UTILIZATION."
    if row.temporal_kind is not IndustrySignalTemporalKind.POINT:
        return "Capacity utilization must be a point observation."
    if row.observation_date != current.period_end:
        return "Capacity utilization date differs from the target period."
    if (
        row.industry_id != current.industry_id
        or row.sub_industry_id != current.sub_industry_id
    ):
        return "Capacity utilization industry scope differs."
    if (
        row.aggregate_region_id != current.aggregate_region_id
        or row.aggregate_region_code != current.aggregate_region_code
        or _requested_scope(row) != current.requested_scope
    ):
        return "Capacity utilization region or requested scope differs."
    if row.source_id != current.source_id:
        return "Capacity utilization source differs from the flow cohort."
    if (
        row.unit_code is not IndustrySignalUnit.PERCENTAGE
        or row.currency_code is not None
    ):
        return "Capacity utilization unit is not a percentage."
    if row.status is AggregateStatus.INSUFFICIENT_DATA or row.value is None:
        return "Capacity utilization value is unavailable."
    if not row.scope_complete or _actual_regions(row) != current.contributing_regions:
        return "Capacity utilization actual contributor regions differ."
    if row.coverage_ratio is None or row.coverage_ratio != current.coverage:
        return "Capacity utilization coverage differs or is unknown."
    if row.as_of > as_of:
        return "Capacity utilization aggregate is after the PIT cutoff."
    if any(
        item.included and (item.available_at > as_of or item.source_id != row.source_id)
        for item in row.contributors
    ):
        return "Capacity utilization contributor violates the PIT/source policy."
    flow_classes = point.flow_refs[0].classification_references
    capacity_classes = tuple(
        sorted(
            {
                (item.classification_version_id, item.classification_mapping_id)
                for item in row.contributors
                if item.included and item.role is AggregateInputRole.MEASURE
            },
            key=lambda value: (value[0] or 0, value[1] or 0),
        )
    )
    if capacity_classes != flow_classes:
        return "Capacity utilization classification cohort differs."
    return None


def _evidence_fraction(count: int) -> Decimal:
    try:
        with localcontext() as context:
            context.prec = 40
            return (Decimal(count) / Decimal(3)).quantize(Decimal("0.0000001"))
    except DecimalException as exc:
        raise DomainValidationError("Industry cycle evidence coverage failed.") from exc


def _inventory_builds(row: IndustrySupplyDemandSnapshot) -> bool:
    return row.inventory_classification in {
        IndustryInventoryClassification.ACCUMULATION,
        IndustryInventoryClassification.RAPID_ACCUMULATION,
    }


def _inventory_eases(
    row: IndustrySupplyDemandSnapshot,
    previous: IndustrySupplyDemandSnapshot | None,
) -> bool:
    if row.inventory_classification in {
        IndustryInventoryClassification.DECELERATING,
        IndustryInventoryClassification.NORMALIZATION,
        IndustryInventoryClassification.DRAWDOWN,
    }:
        return True
    return (
        previous is not None
        and row.inventory_yoy_growth is not None
        and previous.inventory_yoy_growth is not None
        and row.inventory_yoy_growth < previous.inventory_yoy_growth
    )


def _candidate_phase(
    point: _Point,
    previous: _Point | None,
    previous_candidate: IndustryCyclePhase | None,
    recent_candidates: tuple[IndustryCyclePhase, ...],
    *,
    evidence_coverage: Decimal,
    config: IndustryCycleConfig,
) -> IndustryCyclePhase:
    row = point.snapshot
    if (
        row.coverage is None
        or row.coverage < config.minimum_coverage
        or evidence_coverage < config.minimum_evidence_coverage
    ):
        return IndustryCyclePhase.UNKNOWN
    if row.phase is IndustrySupplyDemandPhase.UNKNOWN:
        return IndustryCyclePhase.UNKNOWN

    previous_row = previous.snapshot if previous is not None else None
    if (
        previous is not None
        and previous_row is not None
        and not _adjacent(previous, point)
    ):
        previous_row = None
    demand_growth = row.shipment_growth_yoy
    previous_growth = (
        previous_row.shipment_growth_yoy if previous_row is not None else None
    )
    production = row.production_value
    previous_production = (
        previous_row.production_value if previous_row is not None else None
    )
    production_declined = (
        production is not None
        and previous_production is not None
        and production < previous_production
    )
    production_not_falling = (
        production is not None
        and previous_production is not None
        and production >= previous_production
    )
    inventory_build = _inventory_builds(row)
    inventory_easing = _inventory_eases(row, previous_row)
    weak_balance = row.phase in {
        IndustrySupplyDemandPhase.DEMAND_SLOWDOWN,
        IndustrySupplyDemandPhase.OVERSUPPLY,
    }
    if (
        row.phase is IndustrySupplyDemandPhase.EXPANSION
        and demand_growth is not None
        and demand_growth < _ZERO
    ) or (
        row.phase is IndustrySupplyDemandPhase.DEMAND_RECOVERY
        and row.inventory_classification
        is IndustryInventoryClassification.RAPID_ACCUMULATION
        and production_declined
    ):
        return IndustryCyclePhase.UNKNOWN

    peak_pressure = inventory_build or (
        point.capacity is not None and point.capacity.value == Decimal(100)
    )
    peak_start = previous_candidate is IndustryCyclePhase.EXPANSION
    peak_continue = previous_candidate is IndustryCyclePhase.PEAK
    if (
        (peak_start or peak_continue)
        and weak_balance
        and demand_growth is not None
        and previous_growth is not None
        and demand_growth < previous_growth
        and peak_pressure
    ):
        return IndustryCyclePhase.PEAK

    if weak_balance and (production_declined or inventory_build):
        return IndustryCyclePhase.CONTRACTION

    contraction_recent = (
        IndustryCyclePhase.CONTRACTION
        in recent_candidates[-config.confirmation_periods :]
    )
    demand_not_declining = (
        demand_growth is not None
        and previous_growth is not None
        and demand_growth >= previous_growth
    )
    if (
        contraction_recent
        and row.phase
        in {
            IndustrySupplyDemandPhase.BALANCED,
            IndustrySupplyDemandPhase.DEMAND_RECOVERY,
        }
        and demand_not_declining
        and production_not_falling
        and inventory_easing
    ):
        return IndustryCyclePhase.TROUGH

    if (
        row.phase is IndustrySupplyDemandPhase.DEMAND_RECOVERY
        and demand_growth is not None
        and demand_growth >= _ZERO
        and previous_growth is not None
        and demand_growth > previous_growth
        and production_not_falling
        and inventory_easing
    ):
        return IndustryCyclePhase.EARLY_RECOVERY

    if (
        previous_row is not None
        and row.phase is IndustrySupplyDemandPhase.EXPANSION
        and previous_row.phase is IndustrySupplyDemandPhase.EXPANSION
        and demand_growth is not None
        and previous_growth is not None
        and demand_growth > _ZERO
        and previous_growth > _ZERO
        and demand_growth >= previous_growth
        and production_not_falling
        and row.inventory_classification
        not in {
            None,
            IndustryInventoryClassification.UNKNOWN,
            IndustryInventoryClassification.ACCUMULATION,
            IndustryInventoryClassification.RAPID_ACCUMULATION,
        }
    ):
        return IndustryCyclePhase.EXPANSION
    return IndustryCyclePhase.UNKNOWN


def _transition(
    previous: IndustryCyclePhase | None,
    current: IndustryCyclePhase,
    confirmation: IndustryCycleConfirmation,
) -> tuple[IndustryCycleTransition, IndustryCycleDirection]:
    if previous is None or current is IndustryCyclePhase.UNKNOWN:
        return IndustryCycleTransition.UNKNOWN, IndustryCycleDirection.UNKNOWN
    if previous is current:
        if confirmation is IndustryCycleConfirmation.CONFIRMED:
            return IndustryCycleTransition.NONE, IndustryCycleDirection.STABLE
        return IndustryCycleTransition.TENTATIVE, IndustryCycleDirection.STABLE
    allowed: dict[
        IndustryCyclePhase, tuple[IndustryCyclePhase, IndustryCycleDirection]
    ] = {
        IndustryCyclePhase.CONTRACTION: (
            IndustryCyclePhase.TROUGH,
            IndustryCycleDirection.IMPROVING,
        ),
        IndustryCyclePhase.TROUGH: (
            IndustryCyclePhase.EARLY_RECOVERY,
            IndustryCycleDirection.IMPROVING,
        ),
        IndustryCyclePhase.EARLY_RECOVERY: (
            IndustryCyclePhase.EXPANSION,
            IndustryCycleDirection.IMPROVING,
        ),
        IndustryCyclePhase.EXPANSION: (
            IndustryCyclePhase.PEAK,
            IndustryCycleDirection.DETERIORATING,
        ),
        IndustryCyclePhase.PEAK: (
            IndustryCyclePhase.CONTRACTION,
            IndustryCycleDirection.DETERIORATING,
        ),
    }
    next_phase, direction = allowed.get(
        previous, (IndustryCyclePhase.UNKNOWN, IndustryCycleDirection.UNKNOWN)
    )
    if next_phase is not current:
        return IndustryCycleTransition.TENTATIVE, IndustryCycleDirection.UNKNOWN
    if next_phase is current and confirmation is IndustryCycleConfirmation.CONFIRMED:
        return IndustryCycleTransition.CONFIRMED, direction
    return IndustryCycleTransition.TENTATIVE, direction


def _flow_reference(
    row: IndustrySupplyDemandSnapshot,
    reference: IndustrySupplyDemandInputReference,
    *,
    role: str,
    included: bool,
    reason: str | None = None,
) -> IndustryCycleInputReference:
    return IndustryCycleInputReference(
        role=role,
        supply_demand_snapshot_id=None,
        aggregate_id=reference.aggregate_id,
        inventory_snapshot_id=None,
        period_start=reference.period_start,
        period_end=reference.period_end,
        source_id=reference.source_id,
        unit_code=reference.unit_code,
        currency_code=reference.currency_code,
        available_at=reference.available_at,
        contributing_regions=reference.contributing_regions,
        coverage=reference.coverage,
        included=included,
        exclusion_reason=reason,
    )


def _supply_demand_reference(
    row: IndustrySupplyDemandSnapshot,
    *,
    role: str,
    included: bool,
    reason: str | None = None,
) -> IndustryCycleInputReference:
    assert row.id is not None
    return IndustryCycleInputReference(
        role=role,
        supply_demand_snapshot_id=row.id,
        aggregate_id=None,
        inventory_snapshot_id=None,
        period_start=row.period_start,
        period_end=row.period_end,
        source_id=row.source_id,
        unit_code=row.unit_code,
        currency_code=row.currency_code,
        available_at=row.as_of,
        contributing_regions=row.contributing_regions,
        coverage=row.coverage,
        included=included,
        exclusion_reason=reason,
    )


def _inventory_reference(
    row: IndustrySupplyDemandSnapshot,
    reference: IndustrySupplyDemandInputReference,
    *,
    role: str,
    included: bool,
    reason: str | None = None,
) -> IndustryCycleInputReference:
    assert row.inventory_snapshot_id is not None
    return IndustryCycleInputReference(
        role=role,
        supply_demand_snapshot_id=None,
        aggregate_id=None,
        inventory_snapshot_id=row.inventory_snapshot_id,
        period_start=None,
        period_end=row.period_end,
        source_id=reference.source_id,
        unit_code=reference.unit_code,
        currency_code=reference.currency_code,
        available_at=reference.available_at,
        contributing_regions=reference.contributing_regions,
        coverage=reference.coverage,
        included=included,
        exclusion_reason=reason,
    )


def _capacity_reference(
    row: IndustrySignalAggregateSnapshot,
    *,
    role: str,
    included: bool,
    reason: str | None = None,
) -> IndustryCycleInputReference:
    assert row.id is not None
    available = max(
        (item.available_at for item in row.contributors if item.included),
        default=row.as_of,
    )
    return IndustryCycleInputReference(
        role=role,
        supply_demand_snapshot_id=None,
        aggregate_id=row.id,
        inventory_snapshot_id=None,
        period_start=None,
        period_end=row.observation_date,
        source_id=row.source_id,
        unit_code=row.unit_code.value,
        currency_code=row.currency_code,
        available_at=available,
        contributing_regions=_actual_regions(row),
        coverage=row.coverage_ratio,
        included=included,
        exclusion_reason=reason,
    )


def _nested_references(
    row: IndustrySupplyDemandSnapshot,
    *,
    role_prefix: str,
) -> list[IndustryCycleInputReference]:
    refs: list[IndustryCycleInputReference] = []
    for item in row.input_references:
        if not item.included:
            continue
        if item.aggregate_id is not None:
            refs.append(
                _flow_reference(
                    row,
                    item,
                    role=f"{role_prefix}_{item.role}",
                    included=True,
                )
            )
        elif item.inventory_snapshot_id is not None and row.inventory_snapshot_id:
            refs.append(
                _inventory_reference(
                    row,
                    item,
                    role=f"{role_prefix}_INVENTORY_CONTEXT",
                    included=True,
                )
            )
    return refs


def _point_components(
    point: _Point | None,
    previous: _Point | None,
) -> tuple[IndustryCycleComponent, ...]:
    if point is None:
        reason = "No compatible supply-demand snapshot exists for the target period."
        return tuple(
            IndustryCycleComponent(code, False, None, reason=reason)
            for code in IndustryCycleComponentCode
        )
    row = point.snapshot
    previous_row = previous.snapshot if previous is not None else None
    production_direction: str | None = None
    if (
        row.production_value is not None
        and previous_row is not None
        and previous_row.production_value is not None
    ):
        production_direction = (
            "INCREASING"
            if row.production_value > previous_row.production_value
            else "DECREASING"
            if row.production_value < previous_row.production_value
            else "STABLE"
        )
    return (
        IndustryCycleComponent(
            IndustryCycleComponentCode.DEMAND,
            row.shipment_growth_yoy is not None
            or row.phase is not IndustrySupplyDemandPhase.UNKNOWN,
            row.period_end,
            numeric_value=row.shipment_growth_yoy,
            categorical_value=row.phase.value,
            reason=(
                None
                if row.shipment_growth_yoy is not None
                or row.phase is not IndustrySupplyDemandPhase.UNKNOWN
                else "Supply-demand demand evidence is unavailable."
            ),
        ),
        IndustryCycleComponent(
            IndustryCycleComponentCode.PRODUCTION,
            row.production_value is not None,
            row.period_end,
            numeric_value=row.production_value,
            categorical_value=production_direction,
            reason=(
                None
                if row.production_value is not None
                else "Production value is unavailable."
            ),
        ),
        IndustryCycleComponent(
            IndustryCycleComponentCode.INVENTORY,
            row.inventory_snapshot_id is not None,
            row.period_end,
            numeric_value=row.inventory_yoy_growth,
            categorical_value=(
                row.inventory_classification.value
                if row.inventory_classification is not None
                else None
            ),
            reason=(
                None
                if row.inventory_snapshot_id is not None
                else "Compatible inventory context is unavailable."
            ),
        ),
        IndustryCycleComponent(
            IndustryCycleComponentCode.BALANCE,
            row.flow_gap_ratio is not None
            or row.phase is not IndustrySupplyDemandPhase.UNKNOWN,
            row.period_end,
            numeric_value=row.flow_gap_ratio,
            categorical_value=row.phase.value,
            reason=(
                None
                if row.flow_gap_ratio is not None
                or row.phase is not IndustrySupplyDemandPhase.UNKNOWN
                else "Supply-demand balance evidence is unavailable."
            ),
        ),
        IndustryCycleComponent(
            IndustryCycleComponentCode.CAPACITY_PRESSURE,
            point.capacity is not None,
            row.period_end,
            numeric_value=(point.capacity.value if point.capacity else None),
            categorical_value=(
                "SATURATED"
                if point.capacity is not None and point.capacity.value == Decimal(100)
                else "BELOW_BOUNDARY"
                if point.capacity is not None
                else None
            ),
            reason=(
                None
                if point.capacity is not None
                else "No compatible same-date capacity utilization is available."
            ),
        ),
    )


def calculate_industry_cycle(
    *,
    supply_demand_snapshots: tuple[IndustrySupplyDemandSnapshot, ...],
    capacity_aggregates: tuple[IndustrySignalAggregateSnapshot, ...],
    industry_id: int,
    sub_industry_id: int | None,
    aggregate_region_id: int | None,
    aggregate_region_code: str,
    requested_scope: tuple[tuple[int, str], ...],
    target_period_end: date,
    as_of: datetime,
    calculated_at: datetime,
    config: IndustryCycleConfig,
    source_id: int | None = None,
) -> IndustryCycleSnapshot:
    """Reconstruct a deterministic phase from eligible persisted S17–19 rows."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise DomainValidationError("as_of must be timezone-aware.")
    if calculated_at.tzinfo is None or calculated_at.utcoffset() is None:
        raise DomainValidationError("calculated_at must be timezone-aware.")
    if not isinstance(target_period_end, date) or isinstance(
        target_period_end, datetime
    ):
        raise DomainValidationError("target_period_end must be a calendar date.")
    if config.transition_policy_version != _TRANSITION_POLICY_VERSION:
        raise DomainValidationError(
            "Unsupported industry cycle transition policy version."
        )
    cutoff = as_of.astimezone(UTC)
    calculated_at = calculated_at.astimezone(UTC)
    scope = tuple(sorted(requested_scope))
    if not scope or len(set(scope)) != len(scope):
        raise DomainValidationError(
            "Requested region scope must be unique and non-empty."
        )
    if target_period_end > cutoff.date():
        raise DomainValidationError("target_period_end must not exceed the as_of date.")
    if source_id is not None and source_id < 1:
        raise DomainValidationError("source_id must be positive.")

    eligible: list[IndustrySupplyDemandSnapshot] = []
    excluded_sdd: dict[int, str] = {}
    for row in supply_demand_snapshots:
        if row.id is None or row.as_of > cutoff or row.period_end is None:
            continue
        if row.period_end > target_period_end:
            continue
        reason = _snapshot_reason(
            row,
            industry_id=industry_id,
            sub_industry_id=sub_industry_id,
            aggregate_region_id=aggregate_region_id,
            aggregate_region_code=aggregate_region_code,
            requested_scope=scope,
            source_id=source_id,
            as_of=cutoff,
            target_period_end=target_period_end,
        )
        if reason is None:
            eligible.append(row)
        else:
            excluded_sdd[row.id] = reason

    target_rows = [row for row in eligible if row.period_end == target_period_end]
    target_sources = {row.source_id for row in target_rows}
    if source_id is None and len(target_sources) > 1:
        raise DomainValidationError(
            "Multiple eligible supply-demand sources require explicit source selection."
        )
    current_row = max(
        target_rows, key=lambda row: (row.as_of, row.id or 0), default=None
    )
    signature = _cohort_signature(current_row) if current_row is not None else None
    if current_row is not None and signature is None:
        raise DomainValidationError(
            "Target supply-demand cohort metadata is inconsistent."
        )

    selected_by_period: dict[date, IndustrySupplyDemandSnapshot] = {}
    if current_row is not None and signature is not None:
        for row in eligible:
            row_signature = _cohort_signature(row)
            if row_signature != signature:
                if row.id is not None:
                    excluded_sdd[row.id] = (
                        "Historical supply-demand cohort differs from the target."
                    )
                continue
            assert row.period_end is not None
            existing = selected_by_period.get(row.period_end)
            if existing is None or (row.as_of, row.id or 0) > (
                existing.as_of,
                existing.id or 0,
            ):
                if existing is not None and existing.id is not None:
                    excluded_sdd[existing.id] = (
                        "Superseded by a later eligible snapshot."
                    )
                selected_by_period[row.period_end] = row
            elif row.id is not None:
                excluded_sdd[row.id] = "Superseded by a later eligible snapshot."

    ordered_rows = sorted(
        selected_by_period.values(),
        key=lambda row: (row.period_end or date.min, row.as_of, row.id or 0),
    )
    contiguous_suffix: list[IndustrySupplyDemandSnapshot] = []
    for row in reversed(ordered_rows):
        if not contiguous_suffix:
            contiguous_suffix.append(row)
            continue
        next_row = contiguous_suffix[0]
        next_refs = _current_flow_refs(next_row)
        prior_refs = _current_flow_refs(row)
        assert next_refs is not None and prior_refs is not None
        next_point = _Point(next_row, signature or (), next_refs)
        prior_point = _Point(row, signature or (), prior_refs)
        if not _adjacent(prior_point, next_point):
            if row.id is not None:
                excluded_sdd[row.id] = (
                    "History before the latest non-adjacent period is not used."
                )
            break
        contiguous_suffix.insert(0, row)

    points: list[_Point] = []
    capacity_reasons: dict[int, str] = {}
    selected_capacity_ids: set[int] = set()
    for row in contiguous_suffix:
        refs = _current_flow_refs(row)
        assert refs is not None
        point = _Point(row, signature or (), refs)
        capacity_candidates: list[IndustrySignalAggregateSnapshot] = []
        for aggregate in capacity_aggregates:
            if (
                aggregate.id is None
                or aggregate.observation_date is None
                or aggregate.observation_date > target_period_end
            ):
                continue
            if aggregate.observation_date != row.period_end:
                continue
            reason = _capacity_reason(aggregate, point, as_of=cutoff)
            if reason is None:
                capacity_candidates.append(aggregate)
            else:
                capacity_reasons[aggregate.id] = reason
        cap_signature = {
            (
                item.policy_code,
                item.policy_version,
                item.calculation_version,
                tuple(
                    sorted(
                        {
                            (
                                contributor.classification_version_id,
                                contributor.classification_mapping_id,
                            )
                            for contributor in item.contributors
                            if contributor.included
                            and contributor.role is AggregateInputRole.MEASURE
                        },
                        key=lambda value: (value[0] or 0, value[1] or 0),
                    )
                ),
            )
            for item in capacity_candidates
        }
        selected_capacity = None
        if len(cap_signature) > 1:
            for item in capacity_candidates:
                capacity_reasons[item.id or 0] = (
                    "Multiple capacity calculation cohorts exist for the same date."
                )
        elif capacity_candidates:
            selected_capacity = max(
                capacity_candidates,
                key=lambda item: (item.as_of, item.id or 0),
            )
            if selected_capacity.id is not None:
                selected_capacity_ids.add(selected_capacity.id)
            for item in capacity_candidates:
                if item.id != selected_capacity.id:
                    capacity_reasons[item.id or 0] = (
                        "Superseded by a later eligible capacity aggregate."
                    )
        points.append(_Point(row, signature or (), refs, selected_capacity))

    history_candidates: list[IndustryCyclePhase] = []
    history_evidence: list[Decimal] = []
    for index, point in enumerate(points):
        previous = points[index - 1] if index > 0 else None
        previous_candidate = history_candidates[-1] if history_candidates else None
        recent = tuple(history_candidates[-config.confirmation_periods :])
        row = point.snapshot
        flow_available = (
            row.status is not IndustrySupplyDemandStatus.INSUFFICIENT_DATA
            and row.production_value is not None
            and row.shipments_value is not None
            and row.flow_gap_ratio is not None
            and row.shipment_growth_yoy is not None
            and row.phase is not IndustrySupplyDemandPhase.UNKNOWN
        )
        prior_available = (
            previous is not None
            and previous.snapshot.production_value is not None
            and previous.snapshot.shipment_growth_yoy is not None
        )
        inventory_available = (
            row.inventory_snapshot_id is not None
            and row.inventory_classification
            not in {None, IndustryInventoryClassification.UNKNOWN}
        )
        evidence = _evidence_fraction(
            sum((flow_available, prior_available, inventory_available))
        )
        history_evidence.append(evidence)
        history_candidates.append(
            _candidate_phase(
                point,
                previous,
                previous_candidate,
                recent,
                evidence_coverage=evidence,
                config=config,
            )
        )

    current = points[-1] if points else None
    previous = points[-2] if len(points) >= 2 else None
    phase = history_candidates[-1] if history_candidates else IndustryCyclePhase.UNKNOWN
    persistence = 0
    if phase is not IndustryCyclePhase.UNKNOWN:
        for candidate in reversed(history_candidates):
            if candidate is not phase:
                break
            persistence += 1
    confirmation = (
        IndustryCycleConfirmation.UNKNOWN
        if phase is IndustryCyclePhase.UNKNOWN
        else IndustryCycleConfirmation.CONFIRMED
        if persistence >= config.confirmation_periods
        else IndustryCycleConfirmation.TENTATIVE
    )
    previous_phase = history_candidates[-2] if len(history_candidates) >= 2 else None
    transition, direction = _transition(previous_phase, phase, confirmation)
    coverage = current.snapshot.coverage if current is not None else None
    evidence_coverage = history_evidence[-1] if history_evidence else _ZERO
    reasons: list[str] = []
    if current is None:
        reasons.append(
            "No compatible supply-demand snapshot exists for target period "
            f"{target_period_end.isoformat()}."
        )
    else:
        if coverage is None:
            reasons.append("Target regional coverage is unknown.")
        elif coverage < config.minimum_coverage:
            reasons.append("Target regional coverage is below the configured minimum.")
        if previous is None:
            reasons.append("No equal-duration adjacent historical period is available.")
        if current.snapshot.inventory_snapshot_id is None:
            reasons.append("Compatible inventory context is unavailable.")
        if phase is IndustryCyclePhase.UNKNOWN:
            reasons.append(
                "Available evidence does not satisfy a non-contradictory phase rule."
            )
        elif confirmation is IndustryCycleConfirmation.TENTATIVE:
            reasons.append(
                "Phase persistence is below the configured confirmation_periods."
            )
    if evidence_coverage < config.minimum_evidence_coverage:
        reasons.append("Evidence coverage is below the configured minimum.")

    status = (
        IndustryCycleStatus.INSUFFICIENT_DATA
        if current is None or coverage is None or coverage < config.minimum_coverage
        else IndustryCycleStatus.AVAILABLE
        if phase is not IndustryCyclePhase.UNKNOWN
        and confirmation is IndustryCycleConfirmation.CONFIRMED
        and coverage == _ONE
        and evidence_coverage == _ONE
        else IndustryCycleStatus.PARTIAL
    )
    if status is IndustryCycleStatus.INSUFFICIENT_DATA:
        phase = IndustryCyclePhase.UNKNOWN
        confirmation = IndustryCycleConfirmation.UNKNOWN
        transition = IndustryCycleTransition.UNKNOWN
        direction = IndustryCycleDirection.UNKNOWN
        persistence = 0

    input_refs: list[IndustryCycleInputReference] = []
    used_sdd_ids: set[int] = set()
    if current is not None:
        for index, point in enumerate(points):
            row = point.snapshot
            is_current = index == len(points) - 1
            role = "CURRENT_SUPPLY_DEMAND" if is_current else "HISTORY_SUPPLY_DEMAND"
            input_refs.append(_supply_demand_reference(row, role=role, included=True))
            if row.id is not None:
                used_sdd_ids.add(row.id)
            prefix = "CURRENT" if is_current else f"HISTORY_{row.period_end}"
            input_refs.extend(_nested_references(row, role_prefix=prefix))
            if point.capacity is not None:
                input_refs.append(
                    _capacity_reference(
                        point.capacity,
                        role=f"{prefix}_CAPACITY_UTILIZATION",
                        included=True,
                    )
                )
    for row in supply_demand_snapshots:
        if (
            row.id is None
            or row.id in used_sdd_ids
            or row.as_of > cutoff
            or row.period_end is None
            or row.period_end > target_period_end
        ):
            continue
        reason = excluded_sdd.get(
            row.id,
            "Snapshot is not part of the selected compatible target history.",
        )
        input_refs.append(
            _supply_demand_reference(
                row,
                role="EXCLUDED_SUPPLY_DEMAND",
                included=False,
                reason=reason,
            )
        )
    for aggregate in capacity_aggregates:
        if (
            aggregate.id is None
            or aggregate.id in selected_capacity_ids
            or aggregate.signal_type is not IndustrySignalType.CAPACITY_UTILIZATION
            or aggregate.observation_date is None
            or aggregate.observation_date > target_period_end
        ):
            continue
        input_refs.append(
            _capacity_reference(
                aggregate,
                role="EXCLUDED_CAPACITY_UTILIZATION",
                included=False,
                reason=capacity_reasons.get(
                    aggregate.id,
                    "Capacity aggregate is not a selected exact-date compatible input.",
                ),
            )
        )
    input_refs.sort(
        key=lambda ref: (
            ref.role,
            ref.period_end or date.min,
            ref.supply_demand_snapshot_id
            or ref.aggregate_id
            or ref.inventory_snapshot_id
            or 0,
        )
    )

    requested_regions = scope
    actual_regions = current.snapshot.contributing_regions if current else ()
    components = _point_components(current, previous)
    return IndustryCycleSnapshot(
        industry_id=industry_id,
        sub_industry_id=sub_industry_id,
        aggregate_region_id=(
            current.snapshot.aggregate_region_id if current else aggregate_region_id
        ),
        aggregate_region_code=aggregate_region_code,
        requested_scope=requested_regions,
        contributing_regions=actual_regions,
        source_id=current.snapshot.source_id if current else source_id,
        unit_code=current.snapshot.unit_code if current else None,
        currency_code=current.snapshot.currency_code if current else None,
        target_period_end=target_period_end,
        period_start=current.snapshot.period_start if current else None,
        as_of=cutoff,
        calculated_at=calculated_at,
        phase=phase,
        previous_phase=previous_phase,
        confirmation=confirmation,
        transition=transition,
        direction=direction,
        persistence_periods=persistence,
        status=status,
        coverage=coverage,
        evidence_coverage=evidence_coverage,
        confidence=None,
        calculation_version=1,
        config=config,
        components=components,
        input_references=tuple(input_refs),
        unavailable_reasons=tuple(dict.fromkeys(reasons)),
    )
