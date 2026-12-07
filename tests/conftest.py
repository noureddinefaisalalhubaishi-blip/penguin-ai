import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("PENGUIN_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PENGUIN_API_TOKEN", "test-token")
    from penguin.config import Settings

    return Settings()
