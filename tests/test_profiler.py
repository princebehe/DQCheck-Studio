from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import polars as pl
from typer.testing import CliRunner

from dqcheck.cli import app
from dqcheck.models import DatasetReport
from dqcheck.profiler import load_uploaded_bytes, profile_dataframe
from dqcheck.reporter import render_html, render_markdown

runner = CliRunner()


def test_profile_detects_missingness_duplicates_and_outliers() -> None:
    df = pl.DataFrame(
        {
            "id": [1, 1, 2, 3, 4, 5],
            "amount": [10.0, 10.0, 12.0, 11.0, 13.0, 500.0],
            "notes": [None, None, None, None, "ok", None],
        }
    )
    report = profile_dataframe(df, file_path="sample.csv", key_column="id")

    checks = {issue.check for issue in report.issues}
    assert report.duplicate_rows > 0
    assert "duplicate_key" in checks
    assert "high_missingness" in checks
    assert "iqr_outliers" in checks


def test_schema_drift_detection() -> None:
    base_df = pl.DataFrame({"id": [1, 2], "price": [10.0, 20.0]})
    baseline = profile_dataframe(base_df, file_path="base.csv")

    new_df = pl.DataFrame({"id": ["1", "2"], "extra": [True, False]})
    current = profile_dataframe(new_df, file_path="new.csv", baseline=baseline)

    checks = {issue.check for issue in current.issues}
    assert "schema_drift_removed" in checks
    assert "schema_drift_added" in checks
    assert "schema_drift_dtype" in checks


def test_cli_generates_html_and_json_reports(tmp_path: Path) -> None:
    csv_path = tmp_path / "data.csv"
    html_path = tmp_path / "report.html"
    json_path = tmp_path / "baseline.json"

    pl.DataFrame({"id": [1, 2, 3], "score": [90, 95, 88]}).write_csv(csv_path)

    result = runner.invoke(
        app,
        [
            "profile",
            str(csv_path),
            "--key",
            "id",
            "--output",
            str(html_path),
            "--json-out",
            str(json_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert html_path.exists()
    assert json_path.exists()

    parsed = DatasetReport.model_validate_json(json_path.read_text(encoding="utf-8"))
    assert parsed.row_count == 3
    assert "Data Quality Report" in render_markdown(parsed)
    assert "<html" in render_html(parsed)


def test_profile_handles_utc_datetime_columns() -> None:
    df = pl.DataFrame(
        {
            "ts": [
                datetime(2026, 11, 27, 18, 0, tzinfo=UTC),
                datetime(2026, 11, 28, 0, 0, tzinfo=UTC),
            ],
            "val": [1.0, 2.0],
        }
    )
    report = profile_dataframe(df, file_path="utc.parquet")
    assert report.columns[0].min_value is not None


def test_csv_loader_handles_late_mixed_types() -> None:
    lines = ["id,agentphone"] + [f"{i},12345678" for i in range(150)] + ["150,03 262 6022"]
    raw_bytes = "\n".join(lines).encode("utf-8")

    df = load_uploaded_bytes(raw_bytes, "phones.csv")
    assert df.height == 151
    assert df["agentphone"].dtype == pl.String
