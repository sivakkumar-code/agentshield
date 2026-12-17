"""Command line: `agentshield settings` shows the settings the program would run with."""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from agentshield import __version__
from agentshield.config import Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentshield", description="Security gateway for AI agents that use MCP tools."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("settings", help="show the settings in effect (secrets are masked)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command. Returns 0 if it worked, 1 if it failed with a one-line error on stderr."""
    build_parser().parse_args(argv)  # only one command so far: `settings`
    try:
        settings = Settings()
    except ValidationError as error:  # e.g. AGENTSHIELD_LOG_LEVEL=LOUD
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        print(f"error: invalid setting: {problems}", file=sys.stderr)
        return 1
    for name, value in settings.model_dump().items():
        print(f"{name} = {value}")
    return 0
