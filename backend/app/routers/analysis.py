import json
from dataclasses import asdict

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session


class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder that handles numpy types."""

    def default(self, obj):
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, (np.bool_,)):
            return bool(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)

from app.dependencies import get_current_user, get_db
from app.models.experiment import AnalysisResult, Experiment
from app.models.user import User
from app.schemas.analysis import (
    AnalysisListItem,
    AnalysisRequest,
    AnalysisResponse,
    BayesianSchema,
    BootstrapSchema,
    DiagnosticsSchema,
    FrequentistSchema,
    SampleSizeSchema,
    TestSelectionSchema,
)
from app.services.stats_service import run_full_analysis

router = APIRouter(prefix="/analysis", tags=["analysis"])


def _get_user_experiment(experiment_id: int, user: User, db: Session) -> Experiment:
    exp = (
        db.query(Experiment)
        .filter(Experiment.id == experiment_id, Experiment.user_id == user.id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Эксперимент не найден")
    return exp


def _build_response(ar: AnalysisResult) -> AnalysisResponse:
    details = json.loads(ar.details_json) if ar.details_json else {}
    diag = details.get("diagnostics", {})
    test_sel = details.get("selected_test", {})
    freq = details.get("frequentist", {})
    bayes = details.get("bayesian", {})
    bootstrap = details.get("bootstrap", {})
    sample_size = details.get("sample_size_recommendation", {})
    recommendation = details.get("recommendation", "")

    return AnalysisResponse(
        id=ar.id,
        experiment_id=ar.experiment_id,
        diagnostics=DiagnosticsSchema(**diag),
        selected_test=TestSelectionSchema(**test_sel),
        frequentist=FrequentistSchema(**freq),
        bayesian=BayesianSchema(**bayes),
        bootstrap=BootstrapSchema(**bootstrap),
        sample_size_recommendation=SampleSizeSchema(**sample_size),
        recommendation=recommendation,
        created_at=ar.created_at,
    )


# ─── Run analysis ────────────────────────────────────────────

@router.post("/run", response_model=AnalysisResponse)
def run_analysis(
    request: AnalysisRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exp = _get_user_experiment(request.experiment_id, current_user, db)

    if not exp.data_json:
        raise HTTPException(status_code=400, detail="У эксперимента нет данных для анализа")

    try:
        result = run_full_analysis(
            data_json=exp.data_json,
            group_column=exp.group_column,
            metric_name=exp.metric_name,
            control_label=exp.control_label or "control",
            treatment_label=exp.treatment_label or "treatment",
            input_mode=exp.input_mode or "csv",
            alpha=request.alpha,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Ошибка при выполнении анализа: {str(e)}",
        )

    # Store everything in details_json for full reconstruction
    full_details = {
        "diagnostics": asdict(result.diagnostics),
        "selected_test": asdict(result.selected_test),
        "frequentist": asdict(result.frequentist),
        "bayesian": asdict(result.bayesian),
        "bootstrap": result.details.get("bootstrap", {}),
        "sample_size_recommendation": asdict(result.sample_size_recommendation),
        "recommendation": result.recommendation,
    }

    # Save to DB
    ar = AnalysisResult(
        experiment_id=exp.id,
        test_name=result.selected_test.name,
        p_value=result.frequentist.p_value,
        effect_size=result.frequentist.effect_size,
        power=result.frequentist.power,
        ci_lower=result.frequentist.ci_lower,
        ci_upper=result.frequentist.ci_upper,
        is_significant=result.frequentist.is_significant,
        alpha=request.alpha,
        details_json=json.dumps(full_details, ensure_ascii=False, cls=_NumpyEncoder),
    )
    db.add(ar)
    db.commit()
    db.refresh(ar)

    return _build_response(ar)


# ─── Get latest analysis for experiment ──────────────────────

@router.get("/{experiment_id}", response_model=AnalysisResponse)
def get_analysis(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Verify ownership
    _get_user_experiment(experiment_id, current_user, db)

    ar = (
        db.query(AnalysisResult)
        .filter(AnalysisResult.experiment_id == experiment_id)
        .order_by(AnalysisResult.created_at.desc())
        .first()
    )
    if not ar:
        raise HTTPException(
            status_code=404, detail="Анализ ещё не выполнен для этого эксперимента"
        )

    return _build_response(ar)


# ─── List all analyses for experiment ────────────────────────

@router.get("/{experiment_id}/history", response_model=list[AnalysisListItem])
def list_analyses(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_user_experiment(experiment_id, current_user, db)

    results = (
        db.query(AnalysisResult)
        .filter(AnalysisResult.experiment_id == experiment_id)
        .order_by(AnalysisResult.created_at.desc())
        .all()
    )
    return [
        AnalysisListItem(
            id=r.id,
            experiment_id=r.experiment_id,
            test_name=r.test_name,
            p_value=r.p_value,
            is_significant=r.is_significant,
            alpha=r.alpha,
            created_at=r.created_at,
        )
        for r in results
    ]
