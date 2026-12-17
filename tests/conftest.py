"""Test isolation: tests never see the developer's real .env file or AGENTSHIELD_ settings."""

import os
from pathlib import Path

import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"  # async tests (marked `anyio`) run on asyncio only; trio isn't installed


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # Settings reads ".env" from the current folder: an empty temp folder here
    for name in list(os.environ):
        if name.startswith("AGENTSHIELD_"):
            monkeypatch.delenv(name)
