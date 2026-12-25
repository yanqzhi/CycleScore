"""Pure PIT capacity reconstruction and explicit-scope roll-up services."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal, localcontext

from cyclescope.domain.entities.facility_capacity import (
    AggregateMembershipStatus,
    CapacityAggregateMember,
    CapacityBaseline,
    CapacityCalculationInput,
    CapacityDirection,
    CapacityEvent,
    CapacityEventStatus,
    CapacityEventType,
    CapacityMetric,
    CapacitySourceMode,
    CapacitySourcePolicy,
    CapacityStatus,
    FacilityCapacityAggregate,
    FacilityCapacitySnapshot,
    requested_member_manifest,
)
from cyclescope.domain.exceptions import DomainValidationError


def _series_matches(
    left: CapacityBaseline | CapacityEvent, right: CapacityEvent
) -> bool:
    return (
        left.facility_id == right.facility_id
        and left.product_process_code == right.product_process_code
        and left.metric is right.metric
        and left.unit_code == right.unit_code
        and left.currency_key == right.currency_key
    )


def calculate_effective_capacity(
    *,
    facility_id: int,
    product_process_code: str,
    metric: CapacityMetric,
    unit_code: str,
    currency_code: str | None,
    target_date: date,
    as_of: datetime,
    source_policy: CapacitySourcePolicy,
    baselines: tuple[CapacityBaseline, ...],
    events: tuple[CapacityEvent, ...],
    calculation_version: int = 1,
    calculated_at: datetime | None = None,
) -> FacilityCapacitySnapshot:
    """Reconstruct a facility series from a PIT-selected baseline and events."""
    if type(facility_id) is not int or facility_id <= 0:
        raise DomainValidationError("facility_id must be a positive exact integer.")
    if not isinstance(target_date, date) or isinstance(target_date, datetime):
        raise DomainValidationError("target_date must be a datetime.date.")
    if (
        not isinstance(as_of, datetime)
        or as_of.tzinfo is None
        or as_of.utcoffset() is None
    ):
        raise DomainValidationError("as_of must be timezone-aware.")
    cutoff = as_of.astimezone(UTC)
    if target_date > cutoff.date():
        raise DomainValidationError("target_date cannot be after the UTC as_of date.")
    if calculation_version <= 0:
        raise DomainValidationError("calculation_version must be positive.")
    if source_policy.available_at > cutoff or source_policy.status != "ACTIVE":
        raise DomainValidationError("Capacity source policy is unavailable at as_of.")

    policy_hash = source_policy.payload_sha256 or ""
    # Existing policies are immutable; callers must pass the canonical digest.
    if not policy_hash:
        from cyclescope.domain.entities.facility_capacity import canonical_json

        _, _, policy_hash = canonical_json(
            {
                "baseline_source_id": str(source_policy.baseline_source_id),
                "canonical_event_policy": source_policy.canonical_event_policy,
                "canonical_event_policy_version": str(
                    source_policy.canonical_event_policy_version
                ),
                "event_source_ids": [
                    str(value) for value in source_policy.event_source_ids
                ],
                "event_source_mode": source_policy.event_source_mode.value,
                "version": str(source_policy.version),
            }
        )
    if source_policy.event_source_mode is CapacitySourceMode.SAME_AS_BASELINE:
        event_sources = {source_policy.baseline_source_id}
    else:
        event_sources = set(source_policy.event_source_ids)

    baseline_rows = [
        item
        for item in baselines
        if item.facility_id == facility_id
        and item.product_process_code == product_process_code
        and item.metric is metric
        and item.unit_code == unit_code
        and item.currency_key == (currency_code or "")
        and item.source_id == source_policy.baseline_source_id
        and item.available_at <= cutoff
        and item.effective_from <= target_date
        and (item.effective_to is None or target_date < item.effective_to)
    ]
    revisions: dict[tuple[int, date], CapacityBaseline] = {}
    for item in baseline_rows:
        key = (item.source_id, item.effective_from)
        current = revisions.get(key)
        if current is None or (
            item.revision_number,
            item.available_at,
            item.id or 0,
        ) > (
            current.revision_number,
            current.available_at,
            current.id or 0,
        ):
            revisions[key] = item
    selected_baseline: CapacityBaseline | None = None
    if revisions:
        latest_start = max(item.effective_from for item in revisions.values())
        latest = [
            item for item in revisions.values() if item.effective_from == latest_start
        ]
        if len(latest) != 1:
            raise DomainValidationError(
                "Multiple eligible capacity baselines are ambiguous."
            )
        selected_baseline = latest[0]

    audit: list[CapacityCalculationInput] = []
    if selected_baseline is None:
        for row in baselines:
            audit.append(
                CapacityCalculationInput(
                    "BASELINE",
                    row.id,
                    row.source_id,
                    row.revision_number,
                    False,
                    "NO_ELIGIBLE_BASELINE"
                    if row.available_at <= cutoff
                    else "NOT_AVAILABLE_AT_AS_OF",
                )
            )
        return FacilityCapacitySnapshot(
            facility_id,
            product_process_code,
            metric,
            unit_code,
            currency_code,
            target_date,
            cutoff,
            source_policy.id or 0,
            policy_hash,
            calculation_version,
            CapacityStatus.UNAVAILABLE,
            None,
            tuple(audit),
            calculated_at=calculated_at,
            unavailable_reasons=("NO_ELIGIBLE_BASELINE",),
        )

    audit.append(
        CapacityCalculationInput(
            "BASELINE",
            selected_baseline.id,
            selected_baseline.source_id,
            selected_baseline.revision_number,
            True,
        )
    )
    for row in baselines:
        if row.id == selected_baseline.id:
            continue
        if row.facility_id != facility_id:
            continue
        if row.available_at > cutoff:
            reason = "NOT_AVAILABLE_AT_AS_OF"
        elif row.source_id != source_policy.baseline_source_id:
            reason = "SOURCE_NOT_SELECTED_BY_POLICY"
        elif (
            row.product_process_code != product_process_code
            or row.metric is not metric
            or row.unit_code != unit_code
            or row.currency_key != (currency_code or "")
        ):
            reason = "INCOMPATIBLE_CAPACITY_SERIES"
        elif row.effective_from > target_date or (
            row.effective_to is not None and target_date >= row.effective_to
        ):
            reason = "BASELINE_OUTSIDE_EFFECTIVE_INTERVAL"
        else:
            reason = "SUPERSEDED_BASELINE_REVISION"
        audit.append(
            CapacityCalculationInput(
                "BASELINE", row.id, row.source_id, row.revision_number, False, reason
            )
        )

    event_candidates: list[CapacityEvent] = []
    for event in events:
        if event.facility_id != facility_id:
            continue
        if not _series_matches(selected_baseline, event):
            audit.append(
                CapacityCalculationInput(
                    "EVENT",
                    event.id,
                    event.source_id,
                    event.revision_number,
                    False,
                    "INCOMPATIBLE_CAPACITY_SERIES",
                )
            )
            continue
        if event.available_at > cutoff:
            audit.append(
                CapacityCalculationInput(
                    "EVENT",
                    event.id,
                    event.source_id,
                    event.revision_number,
                    False,
                    "NOT_AVAILABLE_AT_AS_OF",
                )
            )
            continue
        if event.source_id not in event_sources:
            audit.append(
                CapacityCalculationInput(
                    "EVENT",
                    event.id,
                    event.source_id,
                    event.revision_number,
                    False,
                    "SOURCE_NOT_ALLOWED_BY_POLICY",
                )
            )
            continue
        if event.status is CapacityEventStatus.COMPLETED and (
            event.actual_effective_date is None
            or event.actual_effective_date > target_date
        ):
            audit.append(
                CapacityCalculationInput(
                    "EVENT",
                    event.id,
                    event.source_id,
                    event.revision_number,
                    False,
                    "AFTER_TARGET_DATE",
                )
            )
            continue
        event_candidates.append(event)
    # PIT filtering occurs before supersession/revision selection.
    by_canonical: dict[str, list[CapacityEvent]] = {}
    for event in event_candidates:
        by_canonical.setdefault(event.canonical_event_id, []).append(event)
    selected_events: list[CapacityEvent] = []
    excluded_ids: set[int] = set()
    for canonical_id, rows in by_canonical.items():
        source_heads: list[CapacityEvent] = []
        for source_id in {row.source_id for row in rows}:
            source_rows = [row for row in rows if row.source_id == source_id]
            superseded = {
                row.supersedes_event_revision_id
                for row in source_rows
                if row.supersedes_event_revision_id
            }
            leaves = [row for row in source_rows if row.id not in superseded]
            if len(leaves) != 1:
                raise DomainValidationError(
                    f"Capacity event revision lineage is ambiguous for {canonical_id}."
                )
            source_heads.append(leaves[0])
            for revision in source_rows:
                if revision.id == leaves[0].id:
                    continue
                if revision.id is not None:
                    excluded_ids.add(revision.id)
                audit.append(
                    CapacityCalculationInput(
                        "EVENT",
                        revision.id,
                        revision.source_id,
                        revision.revision_number,
                        False,
                        "SUPERSEDED_REVISION",
                    )
                )
        if len(source_heads) > 1:
            if (
                source_policy.event_source_mode
                is not CapacitySourceMode.EXPLICIT_ALLOWLIST
                or source_policy.canonical_event_policy
                != "SOURCE_PRIORITY_THEN_REVISION"
            ):
                raise DomainValidationError(
                    f"Cross-source event evidence is ambiguous for {canonical_id}."
                )
            priorities = {
                source_id: index
                for index, source_id in enumerate(source_policy.event_source_ids)
            }
            source_heads.sort(
                key=lambda row: (
                    priorities.get(row.source_id, len(priorities)),
                    -row.revision_number,
                    -(row.id or 0),
                )
            )
            winner = source_heads[0]
            for excluded in source_heads[1:]:
                if excluded.id is not None:
                    excluded_ids.add(excluded.id)
                    audit.append(
                        CapacityCalculationInput(
                            "EVENT",
                            excluded.id,
                            excluded.source_id,
                            excluded.revision_number,
                            False,
                            "LOWER_PRIORITY_SOURCE_EVIDENCE",
                        )
                    )
        else:
            winner = source_heads[0]
        selected_events.append(winner)
        excluded_ids.update(
            row.id for row in rows if row.id != winner.id and row.id is not None
        )
    selected_events.sort(
        key=lambda event: (
            event.actual_effective_date or date.min,
            event.event_sequence if event.event_sequence is not None else -1,
            event.canonical_event_id,
            event.id or 0,
        )
    )
    same_date: dict[date, list[CapacityEvent]] = {}
    for event in selected_events:
        same_date.setdefault(event.actual_effective_date or date.min, []).append(event)
    for period_events in same_date.values():
        state_changers = [
            event
            for event in period_events
            if event.status is CapacityEventStatus.COMPLETED
            and event.event_type is not CapacityEventType.CAPACITY_CORRECTION
        ]
        sequences = [event.event_sequence for event in state_changers]
        if len(state_changers) > 1 and (
            any(value is None for value in sequences)
            or len(set(sequences)) != len(sequences)
        ):
            raise DomainValidationError(
                "Same-date capacity events require unique event_sequence values."
            )

    active = selected_baseline.value
    suspended: dict[int, Decimal] = {}
    reasons: list[str] = []
    with localcontext() as context:
        context.prec = 80
        for event in selected_events:
            if event.id in excluded_ids:
                audit.append(
                    CapacityCalculationInput(
                        "EVENT",
                        event.id,
                        event.source_id,
                        event.revision_number,
                        False,
                        "SUPERSEDED_REVISION",
                    )
                )
                continue
            if event.status is not CapacityEventStatus.COMPLETED:
                audit.append(
                    CapacityCalculationInput(
                        "EVENT",
                        event.id,
                        event.source_id,
                        event.revision_number,
                        False,
                        "EVENT_NOT_COMPLETED",
                    )
                )
                continue
            if event.event_type is CapacityEventType.CAPACITY_CORRECTION:
                audit.append(
                    CapacityCalculationInput(
                        "EVENT",
                        event.id,
                        event.source_id,
                        event.revision_number,
                        False,
                        "CORRECTION_RECORD",
                    )
                )
                continue
            if event.capacity_delta is None:
                reasons.append("UNKNOWN_EVENT_QUANTITY")
                audit.append(
                    CapacityCalculationInput(
                        "EVENT",
                        event.id,
                        event.source_id,
                        event.revision_number,
                        False,
                        "UNKNOWN_EVENT_QUANTITY",
                    )
                )
                continue
            amount = event.capacity_delta
            if event.event_type in {
                CapacityEventType.CAPACITY_ADDITION,
                CapacityEventType.CAPACITY_EXPANSION,
            }:
                if event.direction is not CapacityDirection.ADD:
                    raise DomainValidationError(
                        "Addition/expansion events require ADD direction."
                    )
                active += amount
            elif event.event_type in {
                CapacityEventType.CAPACITY_RETIREMENT,
                CapacityEventType.CAPACITY_REDUCTION,
            }:
                if event.direction is not CapacityDirection.REMOVE or amount > active:
                    raise DomainValidationError(
                        "Permanent capacity removal exceeds active capacity."
                    )
                active -= amount
            elif event.event_type is CapacityEventType.CAPACITY_SUSPENSION:
                if (
                    event.direction is not CapacityDirection.REMOVE
                    or amount <= 0
                    or amount > active
                ):
                    raise DomainValidationError(
                        "Suspension must remove positive available capacity."
                    )
                active -= amount
                suspended[event.id or 0] = amount
            elif event.event_type is CapacityEventType.CAPACITY_RESTART:
                if (
                    event.direction is not CapacityDirection.ADD
                    or event.reverses_event_id not in suspended
                ):
                    raise DomainValidationError(
                        "Restart must refer to outstanding suspension capacity."
                    )
                suspended_balance = suspended[event.reverses_event_id]
                if amount <= 0 or amount > suspended_balance:
                    raise DomainValidationError(
                        "Restart exceeds its suspension balance."
                    )
                suspended[event.reverses_event_id] = suspended_balance - amount
                active += amount
            if active < 0 or any(value < 0 for value in suspended.values()):
                raise DomainValidationError(
                    "Capacity event sequence produced a negative balance."
                )
            audit.append(
                CapacityCalculationInput(
                    "EVENT",
                    event.id,
                    event.source_id,
                    event.revision_number,
                    True,
                    running_active_capacity=active,
                    running_suspended_capacity=sum(suspended.values(), Decimal(0)),
                )
            )

    status = CapacityStatus.PARTIAL if reasons else CapacityStatus.AVAILABLE
    result_value = None if reasons else active
    return FacilityCapacitySnapshot(
        facility_id,
        product_process_code,
        metric,
        unit_code,
        currency_code,
        target_date,
        cutoff,
        source_policy.id or 0,
        policy_hash,
        calculation_version,
        status,
        result_value,
        tuple(audit),
        calculated_at=calculated_at,
        unavailable_reasons=tuple(reasons),
    )


def aggregate_capacity_snapshots(
    *,
    scope_id: int,
    requested_facility_ids: tuple[int, ...],
    snapshots: tuple[FacilityCapacitySnapshot, ...],
    excluded_reasons: dict[int, str],
    provenance: dict[int, tuple[tuple[tuple[str, int], ...], int | None]] | None = None,
) -> FacilityCapacityAggregate:
    """Aggregate explicit unique requested facilities; preserve excluded members."""
    manifest, digest = requested_member_manifest(requested_facility_ids)
    if not requested_facility_ids:
        return FacilityCapacityAggregate(
            scope_id,
            CapacityStatus.UNAVAILABLE,
            None,
            0,
            "EMPTY_REQUESTED_SET",
            0,
            manifest,
            digest,
            (),
        )
    by_facility = {snapshot.facility_id: snapshot for snapshot in snapshots}
    provenance = provenance or {}
    if len(by_facility) != len(snapshots):
        raise DomainValidationError(
            "Duplicate facility snapshots are not allowed in a roll-up."
        )
    members: list[CapacityAggregateMember] = []
    contributions: list[Decimal] = []
    for facility_id in requested_facility_ids:
        snapshot = by_facility.get(facility_id)
        if (
            snapshot is None
            or snapshot.value is None
            or snapshot.status not in {CapacityStatus.AVAILABLE, CapacityStatus.PARTIAL}
        ):
            reason = excluded_reasons.get(facility_id, "NO_ELIGIBLE_SNAPSHOT")
            members.append(
                CapacityAggregateMember(
                    facility_id,
                    AggregateMembershipStatus.EXCLUDED,
                    reason,
                    snapshot.id if snapshot else None,
                    None,
                    provenance.get(facility_id, ((), None))[0],
                    provenance.get(facility_id, ((), None))[1],
                    snapshot.unit_code if snapshot else None,
                    (snapshot.currency_code or "") if snapshot else None,
                )
            )
            continue
        members.append(
            CapacityAggregateMember(
                facility_id,
                AggregateMembershipStatus.INCLUDED,
                None,
                snapshot.id,
                snapshot.value,
                provenance.get(facility_id, ((), None))[0],
                provenance.get(facility_id, ((), None))[1],
                snapshot.unit_code,
                snapshot.currency_code or "",
            )
        )
        contributions.append(snapshot.value)
    if not contributions:
        return FacilityCapacityAggregate(
            scope_id,
            CapacityStatus.UNAVAILABLE,
            None,
            0,
            "NO_ELIGIBLE_CONTRIBUTORS",
            len(requested_facility_ids),
            manifest,
            digest,
            tuple(members),
        )
    with localcontext() as context:
        context.prec = 80
        value = sum(contributions, Decimal(0))
    status = (
        CapacityStatus.PARTIAL
        if len(contributions) != len(requested_facility_ids)
        else CapacityStatus.AVAILABLE
    )
    return FacilityCapacityAggregate(
        scope_id,
        status,
        value,
        len(contributions),
        None,
        len(requested_facility_ids),
        manifest,
        digest,
        tuple(members),
    )
