import io
import json

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models.experiment import AnalysisResult, Experiment
from app.models.user import User
from app.services.data_service import json_to_dataframe
from app.services.stats_service import detect_metric_type
from app.services.viz_service import generate_all_charts

router = APIRouter(prefix="/visualization", tags=["visualization"])


def _get_user_experiment(experiment_id: int, user: User, db: Session) -> Experiment:
    exp = (
        db.query(Experiment)
        .filter(Experiment.id == experiment_id, Experiment.user_id == user.id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Эксперимент не найден")
    return exp


def _extract_arrays(exp: Experiment) -> tuple[np.ndarray, np.ndarray, str]:
    """Extract control/treatment arrays and metric_type from experiment."""
    if exp.input_mode == "manual":
        data = json.loads(exp.data_json)
        if data["metric_type"] == "proportion":
            control = np.array(
                [1] * data["control_conversions"]
                + [0] * (data["control_size"] - data["control_conversions"]),
                dtype=float,
            )
            treatment = np.array(
                [1] * data["treatment_conversions"]
                + [0] * (data["treatment_size"] - data["treatment_conversions"]),
                dtype=float,
            )
            return control, treatment, "binary"
        else:
            rng = np.random.default_rng(42)
            control = rng.normal(data["control_mean"], data["control_std"], data["control_size"])
            treatment = rng.normal(data["treatment_mean"], data["treatment_std"], data["treatment_size"])
            return control, treatment, "continuous"
    else:
        df = json_to_dataframe(exp.data_json)
        control = (
            df[df[exp.group_column] == (exp.control_label or "control")]
            [exp.metric_name].dropna().to_numpy(dtype=float)
        )
        treatment = (
            df[df[exp.group_column] == (exp.treatment_label or "treatment")]
            [exp.metric_name].dropna().to_numpy(dtype=float)
        )
        metric_type = detect_metric_type(pd.Series(np.concatenate([control, treatment])))
        return control, treatment, metric_type


@router.get("/{experiment_id}/charts")
def get_charts(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exp = _get_user_experiment(experiment_id, current_user, db)

    if not exp.data_json:
        raise HTTPException(status_code=400, detail="У эксперимента нет данных")

    # Need analysis results for CI values
    ar = (
        db.query(AnalysisResult)
        .filter(AnalysisResult.experiment_id == experiment_id)
        .order_by(AnalysisResult.created_at.desc())
        .first()
    )
    if not ar:
        raise HTTPException(
            status_code=404,
            detail="Сначала запустите анализ, чтобы построить графики",
        )

    control, treatment, metric_type = _extract_arrays(exp)

    details = json.loads(ar.details_json) if ar.details_json else {}
    freq = details.get("frequentist", {})
    boot = details.get("bootstrap", {})
    bayes = details.get("bayesian", {})

    charts = generate_all_charts(
        control=control,
        treatment=treatment,
        metric_type=metric_type,
        metric_name=exp.metric_name or "Метрика",
        ci_lower=freq.get("ci_lower", 0),
        ci_upper=freq.get("ci_upper", 0),
        point_estimate=freq.get("absolute_difference", 0),
        boot_ci_lower=boot.get("bootstrap_ci_lower", 0),
        boot_ci_upper=boot.get("bootstrap_ci_upper", 0),
        bayes_ci_lower=bayes.get("credible_interval_lower", 0),
        bayes_ci_upper=bayes.get("credible_interval_upper", 0),
        effect_size=freq.get("effect_size", 0.2),
        n_control=len(control),
        n_treatment=len(treatment),
        alpha=ar.alpha or 0.05,
    )

    return charts
