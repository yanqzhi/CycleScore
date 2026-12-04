"""Application requests and results for Industry Cycle Analysis."""

from dataclasses import dataclass
from datetime import date, datetime

from cyclescope.domain.entities.industry_cycle import (
    IndustryCycleConfig,
    IndustryCycleSnapshot,
)


@dataclass(frozen=True, slots=True)
class AnalyzeIndustryCycleRequest:
    industry_id: int
    aggregate_region_code: str
    requested_scope: tuple[tuple[int, str], ...]
    target_period_end: date
    as_of: datetime
    config: IndustryCycleConfig
    aggregate_region_id: int | None = None
    sub_industry_id: int | None = None
    source_id: int | None = None


@dataclass(frozen=True, slots=True)
class AnalyzeIndustryCycleResult:
    snapshot: IndustryCycleSnapshot
