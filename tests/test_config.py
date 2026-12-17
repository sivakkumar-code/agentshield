from pathlib import Path

import pytest
from pydantic import ValidationError

from agentshield.config import Settings


def test_defaults_when_nothing_is_configured() -> None:
    settings = Settings()
    assert settings.environment == "development"
    assert settings.log_level == "INFO"


def test_reads_dotenv_file_in_current_folder(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("AGENTSHIELD_ENVIRONMENT=production\nAGENTSHIELD_LOG_LEVEL=DEBUG\n")
    settings = Settings()
    assert settings.environment == "production"
    assert settings.log_level == "DEBUG"


def test_environment_wins_over_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("AGENTSHIELD_LOG_LEVEL=DEBUG\n")
    monkeypatch.setenv("AGENTSHIELD_LOG_LEVEL", "ERROR")
    assert Settings().log_level == "ERROR"


def test_variables_without_our_prefix_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    assert Settings().log_level == "INFO"


@pytest.mark.parametrize(
    ("name", "value"),
    [("AGENTSHIELD_ENVIRONMENT", "staging"), ("AGENTSHIELD_LOG_LEVEL", "LOUD")],
)
def test_unknown_values_are_rejected(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings()
