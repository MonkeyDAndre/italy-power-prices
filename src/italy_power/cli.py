"""Command-line interface: `italy-power fetch | validate | build | all`."""

from __future__ import annotations

from datetime import date

import typer

from italy_power import pipeline

app = typer.Typer(help="Italy power prices: data pipeline.", no_args_is_help=True)


def _sources(source: str) -> list[str]:
    if source == "all":
        return list(pipeline.SOURCES)
    if source not in pipeline.SOURCES:
        raise typer.BadParameter(f"choose one of: all, {', '.join(pipeline.SOURCES)}")
    return [source]


@app.command()
def fetch(
    source: str = typer.Option("all", help="Source to download, or 'all'."),
    refresh: bool = typer.Option(False, help="Re-download files that already exist."),
) -> None:
    """Download raw data."""
    for name in _sources(source):
        typer.echo(f"[fetch] {name}: {pipeline.fetch(name, date.today(), refresh=refresh)}")


@app.command()
def validate() -> None:
    """Run quality checks and write reports/quality.json."""
    typer.echo(f"[validate] {pipeline.validate(date.today())}")


@app.command()
def build(allow_fail: bool = typer.Option(False, help="Build even if checks failed.")) -> None:
    """Build processed and interim tables."""
    try:
        typer.echo(f"[build] {pipeline.build(date.today(), allow_fail=allow_fail)}")
    except RuntimeError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command("metrics")
def metrics_cmd() -> None:
    """Compute metric tables from processed data."""
    typer.echo(f"[metrics] {pipeline.metrics()}")


@app.command()
def replicate() -> None:
    """Compare our results with Ember's published figures."""
    for r in pipeline.replicate():
        typer.echo(f"{r['id']} {r['status']} {r['our_value']} vs {r['ember_value']} {r['unit']}")


@app.command("all")
def run_all(
    refresh: bool = typer.Option(False, help="Re-download files that already exist."),
    allow_fail: bool = typer.Option(False, help="Build even if checks failed."),
) -> None:
    """Fetch every source, validate, then build and compute metrics."""
    fetch(source="all", refresh=refresh)
    validate()
    build(allow_fail=allow_fail)
    metrics_cmd()
    replicate()
