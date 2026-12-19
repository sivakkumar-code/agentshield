"""The command-line MCP client against the customers server over real HTTP (Streamable HTTP on a local port)."""

import json
from collections.abc import Iterator
from typing import Any

import pytest

from agentshield.cli import main
from agentshield.samples.customers import build_server
from agentshield.tool_client import ServerUnreachableError, call_tool, list_tools
from tests.servers import free_port, serve_http


@pytest.fixture
def customers_url() -> Iterator[str]:
    with serve_http(build_server().streamable_http_app()) as base_url:
        yield f"{base_url}/mcp"


# ---------- tool_client ----------


@pytest.mark.anyio
async def test_list_tools_over_http(customers_url: str) -> None:
    names = {tool.name for tool in await list_tools(customers_url)}
    assert "delete_customer" in names


@pytest.mark.anyio
async def test_call_tool_returns_structured_content_as_json(customers_url: str) -> None:
    outcome = await call_tool(customers_url, "get_customer", {"customer_id": "cus_004"})
    assert not outcome.is_error
    assert json.loads(outcome.output)["name"] == "Carlos Mendes"


@pytest.mark.anyio
async def test_a_failing_tool_is_an_outcome_not_an_exception(customers_url: str) -> None:
    outcome = await call_tool(customers_url, "get_customer", {"customer_id": "nope"})
    assert outcome.is_error
    assert "not found" in outcome.output


@pytest.mark.anyio
async def test_nothing_listening_is_server_unreachable() -> None:
    url = f"http://127.0.0.1:{free_port()}/mcp"  # free = nobody listening
    with pytest.raises(ServerUnreachableError, match=r"^cannot reach an MCP server at .* \(ConnectError\)$"):
        await list_tools(url)


@pytest.mark.anyio
async def test_wrong_path_shows_the_servers_error(customers_url: str) -> None:
    with pytest.raises(ServerUnreachableError, match=r"rejected the request: Not Found$"):
        await list_tools(customers_url.replace("/mcp", "/not-mcp"))


@pytest.mark.anyio
async def test_a_bug_is_not_disguised_as_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenClient:
        def __init__(self, url: str) -> None: ...

        async def __aenter__(self) -> None:
            raise RuntimeError("a bug in our code")

        async def __aexit__(self, *exc_info: object) -> None: ...

    monkeypatch.setattr("agentshield.tool_client.Client", BrokenClient)
    with pytest.raises(RuntimeError, match="a bug in our code"):
        await list_tools("http://127.0.0.1:1/mcp")


# ---------- CLI ----------


def test_cli_tools_marks_destructive_tools(customers_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["tools", customers_url]) == 0
    out = capsys.readouterr().out
    assert "delete_customer  [destructive]" in out
    assert "get_customer  [read-only]" in out


def test_cli_call_prints_the_result(customers_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["call", customers_url, "delete_customer", "--args", '{"customer_id": "cus_005"}']) == 0
    assert json.loads(capsys.readouterr().out) == {"deleted": "cus_005"}


def test_cli_call_tool_failure_exits_1(customers_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["call", customers_url, "get_customer", "--args", '{"customer_id": "nope"}']) == 1
    assert capsys.readouterr().err.startswith("error: the tool failed:")


def test_cli_unreachable_server_is_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["tools", f"http://127.0.0.1:{free_port()}/mcp"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: cannot reach an MCP server at")
    assert err.count("\n") == 1


@pytest.mark.parametrize(
    ("args", "message"),
    [("{not json", "--args is not valid JSON"), ("[1, 2]", "--args must be a JSON object")],
)
def test_cli_bad_args_are_rejected_before_connecting(
    args: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["call", "http://127.0.0.1:1/mcp", "get_customer", "--args", args]) == 1
    assert message in capsys.readouterr().err


def test_cli_sample_server_runs_uvicorn_with_the_given_address(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(app: object, **kwargs: object) -> None:
        seen.update(kwargs)

    monkeypatch.setattr("agentshield.cli.uvicorn.run", fake_run)
    assert main(["sample-server", "customers", "--port", "9123"]) == 0
    assert seen == {"host": "127.0.0.1", "port": 9123, "log_level": "info"}
