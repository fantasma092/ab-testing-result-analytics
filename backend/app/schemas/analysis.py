from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AnalysisRequest(BaseModel):
    experiment_id: int
    alpha: float = Field(default=0.05, gt=0, lt=1)


# ── Sub-models ───────────────────────────────────────────────

class DiagnosticsSchema(BaseModel):
    metric_type: str
    shapiro_p_control: float | None = None
    shapiro_p_treatment: float | None = None
    dagostino_p_control: float | None = None
    dagostino_p_treatment: float | None = None
    is_normal: bool = False
    levene_p: float | None = None
    is_equal_variance: bool = False
    n_control: int
    n_treatment: int


class TestSelectionSchema(BaseModel):
    name: str
    display_name: str
    reason: str


class FrequentistSchema(BaseModel):
    test_name: str
    test_display_name: str
    statistic: float
    p_value: float
    alpha: float
    is_significant: bool
    ci_lower: float
    ci_upper: float
    effect_size: float
    effect_size_name: str
    effect_size_interpretation: str
    power: float
    control_mean: float
    treatment_mean: float
    absolute_difference: float
    relative_difference_pct: float


class BayesianSchema(BaseModel):
    prob_b_better: float
    expected_lift_pct: float
    credible_interval_lower: float
    credible_interval_upper: float
    risk_b: float


class SampleSizeSchema(BaseModel):
    required_per_group: int
    mde_used: float
    alpha: float
    power: float


class BootstrapSchema(BaseModel):
    bootstrap_ci_lower: float
    bootstrap_ci_upper: float
    bootstrap_mean_diff: float
    bootstrap_p_value: float


# ── Full response ────────────────────────────────────────────

class AnalysisResponse(BaseModel):
    id: int
    experiment_id: int
    diagnostics: DiagnosticsSchema
    selected_test: TestSelectionSchema
    frequentist: FrequentistSchema
    bayesian: BayesianSchema
    bootstrap: BootstrapSchema
    sample_size_recommendation: SampleSizeSchema
    recommendation: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AnalysisListItem(BaseModel):
    id: int
    experiment_id: int
    test_name: str
    p_value: float | None
    is_significant: bool | None
    alpha: float
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
