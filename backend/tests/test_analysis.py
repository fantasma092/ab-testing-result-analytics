"""Tests for the statistical analysis engine (Phase 4)."""

import io
import json

import numpy as np
import pytest

from app.services.stats_service import (
    FullAnalysisResult,
    check_normality,
    check_variance_equality,
    detect_metric_type,
    run_full_analysis,
    select_test,
)


# ── Unit tests: metric type detection ────────────────────────

class TestDetectMetricType:
    def test_binary_integers(self):
        import pandas as pd
        s = pd.Series([0, 1, 1, 0, 1, 0])
        assert detect_metric_type(s) == "binary"

    def test_binary_floats(self):
        import pandas as pd
        s = pd.Series([0.0, 1.0, 1.0, 0.0])
        assert detect_metric_type(s) == "binary"

    def test_continuous(self):
        import pandas as pd
        s = pd.Series([1.5, 2.3, 4.7, 0.0, 3.2])
        assert detect_metric_type(s) == "continuous"


# ── Unit tests: normality check ──────────────────────────────

class TestNormality:
    def test_normal_data(self):
        rng = np.random.default_rng(42)
        a = rng.normal(10, 2, 100)
        b = rng.normal(10, 2, 100)
        result = check_normality(a, b)
        assert result["is_normal"] == True

    def test_skewed_data(self):
        rng = np.random.default_rng(42)
        a = rng.exponential(2, 200)
        b = rng.exponential(2, 200)
        result = check_normality(a, b)
        assert result["is_normal"] == False


# ── Unit tests: variance equality ────────────────────────────

class TestVariance:
    def test_equal_variance(self):
        rng = np.random.default_rng(42)
        a = rng.normal(10, 2, 100)
        b = rng.normal(12, 2, 100)
        result = check_variance_equality(a, b)
        assert result["is_equal_variance"] == True

    def test_unequal_variance(self):
        rng = np.random.default_rng(42)
        a = rng.normal(10, 1, 100)
        b = rng.normal(10, 5, 100)
        result = check_variance_equality(a, b)
        assert result["is_equal_variance"] == False


# ── Unit tests: test selection ───────────────────────────────

class TestSelectTest:
    def test_binary_large_sample(self):
        sel = select_test("binary", False, False, 100, 100)
        assert sel.name == "z_test_proportions"

    def test_binary_medium_sample(self):
        sel = select_test("binary", False, False, 25, 25)
        assert sel.name == "chi_squared"

    def test_binary_small_sample(self):
        sel = select_test("binary", False, False, 10, 10)
        assert sel.name == "fisher_exact"

    def test_binary_very_small_sample(self):
        sel = select_test("binary", False, False, 3, 4)
        assert sel.name == "barnard_exact"

    def test_continuous_normal_equal_var(self):
        sel = select_test("continuous", True, True, 50, 50)
        assert sel.name == "student_ttest"

    def test_continuous_normal_unequal_var(self):
        sel = select_test("continuous", True, False, 50, 50)
        assert sel.name == "welch_ttest"

    def test_continuous_non_normal(self):
        sel = select_test("continuous", False, True, 50, 50)
        assert sel.name == "mannwhitney"


# ── Integration test: full analysis (CSV, continuous) ────────

class TestFullAnalysisCsvContinuous:
    def _make_csv_data_json(self):
        """Create JSON data simulating a CSV with continuous metric."""
        rng = np.random.default_rng(42)
        rows = []
        for i in range(50):
            rows.append({"user_id": i + 1, "group": "control", "revenue": float(rng.normal(20, 5))})
        for i in range(50):
            rows.append({"user_id": i + 51, "group": "treatment", "revenue": float(rng.normal(25, 5))})
        return json.dumps(rows)

    def test_returns_full_result(self):
        data_json = self._make_csv_data_json()
        result = run_full_analysis(
            data_json=data_json,
            group_column="group",
            metric_name="revenue",
            control_label="control",
            treatment_label="treatment",
            input_mode="csv",
            alpha=0.05,
        )
        assert isinstance(result, FullAnalysisResult)
        assert result.diagnostics.metric_type == "continuous"
        assert result.diagnostics.n_control == 50
        assert result.diagnostics.n_treatment == 50
        assert result.frequentist.p_value < 0.05  # should be significant
        assert result.frequentist.is_significant is True
        assert result.bayesian.prob_b_better > 0.9
        assert len(result.recommendation) > 0

    def test_effect_size_positive(self):
        data_json = self._make_csv_data_json()
        result = run_full_analysis(
            data_json=data_json,
            group_column="group",
            metric_name="revenue",
            control_label="control",
            treatment_label="treatment",
            input_mode="csv",
        )
        # Treatment mean (25) > control mean (20), so effect should be positive
        assert result.frequentist.effect_size > 0
        assert result.frequentist.treatment_mean > result.frequentist.control_mean


# ── Integration test: full analysis (CSV, binary) ────────────

class TestFullAnalysisCsvBinary:
    def _make_binary_data_json(self):
        rng = np.random.default_rng(42)
        rows = []
        for i in range(100):
            rows.append({"user_id": i + 1, "group": "control", "converted": int(rng.random() < 0.10)})
        for i in range(100):
            rows.append({"user_id": i + 101, "group": "treatment", "converted": int(rng.random() < 0.30)})
        return json.dumps(rows)

    def test_binary_analysis(self):
        data_json = self._make_binary_data_json()
        result = run_full_analysis(
            data_json=data_json,
            group_column="group",
            metric_name="converted",
            control_label="control",
            treatment_label="treatment",
            input_mode="csv",
        )
        assert result.diagnostics.metric_type == "binary"
        assert result.selected_test.name == "z_test_proportions"
        assert result.frequentist.p_value < 0.05
        assert result.bayesian.prob_b_better > 0.9


# ── Integration test: full analysis (manual, proportions) ────

class TestFullAnalysisManual:
    def test_manual_proportions(self):
        data_json = json.dumps({
            "metric_type": "proportion",
            "control_size": 1000,
            "control_conversions": 100,
            "treatment_size": 1000,
            "treatment_conversions": 150,
        })
        result = run_full_analysis(
            data_json=data_json,
            group_column=None,
            metric_name=None,
            control_label="control",
            treatment_label="treatment",
            input_mode="manual",
        )
        assert result.diagnostics.metric_type == "binary"
        assert result.frequentist.control_mean == pytest.approx(0.1, abs=0.001)
        assert result.frequentist.treatment_mean == pytest.approx(0.15, abs=0.001)

    def test_manual_continuous(self):
        data_json = json.dumps({
            "metric_type": "continuous",
            "control_size": 200,
            "control_mean": 50.0,
            "control_std": 10.0,
            "treatment_size": 200,
            "treatment_mean": 55.0,
            "treatment_std": 10.0,
        })
        result = run_full_analysis(
            data_json=data_json,
            group_column=None,
            metric_name=None,
            control_label="control",
            treatment_label="treatment",
            input_mode="manual",
        )
        assert result.diagnostics.metric_type == "continuous"
        assert result.frequentist.effect_size > 0


# ── Integration test: non-significant result ─────────────────

class TestNonSignificant:
    def test_no_difference(self):
        rng = np.random.default_rng(42)
        rows = []
        for i in range(50):
            rows.append({"group": "control", "value": float(rng.normal(10, 2))})
        for i in range(50):
            rows.append({"group": "treatment", "value": float(rng.normal(10, 2))})
        data_json = json.dumps(rows)

        result = run_full_analysis(
            data_json=data_json,
            group_column="group",
            metric_name="value",
            control_label="control",
            treatment_label="treatment",
            input_mode="csv",
        )
        assert result.frequentist.is_significant is False


# ── API endpoint tests ───────────────────────────────────────

class TestAnalysisAPI:
    def _create_csv_experiment(self, client, auth_headers):
        """Helper: upload a CSV experiment and return its ID."""
        csv_content = "user_id,group,revenue\n"
        rng = np.random.default_rng(42)
        for i in range(30):
            csv_content += f"{i + 1},control,{rng.normal(20, 5):.2f}\n"
        for i in range(30):
            csv_content += f"{i + 31},treatment,{rng.normal(25, 5):.2f}\n"

        resp = client.post(
            "/experiments/upload-csv",
            files={"file": ("test.csv", io.BytesIO(csv_content.encode()), "text/csv")},
            data={
                "name": "Test experiment",
                "metric_name": "revenue",
                "group_column": "group",
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200
        return resp.json()["id"]

    def _create_manual_experiment(self, client, auth_headers):
        resp = client.post(
            "/experiments/manual",
            json={
                "name": "Manual test",
                "metric_type": "proportion",
                "proportions": {
                    "control_size": 500,
                    "control_conversions": 50,
                    "treatment_size": 500,
                    "treatment_conversions": 80,
                },
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200
        return resp.json()["id"]

    def test_run_analysis_csv(self, client, auth_headers):
        exp_id = self._create_csv_experiment(client, auth_headers)
        resp = client.post(
            "/analysis/run",
            json={"experiment_id": exp_id, "alpha": 0.05},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "diagnostics" in data
        assert "frequentist" in data
        assert "bayesian" in data
        assert "bootstrap" in data
        assert "recommendation" in data
        assert data["frequentist"]["p_value"] < 1.0

    def test_run_analysis_manual(self, client, auth_headers):
        exp_id = self._create_manual_experiment(client, auth_headers)
        resp = client.post(
            "/analysis/run",
            json={"experiment_id": exp_id},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["diagnostics"]["metric_type"] == "binary"
        assert data["selected_test"]["name"] == "z_test_proportions"

    def test_get_analysis(self, client, auth_headers):
        exp_id = self._create_csv_experiment(client, auth_headers)
        # Run first
        client.post(
            "/analysis/run",
            json={"experiment_id": exp_id},
            headers=auth_headers,
        )
        # Then get
        resp = client.get(f"/analysis/{exp_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["experiment_id"] == exp_id

    def test_get_analysis_not_found(self, client, auth_headers):
        exp_id = self._create_csv_experiment(client, auth_headers)
        resp = client.get(f"/analysis/{exp_id}", headers=auth_headers)
        assert resp.status_code == 404

    def test_analysis_history(self, client, auth_headers):
        exp_id = self._create_csv_experiment(client, auth_headers)
        # Run twice with different alphas
        client.post("/analysis/run", json={"experiment_id": exp_id, "alpha": 0.05}, headers=auth_headers)
        client.post("/analysis/run", json={"experiment_id": exp_id, "alpha": 0.01}, headers=auth_headers)

        resp = client.get(f"/analysis/{exp_id}/history", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_analysis_requires_auth(self, client):
        resp = client.post("/analysis/run", json={"experiment_id": 1})
        assert resp.status_code == 401

    def test_analysis_wrong_experiment(self, client, auth_headers):
        resp = client.post(
            "/analysis/run",
            json={"experiment_id": 9999},
            headers=auth_headers,
        )
        assert resp.status_code == 404

    def test_custom_alpha(self, client, auth_headers):
        exp_id = self._create_csv_experiment(client, auth_headers)
        resp = client.post(
            "/analysis/run",
            json={"experiment_id": exp_id, "alpha": 0.01},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["frequentist"]["alpha"] == 0.01
