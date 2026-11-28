from datetime import date

import pytest
from typer.testing import CliRunner

from italy_power import cli, pipeline

runner = CliRunner()


def test_help_lists_commands() -> None:
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    for command in ("fetch", "validate", "build", "all"):
        assert command in result.output


def test_fetch_all_sources_calls_each(monkeypatch) -> None:
    called = []
    monkeypatch.setattr(
        pipeline, "fetch", lambda source, today, refresh=False: called.append(source) or {}
    )
    result = runner.invoke(cli.app, ["fetch"])
    assert result.exit_code == 0
    assert called == list(pipeline.SOURCES)


def test_fetch_rejects_unknown_source() -> None:
    result = runner.invoke(cli.app, ["fetch", "--source", "gme"])
    assert result.exit_code != 0


def test_all_runs_steps_in_order(monkeypatch) -> None:
    steps = []
    monkeypatch.setattr(
        pipeline, "fetch", lambda source, today, refresh=False: steps.append("fetch") or {}
    )
    monkeypatch.setattr(pipeline, "validate", lambda today: steps.append("validate") or {"fail": 0})
    monkeypatch.setattr(
        pipeline, "build", lambda today, allow_fail=False: steps.append("build") or {}
    )
    monkeypatch.setattr(pipeline, "metrics", lambda: steps.append("metrics") or {})
    monkeypatch.setattr(pipeline, "replicate", lambda: steps.append("replicate") or [])
    result = runner.invoke(cli.app, ["all"])
    assert result.exit_code == 0
    assert steps == ["fetch"] * len(pipeline.SOURCES) + [
        "validate",
        "build",
        "metrics",
        "replicate",
    ]


def test_build_without_report_asks_to_validate_first() -> None:
    with pytest.raises(RuntimeError, match="validate"):
        pipeline.build(date(2026, 11, 28))


def test_build_command_without_report_exits_cleanly() -> None:
    result = runner.invoke(cli.app, ["build"])
    assert result.exit_code == 1
    assert "validate" in result.output
