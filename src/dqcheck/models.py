from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ColumnProfile(BaseModel):
    name: str
    dtype: str
    null_count: int = Field(ge=0)
    null_pct: float = Field(ge=0.0, le=100.0)
    distinct_count: int = Field(ge=0)
    mean: float | None = None
    std: float | None = None
    min_value: str | None = None
    max_value: str | None = None
    outlier_count: int = Field(default=0, ge=0)


class QualityIssue(BaseModel):
    severity: Literal["warning", "critical"]
    column: str | None = None
    check: str
    message: str


class DatasetReport(BaseModel):
    file_path: str
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    duplicate_rows: int = Field(ge=0)
    columns: list[ColumnProfile]
    issues: list[QualityIssue] = Field(default_factory=list)
