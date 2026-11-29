from datetime import date

import pytest
from typer.testing import CliRunner

from italy_power import cli, paths, pipeline
from italy_power.transform import fuels, tables
from italy_power.validation import report
from italy_power.validation.checks import CheckResult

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
    monkeypatch.setattr(
        pipeline, "metrics", lambda allow_incomplete=False: steps.append("metrics") or {}
    )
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


def _quality(results) -> None:

    report.write_report(results, paths.reports_dir() / "quality.json")


def test_validate_exits_non_zero_on_failed_check(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "validate", lambda today: {"pass": 3, "warn": 0, "fail": 1})
    result = runner.invoke(cli.app, ["validate"])
    assert result.exit_code == 1
    assert "fail" in result.output


def test_validate_passes_with_warnings_unless_strict(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "validate", lambda today: {"pass": 3, "warn": 2, "fail": 0})
    assert runner.invoke(cli.app, ["validate"]).exit_code == 0
    assert runner.invoke(cli.app, ["validate", "--strict"]).exit_code == 1


def test_validate_clean_run_exits_zero_even_when_strict(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "validate", lambda today: {"pass": 3, "warn": 0, "fail": 0})
    assert runner.invoke(cli.app, ["validate", "--strict"]).exit_code == 0


def test_all_stops_after_failed_validation(monkeypatch) -> None:
    steps = []
    monkeypatch.setattr(pipeline, "fetch", lambda source, today, refresh=False: {})
    monkeypatch.setattr(pipeline, "validate", lambda today: {"pass": 1, "warn": 0, "fail": 1})
    monkeypatch.setattr(
        pipeline, "build", lambda today, allow_fail=False: steps.append("build") or {}
    )
    result = runner.invoke(cli.app, ["all"])
    assert result.exit_code == 1
    assert steps == []


def test_all_continues_after_failed_validation_with_allow_fail(monkeypatch) -> None:
    steps = []
    monkeypatch.setattr(pipeline, "fetch", lambda source, today, refresh=False: {})
    monkeypatch.setattr(pipeline, "validate", lambda today: {"pass": 1, "warn": 0, "fail": 1})
    monkeypatch.setattr(
        pipeline, "build", lambda today, allow_fail=False: steps.append("build") or {}
    )
    monkeypatch.setattr(pipeline, "metrics", lambda allow_incomplete=False: steps.append("m") or {})
    monkeypatch.setattr(pipeline, "replicate", lambda: [])
    result = runner.invoke(cli.app, ["all", "--allow-fail"])
    assert result.exit_code == 0
    assert steps == ["build", "m"]


def test_build_records_skipped_datasets_and_metrics_refuses(monkeypatch) -> None:

    _quality([CheckResult("range", "load", "IT", "fail", "x")])
    monkeypatch.setattr(tables, "build_electricity", lambda skip: {"prices": 1})
    monkeypatch.setattr(fuels, "build_fuels", lambda today: {"gas_daily": 1})
    pipeline.build(date(2026, 11, 28))
    assert (paths.interim_dir() / "build_status.json").exists()
    with pytest.raises(RuntimeError, match="load"):
        pipeline.metrics()
    result = runner.invoke(cli.app, ["metrics"])
    assert result.exit_code == 1
    assert "load" in result.output


def test_metrics_runs_after_complete_build_and_allows_override(monkeypatch) -> None:

    monkeypatch.setattr(pipeline, "build_metrics", lambda: {"t": 1})
    _quality([CheckResult("range", "load", "IT", "pass", "ok")])
    monkeypatch.setattr(tables, "build_electricity", lambda skip: {})
    monkeypatch.setattr(fuels, "build_fuels", lambda today: {})
    pipeline.build(date(2026, 11, 28))
    assert pipeline.metrics() == {"t": 1}

    _quality([CheckResult("range", "load", "IT", "fail", "x")])
    pipeline.build(date(2026, 11, 28))
    assert pipeline.metrics(allow_incomplete=True) == {"t": 1}
    assert paths.interim_dir().exists()


def test_metrics_refuses_when_build_never_ran() -> None:
    with pytest.raises(RuntimeError, match="build"):
        pipeline.metrics()
