"""SQLAlchemy append-only adapter for Sprint 21 calibration reports."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleDirection,
    IndustryCyclePhase,
)
from cyclescope.domain.entities.industry_cycle_calibration import (
    CalibrationCandidate,
    CalibrationFoldResult,
    CalibrationFoldStatus,
    CalibrationInput,
    IndustryCycleCalibrationRequest,
    IndustryCycleCalibrationRun,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.repositories.contracts import IndustryCycleCalibrationRepository
from cyclescope.infrastructure.database.models.industry_cycle_calibration import (
    IndustryCycleCalibrationCandidateModel,
    IndustryCycleCalibrationFoldModel,
    IndustryCycleCalibrationInputModel,
    IndustryCycleCalibrationRunModel,
)


def _request_json(request: IndustryCycleCalibrationRequest) -> dict[str, object]:
    return {
        "industry_id": request.industry_id,
        "aggregate_region_code": request.aggregate_region_code,
        "requested_scope": [
            {"region_id": item[0], "region_code": item[1]}
            for item in request.requested_scope
        ],
        "target_period_end": request.target_period_end.isoformat(),
        "as_of": request.as_of.isoformat(),
        "candidates": [
            {
                "minimum_coverage": str(item.minimum_coverage),
                "minimum_evidence_coverage": str(item.minimum_evidence_coverage),
                "confirmation_periods": item.confirmation_periods,
            }
            for item in request.candidates
        ],
        "fold_count": request.fold_count,
        "validation_periods": request.validation_periods,
        "minimum_training_periods": request.minimum_training_periods,
        "minimum_validation_periods": request.minimum_validation_periods,
        "aggregate_region_id": request.aggregate_region_id,
        "sub_industry_id": request.sub_industry_id,
        "source_id": request.source_id,
    }


class SQLAlchemyIndustryCycleCalibrationRepository(IndustryCycleCalibrationRepository):
    """Append one run and its candidates, folds, and PIT input audit rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, run: IndustryCycleCalibrationRun) -> IndustryCycleCalibrationRun:
        row = IndustryCycleCalibrationRunModel(
            request_hash=run.request_hash,
            industry_id=run.request.industry_id,
            aggregate_region_code=run.request.aggregate_region_code,
            target_period_end=run.request.target_period_end,
            as_of=run.request.as_of.replace(tzinfo=None),
            calculation_version=run.calculation_version,
            request_snapshot=_request_json(run.request),
            selected_candidate_index=None,
        )
        self._session.add(row)
        self._session.flush()
        for index, candidate in enumerate(run.request.candidates):
            self._session.add(
                IndustryCycleCalibrationCandidateModel(
                    run_id=row.id,
                    candidate_index=index,
                    minimum_coverage=candidate.minimum_coverage,
                    minimum_evidence_coverage=candidate.minimum_evidence_coverage,
                    confirmation_periods=candidate.confirmation_periods,
                )
            )
        for fold in run.folds:
            self._session.add(
                IndustryCycleCalibrationFoldModel(
                    run_id=row.id,
                    candidate_index=fold.candidate_index,
                    fold_index=fold.fold_index,
                    training_start=fold.training_start,
                    training_end=fold.training_end,
                    validation_start=fold.validation_start,
                    validation_end=fold.validation_end,
                    training_period_count=fold.training_period_count,
                    validation_period_count=fold.validation_period_count,
                    status=fold.status.value,
                    training_gate_pass_rate=fold.training_gate_pass_rate,
                    validation_gate_pass_rate=fold.validation_gate_pass_rate,
                    validation_confirmed_share=fold.validation_confirmed_share,
                    phase_counts=[
                        {"phase": key, "count": value}
                        for key, value in fold.validation_phase_counts
                    ],
                    transition_counts=[
                        {"direction": key, "count": value}
                        for key, value in fold.validation_transition_counts
                    ],
                )
            )
        for item in run.inputs:
            self._session.add(
                IndustryCycleCalibrationInputModel(
                    run_id=row.id,
                    snapshot_id=item.snapshot_id,
                    target_period_end=item.target_period_end,
                    as_of=item.as_of.replace(tzinfo=None),
                    available_at=item.available_at.replace(tzinfo=None),
                    cohort_signature=item.cohort_signature,
                    source_id=item.source_id,
                    phase=item.phase.value,
                    direction=item.direction.value,
                    coverage=item.coverage,
                    evidence_coverage=item.evidence_coverage,
                    persistence_periods=item.persistence_periods,
                    included=item.included,
                    exclusion_reason=item.exclusion_reason,
                )
            )
        self._session.flush()
        self._session.refresh(row)
        return replace(run, id=row.id)

    def get_by_id(self, run_id: int) -> IndustryCycleCalibrationRun | None:
        row = self._session.get(IndustryCycleCalibrationRunModel, run_id)
        if row is None:
            return None
        request = self._request_from(cast(dict[str, Any], row.request_snapshot))
        candidates = self._session.scalars(
            select(IndustryCycleCalibrationCandidateModel)
            .where(IndustryCycleCalibrationCandidateModel.run_id == run_id)
            .order_by(IndustryCycleCalibrationCandidateModel.candidate_index)
        )
        candidate_rows = list(candidates)
        if tuple(item.candidate_index for item in candidate_rows) != tuple(
            range(len(request.candidates))
        ):
            raise DomainValidationError("Calibration candidate audit is incomplete.")
        fold_rows = self._session.scalars(
            select(IndustryCycleCalibrationFoldModel)
            .where(IndustryCycleCalibrationFoldModel.run_id == run_id)
            .order_by(
                IndustryCycleCalibrationFoldModel.candidate_index,
                IndustryCycleCalibrationFoldModel.fold_index,
            )
        )
        folds = tuple(
            CalibrationFoldResult(
                candidate_index=item.candidate_index,
                fold_index=item.fold_index,
                training_start=item.training_start,
                training_end=item.training_end,
                validation_start=item.validation_start,
                validation_end=item.validation_end,
                training_period_count=item.training_period_count,
                validation_period_count=item.validation_period_count,
                status=CalibrationFoldStatus(item.status),
                training_gate_pass_rate=item.training_gate_pass_rate,
                validation_gate_pass_rate=item.validation_gate_pass_rate,
                validation_confirmed_share=item.validation_confirmed_share,
                validation_phase_counts=tuple(
                    sorted(
                        (str(v["phase"]), int(str(v["count"])))
                        for v in item.phase_counts
                    )
                ),
                validation_transition_counts=tuple(
                    sorted(
                        (str(v["direction"]), int(str(v["count"])))
                        for v in item.transition_counts
                    )
                ),
            )
            for item in fold_rows
        )
        input_rows = self._session.scalars(
            select(IndustryCycleCalibrationInputModel)
            .where(IndustryCycleCalibrationInputModel.run_id == run_id)
            .order_by(
                IndustryCycleCalibrationInputModel.target_period_end,
                IndustryCycleCalibrationInputModel.as_of,
                IndustryCycleCalibrationInputModel.snapshot_id,
            )
        )
        inputs = tuple(
            CalibrationInput(
                snapshot_id=item.snapshot_id,
                target_period_end=item.target_period_end,
                as_of=self._utc(item.as_of),
                available_at=self._utc(item.available_at),
                cohort_signature=item.cohort_signature,
                source_id=item.source_id,
                phase=IndustryCyclePhase(item.phase),
                direction=IndustryCycleDirection(item.direction),
                coverage=item.coverage,
                evidence_coverage=item.evidence_coverage,
                persistence_periods=item.persistence_periods,
                included=item.included,
                exclusion_reason=item.exclusion_reason,
            )
            for item in input_rows
        )
        return IndustryCycleCalibrationRun(
            request=request,
            request_hash=row.request_hash,
            inputs=inputs,
            folds=folds,
            calculation_version=row.calculation_version,
            id=row.id,
        )

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return (
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        )

    @staticmethod
    def _request_from(value: dict[str, Any]) -> IndustryCycleCalibrationRequest:
        return IndustryCycleCalibrationRequest(
            industry_id=int(value["industry_id"]),
            aggregate_region_code=str(value["aggregate_region_code"]),
            requested_scope=tuple(
                sorted(
                    (int(item["region_id"]), str(item["region_code"]))
                    for item in value["requested_scope"]
                )
            ),
            target_period_end=date.fromisoformat(str(value["target_period_end"])),
            as_of=datetime.fromisoformat(str(value["as_of"])),
            candidates=tuple(
                CalibrationCandidate(
                    Decimal(str(item["minimum_coverage"])),
                    Decimal(str(item["minimum_evidence_coverage"])),
                    int(item["confirmation_periods"]),
                )
                for item in value["candidates"]
            ),
            fold_count=int(value["fold_count"]),
            validation_periods=int(value["validation_periods"]),
            minimum_training_periods=int(value["minimum_training_periods"]),
            minimum_validation_periods=int(value["minimum_validation_periods"]),
            aggregate_region_id=int(value["aggregate_region_id"])
            if value["aggregate_region_id"] is not None
            else None,
            sub_industry_id=int(value["sub_industry_id"])
            if value["sub_industry_id"] is not None
            else None,
            source_id=int(value["source_id"])
            if value["source_id"] is not None
            else None,
        )
