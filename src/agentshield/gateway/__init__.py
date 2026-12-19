"""The gateway: an MCP server to agents, and an MCP client to the upstream servers it protects."""

# The `_meta` key that carries the gateway's correlation ID: sent upstream with each call, returned to the agent.
CORRELATION_ID_KEY = "agentshield/correlation_id"
