from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import fastexcel
import polars as pl
import streamlit as st

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from dqcheck.models import DatasetReport
from dqcheck.profiler import NUMERIC_DTYPES, load_uploaded_bytes, profile_dataframe
from dqcheck.reporter import render_html, render_markdown

st.set_page_config(
    page_title="DQCheck Studio — Data Quality & Profiling",
    page_icon=":material/fact_check:",
    layout="wide",
)

st.session_state.setdefault("upload_nonce", 0)
st.session_state.setdefault("use_sample_toggle", True)


def _clear_uploads() -> None:
    """Reset file uploaders and clear the active dashboard view."""
    st.session_state["upload_nonce"] += 1
    st.session_state["use_sample_toggle"] = False


@st.cache_data(ttl=300)
def parse_uploaded_file(
    raw_bytes: bytes, filename: str, sheet_name: str | None
) -> pl.DataFrame:
    """Parse an uploaded CSV, Parquet, or Excel file into a Polars DataFrame."""
    return load_uploaded_bytes(raw_bytes, filename, sheet_name=sheet_name)


def build_sample_dataframe() -> pl.DataFrame:
    """Provide a realistic sample dataset with intentional data quality issues."""
    return pl.DataFrame(
        {
            "order_id": [1001, 1001, 1002, 1003, 1004, 1005, 1006, 1007],
            "region": ["EU", "EU", "US", "APAC", "EU", "US", "APAC", "EU"],
            "order_amount": [45.0, 45.0, 52.5, 48.0, 61.0, 55.0, 9950.0, 49.5],
            "currency": ["USD", "USD", "USD", "USD", "USD", "USD", "USD", "USD"],
            "customer_note": [None, None, None, None, None, "VIP", None, None],
        }
    )


def compute_health_score(report: DatasetReport) -> int:
    """Calculate a 0-100 dataset health score from issue severity."""
    penalty = 0
    for issue in report.issues:
        penalty += 25 if issue.severity == "critical" else 10
    return max(0, 100 - penalty)


with st.sidebar:
    st.markdown("## :material/fact_check: DQCheck Studio")
    st.caption("Upload CSV, Parquet, or Excel files for instant profiling.")

    uploaded_file = st.file_uploader(
        "Upload dataset",
        type=["csv", "parquet", "pq", "xlsx", "xls"],
        key=f"dataset_uploader_{st.session_state['upload_nonce']}",
        help="Supports CSV, Parquet, and Excel workbooks.",
    )
    st.button(
        "Clear file & dashboard",
        icon=":material/delete_sweep:",
        on_click=_clear_uploads,
        width="stretch",
    )

    sheet_name: str | None = None
    if uploaded_file is not None and uploaded_file.name.lower().endswith((".xlsx", ".xls")):
        excel_reader = fastexcel.read_excel(uploaded_file.getvalue())
        sheets = excel_reader.sheet_names
        if len(sheets) > 1:
            sheet_name = st.selectbox("Excel sheet", options=sheets)
        else:
            sheet_name = sheets[0]

    use_sample = st.toggle(
        "Use built-in sample dataset",
        key="use_sample_toggle",
        help="Demonstrates duplicate keys, constant columns, high missingness, and outliers.",
    )

    st.space("small")
    st.subheader(":material/compare_arrows: Schema drift")
    baseline_file = st.file_uploader(
        "Upload baseline JSON",
        type=["json"],
        key=f"baseline_uploader_{st.session_state['upload_nonce']}",
        help="Compare against a previously exported JSON baseline.",
    )

# Resolve active dataset
if uploaded_file is not None:
    try:
        df = parse_uploaded_file(
            uploaded_file.getvalue(),
            uploaded_file.name,
            sheet_name=sheet_name,
        )
        source_label = (
            f"{uploaded_file.name} ({sheet_name})" if sheet_name else uploaded_file.name
        )
        source_ext = Path(uploaded_file.name).suffix.lstrip(".").upper()
    except pl.exceptions.NoDataError:
        st.warning(
            "The uploaded file or selected sheet contains no rows or headers.",
            title="Empty dataset",
        )
        st.stop()
    except (ValueError, OSError, pl.exceptions.PolarsError) as exc:
        st.error(f"Could not read file: {exc}", title="File load error")
        st.stop()
elif use_sample:
    df = build_sample_dataframe()
    source_label = "sample_orders.csv (built-in demo)"
    source_ext = "DEMO"
else:
    st.title(":material/fact_check: DQCheck Studio")
    st.info(
        "Upload a CSV, Parquet, or Excel file—or toggle on **Use built-in sample dataset** "
        "in the sidebar—to run a data quality check.",
        title="No active dataset",
    )
    st.stop()

baseline_report: DatasetReport | None = None
if baseline_file is not None:
    try:
        baseline_report = DatasetReport.model_validate_json(
            baseline_file.getvalue().decode("utf-8")
        )
    except ValueError as exc:
        st.error(f"Invalid baseline JSON file: {exc}", title="Baseline parse error")

# Header + Status Badges
st.title(":material/fact_check: DQCheck Studio")

col_meta, col_key = st.columns([2, 1], vertical_alignment="bottom")
with col_key:
    key_col = st.selectbox(
        "Primary key column (duplicate check)",
        options=["(None)", *df.columns],
        index=0,
    )
selected_key = None if key_col == "(None)" else key_col

report = profile_dataframe(
    df=df,
    file_path=source_label,
    key_column=selected_key,
    baseline=baseline_report,
)
health_score = compute_health_score(report)
critical_count = sum(1 for i in report.issues if i.severity == "critical")
warning_count = sum(1 for i in report.issues if i.severity == "warning")

with col_meta:
    status_badge = (
        ":green-badge[:material/check_circle: Healthy]"
        if not report.issues
        else (
            f":red-badge[:material/error: {critical_count} Critical]"
            if critical_count
            else f":orange-badge[:material/warning: {warning_count} Warnings]"
        )
    )
    drift_badge = (
        ":violet-badge[:material/compare_arrows: Baseline active]"
        if baseline_report is not None
        else ":gray-badge[No baseline]"
    )
    st.markdown(
        f"**Source:** `{source_label}` &nbsp; :blue-badge[{source_ext}] &nbsp; "
        f"{status_badge} &nbsp; {drift_badge}"
    )

# KPI Row
with st.grid(5, gap="medium"):
    st.metric(
        "Health score",
        f"{health_score}/100",
        delta="Pass" if health_score >= 80 else "Needs review",
        delta_color="normal" if health_score >= 80 else "inverse",
        border=True,
        height="stretch",
    )
    st.metric("Rows", f"{report.row_count:,}", border=True, height="stretch")
    st.metric("Columns", report.column_count, border=True, height="stretch")
    st.metric("Duplicate rows", f"{report.duplicate_rows:,}", border=True, height="stretch")
    st.metric(
        "Issues flagged",
        len(report.issues),
        delta=f"{critical_count} critical" if critical_count else "0 critical",
        delta_color="inverse" if critical_count else "off",
        border=True,
        height="stretch",
    )

# Navigation Tabs via Segmented Control
view = st.segmented_control(
    "Workspace view",
    options=[
        "Profile & alerts",
        "Numeric distributions",
        "Data preview",
        "Legend & export",
    ],
    default="Profile & alerts",
    label_visibility="collapsed",
    key="studio_view",
)

profile_df = pl.DataFrame([c.model_dump() for c in report.columns]).to_pandas()

if view == "Profile & alerts":
    if not report.issues:
        st.success("No data quality or schema drift issues detected.", title="Healthy dataset")
    else:
        with st.container(border=True):
            st.subheader(f"Quality & drift alerts ({len(report.issues)})")
            for issue in report.issues:
                if issue.severity == "critical":
                    st.error(f"`{issue.check}` — {issue.message}", title="Critical issue")
                else:
                    st.warning(f"`{issue.check}` — {issue.message}", title="Warning")

    col_left, col_right = st.columns([3, 2])
    with col_left, st.container(border=True):
        st.subheader("Column profile")
        st.dataframe(
            profile_df,
            hide_index=True,
            alt="Column-level data quality profile",
            column_config={
                "name": st.column_config.TextColumn("Column"),
                "dtype": st.column_config.TextColumn("Type"),
                "null_count": st.column_config.NumberColumn("Nulls", format="%d"),
                "null_pct": st.column_config.ProgressColumn(
                    "Null %", min_value=0, max_value=100, format="%.1f%%"
                ),
                "distinct_count": st.column_config.NumberColumn("Distinct", format="%d"),
                "mean": st.column_config.NumberColumn("Mean", format="%.2f"),
                "std": st.column_config.NumberColumn("Std", format="%.2f"),
                "min_value": st.column_config.TextColumn("Min"),
                "max_value": st.column_config.TextColumn("Max"),
                "outlier_count": st.column_config.NumberColumn("Outliers", format="%d"),
            },
        )

    with col_right, st.container(border=True):
        st.subheader("Missingness by column")
        null_chart = (
            alt.Chart(profile_df)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("name:N", title="Column", sort="-y"),
                y=alt.Y("null_pct:Q", title="Null %", scale=alt.Scale(domain=[0, 100])),
                color=alt.condition(
                    alt.datum.null_pct >= 50,
                    alt.value("#DC2626"),
                    alt.value("#2563EB"),
                ),
                tooltip=["name:N", "dtype:N", "null_pct:Q", "outlier_count:Q"],
            )
        )
        st.altair_chart(null_chart, alt="Null percentage per column")

elif view == "Numeric distributions":
    numeric_cols = [col for col in df.columns if df[col].dtype in NUMERIC_DTYPES]
    if not numeric_cols:
        st.info("This dataset has no numeric columns to plot.", title="No numeric columns")
    else:
        selected_num = st.pills(
            "Select numeric column",
            options=numeric_cols,
            default=numeric_cols[0],
            selection_mode="single",
            key="numeric_col_picker",
        )
        if selected_num:
            num_pdf = df.select(pl.col(selected_num).drop_nulls()).to_pandas()
            c_hist, c_box = st.columns(2)
            with c_hist, st.container(border=True):
                st.subheader(f"Distribution: {selected_num}")
                hist = (
                    alt.Chart(num_pdf)
                    .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                    .encode(
                        x=alt.X(f"{selected_num}:Q", bin=alt.Bin(maxbins=25), title=selected_num),
                        y=alt.Y("count()", title="Row count"),
                        tooltip=[alt.Tooltip("count()", title="Rows")],
                    )
                )
                st.altair_chart(hist, alt=f"Histogram of {selected_num}")

            with c_box, st.container(border=True):
                st.subheader(f"Outlier spread: {selected_num}")
                box = (
                    alt.Chart(num_pdf)
                    .mark_boxplot(extent=1.5, size=40)
                    .encode(
                        x=alt.X(f"{selected_num}:Q", title=selected_num),
                    )
                )
                st.altair_chart(box, alt=f"Boxplot showing IQR outliers for {selected_num}")

elif view == "Data preview":
    with st.container(border=True):
        search_text = st.text_input(
            "Filter rows (case-insensitive substring match)",
            placeholder="Type to filter preview rows...",
            live=True,
        )
        preview_df = df.head(500)
        if search_text.strip():
            needle = search_text.strip().lower()
            mask = pl.any_horizontal(
                pl.all().cast(pl.String).str.to_lowercase().str.contains(needle, literal=True)
            )
            preview_df = preview_df.filter(mask)
        st.caption(f"Showing {preview_df.height:,} row(s) (capped at first 500).")
        st.dataframe(preview_df.to_pandas(), hide_index=True, alt="Preview of uploaded dataset")

elif view == "Legend & export":
    with st.container(border=True):
        st.subheader("Export report")
        dl_col1, dl_col2, dl_col3 = st.columns(3)
        with dl_col1:
            st.download_button(
                "Download HTML report",
                data=render_html(report),
                file_name="dqcheck_report.html",
                mime="text/html",
                icon=":material/html:",
                width="stretch",
            )
        with dl_col2:
            st.download_button(
                "Download Markdown report",
                data=render_markdown(report),
                file_name="dqcheck_report.md",
                mime="text/markdown",
                icon=":material/markdown:",
                width="stretch",
            )
        with dl_col3:
            st.download_button(
                "Download JSON baseline",
                data=report.model_dump_json(indent=2),
                file_name="dqcheck_baseline.json",
                mime="application/json",
                icon=":material/data_object:",
                width="stretch",
            )

    with st.container(border=True):
        st.subheader("Check legend — what each alert means")
        legend_df = pl.DataFrame(
            {
                "Check": [
                    "high_missingness",
                    "moderate_missingness",
                    "duplicate_rows",
                    "duplicate_key",
                    "missing_key_column",
                    "constant_column",
                    "iqr_outliers",
                    "schema_drift_removed",
                    "schema_drift_added",
                    "schema_drift_dtype",
                ],
                "Severity": [
                    "Critical",
                    "Warning",
                    "Warning",
                    "Critical",
                    "Critical",
                    "Warning",
                    "Warning",
                    "Critical",
                    "Warning",
                    "Critical",
                ],
                "Meaning": [
                    "50% or more of the values in this column are blank/null.",
                    "20% to 49.9% of the values in this column are blank/null.",
                    "Exact duplicate rows exist across all columns.",
                    "The selected primary key column contains repeated IDs.",
                    "The specified primary key column was not found in the dataset.",
                    "Every row has the exact same value (zero variance).",
                    "Numeric values fall outside 1.5x the interquartile range (Q1-Q3), indicating extreme spikes or typos.",
                    "A column present in your baseline JSON is missing from this dataset.",
                    "A new column appeared that was not in your baseline JSON.",
                    "A column's data type (e.g., Int64 -> String) changed compared to your baseline JSON.",
                ],
            }
        ).to_pandas()
        st.table(legend_df, alt="Legend explaining each data quality and schema drift check")
