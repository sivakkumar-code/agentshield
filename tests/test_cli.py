import subprocess
import sys

import pytest

from agentshield import __version__
from agentshield.cli import main


def test_settings_command_prints_each_setting(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["settings"]) == 0
    out = capsys.readouterr().out
    assert "environment = development" in out
    assert "log_level = INFO" in out


def test_invalid_setting_gives_one_line_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AGENTSHIELD_LOG_LEVEL", "LOUD")
    assert main(["settings"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: invalid setting: log_level:")
    assert "Traceback" not in err
    assert err.count("\n") == 1


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"agentshield {__version__}"


def test_a_command_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 2  # argparse's usage-error code
    assert "required" in capsys.readouterr().err


def test_runs_as_a_module() -> None:
    result = subprocess.run(  # noqa: S603 - fixed arguments, our own interpreter
        [sys.executable, "-m", "agentshield", "--version"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"agentshield {__version__}"
