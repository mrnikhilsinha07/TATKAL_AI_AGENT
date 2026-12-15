"""Keep every test, including app startup hooks, off the user's database."""

import pytest


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("TATKAL_DB", str(tmp_path / "isolated.db"))
