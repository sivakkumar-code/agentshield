"""The customers sample server, tested in-process: `Client(server)` needs no network."""

from typing import Any

import pytest
from mcp import Client
from mcp.types import CallToolResult, TextContent

from agentshield.samples.customers import build_server

pytestmark = pytest.mark.anyio


async def call(tool: str, arguments: dict[str, Any], client: Client) -> CallToolResult:
    return await client.call_tool(tool, arguments)


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


async def test_offers_the_four_customer_tools() -> None:
    async with Client(build_server()) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {"list_customers", "get_customer", "update_customer_email", "delete_customer"}
    delete_hints = tools["delete_customer"].annotations
    assert delete_hints is not None
    assert delete_hints.destructive_hint is True
    read_hints = tools["get_customer"].annotations
    assert read_hints is not None
    assert read_hints.read_only_hint is True


async def test_list_customers_returns_summaries_only() -> None:
    async with Client(build_server()) as client:
        result = await call("list_customers", {}, client)
    assert result.structured_content is not None
    customers = result.structured_content["result"]
    assert len(customers) == 5
    assert set(customers[0]) == {"id", "name", "company"}  # no email in a list


async def test_get_customer_returns_the_full_record() -> None:
    async with Client(build_server()) as client:
        result = await call("get_customer", {"customer_id": "cus_001"}, client)
    assert not result.is_error
    assert result.structured_content == {
        "id": "cus_001",
        "name": "Asha Raman",
        "email": "asha.raman@example.com",
        "company": "Northwind Traders",
        "plan": "enterprise",
    }


async def test_unknown_customer_is_a_tool_error_not_a_crash() -> None:
    async with Client(build_server()) as client:
        result = await call("get_customer", {"customer_id": "cus_999"}, client)
    assert "customer 'cus_999' not found" in error_text(result)


async def test_missing_argument_is_rejected_by_the_schema() -> None:
    async with Client(build_server()) as client:
        result = await call("get_customer", {}, client)
    assert "customer_id" in error_text(result)


async def test_update_email() -> None:
    async with Client(build_server()) as client:
        updated = await call("update_customer_email", {"customer_id": "cus_002", "email": "d.o@example.org"}, client)
        fetched = await call("get_customer", {"customer_id": "cus_002"}, client)
    assert updated.structured_content is not None
    assert updated.structured_content["email"] == "d.o@example.org"
    assert fetched.structured_content == updated.structured_content


@pytest.mark.parametrize("bad_email", ["not-an-email", "a@b", "two@@example.com", "spa ce@example.com"])
async def test_update_email_rejects_invalid_addresses(bad_email: str) -> None:
    async with Client(build_server()) as client:
        result = await call("update_customer_email", {"customer_id": "cus_002", "email": bad_email}, client)
    assert "is not a valid email address" in error_text(result)


async def test_delete_removes_the_customer() -> None:
    async with Client(build_server()) as client:
        deleted = await call("delete_customer", {"customer_id": "cus_003"}, client)
        after = await call("get_customer", {"customer_id": "cus_003"}, client)
        again = await call("delete_customer", {"customer_id": "cus_003"}, client)
    assert deleted.structured_content == {"deleted": "cus_003"}
    assert "not found" in error_text(after)
    assert "not found" in error_text(again)


async def test_each_server_starts_from_fresh_data() -> None:
    async with Client(build_server()) as client:
        await call("delete_customer", {"customer_id": "cus_001"}, client)
    async with Client(build_server()) as client:
        result = await call("get_customer", {"customer_id": "cus_001"}, client)
    assert not result.is_error
