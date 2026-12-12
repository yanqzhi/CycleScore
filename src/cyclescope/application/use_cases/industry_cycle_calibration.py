"""Orchestration for a PIT, walk-forward calibration review."""

from cyclescope.application.dto.industry_cycle_calibration import (
    CalibrateIndustryCycleRequest,
    CalibrateIndustryCycleResult,
)
from cyclescope.domain.repositories.contracts import (
    IndustryCycleCalibrationRepository,
    IndustryCycleRepository,
    IndustrySupplyDemandRepository,
)
from cyclescope.domain.services.industry_cycle_calibration import (
    calibrate_industry_cycle,
)


class CalibrateIndustryCycle:
    """Read persisted Sprint 20 analyses and append a separate review report."""

    def __init__(
        self,
        snapshots: IndustryCycleRepository,
        demand_snapshots: IndustrySupplyDemandRepository,
        runs: IndustryCycleCalibrationRepository,
    ) -> None:
        self._snapshots = snapshots
        self._demand_snapshots = demand_snapshots
        self._runs = runs

    def execute(
        self, request: CalibrateIndustryCycleRequest
    ) -> CalibrateIndustryCycleResult:
        calibration = request.calibration
        rows = tuple(self._snapshots.list_by_industry(calibration.industry_id))
        demand_rows = tuple(
            self._demand_snapshots.list_by_industry(calibration.industry_id)
        )
        run = calibrate_industry_cycle(rows, calibration, demand_rows)
        return CalibrateIndustryCycleResult(self._runs.create(run))
