"""
Statistical engine for A/B testing analysis.

Supports 8 statistical tests with automatic selection, Bayesian analysis,
bootstrap confidence intervals, power analysis, and effect size calculations.
"""

from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import (
    NormalIndPower,
    TTestIndPower,
)
from statsmodels.stats.proportion import proportions_ztest


# ── Data structures ──────────────────────────────────────────

@dataclass
class DiagnosticsResult:
    metric_type: str  # "binary" or "continuous"
    shapiro_p_control: float | None = None
    shapiro_p_treatment: float | None = None
    dagostino_p_control: float | None = None
    dagostino_p_treatment: float | None = None
    is_normal: bool = False
    levene_p: float | None = None
    is_equal_variance: bool = False
    n_control: int = 0
    n_treatment: int = 0


@dataclass
class TestSelection:
    name: str  # internal key
    display_name: str  # human-readable (Russian)
    reason: str  # explanation why this test was chosen


@dataclass
class FrequentistResult:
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


@dataclass
class BayesianResult:
    prob_b_better: float
    expected_lift_pct: float
    credible_interval_lower: float
    credible_interval_upper: float
    risk_b: float  # expected loss if B is worse


@dataclass
class SampleSizeResult:
    required_per_group: int
    mde_used: float
    alpha: float
    power: float


@dataclass
class FullAnalysisResult:
    diagnostics: DiagnosticsResult
    selected_test: TestSelection
    frequentist: FrequentistResult
    bayesian: BayesianResult
    sample_size_recommendation: SampleSizeResult
    recommendation: str
    details: dict = field(default_factory=dict)


# ── Metric type detection ────────────────────────────────────

def detect_metric_type(series: pd.Series) -> str:
    """Detect whether a metric is binary (0/1) or continuous."""
    unique_vals = series.dropna().unique()
    if set(unique_vals).issubset({0, 1, 0.0, 1.0}):
        return "binary"
    return "continuous"


# ── Normality checks ────────────────────────────────────────

def check_normality(
    control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05
) -> dict:
    """
    Check normality using Shapiro-Wilk and D'Agostino-Pearson tests.
    Both groups must pass both tests to be considered normal.
    For n > 5000, skip Shapiro-Wilk (not reliable for large samples).
    """
    results = {}

    # Shapiro-Wilk (works well for n <= 5000)
    if len(control) <= 5000:
        _, shapiro_p_c = stats.shapiro(control)
        _, shapiro_p_t = stats.shapiro(treatment)
    else:
        # Use a subsample for Shapiro-Wilk
        rng = np.random.default_rng(42)
        shapiro_p_c = stats.shapiro(rng.choice(control, 5000, replace=False))[1]
        shapiro_p_t = stats.shapiro(rng.choice(treatment, 5000, replace=False))[1]

    results["shapiro_p_control"] = float(shapiro_p_c)
    results["shapiro_p_treatment"] = float(shapiro_p_t)

    # D'Agostino-Pearson (requires n >= 20)
    dagostino_p_c = None
    dagostino_p_t = None
    if len(control) >= 20 and len(treatment) >= 20:
        _, dagostino_p_c = stats.normaltest(control)
        _, dagostino_p_t = stats.normaltest(treatment)
        results["dagostino_p_control"] = float(dagostino_p_c)
        results["dagostino_p_treatment"] = float(dagostino_p_t)

    # Decision: normal if Shapiro-Wilk passes for both groups
    shapiro_normal = shapiro_p_c > alpha and shapiro_p_t > alpha
    dagostino_normal = True
    if dagostino_p_c is not None:
        dagostino_normal = dagostino_p_c > alpha and dagostino_p_t > alpha

    results["is_normal"] = shapiro_normal and dagostino_normal
    return results


# ── Variance equality check ─────────────────────────────────

def check_variance_equality(
    control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05
) -> dict:
    """Check variance equality using Levene's test."""
    stat, p_value = stats.levene(control, treatment)
    return {
        "levene_statistic": float(stat),
        "levene_p": float(p_value),
        "is_equal_variance": p_value > alpha,
    }


# ── Test selection (decision tree) ───────────────────────────

def select_test(
    metric_type: str,
    is_normal: bool,
    is_equal_variance: bool,
    n_control: int,
    n_treatment: int,
) -> TestSelection:
    """
    Decision tree for automatic test selection.

    Binary metrics:
      - n >= 30 each → z-test for proportions
      - n >= 20, expected frequencies >= 5 → chi-squared
      - small n, expected < 5 → Fisher's exact / Barnard's test

    Continuous metrics:
      - normal + equal variance → Student's t-test
      - normal + unequal variance → Welch's t-test
      - non-normal → Mann-Whitney U
      - (bootstrap always computed as supplement)
    """
    min_n = min(n_control, n_treatment)

    if metric_type == "binary":
        if min_n >= 30:
            return TestSelection(
                name="z_test_proportions",
                display_name="Z-тест для пропорций",
                reason=(
                    f"Бинарная метрика (0/1). Размеры выборок достаточны "
                    f"(n₁={n_control}, n₂={n_treatment}, обе ≥ 30) "
                    f"для асимптотического Z-теста."
                ),
            )
        elif min_n >= 20:
            return TestSelection(
                name="chi_squared",
                display_name="Хи-квадрат Пирсона (χ²)",
                reason=(
                    f"Бинарная метрика. Выборки средние "
                    f"(n₁={n_control}, n₂={n_treatment}). "
                    f"Применяется критерий χ²."
                ),
            )
        elif min_n >= 5:
            return TestSelection(
                name="fisher_exact",
                display_name="Точный тест Фишера",
                reason=(
                    f"Бинарная метрика. Малые выборки "
                    f"(n₁={n_control}, n₂={n_treatment}, мин. < 20). "
                    f"Применяется точный тест."
                ),
            )
        else:
            return TestSelection(
                name="barnard_exact",
                display_name="Точный тест Барнарда",
                reason=(
                    f"Бинарная метрика. Очень малые выборки "
                    f"(n₁={n_control}, n₂={n_treatment}). "
                    f"Тест Барнарда мощнее Фишера для таблиц 2×2."
                ),
            )
    else:  # continuous
        if is_normal and is_equal_variance:
            return TestSelection(
                name="student_ttest",
                display_name="t-тест Стьюдента",
                reason=(
                    "Непрерывная метрика. Нормальность подтверждена "
                    "(Shapiro-Wilk + D'Agostino). Дисперсии равны (Levene). "
                    "Применяется классический t-тест."
                ),
            )
        elif is_normal and not is_equal_variance:
            return TestSelection(
                name="welch_ttest",
                display_name="t-тест Уэлча",
                reason=(
                    "Непрерывная метрика. Нормальность подтверждена. "
                    "Дисперсии неравны (Levene p < 0.05). "
                    "Применяется t-тест Уэлча, устойчивый к неравенству дисперсий."
                ),
            )
        else:
            return TestSelection(
                name="mannwhitney",
                display_name="Критерий Манна-Уитни (U-тест)",
                reason=(
                    "Непрерывная метрика. Нормальность не подтверждена "
                    "(Shapiro-Wilk или D'Agostino p < 0.05). "
                    "Применяется непараметрический критерий."
                ),
            )


# ── Effect size calculations ─────────────────────────────────

def _cohens_d(control: np.ndarray, treatment: np.ndarray) -> float:
    """Cohen's d for continuous metrics (pooled std)."""
    n1, n2 = len(control), len(treatment)
    var1, var2 = np.var(control, ddof=1), np.var(treatment, ddof=1)
    pooled_std = math.sqrt(((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2))
    if pooled_std == 0:
        return 0.0
    return float((np.mean(treatment) - np.mean(control)) / pooled_std)


def _cohens_h(p1: float, p2: float) -> float:
    """Cohen's h for proportions."""
    return float(2 * (math.asin(math.sqrt(p2)) - math.asin(math.sqrt(p1))))


def _interpret_effect_size(value: float, metric_type: str) -> str:
    """Interpret effect size magnitude."""
    absval = abs(value)
    if metric_type == "binary":
        # Cohen's h thresholds
        if absval < 0.2:
            return "незначительный"
        elif absval < 0.5:
            return "малый"
        elif absval < 0.8:
            return "средний"
        else:
            return "большой"
    else:
        # Cohen's d thresholds
        if absval < 0.2:
            return "незначительный"
        elif absval < 0.5:
            return "малый"
        elif absval < 0.8:
            return "средний"
        else:
            return "большой"


# ── Confidence intervals ─────────────────────────────────────

def _ci_for_means_diff(
    control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05
) -> tuple[float, float]:
    """Confidence interval for difference in means using t-distribution."""
    diff = np.mean(treatment) - np.mean(control)
    se = math.sqrt(
        np.var(control, ddof=1) / len(control)
        + np.var(treatment, ddof=1) / len(treatment)
    )
    # Welch-Satterthwaite degrees of freedom
    v1 = np.var(control, ddof=1) / len(control)
    v2 = np.var(treatment, ddof=1) / len(treatment)
    if v1 + v2 == 0:
        return (diff, diff)
    df = (v1 + v2) ** 2 / (
        v1 ** 2 / (len(control) - 1) + v2 ** 2 / (len(treatment) - 1)
    )
    t_crit = stats.t.ppf(1 - alpha / 2, df)
    return (float(diff - t_crit * se), float(diff + t_crit * se))


def _ci_for_proportions_diff(
    p1: float, n1: int, p2: float, n2: int, alpha: float = 0.05
) -> tuple[float, float]:
    """Confidence interval for difference in proportions (Wald method)."""
    diff = p2 - p1
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    return (float(diff - z_crit * se), float(diff + z_crit * se))


# ── Bootstrap ────────────────────────────────────────────────

def _bootstrap_ci(
    control: np.ndarray,
    treatment: np.ndarray,
    n_iterations: int = 10_000,
    alpha: float = 0.05,
) -> dict:
    """Bootstrap confidence interval for difference in means."""
    rng = np.random.default_rng(42)
    diffs = np.empty(n_iterations)

    for i in range(n_iterations):
        boot_c = rng.choice(control, size=len(control), replace=True)
        boot_t = rng.choice(treatment, size=len(treatment), replace=True)
        diffs[i] = np.mean(boot_t) - np.mean(boot_c)

    lower = float(np.percentile(diffs, 100 * alpha / 2))
    upper = float(np.percentile(diffs, 100 * (1 - alpha / 2)))
    observed_diff = float(np.mean(treatment) - np.mean(control))
    # p-value: proportion of bootstrap diffs on the opposite side of zero
    if observed_diff >= 0:
        p_value = float(np.mean(diffs <= 0)) * 2  # two-tailed
    else:
        p_value = float(np.mean(diffs >= 0)) * 2
    p_value = min(p_value, 1.0)

    return {
        "bootstrap_ci_lower": lower,
        "bootstrap_ci_upper": upper,
        "bootstrap_mean_diff": float(np.mean(diffs)),
        "bootstrap_p_value": p_value,
    }


# ── Power analysis ───────────────────────────────────────────

def _calculate_power(
    effect_size: float,
    n_control: int,
    n_treatment: int,
    alpha: float,
    metric_type: str,
) -> float:
    """Post-hoc power calculation."""
    if effect_size == 0:
        return alpha  # power = alpha when effect = 0

    try:
        ratio = n_treatment / n_control
        if metric_type == "binary":
            analysis = NormalIndPower()
            power = analysis.power(
                effect_size=abs(effect_size),
                nobs1=n_control,
                alpha=alpha,
                ratio=ratio,
                alternative="two-sided",
            )
        else:
            analysis = TTestIndPower()
            power = analysis.power(
                effect_size=abs(effect_size),
                nobs1=n_control,
                alpha=alpha,
                ratio=ratio,
                alternative="two-sided",
            )
        return float(min(power, 1.0))
    except Exception:
        return 0.0


def _calculate_required_sample_size(
    effect_size: float, alpha: float, power: float, metric_type: str
) -> int:
    """Pre-experiment: required sample size per group for given MDE."""
    if effect_size == 0:
        return 0

    try:
        if metric_type == "binary":
            analysis = NormalIndPower()
        else:
            analysis = TTestIndPower()

        n = analysis.solve_power(
            effect_size=abs(effect_size),
            alpha=alpha,
            power=power,
            ratio=1.0,
            alternative="two-sided",
        )
        return int(math.ceil(n))
    except Exception:
        return 0


# ── Frequentist tests ────────────────────────────────────────

def _run_z_test_proportions(
    control: np.ndarray, treatment: np.ndarray, alpha: float
) -> tuple[float, float]:
    """Z-test for two proportions."""
    count = np.array([treatment.sum(), control.sum()])
    nobs = np.array([len(treatment), len(control)])
    stat, p_value = proportions_ztest(count, nobs, alternative="two-sided")
    return float(stat), float(p_value)


def _run_chi_squared(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Chi-squared test for 2x2 contingency table."""
    table = np.array([
        [control.sum(), len(control) - control.sum()],
        [treatment.sum(), len(treatment) - treatment.sum()],
    ])
    stat, p_value, _, _ = stats.chi2_contingency(table, correction=True)
    return float(stat), float(p_value)


def _run_fisher_exact(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Fisher's exact test for 2x2 contingency table."""
    table = np.array([
        [int(control.sum()), int(len(control) - control.sum())],
        [int(treatment.sum()), int(len(treatment) - treatment.sum())],
    ])
    result = stats.fisher_exact(table, alternative="two-sided")
    return float(result.statistic), float(result.pvalue)


def _run_barnard_exact(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Barnard's exact test for 2x2 contingency table."""
    table = np.array([
        [int(control.sum()), int(len(control) - control.sum())],
        [int(treatment.sum()), int(len(treatment) - treatment.sum())],
    ])
    result = stats.barnard_exact(table, alternative="two-sided")
    return float(result.statistic), float(result.pvalue)


def _run_student_ttest(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Student's t-test (equal variances assumed)."""
    stat, p_value = stats.ttest_ind(control, treatment, equal_var=True)
    return float(stat), float(p_value)


def _run_welch_ttest(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Welch's t-test (unequal variances)."""
    stat, p_value = stats.ttest_ind(control, treatment, equal_var=False)
    return float(stat), float(p_value)


def _run_mannwhitney(
    control: np.ndarray, treatment: np.ndarray
) -> tuple[float, float]:
    """Mann-Whitney U test (non-parametric)."""
    stat, p_value = stats.mannwhitneyu(
        control, treatment, alternative="two-sided"
    )
    return float(stat), float(p_value)


_TEST_RUNNERS = {
    "z_test_proportions": _run_z_test_proportions,
    "chi_squared": _run_chi_squared,
    "fisher_exact": _run_fisher_exact,
    "barnard_exact": _run_barnard_exact,
    "student_ttest": _run_student_ttest,
    "welch_ttest": _run_welch_ttest,
    "mannwhitney": _run_mannwhitney,
}


# ── Bayesian analysis ───────────────────────────────────────

def _bayesian_proportions(
    control_successes: int,
    control_total: int,
    treatment_successes: int,
    treatment_total: int,
    n_samples: int = 100_000,
) -> BayesianResult:
    """
    Bayesian A/B test for proportions using Beta-Binomial model.
    Prior: Beta(1, 1) — uniform (non-informative).
    """
    rng = np.random.default_rng(42)

    # Posterior: Beta(successes + 1, failures + 1)
    alpha_c = control_successes + 1
    beta_c = (control_total - control_successes) + 1
    alpha_t = treatment_successes + 1
    beta_t = (treatment_total - treatment_successes) + 1

    samples_c = rng.beta(alpha_c, beta_c, size=n_samples)
    samples_t = rng.beta(alpha_t, beta_t, size=n_samples)

    prob_b_better = float(np.mean(samples_t > samples_c))

    lift = samples_t - samples_c
    control_mean = control_successes / control_total if control_total > 0 else 0
    if control_mean > 0:
        relative_lift = lift / samples_c * 100
    else:
        relative_lift = np.zeros(n_samples)

    # Expected loss (risk) if we choose B but B is actually worse
    loss = np.where(samples_c > samples_t, samples_c - samples_t, 0)
    risk_b = float(np.mean(loss))

    return BayesianResult(
        prob_b_better=prob_b_better,
        expected_lift_pct=float(np.mean(relative_lift)),
        credible_interval_lower=float(np.percentile(lift, 2.5)),
        credible_interval_upper=float(np.percentile(lift, 97.5)),
        risk_b=risk_b,
    )


def _bayesian_continuous(
    control: np.ndarray,
    treatment: np.ndarray,
    n_samples: int = 100_000,
) -> BayesianResult:
    """
    Bayesian A/B test for continuous metrics using Normal-InverseGamma model.
    Uses conjugate priors with weakly informative settings.
    """
    rng = np.random.default_rng(42)

    def _sample_posterior(data: np.ndarray) -> np.ndarray:
        n = len(data)
        mean = np.mean(data)
        var = np.var(data, ddof=1)

        # Weakly informative prior: mu0=mean, kappa0=1, alpha0=1, beta0=1
        kappa0, mu0, alpha0, beta0_param = 1, mean, 1, 1

        kappa_n = kappa0 + n
        mu_n = (kappa0 * mu0 + n * mean) / kappa_n
        alpha_n = alpha0 + n / 2
        beta_n = beta0_param + 0.5 * (n - 1) * var + (
            kappa0 * n * (mean - mu0) ** 2 / (2 * kappa_n)
        )

        # Sample variance from Inverse-Gamma
        sigma2 = 1.0 / rng.gamma(alpha_n, 1.0 / beta_n, size=n_samples)
        # Sample mean from Normal
        mu_samples = rng.normal(mu_n, np.sqrt(sigma2 / kappa_n))
        return mu_samples

    samples_c = _sample_posterior(control)
    samples_t = _sample_posterior(treatment)

    prob_b_better = float(np.mean(samples_t > samples_c))
    lift = samples_t - samples_c
    control_mean = np.mean(control)
    if control_mean != 0:
        relative_lift = lift / np.abs(samples_c) * 100
    else:
        relative_lift = np.zeros(n_samples)

    loss = np.where(samples_c > samples_t, samples_c - samples_t, 0)
    risk_b = float(np.mean(loss))

    return BayesianResult(
        prob_b_better=prob_b_better,
        expected_lift_pct=float(np.mean(relative_lift)),
        credible_interval_lower=float(np.percentile(lift, 2.5)),
        credible_interval_upper=float(np.percentile(lift, 97.5)),
        risk_b=risk_b,
    )


# ── Recommendation generator ────────────────────────────────

def _generate_recommendation(
    freq: FrequentistResult,
    bayes: BayesianResult,
    diagnostics: DiagnosticsResult,
    selected_test: TestSelection,
) -> str:
    """Generate human-readable recommendation in Russian."""
    parts: list[str] = []

    # Test name and significance
    if freq.is_significant:
        parts.append(
            f"{selected_test.display_name} показал статистически значимое "
            f"различие (p = {freq.p_value:.4f}, α = {freq.alpha})."
        )
    else:
        parts.append(
            f"{selected_test.display_name} не выявил статистически значимого "
            f"различия (p = {freq.p_value:.4f}, α = {freq.alpha})."
        )

    # Effect direction and magnitude
    if diagnostics.metric_type == "binary":
        parts.append(
            f"Конверсия: контроль {freq.control_mean:.2%}, "
            f"тест {freq.treatment_mean:.2%} "
            f"(разница {freq.relative_difference_pct:+.1f}%)."
        )
    else:
        parts.append(
            f"Среднее: контроль {freq.control_mean:.4g}, "
            f"тест {freq.treatment_mean:.4g} "
            f"(разница {freq.relative_difference_pct:+.1f}%)."
        )

    # Confidence interval
    parts.append(
        f"95% доверительный интервал разницы: "
        f"[{freq.ci_lower:.4g}, {freq.ci_upper:.4g}]."
    )

    # Effect size
    parts.append(
        f"Размер эффекта: {freq.effect_size_name} = {freq.effect_size:.3f} "
        f"({freq.effect_size_interpretation})."
    )

    # Power
    if freq.power >= 0.8:
        parts.append(f"Мощность теста: {freq.power:.1%} — достаточная.")
    else:
        parts.append(
            f"Мощность теста: {freq.power:.1%} — недостаточная "
            f"(рекомендуется ≥ 80%). Возможно, выборка слишком мала."
        )

    # Bayesian confirmation
    parts.append(
        f"Байесовский анализ: вероятность что тестовая группа лучше — "
        f"{bayes.prob_b_better:.1%}."
    )

    # Final recommendation
    if freq.is_significant and bayes.prob_b_better > 0.95:
        parts.append("Рекомендация: внедрить изменение.")
    elif freq.is_significant and bayes.prob_b_better > 0.8:
        parts.append(
            "Рекомендация: результат значим, но байесовская уверенность "
            "умеренная. Рассмотрите продолжение теста."
        )
    elif not freq.is_significant and bayes.prob_b_better > 0.8:
        parts.append(
            "Рекомендация: частотный тест не значим, но байесовский анализ "
            "склоняется в пользу тестовой группы. Рекомендуется увеличить выборку."
        )
    elif not freq.is_significant and freq.power < 0.8:
        parts.append(
            "Рекомендация: тест не значим, мощность низкая. "
            "Увеличьте размер выборки и повторите эксперимент."
        )
    else:
        parts.append(
            "Рекомендация: оставить текущую версию (контроль). "
            "Различие не подтверждено."
        )

    return " ".join(parts)


# ── Extracting groups ────────────────────────────────────────

def _extract_groups_csv(
    data_json: str, group_column: str, metric_name: str,
    control_label: str, treatment_label: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract control and treatment arrays from CSV-based experiment."""
    df = pd.read_json(io.StringIO(data_json), orient="records")
    control = df[df[group_column] == control_label][metric_name].dropna().to_numpy(dtype=float)
    treatment = df[df[group_column] == treatment_label][metric_name].dropna().to_numpy(dtype=float)

    if len(control) == 0:
        raise ValueError(
            f"Контрольная группа ('{control_label}') пуста. "
            f"Проверьте значения в колонке '{group_column}'."
        )
    if len(treatment) == 0:
        raise ValueError(
            f"Тестовая группа ('{treatment_label}') пуста. "
            f"Проверьте значения в колонке '{group_column}'."
        )
    return control, treatment


def _extract_groups_manual(data_json: str) -> tuple[str, np.ndarray, np.ndarray]:
    """
    Extract groups from manual/aggregated experiment data.
    Returns (metric_type, control_array, treatment_array).
    For proportions: arrays of 0s and 1s matching the counts.
    For continuous: synthetic arrays from mean/std/n (for stats calculations).
    """
    data = json.loads(data_json)
    metric_type = data["metric_type"]

    if metric_type == "proportion":
        control = np.array(
            [1] * data["control_conversions"]
            + [0] * (data["control_size"] - data["control_conversions"])
        )
        treatment = np.array(
            [1] * data["treatment_conversions"]
            + [0] * (data["treatment_size"] - data["treatment_conversions"])
        )
        return "binary", control.astype(float), treatment.astype(float)
    else:
        # Generate synthetic data from aggregated stats
        rng = np.random.default_rng(42)
        control = rng.normal(
            data["control_mean"], data["control_std"], data["control_size"]
        )
        treatment = rng.normal(
            data["treatment_mean"], data["treatment_std"], data["treatment_size"]
        )
        return "continuous", control, treatment


# ── Main analysis function ───────────────────────────────────

def run_full_analysis(
    data_json: str,
    group_column: str | None,
    metric_name: str | None,
    control_label: str,
    treatment_label: str,
    input_mode: str,
    alpha: float = 0.05,
) -> FullAnalysisResult:
    """
    Run the complete analysis pipeline:
    1. Extract groups
    2. Detect metric type
    3. Run diagnostics (normality, variance)
    4. Select test automatically
    5. Run frequentist test
    6. Run Bayesian analysis
    7. Bootstrap CI
    8. Power analysis
    9. Generate recommendation
    """

    # 1. Extract groups
    if input_mode == "csv":
        if not group_column or not metric_name:
            raise ValueError("Для CSV-эксперимента нужны group_column и metric_name")
        control, treatment = _extract_groups_csv(
            data_json, group_column, metric_name, control_label, treatment_label
        )
        metric_type = detect_metric_type(
            pd.Series(np.concatenate([control, treatment]))
        )
    else:
        metric_type, control, treatment = _extract_groups_manual(data_json)

    n_control, n_treatment = len(control), len(treatment)

    # 2. Diagnostics
    diagnostics = DiagnosticsResult(
        metric_type=metric_type,
        n_control=n_control,
        n_treatment=n_treatment,
    )

    normality_info = {}
    variance_info = {}

    if metric_type == "continuous":
        normality_info = check_normality(control, treatment, alpha)
        diagnostics.shapiro_p_control = normality_info.get("shapiro_p_control")
        diagnostics.shapiro_p_treatment = normality_info.get("shapiro_p_treatment")
        diagnostics.dagostino_p_control = normality_info.get("dagostino_p_control")
        diagnostics.dagostino_p_treatment = normality_info.get("dagostino_p_treatment")
        diagnostics.is_normal = normality_info["is_normal"]

        variance_info = check_variance_equality(control, treatment, alpha)
        diagnostics.levene_p = variance_info["levene_p"]
        diagnostics.is_equal_variance = variance_info["is_equal_variance"]

    # 3. Select test
    selected_test = select_test(
        metric_type=metric_type,
        is_normal=diagnostics.is_normal,
        is_equal_variance=diagnostics.is_equal_variance,
        n_control=n_control,
        n_treatment=n_treatment,
    )

    # 4. Run frequentist test
    if selected_test.name == "z_test_proportions":
        stat, p_value = _run_z_test_proportions(control, treatment, alpha)
    else:
        runner = _TEST_RUNNERS[selected_test.name]
        stat, p_value = runner(control, treatment)

    is_significant = p_value < alpha

    # 5. Effect size & CI
    control_mean = float(np.mean(control))
    treatment_mean = float(np.mean(treatment))
    absolute_diff = treatment_mean - control_mean
    relative_diff_pct = (
        (absolute_diff / control_mean * 100) if control_mean != 0 else 0.0
    )

    if metric_type == "binary":
        effect_size = _cohens_h(control_mean, treatment_mean)
        effect_size_name = "Cohen's h"
        ci_lower, ci_upper = _ci_for_proportions_diff(
            control_mean, n_control, treatment_mean, n_treatment, alpha
        )
    else:
        effect_size = _cohens_d(control, treatment)
        effect_size_name = "Cohen's d"
        ci_lower, ci_upper = _ci_for_means_diff(control, treatment, alpha)

    effect_interpretation = _interpret_effect_size(effect_size, metric_type)

    # 6. Power
    power = _calculate_power(effect_size, n_control, n_treatment, alpha, metric_type)

    # 7. Sample size recommendation
    mde = abs(effect_size) if abs(effect_size) > 0.01 else 0.2
    required_n = _calculate_required_sample_size(mde, alpha, 0.8, metric_type)

    frequentist = FrequentistResult(
        test_name=selected_test.name,
        test_display_name=selected_test.display_name,
        statistic=stat,
        p_value=p_value,
        alpha=alpha,
        is_significant=is_significant,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        effect_size=effect_size,
        effect_size_name=effect_size_name,
        effect_size_interpretation=effect_interpretation,
        power=power,
        control_mean=control_mean,
        treatment_mean=treatment_mean,
        absolute_difference=absolute_diff,
        relative_difference_pct=relative_diff_pct,
    )

    # 8. Bayesian analysis
    if metric_type == "binary":
        bayesian = _bayesian_proportions(
            control_successes=int(control.sum()),
            control_total=n_control,
            treatment_successes=int(treatment.sum()),
            treatment_total=n_treatment,
        )
    else:
        bayesian = _bayesian_continuous(control, treatment)

    # 9. Bootstrap
    bootstrap_info = _bootstrap_ci(control, treatment, alpha=alpha)

    # 10. Sample size recommendation
    sample_size_rec = SampleSizeResult(
        required_per_group=required_n,
        mde_used=mde,
        alpha=alpha,
        power=0.8,
    )

    # 11. Recommendation text
    recommendation = _generate_recommendation(
        frequentist, bayesian, diagnostics, selected_test,
    )

    # Collect extra details
    details = {
        "normality": normality_info,
        "variance": variance_info,
        "bootstrap": bootstrap_info,
    }

    return FullAnalysisResult(
        diagnostics=diagnostics,
        selected_test=selected_test,
        frequentist=frequentist,
        bayesian=bayesian,
        sample_size_recommendation=sample_size_rec,
        recommendation=recommendation,
        details=details,
    )
