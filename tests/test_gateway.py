"""The pass-through gateway: an agent's Client → gateway → upstream MCP server(s)."""

import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx2
import pytest
from mcp import Client, MCPError
from mcp.server import Server
from mcp.server.context import ServerRequestContext
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import INVALID_PARAMS, CallToolResult, ListToolsResult, PaginatedRequestParams, TextContent, Tool

from agentshield.cli import main
from agentshield.gateway import CORRELATION_ID_KEY
from agentshield.gateway.server import Upstream, build_gateway, build_gateway_app
from agentshield.samples.customers import build_server
from tests.servers import free_port, serve_http

pytestmark = pytest.mark.anyio

HEX_32 = re.compile(r"^[0-9a-f]{32}$")


def customers_gateway() -> Server[Any]:
    return build_gateway([Upstream("customers", build_server())])


def text_of(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def echo_server() -> MCPServer:
    """An upstream whose tool returns the request `_meta` it received."""
    server = MCPServer("echo")

    @server.tool()
    def seen_meta(ctx: Context) -> str:
        return json.dumps(dict(ctx.request_context.meta or {}))

    return server


# ---------- tools/list ----------


async def test_lists_upstream_tools_with_the_upstream_prefix() -> None:
    async with Client(customers_gateway()) as agent:
        tools = {tool.name: tool for tool in (await agent.list_tools()).tools}
    assert set(tools) == {
        "customers__list_customers",
        "customers__get_customer",
        "customers__update_customer_email",
        "customers__delete_customer",
    }


async def test_schemas_and_descriptions_pass_through_unchanged() -> None:
    async with Client(build_server()) as direct:
        original = {t.name: t for t in (await direct.list_tools()).tools}["get_customer"]
    async with Client(customers_gateway()) as agent:
        proxied = {t.name: t for t in (await agent.list_tools()).tools}["customers__get_customer"]
    assert proxied.model_dump(exclude={"name"}) == original.model_dump(exclude={"name"})


async def test_lists_tools_from_every_upstream() -> None:
    gateway = build_gateway([Upstream("crm", build_server()), Upstream("echo", echo_server())])
    async with Client(gateway) as agent:
        names = {tool.name for tool in (await agent.list_tools()).tools}
    assert {"crm__get_customer", "echo__seen_meta"} <= names


async def test_an_upstream_that_is_down_is_left_out_of_the_list(caplog: pytest.LogCaptureFixture) -> None:
    gateway = build_gateway(
        [Upstream("down", f"http://127.0.0.1:{free_port()}/mcp"), Upstream("customers", build_server())]
    )
    with caplog.at_level(logging.WARNING, logger="agentshield.gateway"):
        async with Client(gateway) as agent:
            names = {tool.name for tool in (await agent.list_tools()).tools}
    assert names
    assert all(name.startswith("customers__") for name in names)
    assert "tools/list upstream=down unavailable (ConnectError)" in caplog.text


async def test_reads_every_page_of_an_upstream_tool_list() -> None:
    pages = {None: (["a", "b"], "page-2"), "page-2": (["c"], None)}

    async def list_tools(_ctx: ServerRequestContext[Any], params: PaginatedRequestParams | None) -> ListToolsResult:
        names, next_cursor = pages[params.cursor if params else None]
        tools = [Tool(name=n, input_schema={"type": "object"}) for n in names]
        return ListToolsResult(tools=tools, next_cursor=next_cursor)

    paged = Server("paged", on_list_tools=list_tools)
    async with Client(build_gateway([Upstream("paged", paged)])) as agent:
        names = [tool.name for tool in (await agent.list_tools()).tools]
    assert names == ["paged__a", "paged__b", "paged__c"]


# ---------- tools/call ----------


async def test_forwards_a_call_and_returns_the_upstream_result() -> None:
    async with Client(customers_gateway()) as agent:
        result = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["name"] == "Asha Raman"


async def test_routes_each_call_to_its_own_upstream() -> None:
    gateway = build_gateway([Upstream("a", build_server()), Upstream("b", build_server())])
    async with Client(gateway) as agent:
        await agent.call_tool("a__delete_customer", {"customer_id": "cus_001"})
        in_a = await agent.call_tool("a__get_customer", {"customer_id": "cus_001"})
        in_b = await agent.call_tool("b__get_customer", {"customer_id": "cus_001"})
    assert in_a.is_error  # deleted in a
    assert not in_b.is_error  # b is a different server


async def test_every_call_gets_its_own_correlation_id() -> None:
    async with Client(customers_gateway()) as agent:
        first = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
        second = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
    assert first.meta is not None
    assert second.meta is not None
    assert HEX_32.match(first.meta[CORRELATION_ID_KEY])
    assert first.meta[CORRELATION_ID_KEY] != second.meta[CORRELATION_ID_KEY]


async def test_the_upstreams_identity_is_not_passed_on() -> None:
    async with Client(customers_gateway()) as agent:
        result = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
    assert result.meta is not None
    # The SDK stamps the responding server's info on every result: the agent must see the gateway's, not the
    # upstream's ("customers").
    assert set(result.meta) == {CORRELATION_ID_KEY, "io.modelcontextprotocol/serverInfo"}
    assert result.meta["io.modelcontextprotocol/serverInfo"]["name"] == "agentshield"


async def test_the_upstream_receives_the_same_correlation_id() -> None:
    async with Client(build_gateway([Upstream("echo", echo_server())])) as agent:
        result = await agent.call_tool("echo__seen_meta", {})
    upstream_saw = json.loads(text_of(result))
    assert result.meta is not None
    assert upstream_saw[CORRELATION_ID_KEY] == result.meta[CORRELATION_ID_KEY]


async def test_a_tool_error_passes_through_as_a_tool_error() -> None:
    async with Client(customers_gateway()) as agent:
        result = await agent.call_tool("customers__get_customer", {"customer_id": "nope"})
    assert result.is_error
    assert "customer 'nope' not found" in text_of(result)
    assert result.meta is not None
    assert CORRELATION_ID_KEY in result.meta


@pytest.mark.parametrize("name", ["payments__refund", "get_customer", "customers_get_customer", "customers__"])
async def test_unknown_tools_are_a_protocol_error(name: str) -> None:
    async with Client(customers_gateway()) as agent:
        with pytest.raises(MCPError) as raised:
            await agent.call_tool(name, {})
    assert raised.value.error.code == INVALID_PARAMS
    assert raised.value.error.message == f"unknown tool: {name}"


async def test_an_upstream_that_is_down_gives_a_tool_error_without_its_address() -> None:
    address = f"http://127.0.0.1:{free_port()}/mcp"
    async with Client(build_gateway([Upstream("customers", address)])) as agent:
        result = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
    assert result.is_error
    assert text_of(result) == "upstream 'customers' is unavailable"
    assert address not in text_of(result)


async def test_each_call_is_logged_with_its_outcome(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="agentshield.gateway"):
        async with Client(customers_gateway()) as agent:
            ok = await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
            await agent.call_tool("customers__get_customer", {"customer_id": "nope"})
            with pytest.raises(MCPError):
                await agent.call_tool("nope__x", {})
    assert ok.meta is not None
    lines = [r.getMessage() for r in caplog.records if r.name == "agentshield.gateway"]
    assert any(f"correlation_id={ok.meta[CORRELATION_ID_KEY]}" in line and "outcome=ok" in line for line in lines)
    assert any("tool=customers__get_customer outcome=tool_error" in line for line in lines)
    assert any("tool=nope__x outcome=unknown_tool" in line for line in lines)


async def test_a_bug_in_the_gateway_is_not_reported_as_an_unavailable_upstream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BrokenClient:
        def __init__(self, target: object) -> None: ...

        async def __aenter__(self) -> None:
            raise RuntimeError("a bug in our code")

        async def __aexit__(self, *exc_info: object) -> None: ...

    gateway = customers_gateway()
    monkeypatch.setattr("agentshield.gateway.server.Client", BrokenClient)
    async with Client(gateway) as agent:
        # The SDK turns an unexpected exception into a generic protocol error: no "unavailable", and nothing from
        # the exception's own message reaches the agent.
        with pytest.raises(MCPError, match=r"^Internal server error$"):
            await agent.call_tool("customers__get_customer", {"customer_id": "cus_001"})
        with pytest.raises(MCPError, match=r"^Internal server error$"):
            await agent.list_tools()


# ---------- over real HTTP ----------


async def test_health_and_mcp_over_http() -> None:
    with (
        serve_http(build_server().streamable_http_app()) as upstream,
        serve_http(build_gateway_app([Upstream("customers", f"{upstream}/mcp")])) as gateway,
    ):
        async with httpx2.AsyncClient() as http:
            health = await http.get(f"{gateway}/health")
        async with Client(f"{gateway}/mcp") as agent:
            result = await agent.call_tool("customers__get_customer", {"customer_id": "cus_002"})
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert result.structured_content is not None
    assert result.structured_content["name"] == "Daniel Okafor"


def test_cli_call_through_the_gateway_prints_the_correlation_id(capsys: pytest.CaptureFixture[str]) -> None:
    with (
        serve_http(build_server().streamable_http_app()) as upstream,
        serve_http(build_gateway_app([Upstream("customers", f"{upstream}/mcp")])) as gateway,
    ):
        code = main(["call", f"{gateway}/mcp", "customers__delete_customer", "--args", '{"customer_id": "cus_001"}'])
    captured = capsys.readouterr()
    assert code == 0
    assert json.loads(captured.out) == {"deleted": "cus_001"}
    assert re.fullmatch(r"ok \(correlation_id=[0-9a-f]{32}\)\n", captured.err)


def test_cli_gateway_reads_the_config_and_runs_uvicorn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gw.toml"
    config.write_text('[[upstreams]]\nname = "customers"\nurl = "http://127.0.0.1:8101/mcp"\n')
    seen: dict[str, object] = {}

    def fake_run(app: object, **kwargs: object) -> None:
        seen.update(kwargs)

    monkeypatch.setattr("agentshield.cli.uvicorn.run", fake_run)
    assert main(["gateway", "--config", str(config), "--port", "9100"]) == 0
    assert seen == {"host": "127.0.0.1", "port": 9100, "log_level": "info"}


def test_cli_gateway_with_a_bad_config_is_one_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["gateway", "--config", str(tmp_path / "missing.toml")]) == 1
    assert capsys.readouterr().err == f"error: gateway config file not found: {tmp_path / 'missing.toml'}\n"
