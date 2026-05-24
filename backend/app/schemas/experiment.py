from datetime import datetime

from pydantic import BaseModel, ConfigDict


# --- CSV upload ---

class ExperimentCreate(BaseModel):
    name: str
    description: str = ""
    metric_name: str
    group_column: str
    control_label: str = "control"
    treatment_label: str = "treatment"


# --- Manual / aggregated input ---

class AggregatedProportions(BaseModel):
    """Manual input for proportion metrics (e.g., conversion rate)."""
    control_size: int
    control_conversions: int
    treatment_size: int
    treatment_conversions: int


class AggregatedContinuous(BaseModel):
    """Manual input for continuous metrics (e.g., revenue, time)."""
    control_size: int
    control_mean: float
    control_std: float
    treatment_size: int
    treatment_mean: float
    treatment_std: float


class ManualExperimentCreate(BaseModel):
    name: str
    description: str = ""
    metric_type: str  # "proportion" or "continuous"
    proportions: AggregatedProportions | None = None
    continuous: AggregatedContinuous | None = None


# --- Responses ---

class ExperimentResponse(BaseModel):
    id: int
    name: str
    description: str
    metric_name: str | None
    group_column: str | None
    control_label: str
    treatment_label: str
    input_mode: str  # "csv" or "manual"
    row_count: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExperimentListItem(BaseModel):
    id: int
    name: str
    metric_name: str | None
    input_mode: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DataPreview(BaseModel):
    columns: list[str]
    rows: list[dict]
    total_rows: int


class ColumnSuggestions(BaseModel):
    suggested_group: str | None
    suggested_metric: str | None
    recommended_metrics: list[str] = []
    columns: list[str]
    numeric_columns: list[str]
    column_null_counts: dict[str, int] = {}
    column_unique_counts: dict[str, int] = {}
    rows_with_nulls: int = 0
