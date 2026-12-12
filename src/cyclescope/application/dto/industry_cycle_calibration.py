"""Application boundary for industry-cycle calibration review."""

from dataclasses import dataclass

from cyclescope.domain.entities.industry_cycle_calibration import (
    IndustryCycleCalibrationRequest,
    IndustryCycleCalibrationRun,
)


@dataclass(frozen=True, slots=True)
class CalibrateIndustryCycleRequest:
    calibration: IndustryCycleCalibrationRequest


@dataclass(frozen=True, slots=True)
class CalibrateIndustryCycleResult:
    run: IndustryCycleCalibrationRun
