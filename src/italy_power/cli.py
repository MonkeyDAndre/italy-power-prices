"""Command-line interface: `italy-power fetch | validate | build | all`."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from italy_power import checks, pipeline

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


def _validate(strict: bool) -> bool:
    """Run the checks; return True when the data is acceptable (no fail, and no warn if strict)."""
    counts = pipeline.validate(date.today())
    typer.echo(f"[validate] {counts}")
    return not (counts.get("fail", 0) or (strict and counts.get("warn", 0)))


@app.command()
def validate(
    strict: bool = typer.Option(False, help="Also exit non-zero when a check only warns."),
) -> None:
    """Run quality checks and write reports/quality.json; exit 1 when a check fails."""
    if not _validate(strict):
        raise typer.Exit(1)


@app.command()
def build(allow_fail: bool = typer.Option(False, help="Build even if checks failed.")) -> None:
    """Build processed and interim tables."""
    try:
        typer.echo(f"[build] {pipeline.build(date.today(), allow_fail=allow_fail)}")
    except RuntimeError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command("metrics")
def metrics_cmd(
    allow_incomplete: bool = typer.Option(False, help="Run even if the build skipped datasets."),
) -> None:
    """Compute metric tables from processed data."""
    try:
        typer.echo(f"[metrics] {pipeline.metrics(allow_incomplete=allow_incomplete)}")
    except RuntimeError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def replicate() -> None:
    """Compare our results with Ember's published figures."""
    for r in pipeline.replicate():
        typer.echo(f"{r['id']} {r['status']} {r['our_value']} vs {r['ember_value']} {r['unit']}")


@app.command("check-eex-history")
def check_eex_history(
    old: Annotated[Path, typer.Argument(help="Previously published gas_cost_daily.parquet.")],
    new: Annotated[Path, typer.Argument(help="Newly computed gas_cost_daily.parquet.")],
) -> None:
    """Exit 1 when the new table has fewer EEX days than the old one (cache loss guard)."""
    if not old.exists():
        typer.echo("[check] no previous table; nothing to compare")
        return
    before, after = checks.eex_days(old), checks.eex_days(new)
    typer.echo(f"[check] eex_ngp days: previous {before}, new {after}")
    if after < before:
        typer.echo("error: EEX history shrank; refusing to publish", err=True)
        raise typer.Exit(1)


@app.command("all")
def run_all(
    refresh: bool = typer.Option(False, help="Re-download files that already exist."),
    allow_fail: bool = typer.Option(False, help="Build even if checks failed."),
) -> None:
    """Fetch every source, validate, then build and compute metrics.

    Stops with exit code 1 after validation if a check failed, unless --allow-fail is given.
    """
    fetch(source="all", refresh=refresh)
    if not _validate(strict=False) and not allow_fail:
        raise typer.Exit(1)
    build(allow_fail=allow_fail)
    metrics_cmd(allow_incomplete=allow_fail)
    replicate()
