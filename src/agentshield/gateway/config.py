"""Which upstream MCP servers the gateway forwards to, read from a TOML file.

```toml
[[upstreams]]
name = "customers"
url = "http://127.0.0.1:8101/mcp"
```

Agents see each upstream tool as `<upstream name>__<tool name>`, e.g. `customers__get_customer`, so two servers
that both have a `search` tool can't collide.
"""

import tomllib
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator

from agentshield.errors import AgentShieldError

# Lowercase letters, digits and single dashes. No "_", so "__" in a tool name always marks where the upstream
# name ends.
UpstreamName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$", max_length=32)]


class GatewayConfigError(AgentShieldError):
    """The gateway config file is missing, isn't valid TOML, or has a wrong value."""


class UpstreamConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)  # a typo like "ulr" is an error, not ignored

    name: UpstreamName
    url: HttpUrl


class GatewayConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    upstreams: list[UpstreamConfig] = Field(min_length=1)

    @field_validator("upstreams")
    @classmethod
    def names_are_unique(cls, upstreams: list[UpstreamConfig]) -> list[UpstreamConfig]:
        names = [u.name for u in upstreams]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"upstream names must be unique, repeated: {', '.join(duplicates)}")
        return upstreams


def load_gateway_config(path: Path) -> GatewayConfig:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GatewayConfigError(f"gateway config file not found: {path}") from None
    except tomllib.TOMLDecodeError as error:
        raise GatewayConfigError(f"{path} is not valid TOML: {error}") from None
    try:
        return GatewayConfig.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise GatewayConfigError(f"{path}: {problems}") from None
