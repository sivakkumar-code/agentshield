"""A small MCP client for the command line: list a server's tools, call one tool.

It talks to any MCP server over Streamable HTTP: a sample server now, AgentShield's gateway from step 03 on. That makes
it the simplest way to see what an agent would see.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from mcp import Client, MCPError
from mcp.types import TextContent, Tool

from agentshield.errors import AgentShieldError, first_leaf, is_mcp_connection_failure
from agentshield.gateway import CORRELATION_ID_KEY


class ServerUnreachableError(AgentShieldError):
    """The MCP server could not be reached, or the exchange with it failed at the protocol level."""


@dataclass(frozen=True)
class ToolCallOutcome:
    is_error: bool
    output: str  # structured content as JSON when the tool returned it, otherwise the text content
    correlation_id: str | None = None  # present when the call went through the AgentShield gateway


async def list_tools(url: str) -> list[Tool]:
    async with _connect(url) as client:
        return (await client.list_tools()).tools


async def call_tool(url: str, name: str, arguments: dict[str, Any]) -> ToolCallOutcome:
    async with _connect(url) as client:
        result = await client.call_tool(name, arguments)
    if result.structured_content is not None and not result.is_error:
        output = json.dumps(result.structured_content, indent=2)
    else:
        output = "\n".join(block.text for block in result.content if isinstance(block, TextContent))
    correlation_id = (result.meta or {}).get(CORRELATION_ID_KEY)
    return ToolCallOutcome(
        is_error=bool(result.is_error),
        output=output,
        correlation_id=correlation_id if isinstance(correlation_id, str) else None,
    )


@asynccontextmanager
async def _connect(url: str) -> AsyncIterator[Client]:
    """`Client(url)`, with network and protocol failures turned into one `ServerUnreachableError`.

    A tool that fails is not an exception: it comes back as a result with `is_error=True`.
    """
    try:
        async with Client(url) as client:
            yield client
    except Exception as error:
        if not is_mcp_connection_failure(error):
            raise  # anything else is a bug: let it surface
        cause = first_leaf(error)
        if isinstance(cause, MCPError):  # the server answered, with a protocol error: show its message
            raise ServerUnreachableError(f"MCP server at {url} rejected the request: {cause}") from error
        raise ServerUnreachableError(f"cannot reach an MCP server at {url} ({type(cause).__name__})") from error
