# AgentShield

[![CI](https://github.com/sivakkumar-code/agentshield/actions/workflows/ci.yml/badge.svg)](https://github.com/sivakkumar-code/agentshield/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.14-blue)
![Type checked: mypy strict](https://img.shields.io/badge/types-mypy%20strict-informational)
![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-261230)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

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
- Quality gates on every push: lint, formatting, strict types, tests with coverage, dependency vulnerability scan.
- A sample **customers** MCP server with fake data, and a small MCP client on the command line.
- The **gateway**, as a pass-through: agents connect to it, see every upstream's tools as `<upstream>__<tool>`
  (`customers__get_customer`), and every call is forwarded with a correlation ID that appears in the gateway's log,
  the upstream request and the result.

**Not protected yet.** The gateway forwards every call, `delete_customer` included. And an agent that knows the
upstream's address can skip the gateway entirely. Both are the problems the next steps solve.

## Quick start

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/agentshield settings     # shows the settings in effect
.venv/bin/pytest -q
```

### Try it: an agent's calls through the gateway

```bash
# terminal 1: the customers MCP server (fake data) at http://127.0.0.1:8101/mcp
.venv/bin/agentshield sample-server customers

# terminal 2: the gateway at http://127.0.0.1:8100/mcp, forwarding to the upstreams in agentshield.toml
.venv/bin/agentshield gateway

# terminal 3: be the agent. `tools` and `call` talk to the gateway by default
.venv/bin/agentshield tools
.venv/bin/agentshield call http://127.0.0.1:8100/mcp customers__get_customer --args '{"customer_id": "cus_001"}'
.venv/bin/agentshield call http://127.0.0.1:8100/mcp customers__delete_customer --args '{"customer_id": "cus_002"}'  # forwarded: no policy yet

# the gap: straight to the upstream, the gateway never sees it
.venv/bin/agentshield call http://127.0.0.1:8101/mcp delete_customer --args '{"customer_id": "cus_003"}'
```

Calls through the gateway print `ok (correlation_id=…)` on stderr. The same ID is in the gateway's log line for the
call. The data is held in memory: restarting the customers server brings deleted customers back.

The upstreams are listed in [agentshield.toml](agentshield.toml). `GET /health` on the gateway answers
`{"status": "ok"}` while it is running.

## Configuration

Settings come from environment variables or a `.env` file. All are optional. See [.env.example](.env.example).

| Variable | Values | Default |
|---|---|---|
| `AGENTSHIELD_ENVIRONMENT` | `development`, `test`, `production` | `development` |
| `AGENTSHIELD_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | `INFO` |

An invalid value stops the program at start-up with a one-line error.

## Development

```bash
.venv/bin/pre-commit install    # once: run the checks below automatically on every commit

.venv/bin/ruff check .          # lint
.venv/bin/ruff format .         # format
.venv/bin/mypy                  # strict type check
.venv/bin/pytest --cov          # tests + coverage (must stay ≥ 90%)
.venv/bin/pip-audit --skip-editable   # known vulnerabilities in dependencies
```

CI runs the same checks on every push and pull request, on Python 3.12 and 3.14.

## How this repo is built: one step per branch

Each step lives on its own branch (`step-00-…`, `step-01-…`) and builds on the one before, so you can see what was
added and why. `main` is the latest finished step.

| Step | What it added |
|---|---|
| ✅ 00 | Python project, typed settings, `agentshield` command line |
| ✅ 01 | Quality gates: ruff, mypy (strict), coverage ≥ 90%, pre-commit, pip-audit, GitHub Actions CI |
| ✅ 02 | Sample customers MCP server (official MCP SDK v2, Streamable HTTP); `tools` and `call` commands |
| ✅ 03 | Pass-through gateway: `<upstream>__<tool>` names, forwarding, correlation IDs, `/health`; no security yet |

## License

[MIT](LICENSE)
