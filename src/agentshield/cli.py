"""Command line.

- `agentshield settings`: the settings in effect
- `agentshield gateway`: run the AgentShield gateway in front of the upstreams in `agentshield.toml`
- `agentshield sample-server customers`: run a sample MCP server over Streamable HTTP
- `agentshield tools URL` / `agentshield call URL TOOL --args JSON`: what an agent sees and does at that MCP server
"""

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import anyio
import uvicorn
from pydantic import ValidationError

from agentshield import __version__
from agentshield.config import Settings
from agentshield.errors import AgentShieldError
from agentshield.gateway.config import load_gateway_config
from agentshield.gateway.server import Upstream, build_gateway_app
from agentshield.samples import customers
from agentshield.tool_client import call_tool, list_tools

GATEWAY_PORT = 8100
SAMPLE_SERVER_PORT = 8101
DEFAULT_URL = f"http://127.0.0.1:{GATEWAY_PORT}/mcp"  # agents should talk to the gateway


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentshield", description="Security gateway for AI agents that use MCP tools."
    )
    # agentshield --version
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    # agentshield settings
    commands.add_parser("settings", help="show the settings in effect (secrets are masked)")

    # agentshield gateway                                (reads ./agentshield.toml, listens on 127.0.0.1:8100)
    # agentshield gateway --config other.toml --port 9100
    gateway = commands.add_parser("gateway", help="run the AgentShield gateway")
    gateway.add_argument("--config", type=Path, default=Path("agentshield.toml"), help="upstreams file (TOML)")
    gateway.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this machine only)")
    gateway.add_argument("--port", type=int, default=GATEWAY_PORT)

    # agentshield sample-server customers
    # agentshield sample-server customers --host 0.0.0.0 --port 9000
    serve = commands.add_parser("sample-server", help="run a sample MCP server with fake data")
    serve.add_argument("name", choices=["customers"], help="which sample server")
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this machine only)")
    serve.add_argument("--port", type=int, default=SAMPLE_SERVER_PORT)

    # agentshield tools                                  (the gateway, DEFAULT_URL)
    # agentshield tools http://127.0.0.1:8101/mcp        (the customers server directly)
    tools = commands.add_parser("tools", help="list the tools an MCP server offers")
    tools.add_argument("url", nargs="?", default=DEFAULT_URL, help=f"MCP endpoint (default: {DEFAULT_URL})")

    # agentshield call http://127.0.0.1:8100/mcp customers__get_customer --args '{"customer_id": "cus_001"}'
    # agentshield call http://127.0.0.1:8101/mcp get_customer --args '{"customer_id": "cus_001"}'
    call = commands.add_parser("call", help="call one tool on an MCP server")
    call.add_argument("url", help="MCP endpoint, e.g. " + DEFAULT_URL)
    call.add_argument("tool", help="tool name")
    call.add_argument("--args", default="{}", help='arguments as a JSON object, e.g. \'{"customer_id": "cus_001"}\'')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command. Returns 0 if it worked, 1 if it failed with a one-line error on stderr."""
    args = build_parser().parse_args(argv)
    try:
        settings = Settings()
        if args.command == "settings":
            for name, value in settings.model_dump().items():
                print(f"{name} = {value}")
        elif args.command == "gateway":
            config = load_gateway_config(args.config)
            upstreams = [Upstream(name=u.name, target=str(u.url)) for u in config.upstreams]
            logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
            uvicorn.run(
                build_gateway_app(upstreams, host=args.host),
                host=args.host,
                port=args.port,
                log_level=settings.log_level.lower(),
            )
        elif args.command == "sample-server":
            server = customers.build_server()
            uvicorn.run(
                server.streamable_http_app(host=args.host),
                host=args.host,
                port=args.port,
                log_level=settings.log_level.lower(),
            )
        elif args.command == "tools":
            _print_tools(args.url)
        else:  # "call"
            return _call(args.url, args.tool, _parse_arguments(args.args))
    except ValidationError as error:  # e.g. AGENTSHIELD_LOG_LEVEL=LOUD
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        print(f"error: invalid setting: {problems}", file=sys.stderr)
        return 1
    except AgentShieldError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _print_tools(url: str) -> None:
    for tool in anyio.run(list_tools, url):
        hints = tool.annotations
        flags = [
            label
            for label, on in [
                ("read-only", hints and hints.read_only_hint),
                ("destructive", hints and hints.destructive_hint),
            ]
            if on
        ]
        suffix = f"  [{', '.join(flags)}]" if flags else ""
        print(f"{tool.name}{suffix}\n    {tool.description or ''}")


def _call(url: str, tool: str, arguments: dict[str, Any]) -> int:
    outcome = anyio.run(call_tool, url, tool, arguments)
    trace = f" (correlation_id={outcome.correlation_id})" if outcome.correlation_id else ""
    if outcome.is_error:
        print(f"error: the tool failed: {outcome.output}{trace}", file=sys.stderr)
        return 1
    print(outcome.output)
    if trace:
        print(f"ok{trace}", file=sys.stderr)  # stderr, so stdout stays pure JSON for scripts
    return 0


def _parse_arguments(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise AgentShieldError(f"--args is not valid JSON ({error.msg})") from None
    if not isinstance(value, dict):
        raise AgentShieldError('--args must be a JSON object, e.g. \'{"customer_id": "cus_001"}\'')
    return value
