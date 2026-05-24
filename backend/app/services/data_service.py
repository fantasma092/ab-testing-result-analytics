import io

import pandas as pd
from fastapi import UploadFile


async def parse_csv(file: UploadFile) -> pd.DataFrame:
    """Read uploaded CSV file into a DataFrame."""
    contents = await file.read()
    if not contents.strip():
        raise ValueError("Файл пуст")

    df = pd.read_csv(io.BytesIO(contents))

    if df.empty or len(df) < 2:
        raise ValueError("Файл должен содержать минимум 2 строки данных")

    if len(df.columns) < 2:
        raise ValueError("Файл должен содержать минимум 2 колонки")

    return df


def validate_columns(
    df: pd.DataFrame, metric_name: str, group_column: str
) -> None:
    """Check that the specified columns are valid for an A/B test."""
    if group_column not in df.columns:
        raise ValueError(f"Колонка группы '{group_column}' не найдена в данных")

    if metric_name not in df.columns:
        raise ValueError(f"Колонка метрики '{metric_name}' не найдена в данных")

    if metric_name == group_column:
        raise ValueError("Колонка метрики и колонка группы не могут совпадать")

    unique_groups = int(df[group_column].dropna().nunique())
    if unique_groups != 2:
        raise ValueError(
            f"Колонка '{group_column}' должна содержать ровно 2 группы для A/B-теста, найдено: {unique_groups}"
        )

    if not _is_numeric_column(df[metric_name]):
        raise ValueError(
            f"Колонка метрики '{metric_name}' должна содержать числовые значения"
        )

    selected_nulls = int(
        df[[group_column, metric_name]].isna().any(axis=1).sum()
    )
    if selected_nulls > 0:
        raise ValueError(
            f"В колонках группы или метрики найдено {selected_nulls} пустых строк. "
            "Удалите их или включите очистку данных при загрузке."
        )


def _is_id_column(col: str, series: pd.Series) -> bool:
    """Heuristic: likely an ID column if name contains 'id' or values are sequential integers."""
    name_lower = col.lower()
    if "id" in name_lower or "index" in name_lower:
        return True
    if series.dtype in ("int64", "int32", "float64"):
        sorted_vals = series.dropna().sort_values().reset_index(drop=True)
        expected = pd.Series(range(int(sorted_vals.min()), int(sorted_vals.min()) + len(sorted_vals)))
        if sorted_vals.astype(int).equals(expected):
            return True
    return False


def _is_numeric_column(series: pd.Series) -> bool:
    """Detect whether a series contains numeric values or numeric-like strings."""
    if pd.api.types.is_numeric_dtype(series):
        return True
    try:
        pd.to_numeric(series.dropna(), errors="raise")
        return True
    except (ValueError, TypeError):
        return False


def _inspect_dataframe(df: pd.DataFrame) -> dict:
    """Collect metadata about null values and unique counts for each column."""
    column_null_counts = {col: int(df[col].isna().sum()) for col in df.columns}
    column_unique_counts = {col: int(df[col].nunique(dropna=True)) for col in df.columns}
    rows_with_nulls = int(df.isna().any(axis=1).sum())

    return {
        "column_null_counts": column_null_counts,
        "column_unique_counts": column_unique_counts,
        "rows_with_nulls": rows_with_nulls,
    }


def detect_columns(df: pd.DataFrame) -> dict:
    """
    Auto-detect which column is likely the group and which is the metric.

    Group column: categorical with exactly 2 unique values.
    Metric column: numeric, not an ID, not the group column.
    """
    suggested_group = None
    suggested_metric = None

    # Detect group: prefer non-numeric column with exactly 2 unique values
    for col in df.columns:
        if df[col].nunique() == 2 and not pd.api.types.is_numeric_dtype(df[col]):
            suggested_group = col
            break
    # Fallback: any column with exactly 2 unique values
    if suggested_group is None:
        for col in df.columns:
            if df[col].nunique() == 2:
                suggested_group = col
                break

    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()

    # Detect metrics: all numeric columns that are not group and not IDs
    recommended_metrics = [
        col for col in numeric_cols
        if col != suggested_group and not _is_id_column(col, df[col])
    ]

    # First recommended metric is the primary suggestion
    suggested_metric = recommended_metrics[0] if recommended_metrics else None

    result = {
        "suggested_group": suggested_group,
        "suggested_metric": suggested_metric,
        "recommended_metrics": recommended_metrics,
        "columns": df.columns.tolist(),
        "numeric_columns": numeric_cols,
    }
    result.update(_inspect_dataframe(df))
    return result


def dataframe_to_json(df: pd.DataFrame) -> str:
    """Serialize DataFrame to JSON string."""
    return df.to_json(orient="records", force_ascii=False)


def json_to_dataframe(data_json: str) -> pd.DataFrame:
    """Deserialize JSON string back to DataFrame."""
    return pd.read_json(io.StringIO(data_json), orient="records")
