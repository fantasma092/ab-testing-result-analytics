"""
Visualization service: generates Plotly JSON figures for A/B test results.

All functions return a dict (Plotly figure as JSON-serializable dict)
that the frontend renders with react-plotly.js.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy import stats

# ── Shared palette ───────────────────────────────────────────

COLOR_CONTROL = "#5B8FF9"
COLOR_TREATMENT = "#5AD8A6"
COLOR_CI = "#FF6B6B"
COLOR_ZERO = "#999999"

LAYOUT_DEFAULTS = dict(
    template="plotly_white",
    font=dict(family="Inter, sans-serif", size=13),
    margin=dict(l=50, r=30, t=50, b=100),
    legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5),
    height=380,
)


def _fig_to_dict(fig: go.Figure) -> dict:
    """Convert Plotly figure to JSON-serializable dict."""
    return json.loads(fig.to_json())


# ── 1. Distribution (histogram + KDE) ───────────────────────

def distribution_plot(
    control: np.ndarray,
    treatment: np.ndarray,
    metric_type: str,
    metric_name: str = "Метрика",
) -> dict:
    """
    For continuous: overlaid histograms with KDE curves.
    For binary: grouped bar chart of conversion rates.
    """
    fig = go.Figure()

    if metric_type == "binary":
        # Bar chart: conversion rates
        cr_control = float(np.mean(control))
        cr_treatment = float(np.mean(treatment))

        fig.add_trace(go.Bar(
            x=["Контроль", "Тест"],
            y=[cr_control * 100, cr_treatment * 100],
            marker_color=[COLOR_CONTROL, COLOR_TREATMENT],
            text=[f"{cr_control:.1%}", f"{cr_treatment:.1%}"],
            textposition="outside",
            width=0.5,
        ))
        fig.update_layout(
            title="Конверсия по группам",
            yaxis_title="Конверсия (%)",
            showlegend=False,
            **LAYOUT_DEFAULTS,
        )
    else:
        # Histograms
        all_vals = np.concatenate([control, treatment])
        bin_count = min(50, max(15, int(np.sqrt(len(all_vals)))))
        bin_edges = np.linspace(np.min(all_vals), np.max(all_vals), bin_count + 1)

        fig.add_trace(go.Histogram(
            x=control,
            xbins=dict(start=float(bin_edges[0]), end=float(bin_edges[-1]),
                       size=float(bin_edges[1] - bin_edges[0])),
            name="Контроль",
            marker_color=COLOR_CONTROL,
            opacity=0.6,
            histnorm="probability density",
        ))
        fig.add_trace(go.Histogram(
            x=treatment,
            xbins=dict(start=float(bin_edges[0]), end=float(bin_edges[-1]),
                       size=float(bin_edges[1] - bin_edges[0])),
            name="Тест",
            marker_color=COLOR_TREATMENT,
            opacity=0.6,
            histnorm="probability density",
        ))

        # KDE curves
        x_range = np.linspace(float(np.min(all_vals)), float(np.max(all_vals)), 200)
        if np.std(control) > 0:
            kde_c = stats.gaussian_kde(control)
            fig.add_trace(go.Scatter(
                x=x_range, y=kde_c(x_range),
                mode="lines", name="Контроль (KDE)",
                line=dict(color=COLOR_CONTROL, width=2.5),
            ))
        if np.std(treatment) > 0:
            kde_t = stats.gaussian_kde(treatment)
            fig.add_trace(go.Scatter(
                x=x_range, y=kde_t(x_range),
                mode="lines", name="Тест (KDE)",
                line=dict(color=COLOR_TREATMENT, width=2.5),
            ))

        fig.update_layout(
            title=f"Распределение: {metric_name}",
            xaxis_title=metric_name,
            yaxis_title="Плотность",
            barmode="overlay",
            **LAYOUT_DEFAULTS,
        )

    return _fig_to_dict(fig)


# ── 2. Box plot ──────────────────────────────────────────────

def box_plot(
    control: np.ndarray,
    treatment: np.ndarray,
    metric_name: str = "Метрика",
) -> dict:
    """Side-by-side box plots for visual comparison of distributions."""
    fig = go.Figure()

    fig.add_trace(go.Box(
        y=control,
        name="Контроль",
        marker_color=COLOR_CONTROL,
        boxmean="sd",
        jitter=0.3,
        pointpos=-1.5,
        boxpoints="outliers",
    ))
    fig.add_trace(go.Box(
        y=treatment,
        name="Тест",
        marker_color=COLOR_TREATMENT,
        boxmean="sd",
        jitter=0.3,
        pointpos=-1.5,
        boxpoints="outliers",
    ))

    fig.update_layout(
        title=f"Сравнение групп: {metric_name}",
        yaxis_title=metric_name,
        showlegend=False,
        **LAYOUT_DEFAULTS,
    )

    return _fig_to_dict(fig)


# ── 3. Confidence interval plot ──────────────────────────────

def confidence_interval_plot(
    ci_lower: float,
    ci_upper: float,
    point_estimate: float,
    boot_ci_lower: float,
    boot_ci_upper: float,
    bayes_ci_lower: float,
    bayes_ci_upper: float,
    alpha: float = 0.05,
) -> dict:
    """
    Horizontal dot-and-whisker plot comparing CIs from 3 methods:
    frequentist, bootstrap, Bayesian.
    """
    fig = go.Figure()

    methods = ["Частотный", "Bootstrap", "Байесовский"]
    lowers = [ci_lower, boot_ci_lower, bayes_ci_lower]
    uppers = [ci_upper, boot_ci_upper, bayes_ci_upper]
    centers = [
        point_estimate,
        (boot_ci_lower + boot_ci_upper) / 2,
        (bayes_ci_lower + bayes_ci_upper) / 2,
    ]
    colors = [COLOR_CONTROL, COLOR_TREATMENT, "#FAAD14"]

    for i, method in enumerate(methods):
        fig.add_trace(go.Scatter(
            x=[lowers[i], uppers[i]],
            y=[method, method],
            mode="lines",
            line=dict(color=colors[i], width=4),
            showlegend=False,
            hoverinfo="skip",
        ))
        fig.add_trace(go.Scatter(
            x=[centers[i]],
            y=[method],
            mode="markers",
            marker=dict(color=colors[i], size=12, symbol="diamond"),
            name=method,
            hovertemplate=f"{method}<br>Оценка: %{{x:.4f}}<br>ДИ: [{lowers[i]:.4f}, {uppers[i]:.4f}]<extra></extra>",
        ))

    # Zero line
    fig.add_vline(
        x=0, line_dash="dash", line_color=COLOR_ZERO,
        annotation_text="Нет эффекта", annotation_position="top",
    )

    confidence_layout = {
        **LAYOUT_DEFAULTS,
        "height": 330,
        "margin": {**LAYOUT_DEFAULTS["margin"], "b": 120},
        "legend": dict(
            orientation="h",
            yanchor="top",
            y=-0.3,
            xanchor="center",
            x=0.5,
        ),
    }

    fig.update_layout(
        **confidence_layout,
        title=f"Доверительные интервалы ({int((1 - alpha) * 100)}%)",
        xaxis_title="Разница (Тест − Контроль)",
        xaxis=dict(title_standoff=20),
    )

    return _fig_to_dict(fig)


# ── 4. Power curve ───────────────────────────────────────────

def power_curve_plot(
    observed_effect: float,
    n_control: int,
    n_treatment: int,
    alpha: float,
    metric_type: str,
) -> dict:
    """
    Power as a function of sample size, with current position marked.
    Shows how much more data you'd need for 80% power.
    """
    from statsmodels.stats.power import NormalIndPower, TTestIndPower

    if abs(observed_effect) < 0.001:
        observed_effect = 0.2  # default small effect

    power_analysis = NormalIndPower() if metric_type == "binary" else TTestIndPower()
    ratio = n_treatment / n_control if n_control > 0 else 1.0

    # Sample sizes to plot
    max_n = max(n_control * 4, 500)
    ns = np.arange(10, max_n, max(1, max_n // 200))
    powers = []
    for n in ns:
        try:
            p = power_analysis.power(
                effect_size=abs(observed_effect), nobs1=n,
                alpha=alpha, ratio=ratio, alternative="two-sided",
            )
            powers.append(min(float(p), 1.0))
        except Exception:
            powers.append(0.0)

    # Current power
    try:
        current_power = power_analysis.power(
            effect_size=abs(observed_effect), nobs1=n_control,
            alpha=alpha, ratio=ratio, alternative="two-sided",
        )
    except Exception:
        current_power = 0.0

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=ns.tolist(), y=powers,
        mode="lines",
        line=dict(color=COLOR_CONTROL, width=2.5),
        name="Мощность",
        hovertemplate="n = %{x}<br>Мощность = %{y:.1%}<extra></extra>",
    ))

    # 80% threshold
    fig.add_hline(
        y=0.8, line_dash="dash", line_color=COLOR_CI,
        annotation_text="80%", annotation_position="right",
    )

    # Current point
    fig.add_trace(go.Scatter(
        x=[n_control], y=[min(float(current_power), 1.0)],
        mode="markers",
        marker=dict(color=COLOR_CI, size=14, symbol="star"),
        name=f"Текущее (n={n_control})",
        hovertemplate=f"Текущее: n={n_control}<br>Мощность = {current_power:.1%}<extra></extra>",
    ))

    fig.update_layout(
        title="Зависимость мощности от размера выборки",
        xaxis_title="Размер выборки (на группу)",
        yaxis_title="Мощность",
        yaxis=dict(range=[0, 1.05], tickformat=".0%"),
        **LAYOUT_DEFAULTS,
    )

    return _fig_to_dict(fig)


# ── 5. Bayesian posterior ────────────────────────────────────

def bayesian_posterior_plot(
    control: np.ndarray,
    treatment: np.ndarray,
    metric_type: str,
    n_samples: int = 50_000,
) -> dict:
    """
    Plot posterior distributions for both groups and
    the distribution of the difference (lift).
    """
    rng = np.random.default_rng(42)

    if metric_type == "binary":
        a_c = int(np.sum(control)) + 1
        b_c = int(len(control) - np.sum(control)) + 1
        a_t = int(np.sum(treatment)) + 1
        b_t = int(len(treatment) - np.sum(treatment)) + 1
        samples_c = rng.beta(a_c, b_c, size=n_samples)
        samples_t = rng.beta(a_t, b_t, size=n_samples)
        xlabel = "Конверсия"
    else:
        def _sample_post(data):
            n = len(data)
            mean = np.mean(data)
            var = np.var(data, ddof=1)
            kappa_n = 1 + n
            mu_n = (mean + n * mean) / kappa_n
            alpha_n = 1 + n / 2
            beta_n = 1 + 0.5 * (n - 1) * var + (n * (mean - mean) ** 2 / (2 * kappa_n))
            sigma2 = 1.0 / rng.gamma(alpha_n, 1.0 / beta_n, size=n_samples)
            return rng.normal(mu_n, np.sqrt(sigma2 / kappa_n))
        samples_c = _sample_post(control)
        samples_t = _sample_post(treatment)
        xlabel = "Среднее значение"

    diff = samples_t - samples_c

    fig = go.Figure()

    # Difference distribution
    fig.add_trace(go.Histogram(
        x=diff,
        nbinsx=80,
        name="Разница (B − A)",
        marker_color="#FAAD14",
        opacity=0.7,
        histnorm="probability density",
    ))

    # KDE for diff
    if np.std(diff) > 0:
        x_range = np.linspace(float(np.percentile(diff, 0.5)),
                              float(np.percentile(diff, 99.5)), 200)
        kde = stats.gaussian_kde(diff)
        fig.add_trace(go.Scatter(
            x=x_range, y=kde(x_range),
            mode="lines", name="Плотность",
            line=dict(color="#D48806", width=2.5),
        ))

    # Zero line
    fig.add_vline(x=0, line_dash="dash", line_color=COLOR_ZERO,
                  annotation_text="Нет эффекта")

    # Probability annotation
    prob_b = float(np.mean(diff > 0))
    fig.add_annotation(
        x=float(np.percentile(diff, 75)),
        y=0.85,
        yref="paper",
        text=f"P(B > A) = {prob_b:.1%}",
        showarrow=False,
        font=dict(size=15, color="#3f8600" if prob_b > 0.5 else "#cf1322"),
    )

    fig.update_layout(
        title="Апостериорное распределение разницы",
        xaxis_title=f"Разница ({xlabel})",
        yaxis_title="Плотность",
        **LAYOUT_DEFAULTS,
    )

    return _fig_to_dict(fig)


# ── Aggregated: all charts ───────────────────────────────────

def generate_all_charts(
    control: np.ndarray,
    treatment: np.ndarray,
    metric_type: str,
    metric_name: str,
    ci_lower: float,
    ci_upper: float,
    point_estimate: float,
    boot_ci_lower: float,
    boot_ci_upper: float,
    bayes_ci_lower: float,
    bayes_ci_upper: float,
    effect_size: float,
    n_control: int,
    n_treatment: int,
    alpha: float,
) -> dict:
    """Generate all charts and return as a dict of Plotly JSON figures."""
    charts = {}

    charts["distribution"] = distribution_plot(
        control, treatment, metric_type, metric_name,
    )

    if metric_type == "continuous":
        charts["boxplot"] = box_plot(control, treatment, metric_name)

    charts["confidence_intervals"] = confidence_interval_plot(
        ci_lower, ci_upper, point_estimate,
        boot_ci_lower, boot_ci_upper,
        bayes_ci_lower, bayes_ci_upper,
        alpha,
    )

    charts["power_curve"] = power_curve_plot(
        effect_size, n_control, n_treatment, alpha, metric_type,
    )

    charts["bayesian_posterior"] = bayesian_posterior_plot(
        control, treatment, metric_type,
    )

    return charts
