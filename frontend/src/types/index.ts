export interface User {
  id: number;
  email: string;
  created_at: string;
}

export interface Token {
  access_token: string;
  token_type: string;
}

// ─── Experiments ─────────────────────────────────────────────

export interface Experiment {
  id: number;
  name: string;
  description: string;
  metric_name: string | null;
  group_column: string | null;
  control_label: string;
  treatment_label: string;
  input_mode: "csv" | "manual";
  row_count: number | null;
  created_at: string;
}

export interface ExperimentListItem {
  id: number;
  name: string;
  metric_name: string | null;
  input_mode: "csv" | "manual";
  created_at: string;
}

export interface DataPreview {
  columns: string[];
  rows: Record<string, unknown>[];
  total_rows: number;
}

export interface ColumnSuggestions {
  suggested_group: string | null;
  suggested_metric: string | null;
  recommended_metrics: string[];
  columns: string[];
  numeric_columns: string[];
  column_null_counts: Record<string, number>;
  column_unique_counts: Record<string, number>;
  rows_with_nulls: number;
}

// ─── Analysis ───────────────────────────────────────────────

export interface DiagnosticsResult {
  metric_type: "binary" | "continuous";
  shapiro_p_control: number | null;
  shapiro_p_treatment: number | null;
  dagostino_p_control: number | null;
  dagostino_p_treatment: number | null;
  is_normal: boolean;
  levene_p: number | null;
  is_equal_variance: boolean;
  n_control: number;
  n_treatment: number;
}

export interface TestSelection {
  name: string;
  display_name: string;
  reason: string;
}

export interface FrequentistResult {
  test_name: string;
  test_display_name: string;
  statistic: number;
  p_value: number;
  alpha: number;
  is_significant: boolean;
  ci_lower: number;
  ci_upper: number;
  effect_size: number;
  effect_size_name: string;
  effect_size_interpretation: string;
  power: number;
  control_mean: number;
  treatment_mean: number;
  absolute_difference: number;
  relative_difference_pct: number;
}

export interface BayesianResult {
  prob_b_better: number;
  expected_lift_pct: number;
  credible_interval_lower: number;
  credible_interval_upper: number;
  risk_b: number;
}

export interface BootstrapResult {
  bootstrap_ci_lower: number;
  bootstrap_ci_upper: number;
  bootstrap_mean_diff: number;
  bootstrap_p_value: number;
}

export interface SampleSizeResult {
  required_per_group: number;
  mde_used: number;
  alpha: number;
  power: number;
}

export interface AnalysisResponse {
  id: number;
  experiment_id: number;
  diagnostics: DiagnosticsResult;
  selected_test: TestSelection;
  frequentist: FrequentistResult;
  bayesian: BayesianResult;
  bootstrap: BootstrapResult;
  sample_size_recommendation: SampleSizeResult;
  recommendation: string;
  created_at: string;
}
