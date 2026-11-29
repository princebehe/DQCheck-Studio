from __future__ import annotations

from io import BytesIO
from pathlib import Path

import polars as pl

from dqcheck.models import ColumnProfile, DatasetReport, QualityIssue

NUMERIC_DTYPES = {
    pl.Int8,
    pl.Int16,
    pl.Int32,
    pl.Int64,
    pl.UInt8,
    pl.UInt16,
    pl.UInt32,
    pl.UInt64,
    pl.Float32,
    pl.Float64,
}


def _read_csv_resilient(source: Path | BytesIO) -> pl.DataFrame:
    """Read a CSV using full-file schema inference, falling back to string columns if needed."""
    try:
        return pl.read_csv(source, infer_schema_length=None, try_parse_dates=True)
    except pl.exceptions.ComputeError:
        if isinstance(source, BytesIO):
            source.seek(0)
        return pl.read_csv(source, infer_schema=False)


def load_dataset(path: Path, sheet_name: str | None = None) -> pl.DataFrame:
    """Load a CSV, Parquet, or Excel file into a Polars DataFrame."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv_resilient(path)
    if suffix in {".parquet", ".pq"}:
        return pl.read_parquet(path)
    if suffix in {".xlsx", ".xls"}:
        return pl.read_excel(path, sheet_name=sheet_name)
    raise ValueError(
        f"Unsupported file format '{suffix}'. Expected .csv, .parquet, .xlsx, or .xls."
    )


def load_uploaded_bytes(
    data: bytes,
    filename: str,
    sheet_name: str | None = None,
) -> pl.DataFrame:
    """Load an uploaded CSV, Parquet, or Excel file from raw bytes."""
    suffix = Path(filename).suffix.lower()
    buf = BytesIO(data)
    if suffix == ".csv":
        return _read_csv_resilient(buf)
    if suffix in {".parquet", ".pq"}:
        return pl.read_parquet(buf)
    if suffix in {".xlsx", ".xls"}:
        return pl.read_excel(buf, sheet_name=sheet_name)
    raise ValueError(
        f"Unsupported file format '{suffix}'. Expected .csv, .parquet, .xlsx, or .xls."
    )


def _count_iqr_outliers(series: pl.Series) -> int:
    clean = series.drop_nulls()
    if clean.len() < 4:
        return 0
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    if q1 is None or q3 is None:
        return 0
    iqr = float(q3) - float(q1)
    if iqr == 0.0:
        return 0
    lower = float(q1) - 1.5 * iqr
    upper = float(q3) + 1.5 * iqr
    return int(((clean < lower) | (clean > upper)).sum())


def profile_dataframe(
    df: pl.DataFrame,
    file_path: str = "<in-memory>",
    key_column: str | None = None,
    baseline: DatasetReport | None = None,
) -> DatasetReport:
    """Profile a Polars DataFrame and flag data quality & schema drift issues."""
    row_count = df.height
    col_count = df.width
    duplicate_rows = int(df.is_duplicated().sum()) if row_count > 0 else 0

    profiles: list[ColumnProfile] = []
    issues: list[QualityIssue] = []

    if duplicate_rows > 0:
        issues.append(
            QualityIssue(
                severity="warning",
                check="duplicate_rows",
                message=f"Found {duplicate_rows} duplicate row(s) across all columns.",
            )
        )

    if key_column is not None:
        if key_column not in df.columns:
            issues.append(
                QualityIssue(
                    severity="critical",
                    column=key_column,
                    check="missing_key_column",
                    message=f"Primary key column '{key_column}' does not exist.",
                )
            )
        else:
            key_dups = int(df[key_column].is_duplicated().sum())
            if key_dups > 0:
                issues.append(
                    QualityIssue(
                        severity="critical",
                        column=key_column,
                        check="duplicate_key",
                        message=f"Key column '{key_column}' has {key_dups} duplicate value(s).",
                    )
                )

    for col_name in df.columns:
        series = df[col_name]
        null_count = int(series.null_count())
        null_pct = round((null_count / row_count) * 100, 2) if row_count > 0 else 0.0
        distinct_count = int(series.n_unique())

        mean_val: float | None = None
        std_val: float | None = None
        outlier_count = 0

        if series.dtype in NUMERIC_DTYPES and row_count > null_count:
            raw_mean = series.mean()
            raw_std = series.std()
            mean_val = round(float(raw_mean), 4) if raw_mean is not None else None
            std_val = round(float(raw_std), 4) if raw_std is not None else None
            outlier_count = _count_iqr_outliers(series)

        non_null = series.drop_nulls()
        min_val = str(non_null.min()) if non_null.len() > 0 else None
        max_val = str(non_null.max()) if non_null.len() > 0 else None

        profiles.append(
            ColumnProfile(
                name=col_name,
                dtype=str(series.dtype),
                null_count=null_count,
                null_pct=null_pct,
                distinct_count=distinct_count,
                mean=mean_val,
                std=std_val,
                min_value=min_val,
                max_value=max_val,
                outlier_count=outlier_count,
            )
        )

        if null_pct >= 50.0:
            issues.append(
                QualityIssue(
                    severity="critical",
                    column=col_name,
                    check="high_missingness",
                    message=f"Column '{col_name}' is {null_pct:.1f}% null.",
                )
            )
        elif null_pct >= 20.0:
            issues.append(
                QualityIssue(
                    severity="warning",
                    column=col_name,
                    check="moderate_missingness",
                    message=f"Column '{col_name}' is {null_pct:.1f}% null.",
                )
            )

        if row_count > 1 and distinct_count <= 1:
            issues.append(
                QualityIssue(
                    severity="warning",
                    column=col_name,
                    check="constant_column",
                    message=f"Column '{col_name}' has <= 1 distinct value.",
                )
            )

        if outlier_count > 0:
            issues.append(
                QualityIssue(
                    severity="warning",
                    column=col_name,
                    check="iqr_outliers",
                    message=f"Column '{col_name}' has {outlier_count} IQR outlier(s).",
                )
            )

    if baseline is not None:
        _check_schema_drift(profiles, baseline, issues)

    return DatasetReport(
        file_path=file_path,
        row_count=row_count,
        column_count=col_count,
        duplicate_rows=duplicate_rows,
        columns=profiles,
        issues=issues,
    )


def _check_schema_drift(
    current: list[ColumnProfile],
    baseline: DatasetReport,
    issues: list[QualityIssue],
) -> None:
    base_map = {c.name: c.dtype for c in baseline.columns}
    curr_map = {c.name: c.dtype for c in current}

    for col in sorted(set(base_map) - set(curr_map)):
        issues.append(
            QualityIssue(
                severity="critical",
                column=col,
                check="schema_drift_removed",
                message=f"Column '{col}' was present in baseline but is missing now.",
            )
        )

    for col in sorted(set(curr_map) - set(base_map)):
        issues.append(
            QualityIssue(
                severity="warning",
                column=col,
                check="schema_drift_added",
                message=f"New column '{col}' ({curr_map[col]}) was not in baseline.",
            )
        )

    for col in sorted(set(base_map) & set(curr_map)):
        if base_map[col] != curr_map[col]:
            issues.append(
                QualityIssue(
                    severity="critical",
                    column=col,
                    check="schema_drift_dtype",
                    message=(
                        f"Column '{col}' dtype changed from {base_map[col]} to {curr_map[col]}."
                    ),
                )
            )
