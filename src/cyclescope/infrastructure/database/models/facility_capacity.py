"""Sprint 22 additive facility identity and capacity persistence mappings."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from cyclescope.infrastructure.database.base import Base, TimestampMixin


class FacilityModel(TimestampMixin, Base):
    __tablename__ = "facilities"
    id: Mapped[int] = mapped_column(primary_key=True)


class FacilityRevisionModel(TimestampMixin, Base):
    __tablename__ = "facility_revisions"
    __table_args__ = (
        UniqueConstraint("facility_id", "revision_number"),
        UniqueConstraint("id", "facility_id"),
        ForeignKeyConstraint(
            ("supersedes_revision_id", "facility_id"),
            ("facility_revisions.id", "facility_revisions.facility_id"),
            ondelete="RESTRICT",
        ),
        CheckConstraint("revision_number > 0", name="facility_revision_positive"),
        CheckConstraint(
            "length(trim(canonical_name)) > 0", name="facility_revision_name_required"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(64), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    supersedes_revision_id: Mapped[int | None] = mapped_column(Integer)


class FacilityExternalIdentifierModel(TimestampMixin, Base):
    __tablename__ = "facility_external_identifiers"
    __table_args__ = (
        UniqueConstraint("id", "facility_id"),
        UniqueConstraint(
            "source_id", "namespace", "external_facility_id", "revision_number"
        ),
        CheckConstraint(
            "revision_number > 0", name="facility_external_revision_positive"
        ),
        Index(
            "uq_facility_external_active",
            "source_id",
            "namespace",
            "external_facility_id",
            unique=True,
            sqlite_where=__import__("sqlalchemy").text("mapping_status = 'ACTIVE'"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    namespace: Mapped[str] = mapped_column(String(100), nullable=False)
    external_facility_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_reported_name: Mapped[str | None] = mapped_column(String(200))
    first_observed_date: Mapped[datetime | None] = mapped_column(Date)
    last_observed_date: Mapped[datetime | None] = mapped_column(Date)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    mapping_status: Mapped[str] = mapped_column(String(24), nullable=False)


class FacilityCompanyRelationshipModel(TimestampMixin, Base):
    __tablename__ = "facility_company_relationships"
    __table_args__ = (
        UniqueConstraint("id", "facility_id", "company_id"),
        UniqueConstraint("id", "facility_id"),
        UniqueConstraint("facility_id", "company_id", "role", "revision_number"),
        ForeignKeyConstraint(
            ("supersedes_relationship_id", "facility_id"),
            (
                "facility_company_relationships.id",
                "facility_company_relationships.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        CheckConstraint("role IN ('OPERATOR','OWNER')", name="facility_company_role"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="facility_company_effective_interval",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(Date, nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(Date)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_relationship_id: Mapped[int | None] = mapped_column(Integer)


class FacilityClassificationHistoryModel(TimestampMixin, Base):
    __tablename__ = "facility_classification_history"
    __table_args__ = (
        UniqueConstraint("id", "facility_id"),
        UniqueConstraint(
            "id",
            "facility_id",
            "dimension",
            "effective_from",
            "source_id",
            "source_record_key",
        ),
        UniqueConstraint(
            "facility_id",
            "dimension",
            "effective_from",
            "source_id",
            "source_record_key",
            "revision_number",
        ),
        ForeignKeyConstraint(
            (
                "supersedes_revision_id",
                "facility_id",
                "dimension",
                "effective_from",
                "source_id",
                "source_record_key",
            ),
            (
                "facility_classification_history.id",
                "facility_classification_history.facility_id",
                "facility_classification_history.dimension",
                "facility_classification_history.effective_from",
                "facility_classification_history.source_id",
                "facility_classification_history.source_record_key",
            ),
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "dimension IN ('INDUSTRY','SUB_INDUSTRY','REGION')",
            name="facility_classification_dimension",
        ),
        CheckConstraint(
            "status IN ('ACTIVE','RETRACTED')",
            name="facility_classification_status",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="facility_classification_interval",
        ),
        CheckConstraint(
            "(dimension = 'INDUSTRY' AND industry_id IS NOT NULL AND sub_industry_id IS NULL AND region_id IS NULL) OR (dimension = 'SUB_INDUSTRY' AND industry_id IS NOT NULL AND sub_industry_id IS NOT NULL AND region_id IS NULL) OR (dimension = 'REGION' AND industry_id IS NULL AND sub_industry_id IS NULL AND region_id IS NOT NULL AND region_code IS NOT NULL)",  # noqa: E501
            name="facility_classification_reference",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    dimension: Mapped[str] = mapped_column(String(20), nullable=False)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    source_record_key: Mapped[str] = mapped_column(String(200), nullable=False)
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="RESTRICT")
    )
    sub_industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("sub_industries.id", ondelete="RESTRICT")
    )
    region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="RESTRICT")
    )
    region_code: Mapped[str | None] = mapped_column(String(64))
    effective_from: Mapped[datetime] = mapped_column(Date, nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(Date)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    supersedes_revision_id: Mapped[int | None] = mapped_column(Integer)


class CapacityProductModel(TimestampMixin, Base):
    __tablename__ = "capacity_products"
    __table_args__ = (UniqueConstraint("product_process_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_process_code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    process_code: Mapped[str | None] = mapped_column(String(100))
    source_description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class FacilityCapacitySourcePolicyModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_source_policies"
    __table_args__ = (
        UniqueConstraint("code", "version"),
        CheckConstraint("version > 0", name="capacity_source_policy_version"),
        CheckConstraint(
            "canonical_event_policy_version > 0", name="capacity_event_policy_version"
        ),
        CheckConstraint(
            "length(payload_sha256) = 64", name="capacity_policy_digest_length"
        ),
        CheckConstraint(
            "event_source_mode IN ('SAME_AS_BASELINE','EXPLICIT_ALLOWLIST')",
            name="capacity_event_source_mode",
        ),
        CheckConstraint(
            "status IN ('ACTIVE','INACTIVE')", name="capacity_policy_status"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    event_source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    event_source_ids: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_event_policy: Mapped[str] = mapped_column(String(100), nullable=False)
    canonical_event_policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    canonical_payload_text: Mapped[str] = mapped_column(
        Text(collation="BINARY"), nullable=False
    )
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class FacilityCapacityBaselineModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_baselines"
    __table_args__ = (
        UniqueConstraint("id", "facility_id"),
        UniqueConstraint(
            "facility_id",
            "product_process_id",
            "metric_code",
            "unit_code",
            "currency_key",
            "source_id",
            "effective_from",
            "revision_number",
        ),
        CheckConstraint("value >= 0", name="capacity_baseline_nonnegative"),
        CheckConstraint("revision_number > 0", name="capacity_baseline_revision"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="capacity_baseline_interval",
        ),
        CheckConstraint(
            "(currency_code IS NULL AND currency_key = '') OR (currency_code IS NOT NULL AND currency_key = currency_code)",  # noqa: E501
            name="capacity_baseline_currency_key",
        ),
        CheckConstraint(
            "metric_code IN ('NAMEPLATE_CAPACITY','OPERATIONAL_CAPACITY','EFFECTIVE_CAPACITY')",  # noqa: E501
            name="capacity_baseline_metric",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    product_process_id: Mapped[int] = mapped_column(
        ForeignKey("capacity_products.id", ondelete="RESTRICT"), nullable=False
    )
    metric_code: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_code: Mapped[str | None] = mapped_column(String(3))
    currency_key: Mapped[str] = mapped_column(String(3), nullable=False, default="")
    value: Mapped[Decimal] = mapped_column(Numeric(38, 12), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(Date, nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(Date)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    measurement_method: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(Text)


class FacilityCapacityEventModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_events"
    __table_args__ = (
        UniqueConstraint("id", "facility_id"),
        UniqueConstraint("source_id", "external_event_id", "revision_number"),
        ForeignKeyConstraint(
            ("supersedes_event_revision_id", "facility_id"),
            ("facility_capacity_events.id", "facility_capacity_events.facility_id"),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("reverses_event_id", "facility_id"),
            ("facility_capacity_events.id", "facility_capacity_events.facility_id"),
            ondelete="RESTRICT",
        ),
        CheckConstraint("revision_number > 0", name="capacity_event_revision"),
        CheckConstraint(
            "capacity_delta IS NULL OR capacity_delta >= 0",
            name="capacity_event_nonnegative",
        ),
        CheckConstraint(
            "status IN ('ANNOUNCED','IN_PROGRESS','COMPLETED','CANCELLED','POSTPONED','UNKNOWN')",  # noqa: E501
            name="capacity_event_status",
        ),
        CheckConstraint(
            "event_type IN ('CAPACITY_ADDITION','CAPACITY_EXPANSION','CAPACITY_RETIREMENT','CAPACITY_SUSPENSION','CAPACITY_RESTART','CAPACITY_REDUCTION','CAPACITY_CORRECTION')",  # noqa: E501
            name="capacity_event_type",
        ),
        CheckConstraint(
            "status != 'COMPLETED' OR actual_effective_date IS NOT NULL",
            name="capacity_completed_effective_date",
        ),
        CheckConstraint(
            "(currency_code IS NULL AND currency_key = '') OR (currency_code IS NOT NULL AND currency_key = currency_code)",  # noqa: E501
            name="capacity_event_currency_key",
        ),
        Index(
            "ix_facility_capacity_event_series",
            "facility_id",
            "product_process_id",
            "metric_code",
            "unit_code",
            "currency_key",
            "available_at",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    canonical_event_id: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    product_process_id: Mapped[int] = mapped_column(
        ForeignKey("capacity_products.id", ondelete="RESTRICT"), nullable=False
    )
    metric_code: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_code: Mapped[str | None] = mapped_column(String(3))
    currency_key: Mapped[str] = mapped_column(String(3), nullable=False, default="")
    direction: Mapped[str | None] = mapped_column(String(8))
    capacity_delta: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    external_event_id: Mapped[str] = mapped_column(String(200), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    announced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_effective_date: Mapped[datetime | None] = mapped_column(Date)
    actual_effective_date: Mapped[datetime | None] = mapped_column(Date)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    event_sequence: Mapped[int | None] = mapped_column(Integer)
    reverses_event_id: Mapped[int | None] = mapped_column(Integer)
    supersedes_event_revision_id: Mapped[int | None] = mapped_column(Integer)
    measurement_method: Mapped[str] = mapped_column(String(64), nullable=False)


class FacilityCapacitySnapshotModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_snapshots"
    __table_args__ = (
        UniqueConstraint("id", "facility_id"),
        CheckConstraint("calculation_version > 0", name="capacity_snapshot_version"),
        CheckConstraint(
            "value IS NULL OR value >= 0", name="capacity_snapshot_nonnegative"
        ),
        CheckConstraint(
            "(status IN ('UNAVAILABLE','INSUFFICIENT_DATA') AND value IS NULL) OR status IN ('AVAILABLE','PARTIAL')",  # noqa: E501
            name="capacity_snapshot_status_value",
        ),
        UniqueConstraint(
            "facility_id",
            "product_process_id",
            "metric_code",
            "unit_code",
            "currency_key",
            "target_date",
            "as_of",
            "calculation_version",
            "id",
        ),
        Index(
            "ix_facility_capacity_snapshot_lookup",
            "facility_id",
            "product_process_id",
            "metric_code",
            "unit_code",
            "currency_key",
            "target_date",
            "as_of",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    product_process_id: Mapped[int] = mapped_column(
        ForeignKey("capacity_products.id", ondelete="RESTRICT"), nullable=False
    )
    metric_code: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_code: Mapped[str | None] = mapped_column(String(3))
    currency_key: Mapped[str] = mapped_column(String(3), nullable=False, default="")
    target_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    source_policy_id: Mapped[int] = mapped_column(
        ForeignKey("facility_capacity_source_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_policy_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    calculation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))
    unavailable_reasons: Mapped[str] = mapped_column(Text, nullable=False)


class FacilityCapacitySnapshotInputModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_snapshot_inputs"
    __table_args__ = (
        ForeignKeyConstraint(
            ("snapshot_id", "facility_id"),
            (
                "facility_capacity_snapshots.id",
                "facility_capacity_snapshots.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("baseline_id", "facility_id"),
            (
                "facility_capacity_baselines.id",
                "facility_capacity_baselines.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("event_id", "facility_id"),
            ("facility_capacity_events.id", "facility_capacity_events.facility_id"),
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(kind = 'BASELINE' AND baseline_id IS NOT NULL AND event_id IS NULL) OR (kind = 'EVENT' AND baseline_id IS NULL AND event_id IS NOT NULL)",  # noqa: E501
            name="capacity_snapshot_input_exact_source",
        ),
        CheckConstraint(
            "(included = 1 AND reason IS NULL) OR (included = 0 AND reason IS NOT NULL)",  # noqa: E501
            name="capacity_snapshot_input_reason",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(Integer, nullable=False)
    facility_id: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    baseline_id: Mapped[int | None] = mapped_column(Integer)
    event_id: Mapped[int | None] = mapped_column(Integer)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT")
    )
    revision_number: Mapped[int | None] = mapped_column(Integer)
    included: Mapped[bool] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    running_active_capacity: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))
    running_suspended_capacity: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))


class FacilityCapacityAggregateScopeModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_aggregate_scopes"
    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('COMPANY','INDUSTRY','REGION','FACILITY_COHORT')",
            name="capacity_scope_type",
        ),
        CheckConstraint("requested_member_count >= 0", name="capacity_scope_count"),
        CheckConstraint(
            "length(requested_member_set_sha256) = 64",
            name="capacity_scope_hash_length",
        ),
        CheckConstraint(
            "membership_status IN ('BUILDING','FINALIZED')",
            name="capacity_scope_membership_status",
        ),
        CheckConstraint(
            "(scope_type = 'COMPANY' AND company_id IS NOT NULL AND attribution_policy IN ('OPERATOR','OWNER')) OR (scope_type != 'COMPANY' AND company_id IS NULL AND attribution_policy IS NULL)",  # noqa: E501
            name="capacity_scope_attribution",
        ),
        Index(
            "uq_capacity_final_scope_request",
            "scope_type",
            text("coalesce(company_id, 0)"),
            text("coalesce(industry_id, 0)"),
            text("coalesce(sub_industry_id, 0)"),
            text("coalesce(region_id, 0)"),
            "target_date",
            "as_of",
            "product_process_id",
            "metric_code",
            "unit_code",
            "currency_key",
            "source_policy_hash",
            text("coalesce(attribution_policy, '')"),
            "calculation_version",
            "requested_member_set_sha256",
            unique=True,
            sqlite_where=__import__("sqlalchemy").text(
                "membership_status = 'FINALIZED'"
            ),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    product_process_id: Mapped[int] = mapped_column(
        ForeignKey("capacity_products.id", ondelete="RESTRICT"), nullable=False
    )
    metric_code: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_key: Mapped[str] = mapped_column(String(3), nullable=False)
    source_policy_id: Mapped[int] = mapped_column(
        ForeignKey("facility_capacity_source_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_policy_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    calculation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT")
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="RESTRICT")
    )
    sub_industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("sub_industries.id", ondelete="RESTRICT")
    )
    region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="RESTRICT")
    )
    attribution_policy: Mapped[str | None] = mapped_column(String(16))
    requested_member_count: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_member_set_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    membership_status: Mapped[str] = mapped_column(String(16), nullable=False)
    membership_finalized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class FacilityCapacityAggregateScopeMemberModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_aggregate_scope_members"
    __table_args__ = (
        UniqueConstraint("aggregate_scope_id", "facility_id"),
        ForeignKeyConstraint(
            ("facility_capacity_snapshot_id", "facility_id"),
            (
                "facility_capacity_snapshots.id",
                "facility_capacity_snapshots.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("industry_classification_revision_id", "facility_id"),
            (
                "facility_classification_history.id",
                "facility_classification_history.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("sub_industry_classification_revision_id", "facility_id"),
            (
                "facility_classification_history.id",
                "facility_classification_history.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("region_classification_revision_id", "facility_id"),
            (
                "facility_classification_history.id",
                "facility_classification_history.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("company_relationship_revision_id", "facility_id"),
            (
                "facility_company_relationships.id",
                "facility_company_relationships.facility_id",
            ),
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "membership_status IN ('INCLUDED','EXCLUDED')",
            name="capacity_scope_member_status",
        ),
        CheckConstraint(
            "(membership_status = 'INCLUDED' AND facility_capacity_snapshot_id IS NOT NULL AND contributed_value IS NOT NULL AND exclusion_reason_code IS NULL) OR (membership_status = 'EXCLUDED' AND contributed_value IS NULL AND exclusion_reason_code IS NOT NULL)",  # noqa: E501
            name="capacity_scope_member_consistency",
        ),
        CheckConstraint(
            "contributed_value IS NULL OR contributed_value >= 0",
            name="capacity_scope_member_nonnegative",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    aggregate_scope_id: Mapped[int] = mapped_column(
        ForeignKey("facility_capacity_aggregate_scopes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False
    )
    membership_status: Mapped[str] = mapped_column(String(16), nullable=False)
    exclusion_reason_code: Mapped[str | None] = mapped_column(String(64))
    exclusion_detail: Mapped[str | None] = mapped_column(Text)
    facility_capacity_snapshot_id: Mapped[int | None] = mapped_column(Integer)
    industry_classification_revision_id: Mapped[int | None] = mapped_column(Integer)
    sub_industry_classification_revision_id: Mapped[int | None] = mapped_column(Integer)
    region_classification_revision_id: Mapped[int | None] = mapped_column(Integer)
    company_relationship_revision_id: Mapped[int | None] = mapped_column(Integer)
    contributed_value: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))
    unit_code: Mapped[str | None] = mapped_column(String(64))
    currency_key: Mapped[str | None] = mapped_column(String(3))


class FacilityCapacityAggregateModel(TimestampMixin, Base):
    __tablename__ = "facility_capacity_aggregates"
    __table_args__ = (
        UniqueConstraint("scope_id"),
        CheckConstraint(
            "status IN ('AVAILABLE','PARTIAL','UNAVAILABLE','INSUFFICIENT_DATA')",
            name="capacity_aggregate_status",
        ),
        CheckConstraint(
            "included_contributor_count >= 0", name="capacity_aggregate_count"
        ),
        CheckConstraint(
            "(status IN ('UNAVAILABLE','INSUFFICIENT_DATA') AND value IS NULL) OR status IN ('AVAILABLE','PARTIAL')",  # noqa: E501
            name="capacity_aggregate_status_value",
        ),
        CheckConstraint(
            "value IS NULL OR value >= 0", name="capacity_aggregate_nonnegative"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    scope_id: Mapped[int] = mapped_column(
        ForeignKey("facility_capacity_aggregate_scopes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric(38, 12))
    unit_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_key: Mapped[str] = mapped_column(String(3), nullable=False)
    included_contributor_count: Mapped[int] = mapped_column(Integer, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    unavailable_reason: Mapped[str | None] = mapped_column(Text)
