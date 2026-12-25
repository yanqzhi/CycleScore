"""Sprint 22 Domain, PIT, manifest, and canonical serialization tests."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from cyclescope.domain.entities.facility_capacity import (
    CapacityDirection,
    CapacityEvent,
    CapacityEventStatus,
    CapacityEventType,
    CapacityMetric,
    CapacitySourceMode,
    CapacitySourcePolicy,
    CapacityStatus,
    FacilityCapacitySnapshot,
    canonical_json,
    parse_canonical_json,
    requested_member_manifest,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.services.facility_capacity import (
    aggregate_capacity_snapshots,
    calculate_effective_capacity,
)

AS_OF = datetime(2026, 8, 1, 12, tzinfo=UTC)


def _policy(
    *,
    id: int = 1,
    mode: CapacitySourceMode = CapacitySourceMode.SAME_AS_BASELINE,
    event_sources: tuple[int, ...] = (),
) -> CapacitySourcePolicy:
    return CapacitySourcePolicy(
        "STRICT_PROVIDER",
        1,
        1,
        mode,
        event_sources,
        "HIGHEST_VISIBLE_REVISION",
        1,
        AS_OF,
        id=id,
    )


def _baseline(
    *, source_id: int = 1, value: str = "100", available_at: datetime = AS_OF
) -> object:
    from cyclescope.domain.entities.facility_capacity import CapacityBaseline

    return CapacityBaseline(
        10,
        "STEEL",
        CapacityMetric.EFFECTIVE_CAPACITY,
        "TONNE_PER_YEAR",
        None,
        Decimal(value),
        date(2020, 1, 1),
        source_id,
        1,
        available_at,
        AS_OF,
        id=1,
    )


def _event(
    event_id: int,
    event_type: CapacityEventType,
    *,
    quantity: str,
    source_id: int = 1,
    effective: date = date(2025, 1, 1),
    available_at: datetime = AS_OF,
    sequence: int = 1,
    reverses: int | None = None,
    status: CapacityEventStatus = CapacityEventStatus.COMPLETED,
) -> CapacityEvent:
    direction = (
        CapacityDirection.ADD
        if event_type
        in {
            CapacityEventType.CAPACITY_ADDITION,
            CapacityEventType.CAPACITY_EXPANSION,
            CapacityEventType.CAPACITY_RESTART,
        }
        else CapacityDirection.REMOVE
    )
    return CapacityEvent(
        facility_id=10,
        canonical_event_id=f"evt-{event_id}",
        event_type=event_type,
        status=status,
        product_process_code="STEEL",
        metric=CapacityMetric.EFFECTIVE_CAPACITY,
        unit_code="TONNE_PER_YEAR",
        currency_code=None,
        direction=direction,
        capacity_delta=Decimal(quantity),
        source_id=source_id,
        external_event_id=f"external-{event_id}",
        revision_number=1,
        available_at=available_at,
        collected_at=AS_OF,
        id=event_id,
        actual_effective_date=effective,
        event_sequence=sequence,
        reverses_event_id=reverses,
    )


def _calculate(
    baselines: tuple[object, ...],
    events: tuple[CapacityEvent, ...] = (),
    **kwargs: object,
) -> object:
    return calculate_effective_capacity(
        facility_id=10,
        product_process_code="STEEL",
        metric=CapacityMetric.EFFECTIVE_CAPACITY,
        unit_code="TONNE_PER_YEAR",
        currency_code=None,
        target_date=date(2026, 7, 31),
        as_of=AS_OF,
        source_policy=kwargs.get("policy", _policy()),  # type: ignore[arg-type]
        baselines=baselines,  # type: ignore[arg-type]
        events=events,
    )


def test_requested_manifest_golden_vector_and_empty_fixture() -> None:
    text, digest = requested_member_manifest([10, 2, 1])
    assert text == "1\n2\n10"
    assert digest == "881af7b459033bb64ca9409734a3357fde03846195317a9ac027be16814549db"
    empty_text, empty_digest = requested_member_manifest([])
    assert empty_text == ""
    assert empty_text.encode("ascii") == b""
    assert (
        empty_digest
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


@pytest.mark.parametrize("value", [True, False, 1.0, "1", -1])
def test_requested_manifest_rejects_non_exact_or_negative_ids(value: object) -> None:
    with pytest.raises(DomainValidationError):
        requested_member_manifest([value])  # type: ignore[list-item]


def test_requested_manifest_rejects_duplicate_ids() -> None:
    with pytest.raises(DomainValidationError, match="duplicates"):
        requested_member_manifest([1, 1])


def test_cjson_one_golden_vector() -> None:
    text, encoded, digest = canonical_json(
        {
            "a": ["x", True, None],
            "name": "東京",
            "nested": {"control": "line\n", "weight": "0.25"},
        }
    )
    expected = (
        '{"a":["x",true,null],"name":"東京",'
        '"nested":{"control":"line\\u000a","weight":"0.25"}}'
    )
    assert text == expected
    assert encoded.hex() == (
        "7b2261223a5b2278222c747275652c6e756c6c5d2c226e616d65223a22"
        "e69db1e4baac222c226e6573746564223a7b22636f6e74726f6c223a22"
        "6c696e655c7530303061222c22776569676874223a22302e3235227d7d"
    )
    assert digest == "459ba79e833b30f155501ffd9fe6ff1533ef8d64d4f16e3f467677ae5964124e"


def test_cjson_control_boundary_literal() -> None:
    text, encoded, digest = canonical_json(
        {"controls": "".join(chr(i) for i in range(32))}
    )
    expected = '{"controls":"' + "".join(f"\\u{i:04x}" for i in range(32)) + '"}'
    assert text == expected
    assert encoded.hex() == (
        "7b22636f6e74726f6c73223a225c75303030305c75303030315c7530303032"
        "5c75303030335c75303030345c75303030355c75303030365c7530303037"
        "5c75303030385c75303030395c75303030615c75303030625c7530303063"
        "5c75303030645c75303030655c75303030665c75303031305c7530303131"
        "5c75303031325c75303031335c75303031345c75303031355c7530303136"
        "5c75303031375c75303031385c75303031395c75303031615c7530303162"
        "5c75303031635c75303031645c75303031655c7530303166227d"
    )
    assert digest == "776929ecf2835c953b1f81c01b7132c0d521bb727dccacc177ac02fda13f2b70"


@pytest.mark.parametrize(
    "text",
    [
        '{"a":true,"a":false}',
        '{"a":1}',
        '{"name":"é"}',
        '{ "a":true}',
        "[true]",
    ],
)
def test_cjson_parser_rejects_noncanonical_or_invalid_payload(text: str) -> None:
    with pytest.raises(DomainValidationError):
        parse_canonical_json(text)


def test_cjson_round_trip_is_exact() -> None:
    value = {"é": "Å", "sources": ["1", "2"]}
    text, _, _ = canonical_json(value)
    assert parse_canonical_json(text) == value


def test_capacity_baseline_addition_and_point_in_time_filtering() -> None:
    future_known = _event(
        2,
        CapacityEventType.CAPACITY_ADDITION,
        quantity="50",
        available_at=datetime(2026, 8, 1, 12, 0, 1, tzinfo=UTC),
    )
    result = _calculate(
        (_baseline(),),
        (_event(1, CapacityEventType.CAPACITY_ADDITION, quantity="25"), future_known),
    )
    assert result.status is CapacityStatus.AVAILABLE  # type: ignore[attr-defined]
    assert result.value == Decimal("125")  # type: ignore[attr-defined]
    assert any(
        item.record_id == 2
        and item.included is False
        and item.reason == "NOT_AVAILABLE_AT_AS_OF"
        for item in result.inputs  # type: ignore[attr-defined]
    )


def test_same_source_policy_filters_cross_source_event_and_honors_allowlist() -> None:
    event = _event(1, CapacityEventType.CAPACITY_ADDITION, quantity="10", source_id=2)
    strict = _calculate((_baseline(),), (event,))
    assert strict.value == Decimal("100")  # type: ignore[attr-defined]
    allowlisted = _calculate(
        (_baseline(),),
        (event,),
        policy=_policy(mode=CapacitySourceMode.EXPLICIT_ALLOWLIST, event_sources=(2,)),
    )
    assert allowlisted.value == Decimal("110")  # type: ignore[attr-defined]


def test_cross_source_canonical_duplicate_uses_policy_priority_not_sum() -> None:
    preferred = replace(
        _event(31, CapacityEventType.CAPACITY_ADDITION, quantity="7", source_id=3),
        canonical_event_id="same-project",
    )
    secondary = replace(
        _event(30, CapacityEventType.CAPACITY_ADDITION, quantity="19", source_id=2),
        canonical_event_id="same-project",
    )
    policy = CapacitySourcePolicy(
        "SOURCE_PRIORITY",
        1,
        1,
        CapacitySourceMode.EXPLICIT_ALLOWLIST,
        (3, 2),
        "SOURCE_PRIORITY_THEN_REVISION",
        1,
        AS_OF,
        id=2,
    )
    result = _calculate((_baseline(),), (secondary, preferred), policy=policy)
    assert result.value == Decimal("107")  # type: ignore[attr-defined]
    assert any(
        item.record_id == secondary.id
        and item.included is False
        and item.reason == "LOWER_PRIORITY_SOURCE_EVIDENCE"
        for item in result.inputs  # type: ignore[attr-defined]
    )


def test_unknown_event_quantity_is_partial_without_fabricating_zero() -> None:
    event = replace(
        _event(8, CapacityEventType.CAPACITY_ADDITION, quantity="2"),
        capacity_delta=None,
    )
    result = _calculate((_baseline(),), (event,))
    assert result.status is CapacityStatus.PARTIAL  # type: ignore[attr-defined]
    assert result.value is None  # type: ignore[attr-defined]
    assert result.unavailable_reasons == ("UNKNOWN_EVENT_QUANTITY",)  # type: ignore[attr-defined]


def test_capacity_unit_and_event_direction_contracts_are_strict() -> None:
    with pytest.raises(DomainValidationError, match="Physical capacity units"):
        replace(_baseline(), currency_code="USD")
    with pytest.raises(DomainValidationError, match="direction conflicts"):
        replace(
            _event(9, CapacityEventType.CAPACITY_ADDITION, quantity="1"),
            direction=CapacityDirection.REMOVE,
        )


def test_suspension_and_partial_restart_are_tracked_by_origin() -> None:
    suspend = _event(
        1, CapacityEventType.CAPACITY_SUSPENSION, quantity="20", sequence=1
    )
    restart = _event(
        2, CapacityEventType.CAPACITY_RESTART, quantity="5", sequence=2, reverses=1
    )
    result = _calculate((_baseline(),), (suspend, restart))
    assert result.value == Decimal("85")  # type: ignore[attr-defined]


def test_event_sequence_rejects_restart_overdraw_and_same_date_ambiguity() -> None:
    suspend = _event(
        1, CapacityEventType.CAPACITY_SUSPENSION, quantity="20", sequence=1
    )
    restart = _event(
        2, CapacityEventType.CAPACITY_RESTART, quantity="25", sequence=2, reverses=1
    )
    with pytest.raises(DomainValidationError, match="Restart exceeds"):
        _calculate((_baseline(),), (suspend, restart))
    first = _event(3, CapacityEventType.CAPACITY_ADDITION, quantity="1", sequence=1)
    second = _event(4, CapacityEventType.CAPACITY_ADDITION, quantity="1", sequence=1)
    with pytest.raises(DomainValidationError, match="event_sequence"):
        _calculate((_baseline(),), (first, second))


def test_missing_baseline_is_unavailable_not_zero() -> None:
    result = _calculate(())
    assert result.status is CapacityStatus.UNAVAILABLE  # type: ignore[attr-defined]
    assert result.value is None  # type: ignore[attr-defined]
    assert "NO_ELIGIBLE_BASELINE" in result.unavailable_reasons  # type: ignore[attr-defined]


def test_invalid_target_date_and_future_date_raise_domain_error() -> None:
    for target in (datetime(2026, 7, 1, tzinfo=UTC), "2026-07-01"):
        with pytest.raises(DomainValidationError):
            calculate_effective_capacity(
                facility_id=10,
                product_process_code="STEEL",
                metric=CapacityMetric.EFFECTIVE_CAPACITY,
                unit_code="TONNE_PER_YEAR",
                currency_code=None,
                target_date=target,  # type: ignore[arg-type]
                as_of=AS_OF,
                source_policy=_policy(),
                baselines=(),
                events=(),
            )
    with pytest.raises(DomainValidationError, match="UTC as_of date"):
        calculate_effective_capacity(
            facility_id=10,
            product_process_code="STEEL",
            metric=CapacityMetric.EFFECTIVE_CAPACITY,
            unit_code="TONNE_PER_YEAR",
            currency_code=None,
            target_date=date(2026, 8, 2),
            as_of=AS_OF,
            source_policy=_policy(),
            baselines=(),
            events=(),
        )


def test_empty_aggregate_is_unavailable_and_nonempty_scope_keeps_exclusions() -> None:
    empty = aggregate_capacity_snapshots(
        scope_id=1, requested_facility_ids=(), snapshots=(), excluded_reasons={}
    )
    assert empty.status is CapacityStatus.UNAVAILABLE
    assert empty.value is None
    assert empty.reason == "EMPTY_REQUESTED_SET"
    assert (
        empty.requested_member_set_sha256
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    snapshot = FacilityCapacitySnapshot(
        10,
        "STEEL",
        CapacityMetric.EFFECTIVE_CAPACITY,
        "TONNE_PER_YEAR",
        None,
        date(2026, 7, 31),
        AS_OF,
        1,
        _policy().payload_sha256 or "",
        1,
        CapacityStatus.AVAILABLE,
        Decimal("9"),
        (),
    )
    aggregate = aggregate_capacity_snapshots(
        scope_id=2,
        requested_facility_ids=(10, 11),
        snapshots=(snapshot,),
        excluded_reasons={11: "NO_ELIGIBLE_SNAPSHOT"},
    )
    assert aggregate.status is CapacityStatus.PARTIAL
    assert aggregate.value == Decimal("9")
    assert [member.facility_id for member in aggregate.members] == [10, 11]
    assert aggregate.members[1].reason_code == "NO_ELIGIBLE_SNAPSHOT"
