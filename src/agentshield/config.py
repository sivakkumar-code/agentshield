"""Typed settings, loaded from environment variables and `.env`.

Every setting has the `AGENTSHIELD_` prefix. A wrong value (a typo in the log level, an unknown environment) stops
the program at start-up instead of being noticed later. Secrets added in later steps will be `SecretStr`, so they
are shown as `**********` when settings are printed.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """All configuration. Values come from the environment, then `.env`, then the defaults below."""

    model_config = SettingsConfigDict(
        env_prefix="AGENTSHIELD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # other tools' variables in the same .env are not our concern
    )

    environment: Environment = "development"
    log_level: LogLevel = "INFO"
