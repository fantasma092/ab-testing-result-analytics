import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models.experiment import Experiment
from app.models.user import User
from app.schemas.experiment import (
    ColumnSuggestions,
    DataPreview,
    ExperimentListItem,
    ExperimentResponse,
    ManualExperimentCreate,
)
from app.services.data_service import (
    dataframe_to_json,
    detect_columns,
    json_to_dataframe,
    parse_csv,
    validate_columns,
)

router = APIRouter(prefix="/experiments", tags=["experiments"])


def _get_experiment_or_404(
    experiment_id: int, user: User, db: Session
) -> Experiment:
    exp = (
        db.query(Experiment)
        .filter(Experiment.id == experiment_id, Experiment.user_id == user.id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Эксперимент не найден")
    return exp


def _build_response(exp: Experiment) -> ExperimentResponse:
    row_count = None
    if exp.data_json:
        try:
            data = json.loads(exp.data_json)
            row_count = len(data) if isinstance(data, list) else None
        except (json.JSONDecodeError, TypeError):
            pass

    return ExperimentResponse(
        id=exp.id,
        name=exp.name,
        description=exp.description or "",
        metric_name=exp.metric_name,
        group_column=exp.group_column,
        control_label=exp.control_label or "control",
        treatment_label=exp.treatment_label or "treatment",
        input_mode=exp.input_mode or "csv",
        row_count=row_count,
        created_at=exp.created_at,
    )


# ─── CSV Upload ───────────────────────────────────────────────

@router.post("/upload-csv", response_model=ExperimentResponse)
async def upload_csv(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str = Form(""),
    metric_name: str = Form(...),
    group_column: str = Form(...),
    control_label: str = Form("control"),
    treatment_label: str = Form("treatment"),
    remove_nulls: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Допускаются только CSV-файлы")

    try:
        df = await parse_csv(file)
        if remove_nulls:
            df = df.dropna(how="any")
        if df.empty or len(df) < 2:
            raise ValueError("После удаления пустых строк в файле не осталось достаточного количества данных")
        validate_columns(df, metric_name, group_column)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    experiment = Experiment(
        user_id=current_user.id,
        name=name,
        description=description,
        metric_name=metric_name,
        group_column=group_column,
        control_label=control_label,
        treatment_label=treatment_label,
        input_mode="csv",
        data_json=dataframe_to_json(df),
    )
    db.add(experiment)
    db.commit()
    db.refresh(experiment)

    return _build_response(experiment)


# ─── Column detection (upload CSV first, get suggestions) ─────

@router.post("/detect-columns", response_model=ColumnSuggestions)
async def detect_csv_columns(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Допускаются только CSV-файлы")

    try:
        df = await parse_csv(file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    suggestions = detect_columns(df)
    return ColumnSuggestions(**suggestions)


# ─── Manual / aggregated input ────────────────────────────────

@router.post("/manual", response_model=ExperimentResponse)
def create_manual(
    data: ManualExperimentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if data.metric_type == "proportion":
        if not data.proportions:
            raise HTTPException(
                status_code=400, detail="Для типа 'proportion' нужны данные пропорций"
            )
        p = data.proportions
        data_json = json.dumps({
            "metric_type": "proportion",
            "control_size": p.control_size,
            "control_conversions": p.control_conversions,
            "treatment_size": p.treatment_size,
            "treatment_conversions": p.treatment_conversions,
        })
        metric_name = "conversion"
    elif data.metric_type == "continuous":
        if not data.continuous:
            raise HTTPException(
                status_code=400, detail="Для типа 'continuous' нужны данные средних"
            )
        c = data.continuous
        data_json = json.dumps({
            "metric_type": "continuous",
            "control_size": c.control_size,
            "control_mean": c.control_mean,
            "control_std": c.control_std,
            "treatment_size": c.treatment_size,
            "treatment_mean": c.treatment_mean,
            "treatment_std": c.treatment_std,
        })
        metric_name = "continuous_metric"
    else:
        raise HTTPException(
            status_code=400,
            detail="metric_type должен быть 'proportion' или 'continuous'",
        )

    experiment = Experiment(
        user_id=current_user.id,
        name=data.name,
        description=data.description,
        metric_name=metric_name,
        group_column=None,
        control_label="control",
        treatment_label="treatment",
        input_mode="manual",
        data_json=data_json,
    )
    db.add(experiment)
    db.commit()
    db.refresh(experiment)

    return _build_response(experiment)


# ─── List / Read / Delete ─────────────────────────────────────

@router.get("/", response_model=list[ExperimentListItem])
def list_experiments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    experiments = (
        db.query(Experiment)
        .filter(Experiment.user_id == current_user.id)
        .order_by(Experiment.created_at.desc())
        .all()
    )
    return [
        ExperimentListItem(
            id=e.id,
            name=e.name,
            metric_name=e.metric_name,
            input_mode=e.input_mode or "csv",
            created_at=e.created_at,
        )
        for e in experiments
    ]


@router.get("/{experiment_id}", response_model=ExperimentResponse)
def get_experiment(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exp = _get_experiment_or_404(experiment_id, current_user, db)
    return _build_response(exp)


@router.get("/{experiment_id}/preview", response_model=DataPreview)
def get_preview(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exp = _get_experiment_or_404(experiment_id, current_user, db)

    if exp.input_mode == "manual":
        # For manual input, return the aggregated data as a single-row preview
        data = json.loads(exp.data_json)
        return DataPreview(
            columns=list(data.keys()),
            rows=[data],
            total_rows=1,
        )

    df = json_to_dataframe(exp.data_json)
    preview_rows = df.head(50).to_dict(orient="records")

    return DataPreview(
        columns=df.columns.tolist(),
        rows=preview_rows,
        total_rows=len(df),
    )


@router.delete("/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experiment(
    experiment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exp = _get_experiment_or_404(experiment_id, current_user, db)
    db.delete(exp)
    db.commit()
