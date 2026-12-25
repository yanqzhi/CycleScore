"""Database model declarations."""

from cyclescope.infrastructure.database.models.classification import (
    ClassificationSchemeModel,
    ClassificationVersionModel,
    IndustryClassificationMappingModel,
)
from cyclescope.infrastructure.database.models.cycle_score import CycleScoreModel
from cyclescope.infrastructure.database.models.data_quality import (
    DataAnomalyLifecycleEventModel,
    DataAnomalyModel,
    DataQualityReportModel,
)
from cyclescope.infrastructure.database.models.facility_capacity import (
    CapacityProductModel,
    FacilityCapacityAggregateModel,
    FacilityCapacityAggregateScopeMemberModel,
    FacilityCapacityAggregateScopeModel,
    FacilityCapacityBaselineModel,
    FacilityCapacityEventModel,
    FacilityCapacitySnapshotInputModel,
    FacilityCapacitySnapshotModel,
    FacilityCapacitySourcePolicyModel,
    FacilityClassificationHistoryModel,
    FacilityCompanyRelationshipModel,
    FacilityExternalIdentifierModel,
    FacilityModel,
    FacilityRevisionModel,
)
from cyclescope.infrastructure.database.models.financial_data import (
    FinancialItemMappingModel,
    FinancialItemModel,
    FinancialStatementItemModel,
    FinancialStatementModel,
)
from cyclescope.infrastructure.database.models.industry_cycle import (
    IndustryCycleInputModel,
    IndustryCycleScopeModel,
    IndustryCycleSnapshotModel,
)
from cyclescope.infrastructure.database.models.industry_cycle_calibration import (
    IndustryCycleCalibrationCandidateModel,
    IndustryCycleCalibrationFoldModel,
    IndustryCycleCalibrationInputModel,
    IndustryCycleCalibrationRunModel,
)
from cyclescope.infrastructure.database.models.industry_inventory import (
    IndustryInventoryInputModel,
    IndustryInventoryScopeModel,
    IndustryInventorySnapshotModel,
)
from cyclescope.infrastructure.database.models.industry_signal import (
    IndustrySignalObservationModel,
)
from cyclescope.infrastructure.database.models.industry_signal_aggregate import (
    IndustrySignalAggregateContributorModel,
    IndustrySignalAggregateModel,
    IndustrySignalAggregateScopeModel,
)
from cyclescope.infrastructure.database.models.industry_supply_demand import (
    IndustrySupplyDemandInputModel,
    IndustrySupplyDemandScopeModel,
    IndustrySupplyDemandSnapshotModel,
)
from cyclescope.infrastructure.database.models.inventory import InventorySnapshotModel
from cyclescope.infrastructure.database.models.market_data import (
    DailyPriceModel,
    FxRateModel,
)
from cyclescope.infrastructure.database.models.master_data import (
    CompanyIndustryExposureModel,
    CompanyModel,
    DataSourceModel,
    ExchangeModel,
    IndustryModel,
    LegacyListingReconciliationModel,
    ListingModel,
    ListingStatusEventModel,
    SecurityIdentifierModel,
    SecurityModel,
    SubIndustryModel,
)
from cyclescope.infrastructure.database.models.normalized_earnings import (
    NormalizedEarningsInputRefModel,
    NormalizedEarningsResultModel,
)
from cyclescope.infrastructure.database.models.region import (
    RegionModel,
    RegionRelationshipModel,
)
from cyclescope.infrastructure.database.models.valuation import (
    HistoricalValuationMetricModel,
    ValuationMetricModel,
    ValuationSnapshotInputModel,
)
from cyclescope.infrastructure.database.models.valuation_percentile import (
    ValuationPercentileInputModel,
    ValuationPercentileResultModel,
)
from cyclescope.infrastructure.database.models.value_score import ValueScoreModel

__all__ = [
    "CompanyModel",
    "CompanyIndustryExposureModel",
    "DataSourceModel",
    "ExchangeModel",
    "DailyPriceModel",
    "FxRateModel",
    "DataQualityReportModel",
    "DataAnomalyModel",
    "DataAnomalyLifecycleEventModel",
    "IngestionRunModel",
    "RawDataRecordModel",
    "IndustryModel",
    "ListingModel",
    "ListingStatusEventModel",
    "LegacyListingReconciliationModel",
    "SecurityModel",
    "SecurityIdentifierModel",
    "SubIndustryModel",
    "FinancialItemMappingModel",
    "FinancialItemModel",
    "FinancialStatementItemModel",
    "FinancialStatementModel",
    "ValuationMetricModel",
    "HistoricalValuationMetricModel",
    "ValuationSnapshotInputModel",
    "NormalizedEarningsResultModel",
    "NormalizedEarningsInputRefModel",
    "ValuationPercentileResultModel",
    "ValuationPercentileInputModel",
    "ValueScoreModel",
    "CycleScoreModel",
    "InventorySnapshotModel",
    "IndustrySignalObservationModel",
    "IndustrySignalAggregateModel",
    "IndustrySignalAggregateContributorModel",
    "IndustrySignalAggregateScopeModel",
    "IndustryInventorySnapshotModel",
    "IndustryInventoryInputModel",
    "IndustryInventoryScopeModel",
    "IndustrySupplyDemandSnapshotModel",
    "IndustrySupplyDemandInputModel",
    "IndustrySupplyDemandScopeModel",
    "IndustryCycleSnapshotModel",
    "IndustryCycleInputModel",
    "IndustryCycleScopeModel",
    "IndustryCycleCalibrationRunModel",
    "IndustryCycleCalibrationCandidateModel",
    "IndustryCycleCalibrationFoldModel",
    "IndustryCycleCalibrationInputModel",
    "ClassificationSchemeModel",
    "ClassificationVersionModel",
    "IndustryClassificationMappingModel",
    "RegionModel",
    "RegionRelationshipModel",
    "FacilityModel",
    "FacilityRevisionModel",
    "FacilityExternalIdentifierModel",
    "FacilityCompanyRelationshipModel",
    "FacilityClassificationHistoryModel",
    "CapacityProductModel",
    "FacilityCapacitySourcePolicyModel",
    "FacilityCapacityBaselineModel",
    "FacilityCapacityEventModel",
    "FacilityCapacitySnapshotModel",
    "FacilityCapacitySnapshotInputModel",
    "FacilityCapacityAggregateScopeModel",
    "FacilityCapacityAggregateScopeMemberModel",
    "FacilityCapacityAggregateModel",
]

from cyclescope.infrastructure.database.models.ingestion import (
    IngestionRunModel,
    RawDataRecordModel,
)
