from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from dqcheck import __version__
from dqcheck.models import DatasetReport
from dqcheck.profiler import load_dataset, profile_dataframe
from dqcheck.reporter import render_html, render_markdown

app = typer.Typer(
    name="dqcheck",
    help="Profile CSV/Parquet datasets and flag schema drift, missingness, duplicates, and outliers.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def profile(
    file_path: Annotated[Path, typer.Argument(exists=True, help="Path to CSV or Parquet file.")],
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write report to .html or .md file."),
    ] = None,
    json_out: Annotated[
        Path | None,
        typer.Option("--json-out", help="Save JSON profile (usable as a future --baseline)."),
    ] = None,
    key: Annotated[
        str | None,
        typer.Option("--key", "-k", help="Primary key column to check for duplicates."),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option("--baseline", "-b", exists=True, help="Baseline JSON report for drift check."),
    ] = None,
    fail_on_issues: Annotated[
        bool,
        typer.Option("--fail-on-issues", help="Exit with code 1 if critical issues are found."),
    ] = False,
) -> None:
    """Profile a dataset and report data quality and schema drift issues."""
    df = load_dataset(file_path)
    baseline_report = (
        DatasetReport.model_validate_json(baseline.read_text(encoding="utf-8"))
        if baseline is not None
        else None
    )

    report = profile_dataframe(
        df=df,
        file_path=str(file_path),
        key_column=key,
        baseline=baseline_report,
    )

    table = Table(title=f"Profile: {file_path.name} ({report.row_count:,} rows)")
    table.add_column("Column", style="cyan")
    table.add_column("Type", style="magenta")
    table.add_column("Null %", justify="right")
    table.add_column("Distinct", justify="right")
    table.add_column("Outliers", justify="right")

    for col in report.columns:
        table.add_row(
            col.name,
            col.dtype,
            f"{col.null_pct:.1f}%",
            f"{col.distinct_count:,}",
            str(col.outlier_count),
        )
    console.print(table)

    if report.issues:
        console.print(f"\n[bold yellow]Issues ({len(report.issues)}):[/bold yellow]")
        for issue in report.issues:
            color = "red" if issue.severity == "critical" else "yellow"
            console.print(f"  [{color}][{issue.severity.upper()}][/{color}] {issue.message}")
    else:
        console.print("\n[bold green]No data quality issues detected.[/bold green]")

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        content = (
            render_html(report)
            if output.suffix.lower() in {".html", ".htm"}
            else render_markdown(report)
        )
        output.write_text(content, encoding="utf-8")
        console.print(f"Saved report to [bold]{output}[/bold]")

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"Saved JSON baseline to [bold]{json_out}[/bold]")

    if fail_on_issues and any(i.severity == "critical" for i in report.issues):
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the installed dqcheck version."""
    console.print(f"dqcheck {__version__}")


if __name__ == "__main__":
    app()
