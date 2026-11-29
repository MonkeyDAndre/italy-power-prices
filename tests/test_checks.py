from pathlib import Path

import pandas as pd
from typer.testing import CliRunner

from italy_power import checks, cli


def _table(path: Path, sources: list[str]) -> Path:
    pd.DataFrame({"gas_source": sources}).to_parquet(path)
    return path


def test_not_shrunk_when_equal_or_larger(tmp_path: Path) -> None:
    old = _table(tmp_path / "old.parquet", ["eex_ngp", "eex_ngp", "ttf"])
    same = _table(tmp_path / "same.parquet", ["eex_ngp", "eex_ngp", "ttf", "ttf"])
    more = _table(tmp_path / "more.parquet", ["eex_ngp"] * 3)
    assert checks.eex_history_not_shrunk(old, same)
    assert checks.eex_history_not_shrunk(old, more)


def test_shrunk_is_detected(tmp_path: Path) -> None:
    old = _table(tmp_path / "old.parquet", ["eex_ngp", "eex_ngp"])
    new = _table(tmp_path / "new.parquet", ["eex_ngp", "ttf"])
    assert not checks.eex_history_not_shrunk(old, new)


def test_missing_old_file_passes(tmp_path: Path) -> None:
    new = _table(tmp_path / "new.parquet", ["ttf"])
    assert checks.eex_history_not_shrunk(tmp_path / "absent.parquet", new)


def test_cli_exit_codes(tmp_path: Path) -> None:
    runner = CliRunner()
    old = _table(tmp_path / "old.parquet", ["eex_ngp", "eex_ngp"])
    bad = _table(tmp_path / "bad.parquet", ["eex_ngp"])
    ok = _table(tmp_path / "ok.parquet", ["eex_ngp", "eex_ngp"])
    assert runner.invoke(cli.app, ["check-eex-history", str(old), str(bad)]).exit_code == 1
    assert runner.invoke(cli.app, ["check-eex-history", str(old), str(ok)]).exit_code == 0
    absent = str(tmp_path / "none.parquet")
    assert runner.invoke(cli.app, ["check-eex-history", absent, str(bad)]).exit_code == 0
