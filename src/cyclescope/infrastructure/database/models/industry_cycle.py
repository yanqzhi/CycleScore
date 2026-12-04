"""Append-only Industry Cycle Analysis persistence models."""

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from cyclescope.infrastructure.database.base import Base, TimestampMixin


class IndustryCycleSnapshotModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_snapshots"
    __table_args__ = (
        CheckConstraint("industry_id > 0", name="industry_cycle_industry_positive"),
        CheckConstraint("config_version > 0", name="industry_cycle_config_version"),
        CheckConstraint(
            "calculation_version > 0", name="industry_cycle_calculation_version"
        ),
        CheckConstraint(
            "transition_policy_version > 0",
            name="industry_cycle_transition_policy_version",
        ),
        CheckConstraint(
            "persistence_periods >= 0", name="industry_cycle_persistence_nonnegative"
        ),
        CheckConstraint(
            "coverage IS NULL OR coverage BETWEEN 0 AND 1",
            name="industry_cycle_coverage",
        ),
        CheckConstraint(
            "evidence_coverage BETWEEN 0 AND 1",
            name="industry_cycle_evidence_coverage",
        ),
        CheckConstraint("confidence IS NULL", name="industry_cycle_v1_confidence_null"),
        CheckConstraint(
            "phase IN ('UNKNOWN','CONTRACTION','TROUGH','EARLY_RECOVERY',"
            "'EXPANSION','PEAK')",
            name="industry_cycle_phase",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE','PARTIAL','INSUFFICIENT_DATA')",
            name="industry_cycle_status",
        ),
        CheckConstraint(
            "confirmation IN ('CONFIRMED','TENTATIVE','UNKNOWN')",
            name="industry_cycle_confirmation",
        ),
        CheckConstraint(
            "transition IN ('NONE','CONFIRMED','TENTATIVE','UNKNOWN')",
            name="industry_cycle_transition",
        ),
        CheckConstraint(
            "direction IN ('IMPROVING','DETERIORATING','STABLE','UNKNOWN')",
            name="industry_cycle_direction",
        ),
        CheckConstraint(
            "(phase = 'UNKNOWN' AND confirmation = 'UNKNOWN') OR "
            "(phase != 'UNKNOWN' AND confirmation IN ('CONFIRMED','TENTATIVE'))",
            name="industry_cycle_phase_confirmation_consistency",
        ),
        Index(
            "ix_industry_cycle_lookup",
            "industry_id",
            "aggregate_region_code",
            "target_period_end",
            "as_of",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    industry_id: Mapped[int] = mapped_column(
        ForeignKey("industries.id", ondelete="RESTRICT"), nullable=False
    )
    sub_industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("sub_industries.id", ondelete="RESTRICT")
    )
    aggregate_region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="RESTRICT")
    )
    aggregate_region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT")
    )
    unit_code: Mapped[str | None] = mapped_column(String(24))
    currency_code: Mapped[str | None] = mapped_column(String(3))
    target_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    phase: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_phase: Mapped[str | None] = mapped_column(String(24))
    confirmation: Mapped[str] = mapped_column(String(16), nullable=False)
    transition: Mapped[str] = mapped_column(String(16), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    persistence_periods: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(8, 7))
    evidence_coverage: Mapped[Decimal] = mapped_column(Numeric(8, 7), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(8, 7))
    config_version: Mapped[int] = mapped_column(Integer, nullable=False)
    calculation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    transition_policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    config_snapshot: Mapped[dict[str, str | int]] = mapped_column(JSON, nullable=False)
    components_snapshot: Mapped[list[dict[str, str | bool | None]]] = mapped_column(
        JSON, nullable=False
    )
    unavailable_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    validation_warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class IndustryCycleInputModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_inputs"
    __table_args__ = (
        CheckConstraint(
            "(supply_demand_snapshot_id IS NOT NULL AND aggregate_id IS NULL "
            "AND inventory_snapshot_id IS NULL) OR "
            "(supply_demand_snapshot_id IS NULL AND aggregate_id IS NOT NULL "
            "AND inventory_snapshot_id IS NULL) OR "
            "(supply_demand_snapshot_id IS NULL AND aggregate_id IS NULL "
            "AND inventory_snapshot_id IS NOT NULL)",
            name="industry_cycle_input_exactly_one_source",
        ),
        CheckConstraint(
            "coverage IS NULL OR coverage BETWEEN 0 AND 1",
            name="industry_cycle_input_coverage",
        ),
        CheckConstraint(
            "(included = 1 AND exclusion_reason IS NULL) OR "
            "(included = 0 AND exclusion_reason IS NOT NULL "
            "AND length(trim(exclusion_reason)) > 0)",
            name="industry_cycle_input_exclusion_reason",
        ),
        Index("ix_industry_cycle_inputs_supply_demand", "supply_demand_snapshot_id"),
        Index("ix_industry_cycle_inputs_aggregate", "aggregate_id"),
        Index("ix_industry_cycle_inputs_inventory", "inventory_snapshot_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    supply_demand_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("industry_supply_demand_snapshots.id", ondelete="RESTRICT")
    )
    aggregate_id: Mapped[int | None] = mapped_column(
        ForeignKey("industry_signal_aggregates.id", ondelete="RESTRICT")
    )
    inventory_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("industry_inventory_snapshots.id", ondelete="RESTRICT")
    )
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT")
    )
    unit_code: Mapped[str | None] = mapped_column(String(24))
    currency_code: Mapped[str | None] = mapped_column(String(3))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    contributing_regions: Mapped[list[dict[str, int | str]]] = mapped_column(
        JSON, nullable=False
    )
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(8, 7))
    included: Mapped[bool] = mapped_column(Boolean, nullable=False)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)


class IndustryCycleScopeModel(TimestampMixin, Base):
    __tablename__ = "industry_cycle_scopes"
    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "region_id",
            "scope_role",
            name="uq_industry_cycle_scope",
        ),
        CheckConstraint(
            "scope_role IN ('REQUESTED','CONTRIBUTING')",
            name="industry_cycle_scope_role",
        ),
        Index(
            "ix_industry_cycle_scopes_order",
            "snapshot_id",
            "scope_role",
            "region_code",
            "region_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("industry_cycle_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    region_id: Mapped[int] = mapped_column(
        ForeignKey("regions.id", ondelete="RESTRICT"), nullable=False
    )
    region_code: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_role: Mapped[str] = mapped_column(String(16), nullable=False)
