from __future__ import annotations

import html

from dqcheck.models import DatasetReport


def render_markdown(report: DatasetReport) -> str:
    """Render a DatasetReport as a clean Markdown summary."""
    lines = [
        f"# Data Quality Report: `{report.file_path}`",
        "",
        f"- **Rows:** {report.row_count:,}",
        f"- **Columns:** {report.column_count}",
        f"- **Duplicate Rows:** {report.duplicate_rows:,}",
        f"- **Issues Flagged:** {len(report.issues)}",
        "",
        "## Column Profile",
        "",
        "| Column | Type | Nulls | Null % | Distinct | Mean | Std | Min | Max | Outliers |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- | ---: |",
    ]
    for c in report.columns:
        mean_str = f"{c.mean:.4f}" if c.mean is not None else "-"
        std_str = f"{c.std:.4f}" if c.std is not None else "-"
        lines.append(
            f"| `{c.name}` | `{c.dtype}` | {c.null_count:,} | {c.null_pct:.1f}% | "
            f"{c.distinct_count:,} | {mean_str} | {std_str} | "
            f"{c.min_value or '-'} | {c.max_value or '-'} | {c.outlier_count} |"
        )

    lines.extend(["", "## Quality Issues", ""])
    if not report.issues:
        lines.append("No data quality or schema drift issues detected.")
    else:
        for issue in report.issues:
            badge = "CRITICAL" if issue.severity == "critical" else "WARNING"
            lines.append(f"- **[{badge}]** `{issue.check}`: {issue.message}")

    return "\n".join(lines) + "\n"


def render_html(report: DatasetReport) -> str:
    """Render a DatasetReport as a self-contained HTML report."""
    col_rows = "\n".join(
        f"<tr><td><code>{html.escape(c.name)}</code></td>"
        f"<td><code>{html.escape(c.dtype)}</code></td>"
        f"<td>{c.null_count:,}</td><td>{c.null_pct:.1f}%</td>"
        f"<td>{c.distinct_count:,}</td>"
        f"<td>{f'{c.mean:.4f}' if c.mean is not None else '-'}</td>"
        f"<td>{f'{c.std:.4f}' if c.std is not None else '-'}</td>"
        f"<td>{html.escape(c.min_value or '-')}</td>"
        f"<td>{html.escape(c.max_value or '-')}</td>"
        f"<td>{c.outlier_count}</td></tr>"
        for c in report.columns
    )

    if report.issues:
        issue_items = "\n".join(
            f"<li class='{i.severity}'><strong>[{i.severity.upper()}]</strong> "
            f"<code>{html.escape(i.check)}</code>: {html.escape(i.message)}</li>"
            for i in report.issues
        )
    else:
        issue_items = "<li>No data quality or schema drift issues detected.</li>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Data Quality Report - {html.escape(report.file_path)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem auto; max-width: 1100px; color: #0f172a; padding: 0 1rem; }}
  h1, h2 {{ color: #1e293b; }}
  .cards {{ display: flex; gap: 1rem; margin: 1.5rem 0; flex-wrap: wrap; }}
  .card {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 1rem 1.25rem; min-width: 160px; background: #f8fafc; }}
  .card .label {{ font-size: 0.85rem; color: #64748b; }}
  .card .value {{ font-size: 1.5rem; font-weight: 700; margin-top: 0.25rem; }}
  table {{ width: 100%; border-collapse: collapse; margin: 1rem 0 2rem; font-size: 0.92rem; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 0.55rem 0.7rem; text-align: left; }}
  th {{ background: #f1f5f9; }}
  li.critical {{ color: #b91c1c; }}
  li.warning {{ color: #b45309; }}
</style>
</head>
<body>
  <h1>Data Quality Report</h1>
  <p>Source: <code>{html.escape(report.file_path)}</code></p>
  <div class="cards">
    <div class="card"><div class="label">Rows</div><div class="value">{report.row_count:,}</div></div>
    <div class="card"><div class="label">Columns</div><div class="value">{report.column_count}</div></div>
    <div class="card"><div class="label">Duplicate Rows</div><div class="value">{report.duplicate_rows:,}</div></div>
    <div class="card"><div class="label">Issues Flagged</div><div class="value">{len(report.issues)}</div></div>
  </div>
  <h2>Column Profile</h2>
  <table>
    <thead><tr><th>Column</th><th>Type</th><th>Nulls</th><th>Null %</th><th>Distinct</th><th>Mean</th><th>Std</th><th>Min</th><th>Max</th><th>Outliers</th></tr></thead>
    <tbody>{col_rows}</tbody>
  </table>
  <h2>Quality Issues</h2>
  <ul>{issue_items}</ul>
</body>
</html>
"""
