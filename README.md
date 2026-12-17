# AgentShield

Security gateway for AI agents. AgentShield sits between an agent and the MCP servers that give it tools. Before a
tool call reaches a real system, AgentShield checks who the agent is and whether the call is allowed, holds it for a
person if needed, and records what happened.

> **Status: early development.** This README describes only what works today. Features are added step by step.

## Why

An agent that can call `delete_customer` will call it if a prompt injection or a bad plan tells it to. Instructions
in a prompt can be talked around. A check outside the model can't. AgentShield makes that check:

```
agent ──MCP──► AgentShield ──MCP──► tool server
                 identity · policy · approval · audit
```

The model never makes these decisions. They come from the agent's identity, written policy and the request itself.
The same request always gets the same answer, and every answer has a reason.

## What works today

- The `agentshield` package and command line, with typed settings.

## Quick start

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/agentshield settings     # shows the settings in effect
.venv/bin/pytest -q
```

## Configuration

Settings come from environment variables or a `.env` file. All are optional. See [.env.example](.env.example).

| Variable | Values | Default |
|---|---|---|
| `AGENTSHIELD_ENVIRONMENT` | `development`, `test`, `production` | `development` |
| `AGENTSHIELD_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | `INFO` |

An invalid value stops the program at start-up with a one-line error.

## License

[MIT](LICENSE)
