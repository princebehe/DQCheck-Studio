<div align="center">

# DQCheck Studio

### Data quality profiling, schema-drift detection, and report generation for CSV, Excel, and Parquet files.

[![Live App](https://img.shields.io/badge/Live_App-Streamlit_Cloud-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://dqcheck-studio.streamlit.app/)
[![CI](https://img.shields.io/github/actions/workflow/status/princebehe/DQCheck-Studio/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/princebehe/DQCheck-Studio/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Polars](https://img.shields.io/badge/Polars-DataFrames-CD792C?style=flat-square)](https://pola.rs/)
[![Typer](https://img.shields.io/badge/Typer-CLI-009688?style=flat-square)](https://typer.tiangolo.com/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-E92063?style=flat-square)](https://docs.pydantic.dev/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Web_App-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://dqcheck-studio.streamlit.app/)

**[Live Web App](https://dqcheck-studio.streamlit.app/) · [GitHub Actions](https://github.com/princebehe/DQCheck-Studio/actions) · [Report an Issue](https://github.com/princebehe/DQCheck-Studio/issues)**

<a href="https://dqcheck-studio.streamlit.app/"><img alt="Launch DQCheck Studio" src="https://img.shields.io/badge/Launch%20DQCheck%20Studio-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" height="40"></a>

<br /><br />

[Plain-English overview](#plain-english-overview) · [Quick start](#quick-start) · [Architecture](#architecture) · [Checks](#checks) · [Project structure](#project-structure) · [FAQ](#faq)

</div>

<div align="center">

<br />

<img src="assets/screencapture-dqcheck-studio-streamlit-app-2026-11-29-01_43_00.png" alt="DQCheck Studio live Streamlit dashboard showing dataset health score, quality alerts, column profile, and missingness chart" width="1100" />

</div>

---

## Plain-English Overview

If a team sends you a spreadsheet or data file every morning, small mistakes in that file can quietly break downstream reports, dashboards, or models—for example, half a column left blank, duplicate order IDs, a typo like `9950` instead of `49.50`, or a renamed column.

**DQCheck Studio** inspects your file before you use it:

1. **Reads the file** — Loads `.csv`, `.parquet`, or multi-sheet Excel (`.xlsx` / `.xls`) files.
2. **Summarizes each column** — Reports data types, blank counts, distinct values, averages, minimums, and maximums.
3. **Flags problems automatically** — Highlights missing values, duplicate rows or IDs, constant columns, statistical outliers, and **schema drift** (columns added, removed, or changed compared to an earlier baseline).
4. **Produces shareable reports** — Exports standalone HTML, Markdown, or JSON reports from the terminal or inside the Streamlit web interface.

---

## Key Features

| Component | Technology | Purpose |
| :--- | :--- | :--- |
| **File Loader** | `Polars` + `fastexcel` | Reads CSV, Parquet, and Excel workbooks from disk or uploaded bytes |
| **Validation Models** | `Pydantic v2` | Defines typed `ColumnProfile`, `QualityIssue`, and `DatasetReport` schemas |
| **Schema Drift** | JSON baseline diff | Detects added, removed, and dtype-changed columns across runs |
| **Outlier Detection** | Tukey IQR fences | Flags numeric values outside $Q_1 - 1.5\text{IQR}$ and $Q_3 + 1.5\text{IQR}$ |
| **CLI (`dqcheck`)** | `Typer` + `Rich` | Terminal profiling with `--fail-on-issues` exit codes for CI pipelines |
| **Web Studio** | `Streamlit` + `Altair` | File upload UI, multi-sheet selector, distribution plots, and report downloads |

---

## Architecture

```mermaid
flowchart LR
    Input["CSV / Parquet / Excel"] --> Loader["profiler.py\n(Polars + fastexcel)"]
    Baseline["Baseline JSON (optional)"] --> Engine["profile_dataframe()\n(Missingness, Keys, IQR, Drift)"]
    Loader --> Engine
    Engine --> Report["DatasetReport (Pydantic v2)"]
    Report --> CLI["dqcheck CLI\n(Typer + Rich)"]
    Report --> Export["reporter.py\n(HTML / Markdown / JSON)"]
    Report --> UI["DQCheck Studio\n(app.py)"]
```

---

## Quick Start

### 1. Install

```bash
git clone https://github.com/princebehe/DQCheck-Studio.git
cd DQCheck-Studio

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[app,dev]"
```

### 2. Run linter and tests

```bash
ruff check src tests app.py
pytest -v
```

### 3. Run the CLI

```bash
# Profile an Excel or CSV file and save HTML + JSON baseline reports
dqcheck profile path/to/data.xlsx --output report.html --json-out baseline.json

# Compare a new file against the baseline (exits with code 1 on critical issues)
dqcheck profile path/to/new_batch.parquet --baseline baseline.json --key id --fail-on-issues
```

### 4. Launch the Streamlit app

```bash
streamlit run app.py
```

---

## Checks

| Check | Severity | Rule |
| :--- | :--- | :--- |
| `high_missingness` | Critical | Column is $\ge 50\%$ null |
| `moderate_missingness` | Warning | Column is $20\%\text{–}49.9\%$ null |
| `duplicate_rows` | Warning | Exact duplicate rows exist across all columns |
| `duplicate_key` | Critical | Selected `--key` column contains duplicate values |
| `missing_key_column` | Critical | Selected `--key` column is not present in the dataset |
| `constant_column` | Warning | Column has $\le 1$ distinct value across multiple rows |
| `iqr_outliers` | Warning | Numeric values fall outside $1.5 \times \text{IQR}$ |
| `schema_drift_removed` | Critical | Column present in baseline is missing now |
| `schema_drift_added` | Warning | Column appeared that was not in baseline |
| `schema_drift_dtype` | Critical | Column data type changed relative to baseline |

---

## Project Structure

```text
DQCheck-Studio/
├── .github/workflows/
│   └── ci.yml                  # Runs ruff check and pytest on push/PR
├── .streamlit/
│   └── config.toml             # Light/dark theme configuration
├── assets/
│   └── screencapture-dqcheck-studio-streamlit-app-2026-11-29-01_43_00.png
├── src/dqcheck/
│   ├── __init__.py
│   ├── models.py               # Pydantic schemas for profiles and issues
│   ├── profiler.py             # Polars + fastexcel profiling and drift checks
│   ├── reporter.py             # HTML and Markdown report generators
│   └── cli.py                  # Typer CLI commands (profile, version)
├── tests/
│   └── test_profiler.py        # Unit tests for checks, drift, UTC, and CLI
├── app.py                      # Streamlit web application
├── pyproject.toml              # Package metadata, scripts, ruff & pytest config
└── requirements.txt            # Dependencies for Streamlit Community Cloud
```

---

## FAQ

<details>
<summary><strong>Which file formats are supported?</strong></summary>

`.csv`, `.parquet` (`.pq`), `.xlsx`, and `.xls`. For multi-sheet Excel workbooks, DQCheck Studio provides a sheet selector in the sidebar.

</details>

<details>
<summary><strong>How does schema drift detection work?</strong></summary>

Save a JSON profile from a known-good dataset (`--json-out baseline.json` in the CLI, or **Download JSON baseline** in the web app). Pass that file via `--baseline` or the sidebar uploader on future datasets to detect added, removed, or type-changed columns.

</details>
