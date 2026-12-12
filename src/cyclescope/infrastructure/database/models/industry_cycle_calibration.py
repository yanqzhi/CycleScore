"""Append-only persistence for Sprint 21 calibration review artifacts."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from cyclescope.infrastructure.database.base import Base, TimestampMixin


class IndustryCycleCalibrationRunModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_calibration_runs"
    __table_args__ = (
        CheckConstraint("industry_id > 0", name="cycle_calibration_industry_positive"),
        CheckConstraint(
            "calculation_version > 0", name="cycle_calibration_version_positive"
        ),
        CheckConstraint(
            "selected_candidate_index IS NULL", name="cycle_calibration_no_auto_select"
        ),
        Index(
            "ix_cycle_calibration_lookup",
            "industry_id",
            "aggregate_region_code",
            "target_period_end",
            "as_of",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    industry_id: Mapped[int] = mapped_column(Integer, nullable=False)
    aggregate_region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    target_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calculation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    request_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    selected_candidate_index: Mapped[int | None] = mapped_column(Integer)


class IndustryCycleCalibrationCandidateModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_calibration_candidates"
    __table_args__ = (
        CheckConstraint(
            "candidate_index >= 0", name="cycle_calibration_candidate_index"
        ),
        CheckConstraint(
            "minimum_coverage BETWEEN 0 AND 1",
            name="cycle_calibration_candidate_coverage",
        ),
        CheckConstraint(
            "minimum_evidence_coverage BETWEEN 0 AND 1",
            name="cycle_calibration_candidate_evidence",
        ),
        CheckConstraint(
            "confirmation_periods >= 2", name="cycle_calibration_candidate_confirmation"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_calibration_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    candidate_index: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_coverage: Mapped[Decimal] = mapped_column(Numeric(20, 12), nullable=False)
    minimum_evidence_coverage: Mapped[Decimal] = mapped_column(
        Numeric(20, 12), nullable=False
    )
    confirmation_periods: Mapped[int] = mapped_column(Integer, nullable=False)


class IndustryCycleCalibrationFoldModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_calibration_folds"
    __table_args__ = (
        CheckConstraint(
            "candidate_index >= 0 AND fold_index >= 0",
            name="cycle_calibration_fold_indexes",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE','INSUFFICIENT_SAMPLE')",
            name="cycle_calibration_fold_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_calibration_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    candidate_index: Mapped[int] = mapped_column(Integer, nullable=False)
    fold_index: Mapped[int] = mapped_column(Integer, nullable=False)
    training_start: Mapped[date] = mapped_column(Date, nullable=False)
    training_end: Mapped[date] = mapped_column(Date, nullable=False)
    validation_start: Mapped[date] = mapped_column(Date, nullable=False)
    validation_end: Mapped[date] = mapped_column(Date, nullable=False)
    training_period_count: Mapped[int] = mapped_column(Integer, nullable=False)
    validation_period_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    training_gate_pass_rate: Mapped[Decimal | None] = mapped_column(Numeric(20, 12))
    validation_gate_pass_rate: Mapped[Decimal | None] = mapped_column(Numeric(20, 12))
    validation_confirmed_share: Mapped[Decimal | None] = mapped_column(Numeric(20, 12))
    phase_counts: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    transition_counts: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, nullable=False
    )


class IndustryCycleCalibrationInputModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_calibration_inputs"
    __table_args__ = (
        CheckConstraint(
            "(included = 1 AND exclusion_reason IS NULL) OR "
            "(included = 0 AND exclusion_reason IS NOT NULL "
            "AND length(trim(exclusion_reason)) > 0)",
            name="cycle_calibration_input_reason",
        ),
        CheckConstraint(
            "coverage IS NULL OR coverage BETWEEN 0 AND 1",
            name="cycle_calibration_input_coverage",
        ),
        CheckConstraint(
            "evidence_coverage BETWEEN 0 AND 1", name="cycle_calibration_input_evidence"
        ),
        CheckConstraint(
            "persistence_periods >= 0", name="cycle_calibration_input_persistence"
        ),
        Index(
            "ix_cycle_calibration_input_period",
            "run_id",
            "target_period_end",
            "snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_calibration_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    target_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    cohort_signature: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(24), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(8, 7))
    evidence_coverage: Mapped[Decimal] = mapped_column(Numeric(8, 7), nullable=False)
    persistence_periods: Mapped[int] = mapped_column(Integer, nullable=False)
    included: Mapped[bool] = mapped_column(Boolean, nullable=False)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)
