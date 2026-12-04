"""Application orchestration for Industry Cycle Analysis v1."""

from datetime import UTC, datetime

from cyclescope.application.dto.industry_cycle import (
    AnalyzeIndustryCycleRequest,
    AnalyzeIndustryCycleResult,
)
from cyclescope.domain.exceptions import DomainValidationError
from cyclescope.domain.repositories.contracts import (
    IndustryCycleRepository,
    IndustrySignalAggregateRepository,
    IndustrySupplyDemandRepository,
)
from cyclescope.domain.services.industry_cycle import calculate_industry_cycle


class AnalyzeIndustryCycle:
    """Compose PIT-eligible S17/S19 outputs and append one cycle assessment."""

    def __init__(
        self,
        supply_demand: IndustrySupplyDemandRepository,
        aggregates: IndustrySignalAggregateRepository,
        cycles: IndustryCycleRepository,
    ) -> None:
        self._supply_demand = supply_demand
        self._aggregates = aggregates
        self._cycles = cycles

    def execute(
        self, request: AnalyzeIndustryCycleRequest
    ) -> AnalyzeIndustryCycleResult:
        if request.as_of.tzinfo is None or request.as_of.utcoffset() is None:
            raise DomainValidationError("as_of must be timezone-aware.")
        cutoff = request.as_of.astimezone(UTC)
        supply_demand = tuple(
            self._supply_demand.list_by_industry(request.industry_id, as_of=cutoff)
        )
        aggregates = tuple(
            self._aggregates.list_by_industry(request.industry_id, as_of=cutoff)
        )
        snapshot = calculate_industry_cycle(
            supply_demand_snapshots=supply_demand,
            capacity_aggregates=aggregates,
            industry_id=request.industry_id,
            sub_industry_id=request.sub_industry_id,
            aggregate_region_id=request.aggregate_region_id,
            aggregate_region_code=request.aggregate_region_code,
            requested_scope=request.requested_scope,
            target_period_end=request.target_period_end,
            as_of=cutoff,
            calculated_at=datetime.now(UTC),
            config=request.config,
            source_id=request.source_id,
        )
        return AnalyzeIndustryCycleResult(self._cycles.create(snapshot))
