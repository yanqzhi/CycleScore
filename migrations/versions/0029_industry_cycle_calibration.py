"""Add append-only Sprint 21 cycle calibration audit tables."""

import sqlalchemy as sa
from alembic import op

revision = "0029_industry_cycle_calibration"
down_revision = "0028_industry_cycle_analysis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "industry_cycle_calibration_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("industry_id", sa.Integer(), nullable=False),
        sa.Column("aggregate_region_code", sa.String(64), nullable=False),
        sa.Column("target_period_end", sa.Date(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("calculation_version", sa.Integer(), nullable=False),
        sa.Column("request_snapshot", sa.JSON(), nullable=False),
        sa.Column("selected_candidate_index", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "industry_id > 0", name="cycle_calibration_industry_positive"
        ),
        sa.CheckConstraint(
            "calculation_version > 0", name="cycle_calibration_version_positive"
        ),
        sa.CheckConstraint(
            "selected_candidate_index IS NULL", name="cycle_calibration_no_auto_select"
        ),
        sa.ForeignKeyConstraint(
            ["industry_id"], ["industries.id"], ondelete="RESTRICT"
        ),
    )
    op.create_index(
        "ix_cycle_calibration_lookup",
        "industry_cycle_calibration_runs",
        ["industry_id", "aggregate_region_code", "target_period_end", "as_of"],
    )
    op.create_table(
        "industry_cycle_calibration_candidates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("candidate_index", sa.Integer(), nullable=False),
        sa.Column("minimum_coverage", sa.Numeric(20, 12), nullable=False),
        sa.Column("minimum_evidence_coverage", sa.Numeric(20, 12), nullable=False),
        sa.Column("confirmation_periods", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "candidate_index >= 0", name="cycle_calibration_candidate_index"
        ),
        sa.CheckConstraint(
            "minimum_coverage BETWEEN 0 AND 1",
            name="cycle_calibration_candidate_coverage",
        ),
        sa.CheckConstraint(
            "minimum_evidence_coverage BETWEEN 0 AND 1",
            name="cycle_calibration_candidate_evidence",
        ),
        sa.CheckConstraint(
            "confirmation_periods >= 2", name="cycle_calibration_candidate_confirmation"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["industry_cycle_calibration_runs.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "run_id", "candidate_index", name="uq_cycle_calibration_candidate"
        ),
    )
    op.create_table(
        "industry_cycle_calibration_folds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("candidate_index", sa.Integer(), nullable=False),
        sa.Column("fold_index", sa.Integer(), nullable=False),
        sa.Column("training_start", sa.Date(), nullable=False),
        sa.Column("training_end", sa.Date(), nullable=False),
        sa.Column("validation_start", sa.Date(), nullable=False),
        sa.Column("validation_end", sa.Date(), nullable=False),
        sa.Column("training_period_count", sa.Integer(), nullable=False),
        sa.Column("validation_period_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("training_gate_pass_rate", sa.Numeric(20, 12)),
        sa.Column("validation_gate_pass_rate", sa.Numeric(20, 12)),
        sa.Column("validation_confirmed_share", sa.Numeric(20, 12)),
        sa.Column("phase_counts", sa.JSON(), nullable=False),
        sa.Column("transition_counts", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "candidate_index >= 0 AND fold_index >= 0",
            name="cycle_calibration_fold_indexes",
        ),
        sa.CheckConstraint(
            "status IN ('AVAILABLE','INSUFFICIENT_SAMPLE')",
            name="cycle_calibration_fold_status",
        ),
        sa.CheckConstraint(
            "training_gate_pass_rate IS NULL OR "
            "training_gate_pass_rate BETWEEN 0 AND 1",
            name="cycle_calibration_training_rate",
        ),
        sa.CheckConstraint(
            "validation_gate_pass_rate IS NULL OR "
            "validation_gate_pass_rate BETWEEN 0 AND 1",
            name="cycle_calibration_validation_rate",
        ),
        sa.CheckConstraint(
            "validation_confirmed_share IS NULL OR "
            "validation_confirmed_share BETWEEN 0 AND 1",
            name="cycle_calibration_confirmed_rate",
        ),
        sa.CheckConstraint(
            "training_end < validation_start", name="cycle_calibration_fold_separation"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["industry_cycle_calibration_runs.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "run_id", "candidate_index", "fold_index", name="uq_cycle_calibration_fold"
        ),
    )
    op.create_table(
        "industry_cycle_calibration_inputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.Integer(), nullable=False),
        sa.Column("target_period_end", sa.Date(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cohort_signature", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Integer()),
        sa.Column("phase", sa.String(24), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("coverage", sa.Numeric(8, 7)),
        sa.Column("evidence_coverage", sa.Numeric(8, 7), nullable=False),
        sa.Column("persistence_periods", sa.Integer(), nullable=False),
        sa.Column("included", sa.Boolean(), nullable=False),
        sa.Column("exclusion_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(included = 1 AND exclusion_reason IS NULL) OR "
            "(included = 0 AND exclusion_reason IS NOT NULL "
            "AND length(trim(exclusion_reason)) > 0)",
            name="cycle_calibration_input_reason",
        ),
        sa.CheckConstraint(
            "coverage IS NULL OR coverage BETWEEN 0 AND 1",
            name="cycle_calibration_input_coverage",
        ),
        sa.CheckConstraint(
            "evidence_coverage BETWEEN 0 AND 1", name="cycle_calibration_input_evidence"
        ),
        sa.CheckConstraint(
            "persistence_periods >= 0", name="cycle_calibration_input_persistence"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["industry_cycle_calibration_runs.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["industry_cycle_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("run_id", "snapshot_id", name="uq_cycle_calibration_input"),
    )
    op.create_index(
        "ix_cycle_calibration_input_period",
        "industry_cycle_calibration_inputs",
        ["run_id", "target_period_end", "snapshot_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_cycle_calibration_input_period",
        table_name="industry_cycle_calibration_inputs",
    )
    op.drop_table("industry_cycle_calibration_inputs")
    op.drop_table("industry_cycle_calibration_folds")
    op.drop_table("industry_cycle_calibration_candidates")
    op.drop_index(
        "ix_cycle_calibration_lookup", table_name="industry_cycle_calibration_runs"
    )
    op.drop_table("industry_cycle_calibration_runs")
