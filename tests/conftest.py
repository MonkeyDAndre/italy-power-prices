import pytest


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Every test writes into its own temporary data and reports directories."""
    monkeypatch.setenv("ITALY_POWER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ITALY_POWER_REPORTS_DIR", str(tmp_path / "reports"))
    return tmp_path
