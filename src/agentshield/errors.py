"""Errors AgentShield raises on purpose, and how we recognise MCP connection failures."""

import httpx2
from mcp import MCPError


class AgentShieldError(Exception):
    """Base class: a failure we expected and can explain in one line. The message is safe to show as it is."""


def first_leaf(error: BaseException) -> BaseException:
    """The innermost first exception. The MCP SDK runs its transport in a task group, so a connection failure
    arrives wrapped in an ExceptionGroup."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error


def is_mcp_connection_failure(error: BaseException) -> bool:
    """True for network errors (`httpx2.HTTPError`) and MCP protocol errors (`MCPError`), however deeply wrapped.

    Anything else is a bug in our code and must not be mistaken for "the server is down".
    """
    return isinstance(first_leaf(error), httpx2.HTTPError | MCPError)
